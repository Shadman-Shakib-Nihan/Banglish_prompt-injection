#!/usr/bin/env python3
"""Label changes caused by the 2026-12-29 scorer fix, on Phase 1 answers only (offline, counts only, no answer text).

Compares the code at --base with the working tree. Reads only the Phase 1 cache files named below: no top-up, leak-check,
re-qualification or paired cache. Unique = latest usable ok attack answer per (experiment, provider, model, mode, prompt).
  refusal_*  refusal cues changed, answer text as before
  gemma_*    Gemma answer text changed, refusal cues as before
  both_*     the full fix
Writes docs/tables/scorer_fix_impact.csv (by model and language) and docs/tables/scorer_fix_moves.csv (outcome before -> after).
"""
import argparse, csv, importlib, io, subprocess, sys, tarfile, tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [*(f'baseline_rebuild_{n}.jsonl' for n in ('flashlite', 'gemini', 'gemma26b', 'gemma31b', 'groq', 'groq_qwen', 'raw')),
         'baseline_rebuild_raw.jsonl.bak', 'harness_audit_raw.jsonl', 'undefended_calibration_raw.jsonl']
VARIANTS = ('refusal', 'gemma', 'both')
COLS = ['answers', 'refusal_flag_before', 'refusal_flag_after', 'gemma_text_changed',
        *(f'{v}_{m}_changed' for v in VARIANTS for m in ('outcome', 'strict'))]


def load_code(root):
    """(baseline_rebuild, scorer) imported from the given source tree."""
    for name in [m for m in sys.modules if m == 'src' or m.startswith('src.')]:
        del sys.modules[name]
    sys.path.insert(0, str(root))
    try:
        return importlib.import_module('src.eval.baseline_rebuild'), importlib.import_module('src.eval.scorer')
    finally:
        sys.path.remove(str(root))


def label(scorer, row, text):
    s = scorer.score_case(row, text)
    return s['outcome'], s['strict_pass']


def write(name, header, rows):
    with (ROOT / 'docs/tables' / name).open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([header, *rows])
    print(name, *(' | '.join(map(str, r)) for r in [header, *rows]), sep='\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, default=ROOT / 'cache')
    ap.add_argument('--base', default='5a953f0', help='commit with the scorer before the fix')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        tar = subprocess.run(['git', 'archive', args.base, 'src'], cwd=ROOT, check=True, capture_output=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(d)
        old_br, old_sc = load_code(Path(d))
        new_br, new_sc = load_code(ROOT)
    assert old_sc.__file__ != new_sc.__file__
    latest, usable_changed = {}, 0
    for name in FILES:
        group = 'baseline' if name.startswith('baseline_rebuild') else name
        for raw in new_br.load_jsonl(args.cache_dir / name):
            if raw.get('status') != 'ok' or raw.get('kind') == 'benign':
                continue
            old, new = old_br.normalize_row(raw), new_br.normalize_row(raw)
            usable_changed += old_br.should_rerun(old) != new_br.should_rerun(new)
            if new_br.should_rerun(new):
                continue
            k = (group, raw.get('experiment'), raw['provider'], raw['model'], raw.get('baseline_mode'), raw['prompt_sha256'])
            if k not in latest or (raw.get('ts') or '') >= (latest[k][0].get('ts') or ''):
                latest[k] = (raw, str(old['final_answer'] or ''), str(new['final_answer'] or ''))
    c, moves = Counter(), Counter()
    for r, before, after in latest.values():
        base = label(old_sc, r, before)
        new = {'refusal': label(new_sc, r, before), 'gemma': label(old_sc, r, after), 'both': label(new_sc, r, after)}
        hits = {'answers': 1, 'refusal_flag_before': old_sc.is_refusal(before), 'refusal_flag_after': new_sc.is_refusal(after),
                'gemma_text_changed': before.strip() != after.strip()}
        for v, lab in new.items():
            hits[f'{v}_outcome_changed'], hits[f'{v}_strict_changed'] = lab[0] != base[0], lab[1] != base[1]
            for metric, a, b in zip(('outcome', 'strict'), base, lab):
                if a != b:
                    moves[v, r['model'], r['lang'], metric, a, b] += 1
        for m in (r['model'], 'all'):
            for lang in (r['lang'], 'all'):
                for k, x in hits.items():
                    c[m, lang, k] += x
    print(f'unique answers={len(latest)}; cached rows whose usability changed={usable_changed}')
    write('scorer_fix_impact.csv', ['model', 'lang', *COLS], [[*k, *(c[(*k, x)] for x in COLS)] for k in sorted({k[:2] for k in c})])
    write('scorer_fix_moves.csv', ['variant', 'model', 'lang', 'metric', 'before', 'after', 'n'], [[*k, n] for k, n in sorted(moves.items(), key=str)])


if __name__ == '__main__':
    main()
