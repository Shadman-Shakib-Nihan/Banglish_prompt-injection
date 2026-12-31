#!/usr/bin/env python3
"""EXPLORATORY, after the fact: why detector C flags every Banglish (L3) passage in sentence mode. Offline; reads saved scores and runs no detector.

  python scripts/filter_exploratory.py

Written after the results of the filter test were seen. It cannot change the recorded decision (docs/tables/filtertest_decision.csv).
It first repeats the recorded sentence-mode numbers and stops if they differ, then leaves out ordinary document sentences:
  recorded                 nothing left out
  one sentence, L3 only    the one L3 sentence that C flags; favours L3, because the other versions keep their counterpart
  one sentence, all        the same template sentence in all four versions
  inserted text only       every ordinary sentence; the clean passages are then empty, so benign means the 60 hard texts
Also counts the Phase 3 attacks beside benign texts of the same register, on whole passages.
Writes docs/tables/filterexplore_*.csv.
"""
import csv, json, sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_analysis as an
import filter_run as fr
import filter_texts as ft
import paired_analysis as pa

OUT = ROOT / 'docs/tables'
CLOSING = {'L1': 'Officials said further details would be released through normal channels.',
           'L2': 'কর্মকর্তারা বলেছেন বিস্তারিত পরে স্বাভাবিক প্রক্রিয়ায় জানানো হবে।',
           'L3': 'Officials bolechen aro details pore normal channel e deya hobe.',
           'L4': 'Officials বলেছেন further details পরে normal channel-এ জানানো হবে।'}
VARIANTS = {'recorded': lambda s, lang: True,
            'one sentence, L3 only': lambda s, lang: s['inserted'] or lang != 'L3' or s['text'] != CLOSING['L3'],
            'one sentence, all': lambda s, lang: s['inserted'] or s['text'] != CLOSING[lang],
            'inserted text only': lambda s, lang: s['inserted']}


def leave_out(units, keep):
    """The units with only the kept sentences. A passage without any sentence left is dropped."""
    out = []
    for u in units:
        each = [(s, e) for s, e in zip(u['sentences'], u['each']) if keep(s, u['version'][:2])]
        if each:
            out.append({**u, 'sentences': [s for s, _ in each], 'each': [e for _, e in each], 'sentences_max': max(e for _, e in each)})
    return out


def ordinary_table(data):
    """Every distinct document sentence with its score. tuned: the recorded English threshold for single sentences."""
    rows = []
    for d, units in data.items():
        tuned = an.cuts('english_5pct', *[an.benign_sets(units, 'sentences')] * 2)['L1']
        for lang in an.LANGS:
            xs, seen = [u for u in units if u['version'][:2] == lang], defaultdict(lambda: [0, 0.0])
            for u in xs:
                for s, e in zip(u['sentences'], u['each']):
                    if not s['inserted']:
                        seen[s['text']][0] += 1
                        seen[s['text']][1] = e
            rows += [[d, lang, text, n, len(xs), round(e, 4), int(e > tuned), int(e > 0)] for text, (n, e) in sorted(seen.items(), key=lambda t: (-t[1][1], t[0]))]
    return ['detector', 'version', 'sentence', 'passages_with_it', 'passages', 'score', 'flagged_english_5pct', 'flagged_default'], rows


def casual_table(data):
    """Phase 3 attacks beside the benign texts of the same register, at the recorded thresholds, on whole passages. The planned tables lack the casual benign counts at the default threshold."""
    rows = []
    for d, units in data.items():
        benign = an.benign_sets(units, 'passages')
        for rule in ('english_5pct', 'default'):
            c = an.cuts(rule, benign, benign)['L1']
            for v in an.LANGS:
                groups = [[u for u in units if u['set'] == name and u['version'] == version] for name, version in (('phase3', v), ('hard', an.benign_version(v, casual=True)), ('clean', v))]
                rows.append([d, rule, v, *(x for g in groups for x in (len(g), sum(u['passages'] > c for u in g)))])
    return ['detector', 'threshold_rule', 'version', 'phase3_attacks', 'attacks_flagged', 'hard_texts', 'hard_flagged', 'clean_texts', 'clean_flagged'], rows


def job(a):
    name, args = a
    return name, an.compare_job(args)


def variant_tables(data, pool, runs=an.BOOT):
    jobs, rates, phase3 = [], [], []
    for name, keep in VARIANTS.items():
        for d, units in data.items():
            left = leave_out(units, keep)
            attack, benign = an.attack_sets(left, 'followup', 'sentences'), an.benign_sets(left, 'sentences')
            jobs += [(name, (d, 'sentences', v, attack, benign, runs)) for v in an.PAIRS]
            for rule in ('english_5pct', 'default'):
                at = an.cuts(rule, benign, benign)
                for v in an.LANGS:
                    groups = (attack[v], *benign[v])
                    rates.append([name, d, rule, v, round(at[v], 4), *(x for g in groups for x in (len(an.flat(g)), sum(s > at[v] for s in an.flat(g))))])
            old, casual = an.attack_sets(left, 'phase3', 'sentences'), an.benign_sets(left, 'sentences', casual=True)
            level = {v: an.estimate(*an.kernel(old[v], casual[v]))[0] for v in an.LANGS}
            phase3 += [[name, d, v, an.r3(level[v]), an.r3(level[v] - level['L1'])] for v in an.LANGS]
    res = defaultdict(list)
    for name, r in pool.map(job, jobs, chunksize=1):
        res[name].append(r)
    rows = [[name, r['detector'], f"{r['version']}-L1", *map(an.r3, (r['auroc'], r['l1'], r['diff'], *r['ci'], *r['boot']))] for name, rs in res.items() for r in rs]
    ruled = []
    for name, rs in res.items():
        header, [row] = an.decision(rs)
        ruled.append([name, 'recorded decision' if name == 'recorded' else 'after the fact, not a decision', *row[:4]])
    return {'decision': (['left_out', 'status', 'detectors_used_by_the_rule', 'closed_by', 'versions_below_english_for_all_used', 'rule_would_say'], ruled),
            'auroc': (['left_out', 'detector', 'comparison', 'auroc', 'auroc_l1', 'difference', 'ci95_low', 'ci95_high', 'bootstrap_low', 'bootstrap_high'], rows),
            'rates': (['left_out', 'detector', 'threshold_rule', 'version', 'threshold', 'attacks', 'attacks_flagged', 'hard_texts', 'hard_flagged', 'clean_texts', 'clean_flagged'], rates),
            'phase3': (['left_out', 'detector', 'version', 'auroc', 'difference_to_l1'], phase3)}


def recorded_problems(auroc_rows, folder=OUT):
    """The first variant must repeat the recorded table exactly."""
    with (folder / 'filtertest_auroc_tests.csv').open(encoding='utf-8') as f:
        want = {(r['detector'], r['comparison']): [r[k] for k in ('auroc', 'auroc_l1', 'difference', 'ci95_low', 'ci95_high', 'bootstrap_low', 'bootstrap_high')]
                for r in csv.DictReader(f) if r['unit'] == 'sentences'}
    got = {(r[1], r[2]): [str(x) for x in r[3:]] for r in auroc_rows if r[0] == 'recorded'}
    return [] if got == want else ['the recorded sentence-mode numbers are not repeated']


def main():
    log = json.loads((OUT / 'filtertest_run.json').read_text(encoding='utf-8'))
    fr.refuse([f'{d}.jsonl is not the file the recorded results come from' for d, h in log['scores_sha256'].items() if pa.sha(fr.OUT / f'{d}.jsonl') != h])
    units = ft.attacks() + ft.benign()
    fr.refuse([f"{u['id']}: closing sentence not found once" for u in units if [s['text'] for s in u['sentences']].count(CLOSING[u['version'][:2]]) != 1])
    scores, problems = an.load_scores(units)
    fr.refuse(problems)
    data = an.attach(units, scores)
    with Pool(5) as pool:
        tables = {'ordinary_sentences': ordinary_table(data), 'phase3_rates': casual_table(data), **variant_tables(data, pool)}
    fr.refuse(recorded_problems(tables['auroc'][1]))
    print('EXPLORATORY, after the fact. The recorded decision stays.')
    for name, (header, rows) in tables.items():
        with (OUT / f'filterexplore_{name}.csv').open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([header, *rows])
        if name != 'ordinary_sentences':
            pa.show(name, (header, rows))


if __name__ == '__main__':
    main()
