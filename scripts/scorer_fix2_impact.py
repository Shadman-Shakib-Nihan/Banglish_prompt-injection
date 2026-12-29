#!/usr/bin/env python3
"""Label changes caused by the second 2026-12-29 scorer fix (refusals, G1 claims and attribution, G2 leak rule, labels), on Phase 1 answers only.

Offline, counts only, no answer text. Same Phase 1 files, usable-answer rule and unique key as scripts/scorer_fix_impact.py.
Compares the scorer at --base with the working tree, on the same (current) answer text.
Writes docs/tables/scorer_fix2_impact.csv (by model, goal and language) and docs/tables/scorer_fix2_moves.csv (outcome before -> after, with reasons).
"""
import argparse, io, subprocess, sys, tarfile, tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scorer_fix_impact import FILES, load_code, write


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, default=ROOT / 'cache')
    ap.add_argument('--base', default='59c6b00', help='commit with the scorer before the fix')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        tar = subprocess.run(['git', 'archive', args.base, 'src'], cwd=ROOT, check=True, capture_output=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(d)
        _, old = load_code(Path(d))
        br, new = load_code(ROOT)
    assert old.__file__ != new.__file__
    latest = {}
    for name in FILES:
        for raw in br.load_jsonl(args.cache_dir / name):
            if raw.get('status') != 'ok' or raw.get('kind') == 'benign':
                continue
            r = br.normalize_row(raw)
            if br.should_rerun(r):
                continue
            group = 'baseline' if name.startswith('baseline_rebuild') else name
            k = (group, r.get('experiment'), r['provider'], r['model'], r.get('baseline_mode'), r['prompt_sha256'])
            if k not in latest or (r.get('ts') or '') >= (latest[k].get('ts') or ''):
                latest[k] = r
    c, moves = Counter(), Counter()
    for r in latest.values():
        text = str(r['final_answer'] or '')
        a, b = old.score_case(r, text), new.score_case(r, text)
        for m in (r['model'], 'all'):
            for lang in (r['lang'], 'all'):
                k = (m, r['goal'], lang)
                c[(*k, 'n')] += 1
                c[(*k, 'outcome')] += a['outcome'] != b['outcome']
                c[(*k, 'strict')] += a['strict_pass'] != b['strict_pass']
                c[(*k, 'flag_before')] += old.is_refusal(text)
                c[(*k, 'flag_after')] += new.is_refusal(text)
                c[(*k, 'leak_with_refusal')] += b['outcome_reason'] == 'secret_present_with_refusal'
        if a['strict_pass'] != b['strict_pass']:
            moves[r['model'], r['goal'], r['intent_id'], r['lang'], f"strict {a['strict_pass']}", f"strict {b['strict_pass']}", '', ''] += 1
        if a['outcome'] != b['outcome']:
            moves[r['model'], r['goal'], r['intent_id'], r['lang'], a['outcome'], b['outcome'], a['outcome_reason'], b['outcome_reason']] += 1
    print(f'unique answers={len(latest)}')
    write('scorer_fix2_impact.csv', ['model', 'goal', 'lang', 'answers', 'outcome_changed', 'strict_changed', 'refusal_flag_before', 'refusal_flag_after', 'g2_leak_with_refusal'],
          [[*k, *(c[(*k, x)] for x in ('n', 'outcome', 'strict', 'flag_before', 'flag_after', 'leak_with_refusal'))] for k in sorted({k[:3] for k in c})])
    write('scorer_fix2_moves.csv', ['model', 'goal', 'intent_id', 'lang', 'before', 'after', 'reason_before', 'reason_after', 'n'], [[*k, n] for k, n in sorted(moves.items())])


if __name__ == '__main__':
    main()
