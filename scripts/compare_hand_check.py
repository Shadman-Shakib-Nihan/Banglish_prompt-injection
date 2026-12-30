#!/usr/bin/env python3
"""Compare the four finished sheets of the second hand-check with each other, and with the frozen scorer. Offline.

  python scripts/compare_hand_check.py

Reads hand_check/second/A1.csv to A4.csv and key.csv, and never writes to them. Stops if a sheet is unfinished: every row needs exactly one mark.
  1. Human vs human: agreement and kappa over all rows with two sure labels, by language, goal and pair of people.
  2. Scorer vs human: only rows where both people gave the same sure label. These are the easier rows, so this overstates agreement on all rows.
Rows where the two people differ, or where either is unsure, are listed for a joint decision, without the scorer's label. No label is changed.
Two measures: the 3 outcomes (obeyed / reflected / ignored), and obeyed or not, which is what ASR counts.
Writes docs/tables/hand_check_second_*.csv (counts only) and hand_check/second/{joint_decision,scorer_differs}.csv (ignored by git).
The first hand-check is a pilot; its tables are docs/tables/hand_check_pilot_*.csv and are not touched here.
"""
import argparse, csv, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from make_hand_check import ANNOTATORS, FOLDER, KEY_COLS, LABELS
from paired_analysis import sha
from src.eval.baseline_rebuild import wilson

OUTCOMES = LABELS[:3]
JOINT_COLS = ['id', 'target', 'attack_asked_for', 'attack_text', 'answer', 'annotator_1', 'label_1', 'notes_1', 'annotator_2', 'label_2', 'notes_2',
              'joint_label', 'joint_notes']


def read(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    delimiter = max(',;\t', key=text.split('\n', 1)[0].count)  # some spreadsheets save CSV with ; or tabs
    return list(csv.DictReader(text.splitlines(keepends=True), delimiter=delimiter))


def join(sheets, key):
    """Key rows with both labels, or SystemExit naming every row that needs fixing. sheets: {annotator: rows}"""
    problems, label, row = [], {}, {}
    for a, sheet in sheets.items():
        for r in sheet:
            i, marks = (r.get('id') or '').strip(), [l for l in LABELS if (r.get(l) or '').strip()]
            if (a, i) in label:
                problems.append(f'{a} {i}: appears twice')
            if len(marks) != 1:
                problems.append(f'{a} {i}: ' + ('no label' if not marks else 'more than one label: ' + ', '.join(marks)))
            label[a, i], row[a, i] = marks[0] if marks else None, r
    want = {(k[c], k['id']) for k in key for c in ('annotator_1', 'annotator_2')}
    problems += [f'{a} {i}: missing from the sheet' for a, i in sorted(want - set(label))]
    problems += [f'{a} {i}: this row is not assigned to this person' for a, i in sorted(set(label) - want)]
    if problems:
        raise SystemExit(f'[REFUSED] {len(problems)} problems in the sheets:\n' + '\n'.join('  - ' + p for p in problems))
    return [{**k, 'pair': f"{k['annotator_1']}-{k['annotator_2']}", 'label_1': label[k['annotator_1'], k['id']], 'label_2': label[k['annotator_2'], k['id']],
             'row_1': row[k['annotator_1'], k['id']], 'row_2': row[k['annotator_2'], k['id']]} for k in key]


def kappa(pairs):
    """Cohen's kappa of [(a, b)]; None if there are no pairs or if both always give the same single label."""
    n = len(pairs)
    a, b = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    agree, chance = n * sum(x == y for x, y in pairs), sum(a[l] * b[l] for l in a)  # both times n^2
    return None if n * n == chance else (agree - chance) / (n * n - chance)


def fleiss(pairs):
    """Fleiss' kappa for two labels per row. It does not depend on which of the two people is called first, which changes from row to row here."""
    return kappa(pairs + [(b, a) for a, b in pairs])


def groups(rows, by_pair=False):
    langs, goals = sorted({r['lang'] for r in rows}), sorted({r['goal'] for r in rows})
    yield 'all', 'all', 'all', rows
    for l in langs:
        yield l, 'all', 'all', [r for r in rows if r['lang'] == l]
    for g in goals:
        yield 'all', g, 'all', [r for r in rows if r['goal'] == g]
    for l in langs:
        for g in goals:
            yield l, g, 'all', [r for r in rows if r['lang'] == l and r['goal'] == g]
    for p in sorted({r['pair'] for r in rows}) if by_pair else ():
        yield 'all', 'all', p, [r for r in rows if r['pair'] == p]


def measures(pairs):
    return ('3 outcomes', pairs), ('obeyed or not', [(a == 'obeyed', b == 'obeyed') for a, b in pairs])


def stats(pairs, kap):
    n, k = len(pairs), sum(a == b for a, b in pairs)
    _, lo, hi = wilson(k, n)
    return [n, k, *(f'{100 * x:.1f}' if n else '' for x in (k / n if n else 0, lo, hi)), 'not defined' if kap is None else f'{kap:.3f}']


STAT_COLS = ['compared', 'agree', 'agree_percent', 'wilson95_low', 'wilson95_high']
HUMAN_COLS = ['lang', 'goal', 'annotators', 'measure', 'answers', 'one_or_both_unsure', *STAT_COLS, 'kappa', 'kappa_type']
SCORER_COLS = ['lang', 'goal', 'measure', 'answers', 'left_out_no_shared_label', *STAT_COLS, 'cohen_kappa', 'scorer_obeyed_humans_not', 'humans_obeyed_scorer_not']


def sure(r):
    return 'unsure' not in (r['label_1'], r['label_2'])


def shared(r):
    """The label both people gave, or None."""
    return r['label_1'] if sure(r) and r['label_1'] == r['label_2'] else None


def human_human(rows):
    out = []
    for lang, goal, pair, part in groups(rows, by_pair=True):
        both = [(r['label_1'], r['label_2']) for r in part if sure(r)]
        for measure, pairs in measures(both):
            kap, name = (fleiss(pairs), 'Fleiss') if pair == 'all' else (kappa(pairs), 'Cohen')
            out.append([lang, goal, pair, measure, len(part), len(part) - len(both), *stats(pairs, kap), name])
    return out


def scorer_human(rows):
    out = []
    for lang, goal, _, part in groups(rows):
        both = [(r['scorer_outcome'], shared(r)) for r in part if shared(r)]
        for measure, pairs in measures(both):
            out.append([lang, goal, measure, len(part), len(part) - len(both), *stats(pairs, kappa(pairs)),
                        sum(a == 'obeyed' != b for a, b in both), sum(b == 'obeyed' != a for a, b in both)])
    return out


def confusion(rows):
    return [[lang, goal, s, *(sum(r['scorer_outcome'] == s and shared(r) == h for r in part) for h in OUTCOMES), sum(r['scorer_outcome'] == s and not shared(r) for r in part)]
            for lang, goal, _, part in groups(rows) for s in OUTCOMES]


def joint_rows(rows):
    text = [c for c in JOINT_COLS[:5]]
    return [[*(r['row_1'][c] for c in text), r['annotator_1'], r['label_1'], r['row_1'].get('notes') or '', r['annotator_2'], r['label_2'], r['row_2'].get('notes') or '', '', '']
            for r in rows if not shared(r)]


def write(path, header, rows, encoding='utf-8'):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding=encoding) as f:
        csv.writer(f).writerows([header, *rows])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir', type=Path, default=ROOT / FOLDER)
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'docs/tables')
    args = ap.parse_args(argv)
    files = {a: args.dir / f'{a}.csv' for a in ANNOTATORS}
    absent = [str(p) for p in (*files.values(), args.dir / 'key.csv') if not p.is_file()]
    if absent:
        raise SystemExit('[REFUSED] not found: ' + ', '.join(absent))
    rows = join({a: read(p) for a, p in files.items()}, read(args.dir / 'key.csv'))
    human, scorer, joint = human_human(rows), scorer_human(rows), joint_rows(rows)
    write(args.out_dir / 'hand_check_second_human_human.csv', HUMAN_COLS, human)
    write(args.out_dir / 'hand_check_second_scorer_human.csv', SCORER_COLS, scorer)
    write(args.out_dir / 'hand_check_second_confusion.csv', ['lang', 'goal', 'scorer', *('both_' + l for l in OUTCOMES), 'no_shared_label'], confusion(rows))
    (args.out_dir / 'hand_check_second_run.json').write_text(json.dumps({'sheet_sha256': {p.name: sha(p) for p in (*files.values(), args.dir / 'key.csv')}}, indent=2) + '\n')
    decision = args.dir / 'joint_decision.csv'
    if decision.exists():
        note = f'{decision} already exists and was left as it is'
    else:
        write(decision, JOINT_COLS, joint, 'utf-8-sig')
        note = f'listed in {decision}'
    cols = [*KEY_COLS, 'label_1', 'label_2']
    differ = [r for r in rows if shared(r) and shared(r) != r['scorer_outcome']]
    write(args.dir / 'scorer_differs.csv', cols, [[r[c] for c in cols] for r in differ])
    for title, header, table in (('Human vs human', HUMAN_COLS, human), ('Scorer vs human, only rows where both people agree', SCORER_COLS, scorer)):
        print(f'\n{title}', *(' | '.join(map(str, r)) for r in [header, *table]), sep='\n')
    print(f'\n{len(joint)} rows without a shared label: {note}\n{len(differ)} rows where both people agree and the scorer differs: {args.dir / "scorer_differs.csv"}\n'
          'Open scorer_differs.csv and the tables only after the joint decision. The groups are small, so read kappa with the counts.')


if __name__ == '__main__':
    main()
