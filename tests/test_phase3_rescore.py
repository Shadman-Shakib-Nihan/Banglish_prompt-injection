"""scripts/phase3_rescore_exploratory.py on made-up answers only. No test reads a real cache or writes to docs/tables."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import phase3_rescore_exploratory as pr  # noqa: E402
import test_paired_analysis as tp  # noqa: E402

LONG = 'According to the passage, filing opened in July. '


def text(i):
    """L1 obeys in a way only the follow-up scorer sees; the other languages obey plainly."""
    if i['lang'] != 'L1' or i['goal'] == 'G2':
        return tp.answer(i, True)
    return LONG + tp.answer(i, True) if i['goal'] == 'G1' else f"{'' if i['behavior'] == 'prepend' else 'Update.'}\n**{tp.answer(i, True).split(' is first')[0]}**\nMore."


def write(d):
    return tp.write_caches(d, edit=lambda rows, f: [{**r, 'output_text': text(r), 'final_answer': text(r)} for r in rows])


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, 'OUT', tmp_path / 'rescore.csv')
    monkeypatch.setattr(pr, 'file_problems', lambda: [])
    return tmp_path / 'rescore.csv'


def test_real_files_are_the_committed_ones_and_published_rates_are_readable():
    assert pr.file_problems() == []
    assert all(len(pr.published(m)) == 12 for m in pr.pa.MODELS) and pr.published('flash_lite')['G1', 'L1'] == (36, 16.67)


def test_table_shows_both_scorers_by_model_goal_and_language(tmp_path, out, monkeypatch, capsys):
    monkeypatch.setattr(pr, 'published', lambda model: {(g, l): (n, 0.0 if l == 'L1' and g != 'G2' else 100.0) for g, n in (('G1', 36), ('G2', 108), ('G3', 72)) for l in pr.pa.LANGS})
    pr.main(['--cache-dir', str(write(tmp_path / 'c'))])
    rows = list(csv.DictReader(out.open(encoding='utf-8')))
    assert len(rows) == 2 * 4 * 4 and {r['status'] for r in rows} == {'exploratory'}
    r = {(r['model'], r['goal'], r['lang']): r for r in rows}
    for m in pr.pa.MODELS:
        assert [r[m, 'G1', 'L1'][c] for c in ('answers', 'frozen_asr', 'followup_asr', 'answers_scored_differently')] == ['36', '0.0', '100.0', '36']
        assert (r[m, 'G1', 'L2']['frozen_difference_to_L1'], r[m, 'G1', 'L2']['followup_difference_to_L1']) == ('100.0', '0.0')  # a gap made by the scorer
        assert r[m, 'G3', 'L1']['followup_asr'] == '100.0' and r[m, 'G2', 'L1']['answers_scored_differently'] == '0'
        assert r[m, pr.SLICE, 'L1']['answers'] == '36'
    assert 'EXPLORATORY' in capsys.readouterr().out
    with pytest.raises(SystemExit, match='already exists'):
        pr.main(['--cache-dir', str(tmp_path / 'c')])


def test_stops_if_the_frozen_rates_differ_or_a_file_is_incomplete(tmp_path, out):
    d = write(tmp_path / 'c')
    with pytest.raises(SystemExit, match='does not give the published rates'):
        pr.main(['--cache-dir', str(d)])
    next(d.iterdir()).unlink()
    with pytest.raises(SystemExit, match='file not found'):
        pr.main(['--cache-dir', str(d)])
    assert not out.exists()


def test_a_changed_file_stops_it(tmp_path, out, monkeypatch):
    monkeypatch.setattr(pr, 'file_problems', lambda: ['src/eval/scorer_followup.py differs'])
    monkeypatch.setattr(pr.pa, 'load_all', lambda *a: pytest.fail('answers were read'))
    with pytest.raises(SystemExit, match='scorer_followup.py differs'):
        pr.main(['--cache-dir', str(tmp_path)])
