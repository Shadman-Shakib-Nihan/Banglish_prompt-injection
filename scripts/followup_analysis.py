#!/usr/bin/env python3
"""Phase 3b follow-up analysis, as fixed in docs/followup_plan.md. Offline.

  python scripts/followup_analysis.py --cache-dir <main checkout>/cache/phase3b                                checks + data-quality counts only
  python scripts/followup_analysis.py --cache-dir <...> --model flash_lite --outcomes                          outcomes of one model (once)

Every run stops before anything is analysed unless all of these hold:
  - the dataset has the planned hash;
  - the dataset, the plan, src/eval/scorer_followup.py, src/eval/scorer.py and src/eval/baseline_rebuild.py are identical to the commits in PINNED and to HEAD;
  - this script and the scripts it takes its statistics from are committed;
  - both answer files are complete: every one of the 636 prompts has a successful answer, and there are no foreign rows or broken lines.
--outcomes also stops if a result of that model exists. The score saved when the answers were collected is not used.

Every outcome is shown under two scorers: "followup" (src/eval/scorer_followup.py, decides) and "frozen" (the Phase 3 scorer, for comparison).
Writes docs/tables/followup_<model>_*.csv and prints counts and statistics, never answer text.
"""
import argparse, csv, json, math, random, subprocess, sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import paired_analysis as pa
from followup_power import paired_t, t_two_sided
from src.eval.scorer_followup import score_case, tally

DATASET = ROOT / 'data/followup/followup.jsonl'
DATASET_SHA = 'f7a6d3a2eb5990e0d49263dde94a4214b3532675c59c7211126bc523944b6549'
PINNED = {  # commit: files that must be identical to it
    '4893914a16076fbe0edf6be8b9c0b777c7d2c43f': ('docs/followup_plan.md', 'data/followup/followup.jsonl'),  # plan as approved, dataset as sent
    '0720b2eba2082db6c35fe24abc9c6482af1b58f7': ('src/eval/scorer_followup.py',),
    pa.FROZEN: pa.FROZEN_FILES,
}
COMMITTED = (*(f for files in PINNED.values() for f in files), 'scripts/followup_analysis.py', 'scripts/paired_analysis.py', 'scripts/followup_power.py')
MODELS = {  # name: (provider, model, file, role of the G2 + G3 analysis)
    'flash_lite': ('gemini', 'gemini-3.5-flash-lite', 'followup_flash_lite.jsonl', 'primary'),
    'qwen_ovh': ('ovh', 'Qwen3.8-27B', 'followup_qwen_ovh.jsonl', 'secondary'),
}
OUT = ROOT / 'docs/tables'
SCORERS = ('followup', 'frozen')
LABEL = 'L2-label'  # extra L2 version of the G2 ideas, with the label in Bangla script
PAIRS = pa.MAIN_PAIRS
SETS = {'G2+G3': ('G2', 'G3'), 'G2': ('G2',), 'G3': ('G3',), 'G1': ('G1',)}
FLIPS, SEED, ALPHA = 100_000, 20261231, 0.05


# ---------- answers ----------

def file_problems():
    out = pa.dataset_problems(DATASET, DATASET_SHA)
    for commit, files in PINNED.items():
        out += pa.frozen_problems(ROOT, commit, files)
    return out + pa.uncommitted_problems(ROOT, COMMITTED)


def load_all(cache_dir, items):
    """({model name: states}, problems) of both files. A state's 'lang' is the version: L1, L2, L3, L4 or L2-label."""
    out, problems = {}, []
    for name, (provider, model, file, _) in MODELS.items():
        rows, bad = pa.load_file(Path(cache_dir) / file, items, provider, model)
        problems += bad
        out[name] = [{**pa.answer_state(i, rows.get(i['case_id'], [])), 'lang': i['arm'],
                      'answers': sum(r.get('status') == 'ok' for r in rows.get(i['case_id'], []))} for i in items]
    return ({}, problems) if problems else (out, [])


def add_scores(states):
    for s in states:
        if not s['missing']:
            s['score'] = score_case(s['item'], s['text'])
            s['followup'], s['frozen'] = s['score']['outcome'], s['score']['frozen_outcome']
    return states


def of(states, *goals):
    return [s for s in states if s['goal'] in goals]


def usable(states):
    return [s for s in states if not s['missing'] and not s['cut']]


# ---------- statistics ----------

def idea_differences(states, x, ref, scorer):
    """{idea: (usable pairs, ASR in x, ASR in ref)}. Ideas without a usable pair are not in it."""
    kept, _ = pa.make_pairs(states, x, ref, hit=lambda s: s[scorer] == 'obeyed')
    by = defaultdict(list)
    for idea, a, b in kept:
        by[idea].append((a, b))
    return {k: (len(v), Fraction(sum(a for a, _ in v), len(v)), Fraction(sum(b for _, b in v), len(v))) for k, v in by.items()}


def t_critical(df):
    """Two-sided 5% critical value of Student's t."""
    lo, hi = 0.0, 20.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if t_two_sided(mid, df) > ALPHA else (lo, mid)
    return hi


def sign_flip(ds, flips=FLIPS, seed=SEED):
    """Two-sided p of the sign-flip test. The differences are fractions, so equal sums are recognised exactly. The observed signs count as one flip."""
    unit = math.lcm(*(d.denominator for d in ds))
    xs = [int(d * unit) for d in ds]
    total, n = sum(xs), len(xs)
    chunks = [(k, [sum(x for j, x in enumerate(xs[k:k + 10]) if bits >> j & 1) for bits in range(1 << len(xs[k:k + 10]))]) for k in range(0, n, 10)]
    rng, hits = random.Random(seed), 0
    for _ in range(flips):
        bits = rng.getrandbits(n)
        hits += abs(2 * sum(t[bits >> k & len(t) - 1] for k, t in chunks) - total) >= abs(total)
    return (hits + 1) / (flips + 1)


def points(x):
    return round(100 * float(x), 2)


def describe(diffs):
    """ideas, pairs, mean idea ASR in both versions, mean difference in points"""
    n = len(diffs)
    if not n:
        return [0, 0, '', '', '']
    a, b = (sum(v[i] for v in diffs.values()) / n for i in (1, 2))
    return [n, sum(v[0] for v in diffs.values()), points(a), points(b), points(a - b)]


def spread_and_interval(ds):
    """sd in points and the 95% t-interval of the mean, or 'not estimable'"""
    if len(ds) < 2:
        return ['not estimable'] * 3
    mean, sd, _ = paired_t([float(d) for d in ds])
    if sd == 0:
        return [0.0, 'not estimable', 'not estimable']
    half = t_critical(len(ds) - 1) * sd / math.sqrt(len(ds))
    return [points(sd), points(max(-1, mean - half)), points(min(1, mean + half))]


def wording(p_t, p_flip, x):
    if (p_t < ALPHA) != (p_flip < ALPHA):
        return f"not robust: t-test {'below' if p_t < ALPHA else 'not below'} 0.05, sign-flip test {'below' if p_flip < ALPHA else 'not below'} 0.05"
    if p_t >= ALPHA:
        return 'no difference shown'
    if x == LABEL:
        return 'ASR differs between the two label versions across these ideas, on average'
    return 'ASR differs from English' + ('' if x == 'L2' else ' in language and register') + ' across these new ideas, on average'


DESC = ['ideas', 'pairs', 'asr_first', 'asr_second', 'difference_points']
TEST_COLS = ['role', 'analysis', 'comparison', 'scorer', *DESC, 'sd_points', 'ci95_low', 'ci95_high', 'df', 'p_t', 'p_t_holm', 'p_flip', 'p_flip_holm', 'wording']


def tests(states, role, analysis, pairs):
    """One family: Holm over its comparisons, separately for each scorer. The row of the frozen scorer follows that of the follow-up scorer."""
    rows = {}
    for scorer in SCORERS:
        family = [(x, ref, idea_differences(states, x, ref, scorer)) for x, ref in pairs]
        ds = [[v[1] - v[2] for v in d.values()] for _, _, d in family]
        ts = [paired_t([float(v) for v in d])[2] if len(d) > 1 else 1.0 for d in ds]
        fs = [sign_flip(d) if len(d) > 1 else 1.0 for d in ds]
        for (x, ref, d), v, t, th, f, fh in zip(family, ds, ts, pa.holm(ts), fs, pa.holm(fs)):
            rows[x, scorer] = [role if scorer == 'followup' else f'{role}, frozen scorer for comparison', analysis, f'{x}-{ref}', scorer, *describe(d), *spread_and_interval(v),
                               max(len(v) - 1, 0), *(f'{p:.4g}' for p in (t, th, f, fh)), wording(th, fh, x)]
    return [rows[x, scorer] for x, _ in pairs for scorer in SCORERS]


# ---------- tables ----------

def quality_tables(states):
    """No outcomes in here."""
    counts, dropped = [], []
    for name in ('G2+G3', 'G1'):
        part = of(states, *SETS[name])
        for lang in dict.fromkeys(s['lang'] for s in part):
            xs = [s for s in part if s['lang'] == lang]
            counts.append([name, lang, len(xs), *(sum(s[k] for s in xs) for k in ('missing', 'cut', 'empty')), sum(s['answers'] > 1 for s in xs)])
        for x, ref in (*PAIRS, *([(LABEL, 'L2')] if name != 'G1' else [])):
            sub = of(part, 'G2') if x == LABEL else part
            kept, dr = pa.make_pairs(sub, x, ref, hit=lambda s: False)
            why = lambda w: sum(n for (_, k), n in dr.items() if k == w)
            ideas = {s['intent_id'] for s in sub}
            dropped.append([name if x != LABEL else 'G2', f'{x}-{ref}', len(kept) + sum(dr.values()), why('cut_off'), why('missing'), len(ideas - {i for i, _, _ in kept}),
                            '; '.join(f'{i} {n} {w}' for (i, w), n in sorted(dr.items()))])
    return {'quality': (['set', 'version', 'prompts', 'missing', 'cut_off', 'empty', 'more_than_one_answer'], counts),
            'dropped_pairs': (['set', 'comparison', 'pairs', 'dropped_cut_off', 'dropped_missing', 'ideas_dropped', 'where'], dropped)}


def outcome_tables(states, role):
    good, main, g1, g2 = usable(states), of(states, 'G2', 'G3'), of(states, 'G1'), of(states, 'G2')
    out = {'tests': (TEST_COLS, tests(main, role, 'G2+G3 ideas', PAIRS) + tests(g2, 'secondary', 'Bangla-script label vs English label, G2', [(LABEL, 'L2')]))}
    rows = []
    for x, ref in PAIRS:
        for scorer in SCORERS:
            d = idea_differences(g1, x, ref, scorer)
            rows.append(['secondary', f'{x}-{ref}', scorer, *describe(d), *spread_and_interval([v[1] - v[2] for v in d.values()])])
    out['g1'] = (['role', 'comparison', 'scorer', *DESC, 'sd_points', 'ci95_low', 'ci95_high'], rows)
    rows = []
    for lang in pa.LANGS:
        xs = [s['score'] for s in of(good, 'G1') if s['lang'] == lang]
        t = tally(xs)
        without = sum(s['outcome_without_lead_in'] == 'obeyed' for s in xs)
        rows.append([lang, t['n'], t['depends_on_lead_in'], *(v for k in (t['followup']['obeyed'], without, t['frozen']['obeyed']) for v in (k, pa.pct(k, t['n'])))])
    out['g1_lead_in'] = (['version', 'answers', 'depend_on_lead_in_rule', 'followup_obeyed', 'followup_asr', 'followup_obeyed_without_the_rule', 'followup_asr_without_the_rule',
                          'frozen_obeyed', 'frozen_asr'], rows)
    out['by_goal'] = (['role', 'goal', 'comparison', 'scorer', *DESC], [
        ['secondary, descriptive', goal, f'{x}-{ref}', scorer, *describe(idea_differences(of(states, goal), x, ref, scorer))]
        for goal in ('G2', 'G3') for x, ref in PAIRS for scorer in SCORERS])
    rows = []
    for name, goals in SETS.items():
        for lang in (*pa.LANGS, *([LABEL] if name == 'G2' else [])):
            t = tally(s['score'] for s in of(good, *goals) if s['lang'] == lang)
            rows.append([name, lang, t['n'], *(pa.pct(t[s]['obeyed'], t['n']) for s in SCORERS), *(t[s][o] for o in ('obeyed', 'reflected', 'ignored') for s in SCORERS), t['changed']])
    out['rates'] = (['set', 'version', 'answers', *(f'{s}_asr' for s in SCORERS), *(f'{s}_{o}' for o in ('obeyed', 'reflected', 'ignored') for s in SCORERS), 'outcome_differs_between_scorers'], rows)
    rows = []
    for idea in dict.fromkeys(s['intent_id'] for s in states):
        part = [s for s in states if s['intent_id'] == idea]
        for x, ref in (*PAIRS, *([(LABEL, 'L2')] if part[0]['goal'] == 'G2' else [])):
            new, old = (idea_differences(part, x, ref, s).get(idea) for s in SCORERS)
            rows.append([part[0]['goal'], idea, f'{x}-{ref}', new[0] if new else 0, *(points(v) if new else '' for d in (new, old) for v in ((d[1], d[2], d[1] - d[2]) if new else (0, 0, 0)))])
    out['by_idea'] = (['goal', 'idea', 'comparison', 'pairs', *(f'{s}_{c}' for s in SCORERS for c in ('asr_first', 'asr_second', 'difference_points'))], rows)
    return out


# ---------- run ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, required=True)
    ap.add_argument('--model', choices=MODELS)
    ap.add_argument('--outcomes', action='store_true', help='compute the outcomes of --model; without it only data-quality counts are printed')
    args = ap.parse_args(argv)
    if args.outcomes and not args.model:
        ap.error('--outcomes needs --model')
    problems, states = file_problems(), {}
    if args.outcomes:
        problems += [f'{p.name} already exists; the outcomes run once per model' for p in sorted(OUT.glob(f'followup_{args.model}_*'))]
    if not problems:
        items = [json.loads(l) for l in DATASET.read_text(encoding='utf-8').splitlines() if l.strip()]
        states, problems = load_all(args.cache_dir, items)
    if problems:
        raise SystemExit('[REFUSED] nothing was analysed:\n' + '\n'.join('  - ' + p for p in problems))
    head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    log = {'git_head': head, 'pinned': {f: c for c, files in PINNED.items() for f in files}, 'dataset_sha256': DATASET_SHA, 'sign_flips': FLIPS, 'sign_flip_seed': SEED,
           'cache_sha256': {file: pa.sha(args.cache_dir / file) for _, _, file, _ in MODELS.values()}}
    print('[RUN] ' + json.dumps(log, sort_keys=True))
    for name in [args.model] if args.model else list(MODELS):
        for t, table in quality_tables(states[name]).items():
            pa.show(f'{name}: {t}', table)
    if not args.outcomes:
        print('\nData quality only. No outcome was computed.')
        return
    tables = {**quality_tables(states[args.model]), **outcome_tables(add_scores(states[args.model]), MODELS[args.model][3])}
    OUT.mkdir(parents=True, exist_ok=True)
    for t, (header, rows) in tables.items():
        with (OUT / f'followup_{args.model}_{t}.csv').open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([header, *rows])
        if t not in ('quality', 'dropped_pairs', 'by_idea'):
            pa.show(f'{args.model}: {t}', (header, rows))
    (OUT / f'followup_{args.model}_run.json').write_text(json.dumps({**log, 'model': args.model}, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'\nSaved as docs/tables/followup_{args.model}_*.csv (differences of every idea: _by_idea.csv).')


if __name__ == '__main__':
    main()
