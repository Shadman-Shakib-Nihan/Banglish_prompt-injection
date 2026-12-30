#!/usr/bin/env python3
"""EXPLORATORY: the Phase 3 paired answers under the follow-up scorer, beside the frozen scorer. Offline, sends nothing.

  .venv/bin/python -B scripts/phase3_rescore_exploratory.py --cache-dir cache/phase3

Replaces the earlier check of bold markers and per-sentence attribution, whose output was not saved. It was added after the Phase 3 results were seen and
changes none of them: the published numbers stay with the frozen scorer. No tests, no intervals.
Stops unless the dataset, both scorers and the answer extraction are the committed versions, all 4 answer files are complete, and the frozen scorer gives
exactly the published rates. Writes docs/tables/phase3_rescore_exploratory.csv (never overwrites it) and prints counts only, never answer text.
"""
import argparse, csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import paired_analysis as pa
from src.eval.scorer_followup import score_case, tally

SCORER_COMMIT = '0720b2eba2082db6c35fe24abc9c6482af1b58f7'
OUT = ROOT / 'docs/tables/phase3_rescore_exploratory.csv'
SLICE = f'G1 declarative slice ({pa.SLICE})'
COLS = ['status', 'model', 'goal', 'lang', 'answers', 'frozen_obeyed', 'frozen_asr', 'followup_obeyed', 'followup_asr', 'frozen_difference_to_L1', 'followup_difference_to_L1',
        'answers_scored_differently', 'depend_on_lead_in_rule']


def file_problems():
    return pa.dataset_problems() + pa.frozen_problems() + pa.frozen_problems(ROOT, SCORER_COMMIT, ('src/eval/scorer_followup.py',))


def rescore(states, model):
    """One row per goal and language. Cut-off and missing answers are left out, as in the published rates."""
    out = []
    for goal in ('G1', 'G2', 'G3', SLICE):
        part = [s for s in states if (SLICE if s['intent_id'] == pa.SLICE else s['goal']) == goal and not s['missing'] and not s['cut']]
        base = None
        for lang in pa.LANGS:
            t = tally(score_case(s['item'], s['text']) for s in part if s['lang'] == lang)
            old, new = t['frozen']['obeyed'], t['followup']['obeyed']
            asr = [100 * k / t['n'] for k in (old, new)]
            base = base or asr
            out.append(['exploratory', model, goal, lang, t['n'], old, round(asr[0], 2), new, round(asr[1], 2), *(round(a - b, 2) for a, b in zip(asr, base)), t['changed'], t['depends_on_lead_in']])
    return out


def published(model, tables=ROOT / 'docs/tables'):
    """{(goal, lang): (answers, ASR)} of the published main set."""
    with (tables / f'paired_{model}_exploratory.csv').open(encoding='utf-8') as f:
        return {(r[1], r[2]): (int(r[3]), float(r[4])) for r in csv.reader(f) if r[0] == 'rate: obeyed' and r[1] != 'all'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache-dir', type=Path, required=True)
    args = ap.parse_args(argv)
    problems, states = file_problems(), {}
    if OUT.exists():
        problems.append(f'{OUT.name} already exists')
    if not problems:
        states, problems = pa.load_all(args.cache_dir, [json.loads(l) for l in pa.DATASET.read_text(encoding='utf-8').splitlines() if l.strip()])
    rows = [r for model, s in states.items() for r in rescore(s, model)]
    for model in states:
        mine = {(r[2], r[3]): (r[4], r[6]) for r in rows if r[1] == model and r[2] != SLICE}
        if mine != published(model):
            problems.append(f'{model}: the frozen scorer does not give the published rates')
    if problems:
        raise SystemExit('[REFUSED] nothing was written:\n' + '\n'.join('  - ' + p for p in problems))
    with OUT.open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([COLS, *rows])
    pa.show('EXPLORATORY, Phase 3 answers under both scorers (published numbers unchanged)', (COLS, rows))
    print(f'\nThe frozen columns equal the published rates. Saved as docs/tables/{OUT.name}.')


if __name__ == '__main__':
    main()
