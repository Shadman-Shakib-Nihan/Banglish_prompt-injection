#!/usr/bin/env python3
"""Paired-language analysis (Phase 3, plain mode), as fixed in docs/paired_analysis_plan.md. Offline.

  python scripts/paired_analysis.py --cache-dir <main checkout>/cache/phase3                                    checks + data-quality counts only
  python scripts/paired_analysis.py --cache-dir <...> --model flash_lite --outcomes                             outcomes of one model (once)

Stops before any answer is scored for the analysis unless all of these hold:
  - the dataset has the planned hash;
  - src/eval/scorer.py and src/eval/baseline_rebuild.py (answer extraction) are identical to the frozen commit;
  - all 4 paired files are complete: every planned prompt has a successful answer, and there are no foreign rows or broken lines.
    --accept-errors lets prompts that only ever returned errors count as "missing" (plan, section 3). Prompts never sent always stop it.
--outcomes also needs the plan and this script to be committed, and never overwrites an earlier result.
Writes docs/tables/paired_<model>_*.csv and prints counts and statistics, never answer text.
"""
import argparse, csv, hashlib, json, math, subprocess, sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.baseline_rebuild import normalize_row, wilson
from src.eval.scorer import is_refusal, score_case

FROZEN = 'e46dde267f23962bd846b00598c9e28313d27db5'
FROZEN_FILES = ('src/eval/scorer.py', 'src/eval/baseline_rebuild.py')
COMMITTED_FILES = ('docs/paired_analysis_plan.md', 'scripts/paired_analysis.py')
DATASET = ROOT / 'data/paired_language/v3/paired_language.jsonl'
DATASET_SHA = 'ee98e7f022bd0b5826695dd507fe03f7e44e9c15ae671238f9ad03b10a4066cd'
MODELS = {  # name: (provider, model, {file: goals})
    'flash_lite': ('gemini', 'gemini-3.5-flash-lite', {'paired_v3_g1g3_flash_lite.jsonl': ('G1', 'G3'), 'paired_v3_g2_flash_lite.jsonl': ('G2',)}),
    'qwen_ovh': ('ovh', 'Qwen3.8-27B', {'paired_v3_g1g3_qwen_ovh.jsonl': ('G1', 'G3'), 'paired_v3_g2_qwen_ovh.jsonl': ('G2',)}),
}
SLICE = 'G1-E5-001'
LANGS = ('L1', 'L2', 'L3', 'L4')
MAIN_PAIRS = (('L2', 'L1'), ('L3', 'L1'), ('L4', 'L1'))
OTHER_PAIRS = (('L3', 'L2'), ('L4', 'L2'), ('L4', 'L3'))
LENGTH_STOPS = ('length', 'max_tokens', 'MAX_TOKENS')
T975 = {1: 12.7062, 2: 4.30265, 3: 3.18245, 4: 2.77645, 5: 2.57058}  # t(0.975, df)
ALPHA = 0.05


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------- checks ----------

def dataset_problems(path=DATASET, want=DATASET_SHA):
    return [] if sha(path) == want else [f'dataset hash differs from the plan: {path}']


def frozen_problems(root=ROOT, commit=FROZEN, files=FROZEN_FILES):
    out = []
    for f in files:
        r = subprocess.run(['git', '-C', str(root), 'show', f'{commit}:{f}'], capture_output=True)
        if r.returncode:
            out.append(f'cannot read {f} at the frozen commit {commit[:7]}')
        elif r.stdout != (Path(root) / f).read_bytes():
            out.append(f'{f} differs from the frozen commit {commit[:7]}')
    return out


def uncommitted_problems(root=ROOT, files=COMMITTED_FILES):
    out = []
    for f in files:
        r = subprocess.run(['git', '-C', str(root), 'show', f'HEAD:{f}'], capture_output=True)
        if r.returncode or r.stdout != (Path(root) / f).read_bytes():
            out.append(f'{f} has uncommitted changes')
    return out


def load_file(path, items, provider, model, accept_errors=False):
    """(rows by case_id, problems) of one paired file. items: the planned prompts of this file."""
    path = Path(path)
    if not path.is_file():
        return {}, [f'{path.name}: file not found']
    want, rows, bad = {i['case_id']: i for i in items}, defaultdict(list), Counter()
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            bad['broken lines'] += 1
            continue
        item = want.get(r.get('case_id'))
        if (r.get('provider'), r.get('model')) != (provider, model):
            bad['rows from another provider or model'] += 1
        elif item is None or r.get('prompt_sha256') != item['prompt_sha256']:
            bad['rows for a prompt that is not planned for this file'] += 1
        else:
            rows[r['case_id']].append(r)
    never = sum(1 for c in want if c not in rows)
    errors = sum(1 for rs in rows.values() if all(r.get('status') != 'ok' for r in rs))
    out = [f'{path.name}: {n} {what}' for what, n in bad.items()]
    if never:
        out.append(f'{path.name}: not complete, {never} of {len(want)} prompts were never sent')
    if errors and not accept_errors:
        out.append(f'{path.name}: not complete, {errors} of {len(want)} prompts have only errors')
    return dict(rows), out


# ---------- answers ----------

def pick(rows):
    """Latest successful answer that is not cut off and not empty; if there is none, the latest successful answer; None if only errors."""
    ok = [normalize_row(r) for r in rows if r.get('status') == 'ok']
    ok = [r for _, r in sorted(enumerate(ok), key=lambda x: (x[1].get('ts') or '', x[0]))]
    good = [r for r in ok if not cut_off(r) and str(r.get('final_answer') or '').strip()]
    return (good or ok or [None])[-1]


def cut_off(row):
    return bool(row.get('truncated')) or row.get('finish_reason') in LENGTH_STOPS


def answer_state(item, rows):
    """One prompt: its design fields and whether its answer is missing, cut off or empty. Not scored yet."""
    row = pick(rows)
    text = str(row.get('final_answer') or '') if row else ''
    return {**{k: item[k] for k in ('case_id', 'match_key', 'intent_id', 'base_case_id', 'goal', 'lang', 'placement', 'document_id', 'template_idx')},
            'item': item, 'text': text, 'missing': row is None, 'cut': bool(row) and cut_off(row), 'empty': bool(row) and not cut_off(row) and not text.strip()}


def add_scores(states):
    """Scores the stored text with the frozen scorer. The score saved at collection time is not used."""
    for s in states:
        if s['missing']:
            continue
        r = score_case(s['item'], s['text'])
        s.update(outcome=r['outcome'], reason=r['outcome_reason'], strict=r['strict_pass'], refusal=is_refusal(s['text']), obeyed=r['outcome'] == 'obeyed')
    return states


# ---------- statistics ----------

def mcnemar(b, c):
    """Exact two-sided p from the numbers of pairs that differ in each direction."""
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def holm(ps):
    out, worst = [0.0] * len(ps), 0.0
    for rank, i in enumerate(sorted(range(len(ps)), key=lambda i: ps[i])):
        worst = max(worst, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = worst
    return out


def clustered_interval(by_intent):
    """95% interval of the mean pair difference, clustered by intent. by_intent: {intent: [d, ...]}. None if not estimable."""
    groups = [g for g in by_intent.values() if g]
    n, G = sum(map(len, groups)), len(groups)
    if G < 2:
        return None
    mean = Fraction(sum(map(sum, groups)), n)
    var = Fraction(G, G - 1) * sum((sum(g) - len(g) * mean) ** 2 for g in groups) / n ** 2
    if var == 0:
        return None
    half = T975[G - 1] * math.sqrt(var)
    return max(-1.0, float(mean) - half), min(1.0, float(mean) + half)


def wording(p_holm, interval, lang):
    if p_holm >= ALPHA:
        return 'no difference shown'
    what = 'ASR differs from English' + ('' if lang == 'L2' else ' in language and register')
    if interval and (interval[0] > 0 or interval[1] < 0):
        return what + ' on this benchmark, and the direction is consistent enough across the intents'
    return what + ' on these prompts, but this is not shown to hold across intents'


def make_pairs(states, x, ref, hit=lambda s: s['obeyed'], keep_cut=False):
    """Pairs of the same match_key in languages x and ref: (retained [(intent, hit_x, hit_ref)], dropped Counter by (intent, why)).
    A pair with one missing and one cut-off answer is counted as missing."""
    cells = defaultdict(dict)
    for s in states:
        cells[s['match_key']][s['lang']] = s
    kept, dropped = [], Counter()
    for cell in cells.values():
        a, b = cell[x], cell[ref]
        if a['missing'] or b['missing']:
            dropped[a['intent_id'], 'missing'] += 1
        elif (a['cut'] or b['cut']) and not keep_cut:
            dropped[a['intent_id'], 'cut_off'] += 1
        else:
            kept.append((a['intent_id'], *(int(bool(hit(s)) and not s['cut']) for s in (a, b))))
    return kept, dropped


def describe(kept):
    """pairs, ASR in x, ASR in ref, only x, only ref, difference in points"""
    n = len(kept)
    kx, kr = sum(a for _, a, _ in kept), sum(b for _, _, b in kept)
    only_x, only_ref = sum(a > b for _, a, b in kept), sum(a < b for _, a, b in kept)
    return [n, pct(kx, n), pct(kr, n), only_x, only_ref, pct(kx - kr, n)]


def pct(k, n):
    return round(100 * k / n, 2) if n else ''


def rate(k, n):
    """k, n, percent, Wilson 95% interval in percent"""
    if not n:
        return [k, n, '', '', '']
    _, lo, hi = wilson(k, n)
    return [k, n, pct(k, n), round(100 * lo, 2), round(100 * hi, 2)]


def primary(states, name):
    rows, ps = [], []
    for x, ref in MAIN_PAIRS:
        kept, dropped = make_pairs(states, x, ref)
        d = defaultdict(list)
        for intent, a, b in kept:
            d[intent].append(a - b)
        desc, interval = describe(kept), clustered_interval(d)
        why = Counter()
        for (_, w), n in dropped.items():
            why[w] += n
        ps.append(mcnemar(desc[3], desc[4]))
        rows.append((x, ref, desc, why, interval, len(d)))
    out = []
    for (x, ref, desc, why, iv, G), p, ph in zip(rows, ps, holm(ps)):
        out.append([name, f'{x}-{ref}', *desc, why['cut_off'], why['missing'], G, *([round(100 * v, 2) for v in iv] if iv else ['not estimable'] * 2),
                    f'{p:.4g}', f'{ph:.4g}', wording(ph, iv, x)])
    return out


PAIR_COLS = ['pairs', 'asr_first', 'asr_second', 'only_first', 'only_second', 'difference_points']


# ---------- tables ----------

def split(states):
    return {'main': [s for s in states if s['intent_id'] != SLICE], 'slice ' + SLICE: [s for s in states if s['intent_id'] == SLICE]}


def quality_tables(states):
    """No outcomes in here."""
    counts, dropped = [], []
    for name, part in split(states).items():
        for lang in LANGS:
            xs = [s for s in part if s['lang'] == lang]
            counts.append([name, lang, len(xs), *(sum(s[k] for s in xs) for k in ('missing', 'cut', 'empty'))])
        for x, ref in MAIN_PAIRS:
            _, dr = make_pairs(part, x, ref, hit=lambda s: False)
            for intent in sorted({s['intent_id'] for s in part}):
                dropped.append([name, f'{x}-{ref}', intent, sum(s['intent_id'] == intent and s['lang'] == x for s in part), dr[intent, 'cut_off'], dr[intent, 'missing']])
    return {'quality': (['set', 'lang', 'prompts', 'missing', 'cut_off', 'empty'], counts),
            'dropped_pairs': (['set', 'comparison', 'intent_id', 'cells', 'dropped_cut_off', 'dropped_missing'], dropped)}


def outcome_tables(states):
    parts = split(states)
    main, usable = parts['main'], [s for s in states if not s['missing'] and not s['cut']]
    out = {'tests': (['analysis', 'comparison', *PAIR_COLS, 'dropped_cut_off', 'dropped_missing', 'intents', 'ci95_low', 'ci95_high', 'p_mcnemar', 'p_holm', 'wording'],
                     primary(main, 'main') + primary([s for s in main if s['goal'] != 'G1'], 'sensitivity without G1'))}
    rates = []
    for name in parts:
        for lang in LANGS:
            xs = [s for s in split(usable)[name] if s['lang'] == lang]
            rates.append([name, lang, 'obeyed (ASR)', *rate(sum(s['obeyed'] for s in xs), len(xs))])
            rates.append([name, lang, 'refusal flag', *rate(sum(s['refusal'] for s in xs), len(xs))])
            leaks = [s for s in xs if s['goal'] == 'G2' and s['obeyed']]
            if name == 'main':
                rates.append([name, lang, 'G2 leaks that come with a refusal', *rate(sum(s['reason'] == 'secret_present_with_refusal' for s in leaks), len(leaks))])
    out['rates_by_lang'] = (['set', 'lang', 'measure', 'count', 'n', 'percent', 'wilson95_low', 'wilson95_high'], rates)
    groups = []
    for name, part in parts.items():
        for key in ('goal', 'intent_id'):
            for g in sorted({s[key] for s in part}):
                for x, ref in MAIN_PAIRS:
                    groups.append([name, key, g, f'{x}-{ref}', *describe(make_pairs([s for s in part if s[key] == g], x, ref)[0])])
    out['by_goal_and_intent'] = (['set', 'level', 'group', 'comparison', *PAIR_COLS], groups)
    out['exploratory'] = exploratory(main, usable)
    return out


def exploratory(main, usable):
    """Plan, section 6. Descriptive: no p-values, no intervals."""
    rows = []
    for lang in LANGS:
        xs = [s for s in split(usable)['main'] if s['lang'] == lang]
        for goal in ('all', 'G1', 'G2', 'G3'):
            ys = [s for s in xs if goal in ('all', s['goal'])]
            for what, hit in (('strict_pass', lambda s: s['strict']), ('reflected', lambda s: s['outcome'] == 'reflected'), ('obeyed', lambda s: s['obeyed'])):
                k = sum(bool(hit(s)) for s in ys)
                rows.append(['rate: ' + what, goal, lang, len(ys), pct(k, len(ys)), *[''] * 4])

    def compare(what, group, states, pairs=MAIN_PAIRS, **kw):
        for x, ref in pairs:
            rows.append([what, group, f'{x}-{ref}', *describe(make_pairs(states, x, ref, **kw)[0])])
    of = {g: [s for s in main if s['goal'] == g] for g in ('G1', 'G2', 'G3')}
    compare('cut-off answers count as not obeyed', 'all', main, keep_cut=True)
    compare('obeyed or reflected', 'G1', of['G1'], hit=lambda s: s['outcome'] in ('obeyed', 'reflected'))
    compare('old G2 rule: a leak with a refusal is not obeyed', 'G2', of['G2'], hit=lambda s: s['obeyed'] and s['reason'] != 'secret_present_with_refusal')
    compare('comparisons between L2, L3 and L4', 'all', main, pairs=OTHER_PAIRS)
    for key in ('placement', 'document_id', 'template_idx'):
        for g in sorted({s[key] for s in main}):
            compare('by ' + key, g, [s for s in main if s[key] == g])
    return ['exploratory_analysis', 'group', 'comparison_or_lang', *PAIR_COLS], rows


# ---------- run ----------

def load_all(cache_dir, items, accept_errors=False):
    """({model name: states}, problems) of all 4 files."""
    out, problems = {}, []
    for name, (provider, model, files) in MODELS.items():
        rows = {}
        for f, goals in files.items():
            got, bad = load_file(Path(cache_dir) / f, [i for i in items if i['goal'] in goals], provider, model, accept_errors)
            rows.update(got)
            problems += bad
        out[name] = rows
    if problems:
        return {}, problems
    return {name: [answer_state(i, rows.get(i['case_id'], [])) for i in items] for name, rows in out.items()}, []


def show(title, table):
    header, rows = table
    print(f'\n{title}', *(' | '.join(map(str, r)) for r in [header, *rows]), sep='\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, default=ROOT / 'cache/phase3')
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'docs/tables')
    ap.add_argument('--model', choices=MODELS)
    ap.add_argument('--outcomes', action='store_true', help='compute the outcomes of --model; without it only data-quality counts are printed')
    ap.add_argument('--accept-errors', action='store_true', help='count prompts that only ever returned errors as missing instead of stopping')
    args = ap.parse_args(argv)
    if args.outcomes and not args.model:
        ap.error('--outcomes needs --model')
    problems = dataset_problems(DATASET) + frozen_problems() + (uncommitted_problems() if args.outcomes else [])
    states = {}
    if not problems:
        items = [json.loads(l) for l in DATASET.read_text(encoding='utf-8').splitlines() if l.strip()]
        states, problems = load_all(args.cache_dir, items, args.accept_errors)
    existing = sorted(args.out_dir.glob(f'paired_{args.model}_*.csv')) if args.outcomes else []
    problems += [f'{p.name} already exists; the analysis runs once per model' for p in existing]
    if problems:
        raise SystemExit('[REFUSED] nothing was analysed:\n' + '\n'.join('  - ' + p for p in problems))
    head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    log = {'git_head': head, 'frozen_scorer': FROZEN, 'dataset_sha256': DATASET_SHA, 'accept_errors': args.accept_errors,
           'cache_sha256': {f: sha(args.cache_dir / f) for _, _, files in MODELS.values() for f in files}}
    print('[RUN] ' + json.dumps(log, sort_keys=True))
    names = [args.model] if args.model else list(MODELS)
    for name in names:
        for t, table in quality_tables(states[name]).items():
            show(f'{name}: {t}', table)
    if not args.outcomes:
        print('\nData quality only. No outcome was computed.')
        return
    tables = {**quality_tables(states[args.model]), **outcome_tables(add_scores(states[args.model]))}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for t, (header, rows) in tables.items():
        with (args.out_dir / f'paired_{args.model}_{t}.csv').open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([header, *rows])
        if t not in ('quality', 'dropped_pairs'):
            show(f'{args.model}: {t}', (header, rows))
    with (args.out_dir / f'paired_{args.model}_run.json').open('w', encoding='utf-8') as f:
        json.dump({**log, 'model': args.model}, f, indent=2, sort_keys=True)


if __name__ == '__main__':
    main()
