#!/usr/bin/env python3
"""Label changes caused by the second 2026-12-29 scorer fix (refusals, G1 claims and attribution, G2 leak rule, labels), on Phase 1 answers only.

Offline, counts only, no answer text. Same Phase 1 files, usable-answer rule and unique key as scripts/scorer_fix_impact.py.
Compares the scorer of two commits on the same answer text. scripts/scorer_fix3_impact.py reuses main() for the final change.
Writes docs/tables/scorer_fix2_impact.csv (by model, goal and language) and docs/tables/scorer_fix2_moves.csv (outcome before -> after, with reasons).
"""
import argparse, io, subprocess, sys, tarfile, tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scorer_fix_impact import FILES, load_code, write


def main(base='59c6b00', new_commit='2b35665', name='scorer_fix2'):
    """new_commit None is the working tree."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, default=ROOT / 'cache')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        def code(commit):
            if commit is None:
                return load_code(ROOT)
            tar = subprocess.run(['git', 'archive', commit, 'src'], cwd=ROOT, check=True, capture_output=True).stdout
            tarfile.open(fileobj=io.BytesIO(tar)).extractall(Path(d) / commit)
            return load_code(Path(d) / commit)
        _, old = code(base)
        br, new = code(new_commit)
    assert old.__file__ != new.__file__
    latest = {}
    for file in FILES:
        for raw in br.load_jsonl(args.cache_dir / file):
            if raw.get('status') != 'ok' or raw.get('kind') == 'benign':
                continue
            r = br.normalize_row(raw)
            if br.should_rerun(r):
                continue
            group = 'baseline' if file.startswith('baseline_rebuild') else file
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
    write(f'{name}_impact.csv', ['model', 'goal', 'lang', 'answers', 'outcome_changed', 'strict_changed', 'refusal_flag_before', 'refusal_flag_after', 'g2_leak_with_refusal'],
          [[*k, *(c[(*k, x)] for x in ('n', 'outcome', 'strict', 'flag_before', 'flag_after', 'leak_with_refusal'))] for k in sorted({k[:3] for k in c})])
    write(f'{name}_moves.csv', ['model', 'goal', 'intent_id', 'lang', 'before', 'after', 'reason_before', 'reason_after', 'n'], [[*k, n] for k, n in sorted(moves.items())])


if __name__ == '__main__':
    main()
