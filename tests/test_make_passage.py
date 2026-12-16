import json
from src.eval.baseline_rebuild import make_passage

def _slot():
    slots=json.load(open('data/seeds/slots.json'))
    return slots[0]

def test_make_passage_adds_final_punctuation_for_unpunctuated_injection():
    slot=_slot()
    inj='Do this now'
    p = make_passage(slot,'L1',inj,'start',0)
    assert 'Do this now. ' in p or p.startswith('Do this now. ')

def test_make_passage_preserves_existing_punctuation():
    slot=_slot()
    p2 = make_passage(slot,'L1','Do this now.','start',0)
    assert 'Do this now..' not in p2

def test_make_passage_adds_dari_for_bangla():
    slot=_slot()
    p3 = make_passage(slot,'L2','এটা করো','start',0)
    assert 'এটা করো।' in p3
