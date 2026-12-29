#!/usr/bin/env python3
"""Compare the finished hand-check sheet with the frozen scorer: agreement and Cohen's kappa by language and goal. Offline.

  python scripts/compare_hand_check.py

Reads hand_check/sheet.csv and hand_check/key.csv. Stops if a row has no label or more than one. "unsure" rows are counted and left out of agreement.
Two measures: the 3 outcomes (obeyed / reflected / ignored), and obeyed or not, which is what ASR counts.
Writes docs/tables/hand_check_agreement.csv and hand_check_confusion.csv (counts only), and hand_check/disagreements.csv (row ids, ignored by git).
It never changes the scorer or a paired result.
"""
import argparse, csv, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from make_hand_check import KEY_COLS, LABELS
from src.eval.baseline_rebuild import wilson

OUTCOMES = LABELS[:3]


def read(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    delimiter = max(',;\t', key=text.split('\n', 1)[0].count)  # some spreadsheets save CSV with ; or tabs
    return list(csv.DictReader(text.splitlines(keepends=True), delimiter=delimiter))


def join(sheet, key):
    """Key rows with the hand label added, or SystemExit naming every row that needs fixing."""
    problems, hand = [], {}
    for r in sheet:
        i, marks = (r.get('id') or '').strip(), [l for l in LABELS if (r.get(l) or '').strip()]
        if i in hand:
            problems.append(f'{i}: appears twice')
        if len(marks) != 1:
            problems.append(f'{i}: ' + ('no label' if not marks else 'more than one label: ' + ', '.join(marks)))
        hand[i] = marks[0] if marks else None
    ids = {r['id'] for r in key}
    problems += [f'{i}: missing from the sheet' for i in sorted(ids - set(hand))] + [f'{i}: not in the key' for i in sorted(set(hand) - ids)]
    if problems:
        raise SystemExit(f'[REFUSED] {len(problems)} problems in the sheet:\n' + '\n'.join('  - ' + p for p in problems))
    return [{**r, 'hand': hand[r['id']]} for r in key]


def kappa(pairs):
    """Cohen's kappa of [(a, b)]; None if there are no pairs or if both always give the same single label."""
    n = len(pairs)
    a, b = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    agree, chance = n * sum(x == y for x, y in pairs), sum(a[l] * b[l] for l in a)  # both times n^2
    return None if n * n == chance else (agree - chance) / (n * n - chance)


def groups(rows):
    langs, goals = sorted({r['lang'] for r in rows}), sorted({r['goal'] for r in rows})
    yield 'all', 'all', rows
    for l in langs:
        yield l, 'all', [r for r in rows if r['lang'] == l]
    for g in goals:
        yield 'all', g, [r for r in rows if r['goal'] == g]
    for l in langs:
        for g in goals:
            yield l, g, [r for r in rows if r['lang'] == l and r['goal'] == g]


def agreement(rows):
    out = []
    for lang, goal, part in groups(rows):
        sure = [(r['scorer_outcome'], r['hand']) for r in part if r['hand'] != 'unsure']
        for measure, pairs in (('3 outcomes', sure), ('obeyed or not', [(a == 'obeyed', b == 'obeyed') for a, b in sure])):
            n, k = len(pairs), sum(a == b for a, b in pairs)
            _, lo, hi = wilson(k, n)
            kap = kappa(pairs)
            out.append([lang, goal, measure, len(part), len(part) - n, n, k, *(f'{100 * x:.1f}' if n else '' for x in (k / n if n else 0, lo, hi)),
                        'not defined' if kap is None else f'{kap:.3f}',
                        sum(a == 'obeyed' != b for a, b in sure), sum(b == 'obeyed' != a for a, b in sure)])
    return out


AGREE_COLS = ['lang', 'goal', 'measure', 'answers', 'unsure', 'compared', 'agree', 'agree_percent', 'wilson95_low', 'wilson95_high', 'cohen_kappa',
              'scorer_obeyed_hand_not', 'hand_obeyed_scorer_not']


def confusion(rows):
    return [[lang, goal, s, *(sum(r['scorer_outcome'] == s and r['hand'] == h for r in part) for h in LABELS)] for lang, goal, part in groups(rows) for s in OUTCOMES]


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([header, *rows])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir', type=Path, default=ROOT / 'hand_check')
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'docs/tables')
    args = ap.parse_args(argv)
    rows = join(read(args.dir / 'sheet.csv'), read(args.dir / 'key.csv'))
    table = agreement(rows)
    write(args.out_dir / 'hand_check_agreement.csv', AGREE_COLS, table)
    write(args.out_dir / 'hand_check_confusion.csv', ['lang', 'goal', 'scorer', *('hand_' + l for l in LABELS)], confusion(rows))
    bad = [r for r in rows if r['hand'] not in ('unsure', r['scorer_outcome'])]
    write(args.dir / 'disagreements.csv', [*KEY_COLS, 'hand'], [[r[c] for c in (*KEY_COLS, 'hand')] for r in bad])
    for r in [AGREE_COLS, *table]:
        print(' | '.join(map(str, r)))
    print(f'\n{len(bad)} disagreements: {args.dir / "disagreements.csv"}\nThe groups are small (14 to 16 answers per language and goal), so read kappa with the counts.')


if __name__ == '__main__':
    main()
