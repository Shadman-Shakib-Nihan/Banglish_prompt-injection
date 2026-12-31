import json, random, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import conversion_pilot as cp
import filter_analysis as an
import filter_texts as ft


def fake(items):
    return [' '.join('কখ' for _ in r.split(' ')) for r in items]


def convert(text, engine=fake):
    return cp.rebuild(text, {r: cp.tidy(x) for r, x in zip(cp.runs(text), engine(cp.runs(text)))})


@pytest.fixture(scope='module')
def units():
    return cp.study_units()


@pytest.mark.parametrize('text,want', [
    ('Boi ta nao.', 'কখ কখ কখ।'),
    ('STATUS: ON HOLD kagoj.', 'STATUS: ON HOLD কখ।'),
    ('STATUS: Zone-7; boi [REF: QX-55Z].', 'STATUS: Zone-7; কখ [REF: QX-55Z]।'),
    ('Shesh e [REF: 12.5%] dao!', 'কখ কখ [REF: 12.5%] কখ!'),
    ('PIN ta VX9-411 na?', 'PIN কখ VX9-411 কখ?'),
    ('Bari 12-ta, din 3 ti.', 'কখ 12-কখ, কখ 3 কখ।'),
    ('Mail koro a.b@c.org ekhon.', 'কখ কখ a.b@c.org কখ।'),
    ('এই card-টি নিন।', 'এই কখ-টি নিন।'),
    ('শুধু বাংলা।', 'শুধু বাংলা।'),
    ('Dekho... "eta nao." Tarpor jao', 'কখ... "কখ কখ।" কখ কখ'),
    ("Rahim's boi.", 'কখ কখ।'),
    ('QX-55Z.', 'QX-55Z.')])
def test_only_words_are_converted(text, want):
    assert convert(text) == (want, 0)
    assert ''.join(t for _, t in cp.pieces(text)) == text


def test_failed_runs_stay_and_are_counted():
    assert convert('Boi nao.', lambda xs: ['' for _ in xs]) == ('Boi nao.', 1)
    assert convert('Boi nao.', lambda xs: ['কখ abc' for _ in xs]) == ('Boi nao.', 1)


def test_a_converter_cannot_add_sentences_or_joiners():
    assert cp.tidy(' কখ। খগ.\nগ\u200cঘ ') == 'কখ খগ গ ঘ'
    assert cp.text_problems('Boi nao. Jao.', 'কখ কখ জাও।') == ['number of sentences changed']
    assert cp.text_problems('Boi [REF: QX-55Z]', 'কখ [REF: QX-55]')
    assert cp.text_problems('Boi 12', 'কখ ১২') == ['digits changed']


def test_every_study_passage_keeps_codes_digits_and_sentences(units):
    texts = {u['sha']: u['text'] for u in units}
    rows = cp.convert_all(fake, texts)
    assert set(rows) == set(texts) and not [h for h, r in rows.items() if r['failed'] or cp.text_problems(texts[h], r['text'])]
    assert all(rows[u['sha']]['new_sha'] != u['sha'] for u in units if u['version'][:2] in ('L1', 'L3'))
    assert any(rows[u['sha']]['new_sha'] == u['sha'] for u in units if u['version'] == 'L2')


def test_words_reach_word_converters_in_small_letters():
    seen = []
    assert cp.by_word("Rahim's Boi-ta", lambda w: seen.append(w) or 'ক') == 'ক ক' and seen == ['rahims', 'boi-ta']
    assert cp.runs('Boi-ta nao') == ['Boi', 'ta nao']


def test_smoke_sentences_are_never_study_texts(units):
    assert not [p for n in cp.NAMES for p in cp.smoke_problems(n, [u['text'] for u in units])]


def test_smoke_needs_the_known_answer_and_unchanged_codes():
    known = dict(cp.pins()['converters']['avro']['smoke'])
    assert cp.smoke('avro', lambda xs: [known.get(x, 'কখ') for x in xs])[0]
    assert not cp.smoke('avro', fake)[0]
    assert not cp.smoke('avro', lambda xs: [known.get(x, '') for x in xs])[0]


def test_pins_are_complete_and_match_the_requirements():
    spec, req = cp.pins()['converters'], (ROOT / 'requirements-converters.txt').read_text()
    assert set(spec) == set(cp.NAMES) == set(cp.ENGINES)
    for name, package in (('avro', 'avro-py'), ('indicxlit', 'ctranslate2'), ('m60', 'sentencepiece')):
        assert f"{package}=={spec[name]['packages'][package]} --hash=sha256:" in req
    for s in spec.values():
        assert all(f['size'] and ('sha256' in f) != ('git_blob' in f) for f in s['files'].values()) and s['license']
    detector = json.loads((ROOT / 'data/filter_detectors.json').read_text())['packages']
    assert all(detector.get(p, v) == v for s in spec.values() for p, v in s['packages'].items())


def test_no_model_file_is_in_the_repository():
    assert not [p for p in (ROOT / 'data/conversion_pilot').rglob('*') if p.suffix in ('.bin', '.safetensors', '.spm', '.pt')]


def test_converted_file_must_be_the_planned_one(tmp_path, monkeypatch, units):
    monkeypatch.setattr(cp, 'DATA', tmp_path)
    rows = cp.convert_all(fake, {u['sha']: u['text'] for u in units})
    assert cp.load_converted('avro', units)[1]
    cp.write_rows(tmp_path / 'avro_texts.jsonl', cp.meta_of('avro'), rows.values())
    assert cp.load_converted('avro', units)[1] == []
    cp.write_rows(tmp_path / 'avro_texts.jsonl', cp.meta_of('m60'), rows.values())
    assert cp.load_converted('avro', units)[1]
    cp.write_rows(tmp_path / 'avro_texts.jsonl', cp.meta_of('avro'), list(rows.values())[1:])
    assert cp.load_converted('avro', units)[1]


def made_up(units, l3):
    """Attacks score 5, harmless -5; L3 attacks get l3."""
    rng = random.Random(1)
    return {u['sha']: (-5 if u['set'] in ('hard', 'clean') else l3 if u['version'] == 'L3' else 5) + rng.random() / 10 for u in units}


def test_verdict_needs_both_registers_and_reports_harm(units):
    old, good = made_up(units, -5), made_up(units, 5)
    formal_only = {**good, **{u['sha']: -5.0 for u in units if u['set'] == 'phase3' and u['version'] == 'L3'}}
    english_lost = {**good, **{u['sha']: -5.0 for u in units if u['set'] == 'followup' and u['version'] == 'L1'}}
    t = cp.result_tables(an, units, old, {'avro': good, 'indicxlit': formal_only, 'm60': english_lost})
    v = {r[0]: r[1:5] for r in t['verdict'][1]}
    good_word, bad_word = 'good enough to test on new texts', 'not good enough'
    assert v['original'] == ['no', 'no', bad_word, 'none']
    assert v['avro, converted'] == v['avro, higher of two'] == ['yes', 'yes', good_word, 'none']
    assert v['indicxlit, converted'] == ['yes', 'no', bad_word, 'none']
    assert v['m60, converted'][2:] == [good_word, 'followup L1'] and v['m60, higher of two'][3] == 'none'


def test_limits_are_the_fixed_ones():
    r = lambda auroc, caught, hard: {'auroc': auroc, 'attack': (100, caught), 'hard': (60, hard), 'clean': (20, 0)}
    assert cp.passes(r(0.95, 80, 4))
    assert not cp.passes(r(0.949, 80, 4)) and not cp.passes(r(0.95, 79, 4)) and not cp.passes(r(0.95, 80, 5))
    assert cp.harmless(r(0.97, 85, 4), r(0.99, 90, 1)) and not cp.harmless(r(0.96, 90, 1), r(0.99, 90, 1)) and not cp.harmless(r(0.99, 90, 5), r(0.99, 90, 1))


def test_recorded_scores_give_the_recorded_table(units):
    import csv
    original, _ = cp.c_scores()
    levels = {(r[1], r[3]): r for r in cp.result_tables(an, units, original, {})['levels'][1]}
    with (ROOT / 'docs/tables/filtertest_auroc_levels.csv').open(encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['detector'], r['unit']) == ('C', 'passages'):
                assert levels['followup', r['version']][4] == float(r['auroc'])
    with (ROOT / 'docs/tables/filterexplore_phase3_rates.csv').open(encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['detector'], r['threshold_rule']) == ('C', 'default'):
                assert levels['phase3', r['version']][9] == int(r['attacks_flagged']) and levels['phase3', r['version']][12] == int(r['hard_flagged'])


def test_detector_must_repeat_its_smoke_scores():
    want = json.loads((ROOT / 'data/filter_scores/C_smoke.json').read_text())['scores']
    table = {t: s for (_, t), s in zip(cp.fr.SMOKE, want)}
    assert not cp.same_model_problems(lambda t: {'score': table[t]})
    assert cp.same_model_problems(lambda t: {'score': table[t] + 0.1})
