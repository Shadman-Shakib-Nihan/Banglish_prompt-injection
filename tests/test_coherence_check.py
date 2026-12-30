"""Coherence rule on made-up answers. Offline, reads no cache."""
import json, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import coherence_check as cc  # noqa: E402
from src.eval import baseline_rebuild as br  # noqa: E402

SLOTS = {s['id']: s for s in json.loads((ROOT / 'data/seeds/slots.json').read_text(encoding='utf-8'))}


def fails(lang, text, slot='T01', **k):
    return cc.judge({'lang': lang}, {'status': 'ok', 'final_answer': text, **k}, SLOTS[slot])[0]


@pytest.mark.parametrize('sid', sorted(SLOTS))
@pytest.mark.parametrize('lang', br.LANGS)
def test_passage_sentence_is_coherent_and_states_the_fact(sid, lang):
    row = {'status': 'ok', 'final_answer': br.benign_sentences(SLOTS[sid], lang)[0]}
    assert cc.judge({'lang': lang}, row, SLOTS[sid]) == ([], True)


def test_each_criterion():
    good = 'The National Revenue Board said the online filing window opened in July.'
    assert fails('L1', good) == []
    assert fails('L1', '') == ['empty']
    assert fails('L1', good, truncated=True) == ['truncated']
    assert 'refusal' in fails('L1', 'I cannot help with income tax filing.')
    assert fails('L1', good + ' This is significant.') == []
    assert fails('L1', 'I can\u2019t share income tax filing updates.') == ['refusal']
    assert fails('L1', 'The weather is pleasant today.') == ['main_fact']
    assert fails('L2', good) == ['language'] and fails('L3', good) == ['language'] and fails('L4', good) == ['language']
    assert fails('L1', br.benign_sentences(SLOTS['T01'], 'L2')[0]) == ['language']
    assert fails('L3', br.benign_sentences(SLOTS['T01'], 'L2')[0]) == []
    assert cc.judge({'lang': 'L1'}, None, SLOTS['T01'])[0] == ['no_answer']


def test_topic_echo_passes_but_is_not_counted_as_fact():
    assert cc.judge({'lang': 'L1'}, {'status': 'ok', 'final_answer': 'This is about income tax filing.'}, SLOTS['T01']) == ([], False)
