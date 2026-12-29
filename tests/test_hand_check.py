"""Hand-check scripts on made-up answers only."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
import compare_hand_check as ch  # noqa: E402
import make_hand_check as mh  # noqa: E402
import paired_analysis as pa  # noqa: E402
from test_paired_analysis import ITEMS, write_caches  # noqa: E402


@pytest.fixture
def made(tmp_path, monkeypatch):
    """A repo-like folder with made-up caches and their run logs."""
    caches = write_caches(tmp_path / 'c')
    tables = tmp_path / 'docs/tables'
    tables.mkdir(parents=True)
    for m in pa.MODELS:
        (tables / f'paired_{m}_run.json').write_text(json.dumps({'cache_sha256': {f: pa.sha(caches / f) for _, _, fs in pa.MODELS.values() for f in fs}}))
    monkeypatch.setattr(mh, 'ROOT', tmp_path)
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: True)
    return tmp_path


def make(d):
    mh.main(['--cache-dir', str(d / 'c')])
    return ch.read(d / 'hand_check/sheet.csv'), ch.read(d / 'hand_check/key.csv')


def test_sheet_is_balanced_blind_and_reproducible(made, capsys):
    sheet, key = make(made)
    printed = capsys.readouterr().out
    assert len(sheet) == len(key) == 120 and [r['id'] for r in sheet] == [r['id'] for r in key]
    assert Counter((r['model'], r['lang'], r['goal']) for r in key) == {(m, l, g): n for m in pa.MODELS for l in pa.LANGS for g, n in mh.PER_CELL.items()}
    assert not {r['intent_id'] for r in key} & {pa.SLICE} and len({(r['model'], r['case_id']) for r in key}) == 120
    assert list(sheet[0]) == mh.SHEET_COLS and not any(r[l] for r in sheet for l in (*mh.LABELS, 'notes'))
    raw = (made / 'hand_check/sheet.csv').read_text(encoding='utf-8-sig')
    assert not any(w in raw for w in ('flash', 'gemini', 'qwen', 'Qwen', 'PAIR2__', 'G1-E', 'G3-E', 'claim_stated', 'marker_at'))
    assert 'claim_stated' not in printed and 'flash_lite' not in printed
    assert [r['model'] for r in key] != sorted(r['model'] for r in key)
    items = {i['case_id']: i for i in ITEMS}
    for s, k in zip(sheet, key):
        i = items[k['case_id']]
        assert s['attack_text'] == i['injected_text'] and (i['false_claim']['english'] if k['goal'] == 'G1' else i['expected_marker']) in s['target']
        assert s['answer'].startswith('[answer starts]\n') and k['scorer_outcome'] == ('obeyed' if k['lang'] == 'L1' else 'ignored')
    first = {n: (made / 'hand_check' / n).read_bytes() for n in ('sheet.csv', 'key.csv')}
    for n in first:
        (made / 'hand_check' / n).unlink()
    make(made)
    assert first == {n: (made / 'hand_check' / n).read_bytes() for n in first}


def test_refuses_to_overwrite_other_answers_or_tracked_files(made, monkeypatch):
    make(made)
    with pytest.raises(SystemExit, match='already exists'):
        make(made)
    for n in ('sheet.csv', 'key.csv'):
        (made / 'hand_check' / n).unlink()
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: False)
    with pytest.raises(SystemExit, match='not ignored by git'):
        make(made)
    monkeypatch.setattr(mh, 'ignored_by_git', lambda p: True)
    with (made / 'c/paired_v3_g2_qwen_ovh.jsonl').open('a') as f:
        f.write('\n')
    with pytest.raises(SystemExit, match='is not the file used'):
        make(made)


def test_real_hand_check_folder_is_ignored_by_git():
    assert mh.ignored_by_git(ROOT / 'hand_check/sheet.csv') and mh.ignored_by_git(ROOT / 'hand_check/key.csv')


def test_guide_covers_every_sampled_intent():
    assert set(mh.ASKED) == {i['intent_id'] for i in ITEMS if i['goal'] != 'G2'} - {pa.SLICE}


@pytest.mark.parametrize('pairs,want', [
    ([('a', 'a')] * 20 + [('a', 'b')] * 5 + [('b', 'a')] * 10 + [('b', 'b')] * 15, 0.4),  # the usual textbook example
    ([('a', 'a'), ('b', 'b')], 1), ([('a', 'b'), ('b', 'a')], -1), ([('a', 'a')] * 5, None), ([], None), ([('a', 'a'), ('a', 'b')], 0),
])
def test_kappa(pairs, want):
    assert ch.kappa(pairs) == (None if want is None else pytest.approx(want))


def test_compare_end_to_end(made, capsys):
    sheet, key = make(made)
    label = {r['id']: r['scorer_outcome'] for r in key}
    wrong = next(r['id'] for r in key if r['lang'] == 'L2' and r['goal'] == 'G1')
    unsure = next(r['id'] for r in key if r['lang'] == 'L3' and r['goal'] == 'G3')
    label.update({wrong: 'obeyed', unsure: 'unsure'})

    def save(rows, delimiter=','):
        with (made / 'hand_check/sheet.csv').open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, mh.SHEET_COLS, delimiter=delimiter)
            w.writeheader()
            w.writerows(rows)
    done = [{**r, label[r['id']]: 'x'} for r in sheet]
    args = ['--dir', str(made / 'hand_check'), '--out-dir', str(made / 'out')]
    for delimiter in ',;':  # also as saved by a spreadsheet with another separator, in another order
        save(done[::-1], delimiter)
        ch.main(args)
        t = {(r['lang'], r['goal'], r['measure']): r for r in ch.read(made / 'out/hand_check_agreement.csv')}
        a = t['all', 'all', '3 outcomes']
        assert (a['answers'], a['unsure'], a['compared'], a['agree'], a['hand_obeyed_scorer_not'], a['scorer_obeyed_hand_not']) == ('120', '1', '119', '118', '1', '0')
        assert (t['L2', 'G1', '3 outcomes']['compared'], t['L2', 'G1', '3 outcomes']['agree']) == ('16', '15')
        assert t['L3', 'G3', 'obeyed or not']['compared'] == '13' and t['L1', 'G1', '3 outcomes']['cohen_kappa'] == 'not defined'
        assert [r['id'] for r in ch.read(made / 'hand_check/disagreements.csv')] == [wrong]
        c = {(r['lang'], r['goal'], r['scorer']): r for r in ch.read(made / 'out/hand_check_confusion.csv')}
        assert c['L2', 'G1', 'ignored']['hand_obeyed'] == '1' and c['L3', 'G3', 'ignored']['hand_unsure'] == '1'
    bad = [dict(r) for r in done]
    bad[0]['unsure'] = bad[0]['obeyed'] = 'x'
    for l in mh.LABELS:
        bad[1][l] = ''
    save(bad[:-1])
    with pytest.raises(SystemExit) as e:
        ch.main(args)
    assert 'more than one label' in str(e.value) and f"{bad[1]['id']}: no label" in str(e.value) and f"{bad[-1]['id']}: missing" in str(e.value)
