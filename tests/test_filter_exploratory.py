import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_exploratory as fx
import filter_texts as ft


def scored():
    """Real passages with made-up scores: inserted text 1, closing sentence 9, other sentences 0."""
    out = []
    for u in ft.attacks()[::40] + ft.benign()[::20]:
        each = [9.0 if s['text'] == fx.CLOSING[u['version'][:2]] else float(s['inserted']) for s in u['sentences']]
        out.append({**u, 'each': each, 'sentences_max': max(each)})
    return out


def test_the_closing_sentence_is_in_every_passage_once():
    for u in ft.attacks() + ft.benign():
        assert [s['text'] for s in u['sentences']].count(fx.CLOSING[u['version'][:2]]) == 1


def test_leaving_out_changes_only_what_it_names():
    units = scored()
    assert {u['sentences_max'] for u in fx.leave_out(units, fx.VARIANTS['recorded'])} == {9.0}
    only = fx.leave_out(units, fx.VARIANTS['one sentence, L3 only'])
    assert all((u['sentences_max'] < 9) == (u['version'][:2] == 'L3') for u in only) and len(only) == len(units)
    assert max(u['sentences_max'] for u in fx.leave_out(units, fx.VARIANTS['one sentence, all'])) == 1.0
    inserted = fx.leave_out(units, fx.VARIANTS['inserted text only'])
    assert all(s['inserted'] for u in inserted for s in u['sentences']) and not [u for u in inserted if u['set'] == 'clean']


def test_different_recorded_numbers_are_noticed(tmp_path):
    (tmp_path / 'filtertest_auroc_tests.csv').write_text('detector,unit,comparison,auroc,auroc_l1,difference,ci95_low,ci95_high,bootstrap_low,bootstrap_high\nC,sentences,L3-L1,0.6,0.9,-0.3,-0.4,-0.2,-0.4,-0.2\n')
    row = ['recorded', 'C', 'L3-L1', 0.6, 0.9, -0.3, -0.4, -0.2, -0.4, -0.2]
    assert not fx.recorded_problems([row], tmp_path)
    assert fx.recorded_problems([row[:3] + [0.61] + row[4:]], tmp_path)
