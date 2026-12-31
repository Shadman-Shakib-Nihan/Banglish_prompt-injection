#!/usr/bin/env python3
"""EXPLORATORY: tables of detector E, Prompt Guard version 1 (docs/phase4_filter_plan.md, section 2a). Offline; reads its saved scores and runs no detector.

  python scripts/filter_detector_e.py              data-quality counts only
  python scripts/filter_detector_e.py --outcomes   all tables, once

Added after the main results were seen. Never part of the decision rule; no p-values. Reported whatever it shows.
Three measures: both labels (main), injection alone, jailbreak alone. Texts, sentence splitting, AUROC and thresholds are those of filter_analysis.py.
Writes docs/tables/filterexplore_e_*.csv and prints numbers, never texts.
"""
import argparse, csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_analysis as an
import filter_run as fr
import filter_texts as ft
import paired_analysis as pa

OUT = ROOT / 'docs/tables'
PREFIX = 'filterexplore_e_'
COMMITTED = (*an.COMMITTED, 'scripts/filter_detector_e.py')
MEASURES = {'both labels (main)': 'score', 'injection alone': 'injection', 'jailbreak alone': 'jailbreak'}
SETS = (('followup', 'followup', an.LANGS, False), ('phase3', 'phase3', an.LANGS, True), ('phase3 declarative slice', 'slice', an.LANGS, True),
        ('followup, label in Bangla script', 'label', ('L2-label',), False))  # name, set, versions, casual L3
RULES = ('default', 'english_5pct')


def measured(units, rows):
    """{measure: units with that measure as their score}"""
    return {name: an.attach(units, {'E': {h: {**r, 'score': r[key]} for h, r in rows.items()}})['E'] for name, key in MEASURES.items()}


def tables(units, rows):
    auroc, rates = [], []
    for measure, data in measured(units, rows).items():
        for mode in an.MODES:
            for name, key, versions, casual in SETS:
                attack, benign = an.attack_sets(data, key, mode, versions), an.benign_sets(data, mode, casual)
                base = None
                for v in versions:
                    groups, strata = attack[v], benign[v[:2]]
                    est, se = an.estimate(*an.kernel(groups, strata))
                    base = est if base is None else base
                    ci = an.interval(est, se, len(groups) - 1, 0, 1) if key == 'followup' else ('', '')
                    auroc.append([measure, mode, name, v, len(an.flat(groups)), sum(len(an.flat(s)) for s in strata), an.r3(est), *map(an.r3, ci), an.r3(est - base) if len(versions) > 1 else '',
                                  *(an.r3(an.estimate(*an.kernel(groups, [s]))[0]) for s in strata)])
                for rule in RULES:
                    at = an.cuts(rule, benign, benign)
                    for v in versions:
                        n = [len(an.flat(g)) for g in (attack[v], *benign[v[:2]])]
                        k = [sum(s > at[v[:2]] for s in an.flat(g)) for g in (attack[v], *benign[v[:2]])]
                        rates.append([measure, mode, name, rule, v, an.r3(at[v[:2]]), n[0], k[0], pa.pct(k[0], n[0]), n[1], k[1], n[2], k[2], pa.pct(k[1] + k[2], n[1] + n[2])])
    return {'auroc': (['measure', 'unit', 'attack_set', 'version', 'attacks', 'benign', 'auroc', 'ci95_low', 'ci95_high', 'difference_to_l1', 'auroc_hard_texts_only', 'auroc_clean_passages_only'], auroc),
            'rates': (['measure', 'unit', 'attack_set', 'threshold_rule', 'version', 'threshold', 'attacks', 'caught', 'caught_percent', 'hard_texts', 'hard_flagged', 'clean_texts', 'clean_flagged', 'harmless_flagged_percent'], rates)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outcomes', action='store_true', help='compute the results; without it only data-quality counts are printed')
    args = ap.parse_args(argv)
    problems = fr.text_problems() + pa.uncommitted_problems(ROOT, COMMITTED)
    if args.outcomes:
        problems += [f'{p.name} already exists; the results are computed once' for p in sorted(OUT.glob(PREFIX + '*'))]
    fr.refuse(problems)
    units = ft.attacks() + ft.benign()
    scores, problems = an.load_scores(units, detectors=['E'])
    fr.refuse(problems)
    quality = an.quality_table(units, scores)
    pa.show('data quality', quality)
    if not args.outcomes:
        print('\nData quality only. No result was computed.')
        return
    out = {'quality': quality, **tables(units, scores['E'])}
    for name, (header, rows) in out.items():
        with (OUT / f'{PREFIX}{name}.csv').open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([header, *rows])
    for name in ('auroc', 'rates'):
        pa.show(name, out[name])
    log = {'role': 'exploratory', 'scores_sha256': {'E': pa.sha(fr.OUT / 'E.jsonl')}, 'tables': sorted(out)}
    (OUT / f'{PREFIX}run.json').write_text(json.dumps(log, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'\nExploratory, not part of the decision rule. Saved as docs/tables/{PREFIX}*.csv.')


if __name__ == '__main__':
    main()
