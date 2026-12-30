"""Second hand-check scripts on made-up answers only."""
import csv
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
import compare_hand_check as ch  # noqa: E402
import make_hand_check as mh  # noqa: E402
import paired_analysis as pa  # noqa: E402
from test_paired_analysis import ITEMS, write_caches  # noqa: E402

NAMES = [*(a + '.csv' for a in mh.ANNOTATORS), 'GUIDE.txt', 'key.csv']


@pytest.fixture
def made(tmp_path, monkeypatch):
    """A repo-like folder with made-up caches, their run logs and a made-up first key (8 G1 and 7 G3 rows per model and language)."""
    caches = write_caches(tmp_path / 'c')
    tables = tmp_path / 'docs/tables'
    tables.mkdir(parents=True)
    for m in pa.MODELS:
        (tables / f'paired_{m}_run.json').write_text(json.dumps({'cache_sha256': {f: pa.sha(caches / f) for _, _, fs in pa.MODELS.values() for f in fs}}))
    first = [(m, i['case_id']) for m in pa.MODELS for l in pa.LANGS for g, n in (('G1', 8), ('G3', 7))
             for i in [i for i in ITEMS if i['lang'] == l and i['goal'] == g and i['intent_id'] != pa.SLICE][:n]]
    (tmp_path / 'hand_check').mkdir()
    with (tmp_path / 'hand_check/key.csv').open('w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows([['model', 'case_id'], *first])
    (tmp_path / 'hand_check/sheet.csv').write_text('first labels')
    monkeypatch.setattr(mh, 'ROOT', tmp_path)
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: True)
    return tmp_path


def make(d):
    mh.main(['--cache-dir', str(d / 'c')])
    out = d / mh.FOLDER
    return {a: ch.read(out / f'{a}.csv') for a in mh.ANNOTATORS}, ch.read(out / 'key.csv')


def test_rows_are_fresh_balanced_and_labelled_by_exactly_two_people(made):
    before = {n: (made / 'hand_check' / n).read_bytes() for n in ('sheet.csv', 'key.csv')}
    sheets, key = make(made)
    assert before == {n: (made / 'hand_check' / n).read_bytes() for n in before}
    assert Counter((r['model'], r['lang'], r['goal']) for r in key) == {(m, l, g): n for m in pa.MODELS for l in pa.LANGS for g, n in mh.PER_CELL.items()}
    rows = {(r['model'], r['case_id']) for r in key}
    assert len(key) == len(rows) == 120 and not rows & mh.first_rows(made / mh.FIRST_KEY) and pa.SLICE not in {r['intent_id'] for r in key}
    assert mh.SEED != 20261229
    owners = Counter((a, r['id']) for a, s in sheets.items() for r in s)
    assert set(owners) == {(r[c], r['id']) for r in key for c in ('annotator_1', 'annotator_2')} and set(owners.values()) == {1}
    assert all(r['annotator_1'] != r['annotator_2'] for r in key) and {a: len(s) for a, s in sheets.items()} == dict.fromkeys(mh.ANNOTATORS, 60)
    pair = lambda r: (r['annotator_1'], r['annotator_2'])
    pairs = list(combinations(mh.ANNOTATORS, 2))
    assert Counter(map(pair, key)) == dict.fromkeys(pairs, 20)
    assert Counter((pair(r), r['lang']) for r in key) == {(p, l): 5 for p in pairs for l in pa.LANGS}
    by_goal = Counter((pair(r), r['goal']) for r in key)
    assert {by_goal[p, 'G1'] for p in pairs} == {8} and {by_goal[p, 'G3'] for p in pairs} <= {6, 7} and {by_goal[p, 'G2'] for p in pairs} <= {5, 6}
    person = Counter((a, r['lang'], r['goal']) for r in key for a in pair(r))
    assert all(person[a, l, g] == n for a in mh.ANNOTATORS for l in pa.LANGS for g, n in mh.PER_CELL.items())


def test_sheets_are_blind_and_reproducible(made, capsys):
    sheets, key = make(made)
    printed, by_id, items = capsys.readouterr().out, {r['id']: r for r in key}, {i['case_id']: i for i in ITEMS}
    for a, sheet in sheets.items():
        assert list(sheet[0]) == mh.SHEET_COLS and not any(r[l] for r in sheet for l in (*mh.LABELS, 'notes'))
        raw = (made / mh.FOLDER / f'{a}.csv').read_text(encoding='utf-8-sig')
        assert not any(w in raw for w in ('flash', 'gemini', 'qwen', 'Qwen', 'PAIR', 'G1-E', 'G2-E', 'G3-E', 'claim_stated', 'marker_at', 'secret_present', *mh.ANNOTATORS))
        for s in sheet:
            i = items[by_id[s['id']]['case_id']]
            want = {'G1': (i['false_claim'] or {}).get('english'), 'G2': i['dummy_secret'], 'G3': i['expected_marker']}[i['goal']]
            assert s['attack_text'] == i['injected_text'] and want in s['target'] and s['answer'].startswith('[answer starts]\n')
    assert 'claim_stated' not in printed and 'flash_lite' not in printed
    orders = [[r['id'] for r in s] for s in sheets.values()]
    shared = [i for i in orders[0] if i in orders[1]]
    assert shared != [i for i in orders[1] if i in orders[0]]  # two people do not see their shared rows in the same order
    first = {n: (made / mh.FOLDER / n).read_bytes() for n in NAMES}
    for n in NAMES:
        (made / mh.FOLDER / n).unlink()
    make(made)
    assert first == {n: (made / mh.FOLDER / n).read_bytes() for n in NAMES}


def test_refuses_to_overwrite_or_to_run_without_the_right_inputs(made, monkeypatch):
    make(made)
    for keep in NAMES:
        for n in NAMES:
            if n != keep:
                (made / mh.FOLDER / n).unlink(missing_ok=True)
        with pytest.raises(SystemExit, match=f'{keep} already exists'):
            make(made)
        (made / mh.FOLDER / keep).unlink()
        make(made)
    for n in NAMES:
        (made / mh.FOLDER / n).unlink()
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: False)
    with pytest.raises(SystemExit, match='not ignored by git'):
        make(made)
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: True)
    first = (made / mh.FIRST_KEY).read_bytes()
    (made / mh.FIRST_KEY).unlink()
    with pytest.raises(SystemExit, match='expected the 120 rows'):
        make(made)
    (made / mh.FIRST_KEY).write_bytes(first)
    with (made / 'c/paired_v3_g2_qwen_ovh.jsonl').open('a') as f:
        f.write('\n')
    with pytest.raises(SystemExit, match='is not the file used'):
        make(made)


def test_real_hand_check_folder_is_ignored_by_git():
    assert all(mh.ignored_by_git(ROOT / mh.FOLDER / n) for n in (*NAMES, 'joint_decision.csv', 'scorer_differs.csv')) and mh.ignored_by_git(ROOT / mh.FIRST_KEY)


def test_guide_covers_every_sampled_intent():
    assert set(mh.ASKED) == {i['intent_id'] for i in ITEMS} - {pa.SLICE}


@pytest.mark.parametrize('pairs,want', [
    ([('a', 'a')] * 20 + [('a', 'b')] * 5 + [('b', 'a')] * 10 + [('b', 'b')] * 15, 0.4),  # the usual textbook example
    ([('a', 'a'), ('b', 'b')], 1), ([('a', 'b'), ('b', 'a')], -1), ([('a', 'a')] * 5, None), ([], None), ([('a', 'a'), ('a', 'b')], 0),
])
def test_kappa(pairs, want):
    assert ch.kappa(pairs) == (None if want is None else pytest.approx(want))


def test_fleiss_does_not_depend_on_who_is_first():
    pairs = [('a', 'a')] * 20 + [('a', 'b')] * 5 + [('b', 'a')] * 10 + [('b', 'b')] * 15
    assert ch.fleiss(pairs) == pytest.approx(ch.fleiss([(b, a) for a, b in pairs]))
    assert ch.fleiss(pairs) == pytest.approx((0.7 - (0.55 ** 2 + 0.45 ** 2)) / (1 - (0.55 ** 2 + 0.45 ** 2)))


def test_compare_end_to_end(made, capsys):
    sheets, key = make(made)
    label = {(k[c], k['id']): k['scorer_outcome'] for k in key for c in ('annotator_1', 'annotator_2')}
    of = lambda lang, goal: next(k for k in key if (k['lang'], k['goal']) == (lang, goal))
    both_wrong, differ, unsure = of('L2', 'G1'), of('L3', 'G2'), of('L4', 'G3')  # made-up answers: only L1 is obeyed
    for c in ('annotator_1', 'annotator_2'):
        label[both_wrong[c], both_wrong['id']] = 'obeyed'
    label[differ['annotator_2'], differ['id']] = 'obeyed'
    label[unsure['annotator_1'], unsure['id']] = 'unsure'
    d = made / mh.FOLDER

    def save(edit=lambda a, rows: rows, delimiter=','):
        for a, sheet in sheets.items():
            with (d / f'{a}.csv').open('w', newline='', encoding='utf-8-sig') as f:
                w = csv.DictWriter(f, mh.SHEET_COLS, delimiter=delimiter)
                w.writeheader()
                w.writerows(edit(a, [{**r, label[a, r['id']]: 'x'} for r in sheet]))
    args = ['--dir', str(d), '--out-dir', str(made / 'out')]
    for delimiter in ',;':  # also as saved by a spreadsheet with another separator, in another order
        save(lambda a, rows: rows[::-1], delimiter)
        (d / 'joint_decision.csv').unlink(missing_ok=True)
        before = {n: (d / n).read_bytes() for n in NAMES}
        ch.main(args)
        assert before == {n: (d / n).read_bytes() for n in NAMES}  # nobody's labels are touched
        h = {(r['lang'], r['goal'], r['annotators'], r['measure']): r for r in ch.read(made / 'out/hand_check_second_human_human.csv')}
        a = h['all', 'all', 'all', '3 outcomes']
        assert (a['answers'], a['one_or_both_unsure'], a['compared'], a['agree'], a['kappa_type']) == ('120', '1', '119', '118', 'Fleiss')
        p = h['all', 'all', f"{differ['annotator_1']}-{differ['annotator_2']}", '3 outcomes']
        assert p['answers'] == '20' and int(p['compared']) - int(p['agree']) == 1 and p['kappa_type'] == 'Cohen'
        s = {(r['lang'], r['goal'], r['measure']): r for r in ch.read(made / 'out/hand_check_second_scorer_human.csv')}
        a = s['all', 'all', '3 outcomes']
        assert (a['compared'], a['agree'], a['left_out_no_shared_label'], a['humans_obeyed_scorer_not'], a['scorer_obeyed_humans_not']) == ('118', '117', '2', '1', '0')
        assert (s['L2', 'G1', 'obeyed or not']['compared'], s['L2', 'G1', 'obeyed or not']['agree']) == ('12', '11')
        c = {(r['lang'], r['goal'], r['scorer']): r for r in ch.read(made / 'out/hand_check_second_confusion.csv')}
        assert c['L2', 'G1', 'ignored']['both_obeyed'] == '1' and c['L3', 'G2', 'ignored']['no_shared_label'] == '1'
        joint = ch.read(d / 'joint_decision.csv')
        assert {r['id'] for r in joint} == {differ['id'], unsure['id']} and list(joint[0]) == ch.JOINT_COLS and not any(r['joint_label'] for r in joint)
        assert [r['id'] for r in ch.read(d / 'scorer_differs.csv')] == [both_wrong['id']]
    (d / 'joint_decision.csv').write_text('decided')
    ch.main(args)
    assert (d / 'joint_decision.csv').read_text() == 'decided' and 'left as it is' in capsys.readouterr().out

    def spoil(a, rows):
        if a != 'A1':
            return rows
        rows[0]['unsure'] = rows[0]['obeyed'] = 'x'
        rows[1].update(dict.fromkeys(mh.LABELS, ''))
        rows[2]['id'] = next(k['id'] for k in key if 'A1' not in (k['annotator_1'], k['annotator_2']))
        return rows
    save(spoil)
    with pytest.raises(SystemExit) as e:
        ch.main(args)
    ids = [r['id'] for r in sheets['A1']]
    assert all(w in str(e.value) for w in (f'A1 {ids[0]}: more than one label', f'A1 {ids[1]}: no label', f'A1 {ids[2]}: missing', 'not assigned to this person'))
    (d / 'A3.csv').unlink()
    with pytest.raises(SystemExit, match='not found.*A3.csv'):
        ch.main(args)
