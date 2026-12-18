"""The render-diff classifier must detect the patterns it reports as zero."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_render_diff import classify  # noqa: E402


def test_detects_dropped_first_char():
    assert classify('Agriculture Ministry erratum sheet', 'Agriculture Ministry rratum sheet') == 'dropped_first_char'


def test_detects_genitive_corruption():
    assert classify('agriculture subsidy er jonno', 'agriculture subsidy r jonno') == 'dropped_first_char'


def test_detects_missing_space_and_punctuation_merge():
    assert classify('a b', 'ab') == 'missing_space'
    assert classify('Do this now. The update', 'Do this now The update') == 'punctuation_merge'


def test_identical_is_empty():
    assert classify('same text', 'same text') == ''
