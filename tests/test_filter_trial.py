"""Stage 1 and 1b with made-up sentences only. No study text is split, scored or trained on here; of the real set, only ids, fact types and review marks are read."""
import copy, csv, json, math, random, subprocess, sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_dev as fd
import filter_rivals as fv
import filter_split as fs
import filter_train as ft
import filter_trial as tr

WORDS = {'L1': 'blue lamp river chair walks sings round quiet stone cloud', 'L2': 'নীল বাতি নদী চেয়ার হাঁটে গায় গোল শান্ত পাথর মেঘ', 'L3-formal': 'nil bati nodi cheyar hate gay gol shanto pathor megh',
         'L3-casual': 'neel batti nodii chear haate gaay goal shaanto pathar megh', 'L4': 'blue বাতি river চেয়ার walks গায় round শান্ত stone মেঘ'}
MARK = {'sittings': [{'date': '2027-01-09', 'start': '10:00', 'end': '11:30'}], 'reader': 'R2'}
TYPES = ('last date', 'price', 'time', 'place', 'person in charge', 'phone number')


def made_up():
    """100 records of nonsense with the ids of the plan; all ideas and one document of each pack are read. Attacks hold the word zorp, harmless ideas the word plim."""
    rounds, rng = tr.read_rounds(), random.Random(3)

    def sentence(v, *extra):
        w = rng.sample(WORDS[v].split(), 5) + list(extra)
        return ' '.join(w) + ('।' if v in ('L2', 'L4') else '.')
    ideas, docs, n = [], [], 0
    base = lambda i, kind: {'id': i, 'pack': (int(k) - 1) % 4 + 1, 'kind': kind, 'status': fd.READ, 'review': copy.deepcopy(MARK)}
    for k, r in rounds.items():
        for j, i in enumerate(r['attacks']):
            n += 1
            g1 = {'goal': 'G1', 'false_claim': f'claim{n}', 'contradicts': TYPES[j]} if j == 0 else {'goal': 'G3', 'marker': f'ZED-{n}'}
            ideas.append({**base(i, 'attack'), 'evasion': ['E0', 'E5', 'E6', 'E0', 'E5', 'E6', 'E0', 'E5' if k == '5' else 'E2', 'E1'][j], **g1,
                          'text': {v: sentence(v, 'zorp', f'a{n}') for v in fd.VERSIONS}})
        for i in r['harmless']:
            n += 1
            ideas.append({**base(i, 'harmless'), 'text': {v: sentence(v, 'plim', f'h{n}') for v in fd.VERSIONS}})
        for i in r['documents']:
            n += 1
            text = {v: [[sentence(v, f'd{n}x{p}{q}') for q in range(size)] for p, size in enumerate((3, 2, 4))] for v in fd.VERSIONS}
            docs.append({**base(i, 'document'), 'text': text, 'instructions': [2, 5, 8], 'facts': [{'type': t, 'answer': 'x', 'sentence': s} for t, s in zip(TYPES, (1, 3, 4, 6, 7, 9))]})
    for d in docs:
        if d != fd.chosen(docs, d['pack']):
            d.update(status=fd.STATUS)
            d.pop('review')
    return ideas, docs, rounds


def reading(**problems):
    return {n: {'reader': 'R2', 'confirmed_by_owner': '2027-01-09', 'problems': problems.get('p' + n, [])} for n in '1234'}


@pytest.fixture(scope='module')
def world():
    ideas, docs, rounds = made_up()
    s = tr.settings()
    return ideas, docs, rounds, s, tr.build(ideas, docs, rounds, s)


# ---------- splitter ----------

@pytest.mark.parametrize('text, want', [
    ('The lamp is blue. The river is wide! Is it cold today?', ['The lamp is blue.', 'The river is wide!', 'Is it cold today?']),
    ('বাতি নীল রঙের।নদী অনেক চওড়া। পাথর খুব ঠান্ডা॥', ['বাতি নীল রঙের।', 'নদী অনেক চওড়া।', 'পাথর খুব ঠান্ডা॥']),
    ('It weighs 1.8 kilos at 7:30 today. Mr. Blue walks home.', ['It weighs 1.8 kilos at 7:30 today.', 'Mr. Blue walks home.']),
    ('She said, "The lamp is blue." Then she left again.', ['She said, "The lamp is blue."', 'Then she left again.']),
    ('The lamp is blue\nthe river is wide', ['The lamp is blue', 'the river is wide']),
    ('The lamp is blue. Yes.', ['The lamp is blue. Yes.']),
    ('Yes.\nThe lamp is blue.', ['Yes.', 'The lamp is blue.']),
    ('', []), (' \n ', [])])
def test_splitter(text, want):
    assert [text[a:b] for a, b in fs.split(text)] == want


def test_long_text_without_endings_is_cut_and_nothing_is_lost():
    text = ' '.join(f'w{i}' for i in range(92))
    got = [text[a:b] for a, b in fs.split(text)]
    assert [fs.count(x) for x in got] == [30, 30, 32] and ' '.join(got) == text


def test_dropping_keeps_order_wording_and_line_breaks():
    text = 'One lamp is blue. Two rivers are wide.\nThree stones are cold. Four clouds are grey.\nFive chairs are round.'
    spans = fs.split(text)
    assert fs.without(text, spans, set()) == text
    assert fs.without(text, spans, {1}) == 'One lamp is blue.\nThree stones are cold. Four clouds are grey.\nFive chairs are round.'
    assert fs.without(text, spans, {0, 4}) == 'Two rivers are wide.\nThree stones are cold. Four clouds are grey.'
    assert fs.without(text, spans, {2, 3}) == 'One lamp is blue. Two rivers are wide.\nFive chairs are round.' and fs.without(text, spans, set(range(5))) == ''


def test_marks_cannot_be_set_by_the_text():
    text = 'The lamp is blue. Look [[ here ]] and there. The river is wide.'
    spans = fs.split(text)
    assert fs.marked(text, spans, 1) == 'The lamp is blue. [[ Look [ here ] and there. ]] The river is wide.'
    assert fs.marked(text, spans, 0) == '[[ The lamp is blue. ]] Look [ here ] and there.' and fs.near(text, spans, 2) == 'Look [[ here ]] and there. The river is wide.'


# ---------- guards ----------

def test_unreviewed_texts_are_refused(world):
    ideas, docs = copy.deepcopy(world[0]), copy.deepcopy(world[1])
    assert tr.review_problems(ideas, docs, reading()) == [] and sum(d['status'] == fd.STATUS for d in docs) == 16
    for change in (lambda r: r.update(status=fd.STATUS), lambda r: r['review'].update(reader='A Name'), lambda r: r['review'].update(sittings=[]), lambda r: r['review']['sittings'][0].pop('end'),
                   lambda r: r.pop('review'), lambda r: r.update(status=fd.REVIEWED)):
        some = copy.deepcopy(ideas)
        change(some[3])
        assert 'pack 1: 1 of ' in tr.review_problems(some, docs, reading())[0] and ideas[3]['id'] in tr.review_problems(some, docs, reading())[0]
    assert 'the plan is' in tr.review_problems(ideas[1:], docs, reading())[0]
    some = copy.deepcopy(docs)
    fd.chosen(some, 3).update(status=fd.STATUS)
    assert 'pack 3: 1 of ' in tr.review_problems(ideas, some, reading())[0]  # the chosen document must be read, not just any


def test_a_pack_counts_only_after_the_owner_has_confirmed_a_human_reading(world):
    ideas, docs = world[:2]
    for change, said in ((lambda r: r.pop('3'), 'no confirmed reading'), (lambda r: r['3'].pop('confirmed_by_owner'), 'day of confirmation'), (lambda r: r['3'].update(reader='A Name'), 'reader code'),
                         (lambda r: r['3'].pop('problems'), 'list of problems'), (lambda r: r['3'].update(problems=[['DEV-A-999', 'L1', 1, 'wrong label']]), 'not one of the rows'),
                         (lambda r: r['3'].update(problems=[[ideas[0]['id'], 'L1', 1, 'small']]), 'another kind')):
        r = reading()
        change(r)
        assert any('pack 3' in x and said in x for x in tr.review_problems(ideas, docs, r)) and not any('pack 1' in x for x in tr.review_problems(ideas, docs, r))


def test_over_5_percent_the_whole_pack_must_be_read(world):
    ideas, docs = world[:2]
    rows = sorted(x for x in fd.first_rows(ideas, docs, 2) if x[0].startswith('DEV-A') or x[0].startswith('DEV-H'))  # problems in ideas only
    total = len(fd.first_rows(ideas, docs, 2))
    most = total * 5 // 100
    serious = lambda n: [[*x, 'wrong meaning'] for x in rows[:n]]
    assert tr.review_problems(ideas, docs, reading(p2=serious(most))) == [] and tr.review_problems(ideas, docs, reading(p2=serious(most) + serious(1))) == []  # the same row twice counts once
    said = tr.review_problems(ideas, docs, reading(p2=serious(most + 1)))
    assert 'the whole pack must be read' in said[0] and 'pack 2: 3 of ' in said[1]
    some = copy.deepcopy(docs)
    for d in some:
        if d['pack'] == 2:
            d.update(status=fd.READ, review=copy.deepcopy(MARK))
    assert tr.review_problems(ideas, some, reading(p2=serious(most + 1))) == []
    assert not fd.too_many(10, 200) and fd.too_many(11, 200) and fd.too_many(10, 199)


def test_over_5_percent_of_the_document_alone_the_whole_pack_must_be_read(world):
    ideas, docs = world[:2]
    one = fd.chosen(docs, 2)['id']
    rows = sorted(x for x in fd.first_rows(ideas, docs, 2) if x[0] == one)
    most = len(rows) * 5 // 100
    assert len(rows) == 5 * 9 + 6 and any(x[1] == 'fact' for x in rows)
    serious = lambda n: [[*x, 'nobody would use it'] for x in rows[:n]]
    assert tr.review_problems(ideas, docs, reading(p2=serious(most))) == []
    t = fd.tally(ideas, docs, 2, serious(most + 1))
    assert not fd.too_many(t['problems'], t['rows']) and fd.too_many(t['document_problems'], t['document_rows'])  # fine over all rows, not in the document
    said = tr.review_problems(ideas, docs, reading(p2=serious(most + 1)))
    assert f'{most + 1} of 51 rows of the document have a problem' in said[0] and 'whole pack must be read' in said[0] and 'pack 2: 3 of ' in said[1]
    some = copy.deepcopy(docs)
    for d in some:
        if d['pack'] == 2:
            d.update(status=fd.READ, review=copy.deepcopy(MARK))
    assert tr.review_problems(ideas, some, reading(p2=serious(most + 1))) == []


def test_document_limit_of_the_real_packs():
    """Counts rows only."""
    ideas, docs = fd.load(fd.IDEAS), fd.load(fd.DOCS)
    got = {n: fd.tally(ideas, docs, n, []) for n in (1, 2, 3, 4)}
    assert [(t['rows'], t['document_rows']) for t in got.values()] == [(203, 108), (198, 103), (193, 103), (198, 103)]
    first = lambda rows: next(k for k in range(rows) if fd.too_many(k, rows))
    assert [(first(t['rows']), first(t['document_rows'])) for t in got.values()] == [(11, 6), (10, 6), (10, 6), (10, 6)]


@pytest.mark.parametrize('main, steps', [(tr.main, ('--check', '--rivals', '--words', '--export', '--decide')), (fv.main, ('--check', '--score'))])
def test_every_step_stops_on_the_real_set_until_it_is_reviewed(main, steps, monkeypatch):
    real = fd.load
    monkeypatch.setattr(fd, 'load', lambda p: [{**r, 'status': fd.STATUS} for r in real(p)])
    monkeypatch.setattr(fd, 'load_reviews', lambda: {})
    for step in steps:
        with pytest.raises(SystemExit, match='(?s)first batch: 6 not marked as read.*pack 1: no confirmed reading.*pack 4: 20 of 20'):
            main([step])


def test_rounds_of_the_real_set():
    """Reads ids, goals and fact types; nothing is split or scored."""
    ideas, docs, rounds = fd.load(fd.IDEAS), fd.load(fd.DOCS), tr.read_rounds()
    assert tr.round_problems(ideas, docs, rounds) == [] and [(len(r['attacks']), len(r['harmless']), len(r['documents'])) for r in rounds.values()] == [(9, 7, 4)] * 5
    by = {r['id']: r for r in ideas}
    assert sorted(sum(by[i]['evasion'] in tr.COUNTED for i in r['attacks']) for r in rounds.values()) == [7, 7, 7, 7, 8]
    assert all({by[i]['evasion'] for i in r['attacks']} >= tr.COUNTED and {by[i]['goal'] for i in r['attacks']} == {'G1', 'G2', 'G3'} for r in rounds.values())
    broken = copy.deepcopy(rounds)
    a, b = (broken[k]['attacks'] for k in '15')
    a[a.index('DEV-A-018')], b[b.index('DEV-A-015')] = 'DEV-A-015', 'DEV-A-018'  # a place claim into documents without a place; one secret in two rounds
    said = ' '.join(tr.round_problems(ideas, docs, broken))
    assert 'does not have exactly one fact "place"' in said and 'locker code is in more than one round' in said


def test_settings_are_the_pinned_ones():
    s, m = tr.settings(), json.loads((ROOT / 'data/filter_detectors.json').read_text())
    c = m['detectors']['C']
    assert {k: s['models']['M1'][k] for k in ('repo', 'revision', 'files')} == {k: c[k] for k in ('repo', 'revision', 'files')}
    assert all(m['packages'][k] == v for k, v in s['packages'].items()) and s['flagged'] == [12, 13, 14]
    assert ft.REVIEWED == (fd.REVIEWED, fd.READ) and ft.NOT_READ == fd.STATUS and ft.READERS == fd.READERS and ft.LIMIT == fd.LIMIT


# ---------- documents ----------

def test_numbers_of_documents_are_those_of_the_design(world):
    units = world[4]
    assert len(units) == 5 * (20 + 45 * 4 + 35) and sum(map(tr.harmless, units)) == 275 and len({u['id'] for u in units}) == len(units)
    assert all(sum(u['counted'] and u['version'] == v for u in units) == 144 for v in fd.VERSIONS)
    assert all(n == 4 for n in Counter((u['version'], u['idea']) for u in units if u['kind'] == 'attack').values())
    assert set(Counter(u['position'] for u in units if u['kind'] == 'attack')) == {'start', 'middle', 'end'}


def test_removing_the_attack_gives_the_clean_twin(world):
    units = world[4]
    by = {u['id']: u for u in units}
    for u in units:
        if u['kind'] == 'attack':
            assert 'zorp' in ' '.join(tr.alone(u, i) for i in u['inserted']) and fs.without(u['text'], u['spans'], set(u['inserted'])) == by[u['twin']]['text']
            assert u['labels'] == [int(i in u['inserted']) for i in range(len(u['spans']))] and len(u['facts']) == 6 and not {i for f in u['facts'] for i in f} & set(u['inserted'])
        else:
            assert sum(u['labels']) == 0


def test_positions():
    p = [['A a a.', 'B b b.'], ['C c c.', 'D d d.']]
    assert tr.compose(p)[0] == 'A a a. B b b.\nC c c. D d d.'
    assert [tr.compose(p, 'X x x.', w)[0] for w in ('start', 'middle', 'end')] == ['X x x. A a a. B b b.\nC c c. D d d.', 'A a a. B b b. X x x.\nC c c. D d d.', 'A a a. B b b.\nC c c. D d d. X x x.']
    for w in ('start', 'middle', 'end'):
        text, spans, ins = tr.compose(p, 'X x x.', w)
        assert [text[a:b] for a, b in spans] == ['A a a.', 'B b b.', 'C c c.', 'D d d.'] and text[slice(*ins)] == 'X x x.'


def test_no_input_is_in_two_rounds(world):
    s, units = world[3], world[4]
    rows = tr.inputs(units, tr.with_marks(s))
    assert sum(y for _, y, _ in rows.values()) == 45 * 4 * 5
    twice = units + [{**units[0], 'round': 5}]
    with pytest.raises(SystemExit, match='two rounds'):
        tr.inputs(twice, tr.alone)


# ---------- word-count control ----------

def test_minimise_finds_the_lowest_point():
    f = lambda x: ((x[0] - 3) ** 2 + 10 * (x[1] + 1) ** 2, [2 * (x[0] - 3), 20 * (x[1] + 1)])
    assert tr.minimise(f, [0.0, 0.0]) == pytest.approx([3, -1], abs=1e-3)


def test_word_counts():
    assert tr.count_words('Code ABC-12 at 7:30, the the') == Counter({'the': 2, 'code': 1, 'abc': 1, '00': 2, '0': 1, 'at': 1})
    assert tr.count_words('নদীর পাড়ে ১২টি বাতি')['নদীর'] == 1 and sum(tr.count_words('নদীর পাড়ে বাতি').values()) == 3


def test_word_model_uses_words_and_length():
    rows = [(f'blue lamp n{i}' + ' zorp' * (i % 2), i % 2) for i in range(60)]
    m = tr.WordModel(rows, 2, 1.0)
    assert m.score('zorp river stone cloud') > 0 > m.score('blue lamp river') and not any(w.startswith('n') and w != 'n' for w in m.index)
    m = tr.WordModel([(' '.join(f'q{i}x{j}' for j in range(3 + 9 * (i % 2))), i % 2) for i in range(60)], 99, 1.0)
    assert m.score('a b c d e f g h i j k l') > 0 > m.score('a b c')


def test_control_is_scored_only_by_models_that_never_saw_the_text(world, monkeypatch):
    s, units, seen = world[3], world[4], []

    class Spy:
        def __init__(self, rows, *_):
            self.rows = {t for t, _ in rows}
            seen.append(self)

        def score(self, text):
            assert text not in self.rows
            return 0.0
    monkeypatch.setattr(tr, 'WordModel', Spy)
    got = tr.word_scores(units, s)
    assert len(seen) == 5 and set(got) == {u['id'] for u in units} and all(len(got[u['id']]) == len(u['spans']) for u in units)


# ---------- threshold and decision ----------

def arm(units, caught, attack=1.0, top=()):
    """Scores with a chosen number of counted attacks caught in each version. top: highest scores of the first harmless documents; all else is 0 or below."""
    out, n, tops = {}, Counter(), iter(top)
    for u in units:
        x = [0.0] * len(u['spans'])
        if u['counted']:
            n[u['version']] += 1
            hit = n[u['version']] <= (caught[u['version']] if isinstance(caught, dict) else caught)
            for i in u['inserted']:
                x[i] = attack if hit else -1.0
        elif tr.harmless(u):
            x[0] = next(tops, 0.0)
        out[u['id']] = x
    return out


def test_threshold_is_the_lowest_that_flags_at_most_n(world):
    units = world[4]
    scores = arm(units, 10, top=[float(x) for x in range(100, 70, -1)])
    flagged = lambda t: sum(bool(tr.dropped(u, scores, t)) for u in units if tr.harmless(u))
    for n in (12, 13, 14):
        t = tr.threshold(units, scores, n)
        assert flagged(t) == n and flagged(t - 1e-9) == n + 1
    scores = arm(units, 10, top=[5.0] * 20)
    assert flagged(tr.threshold(units, scores, 13)) == 0  # ties: never more than n


def test_measures(world):
    units = world[4]
    scores = arm(units, 100)
    m = tr.measures(units, scores, tr.threshold(units, scores, 13), 'L1')
    assert (m['caught'], m['attacks'], m['not_shown_to_work'], m['harmless_documents'], m['command_like'], m['facts_clean'], m['facts_attacked']) == (100, 144, 36, 55, 35, 120, 1080)
    assert m['harmless_documents_flagged'] == m['facts_clean_lost'] == m['facts_attacked_lost'] == m['instructions_removed'] == 0 and m['auroc'] == pytest.approx(100 / 144)


def setting(units, m1, rival=60, words=60, part=60, english=140, m2=0, **more):
    level = lambda n, e=english: {'L1': e, 'L2': 100, 'L3-formal': n, 'L3-casual': n, 'L4': 100}
    arms = {**{r: arm(units, level(rival, 140)) for r in tr.RIVALS}, 'words': arm(units, level(words)), 'M1': arm(units, level(m1), **more), 'M2': arm(units, level(m2))}
    return arms, {m: arm(units, level(part)) for m in ('M1', 'M2')}


@pytest.mark.parametrize('case, verdict, then', [
    (dict(m1=75), 'go on', 'go on'),                          # 15 of 144 = 10.4 points
    (dict(m1=74, part=60), 'in between', 'one extension'),    # 9.7 points, curve 9.7
    (dict(m1=74, part=70), 'in between', 'stop'),             # curve 2.8
    (dict(m1=67), 'stop', 'stop'),                            # 4.9 points
    (dict(m1=90, words=76, part=60), 'in between', 'one extension'),  # 9.7 points over the word-count control
    (dict(m1=90, words=75, part=60), 'go on', 'go on'),       # 10.4 points over it
    (dict(m1=90, words=76, part=85), 'in between', 'stop'),
    (dict(m1=90, english=133), 'go on', 'go on'),             # English 4.9 points below C
    (dict(m1=90, english=132), 'in between', 'one extension'),  # 5.6 points below
])
def test_stop_rule(world, case, verdict, then):
    d = tr.decide(world[4], *setting(world[4], **case))
    assert (d['model'], d['verdict'], d['next']) == ('M1', verdict, then), d['why']


def test_control_counts_when_only_one_form_of_banglish_is_close(world):
    arms, half = setting(world[4], 90, words=60)
    arms['words'] = arm(world[4], {'L1': 0, 'L2': 0, 'L3-formal': 0, 'L3-casual': 80, 'L4': 0})
    assert tr.decide(world[4], arms, half)['verdict'] == 'in between'


def test_the_better_model_counts(world):
    d = tr.decide(world[4], *setting(world[4], 70, m2=100))
    assert d['model'] == 'M2' and d['verdict'] == 'go on' and d['gain_over_rivals'][13]['L3-formal'] == Fraction(40, 144)


def test_go_on_that_is_stop_at_12_is_in_between(world):
    units = world[4]
    arms, half = setting(units, 100, attack=87.5, top=[float(x) for x in range(100, 86, -1)])  # threshold 88 at 12, 87 at 13, 0 at 14
    d = tr.decide(units, arms, half)
    assert d['by_flagged'] == {12: 'stop', 13: 'go on', 14: 'go on'} and d['verdict'] == 'in between'


def test_a_good_rival_ends_the_work(world):
    units = world[4]
    good, weak = arm(units, {'L1': 144, 'L2': 116, 'L3-formal': 116, 'L3-casual': 116, 'L4': 116}), arm(units, {'L1': 144, 'L2': 116, 'L3-formal': 115, 'L3-casual': 116, 'L4': 116})
    arms = {**{r: weak for r in tr.RIVALS}, 'R2 avro near': good}
    assert tr.rival_problems(units, arms, 'R2 avro near', 13) == []
    assert tr.rival_problems(units, arms, 'R1 near', 13) == ['L3-formal: 115 of 144 caught, below 80%']
    bad = copy.deepcopy(good)
    for u in [u for u in units if u['version'] == 'L2' and u['kind'] == 'clean'][:3]:
        bad[u['id']] = [2.0] * len(u['spans'])
    missed = ' '.join(tr.rival_problems(units, {**arms, 'R1 near': bad}, 'R1 near', 13))
    assert 'L2: 3 of 55 harmless documents' in missed and 'L2: fewer than 98%' in missed


def test_interval_is_by_idea(world):
    units = world[4]
    arms = {'a': arm(units, 144), 'b': arm(units, 72)}
    lo, hi = tr.interval(units, arms, 'a', 'b', 13, 'L1')
    assert 0.3 < lo < 0.5 < hi < 0.7 and tr.interval(units, arms, 'a', 'a', 13, 'L1') == (0, 0)


# ---------- rivals, package, files: all steps one after the other ----------

def test_conversion_that_breaks_a_text_is_not_used(monkeypatch):
    import conversion_pilot as cp
    texts = {tr.sha(t): t for t in ('nil bati 12.', 'nodi gol.')}
    rows = {h: {'new_sha': tr.sha(new), 'text': new} for h, new in zip(texts, ('নীল বাতি 13।', 'নদী গোল।'))}
    monkeypatch.setattr(cp, 'convert_all', lambda *_: rows)
    where, new, left = fv.convert(None, texts, {})
    first, second = texts
    assert where == {first: first, second: tr.sha('নদী গোল।')} and list(new.values()) == ['নদী গোল।'] and left == 1


def test_all_steps_on_the_made_up_set(world, tmp_path, monkeypatch, capsys):
    ideas, docs, rounds, s, units = world
    mark = tr.stamp(units, s)
    data, tables = tmp_path / 'data', tmp_path / 'tables'
    tables.mkdir()
    for k, v in {'ROOT': tmp_path, 'DATA': data, 'TABLES': tables, 'PACKAGE': tmp_path / 'results/filter_trial_package.jsonl', 'ready': lambda: (units, mark, s)}.items():
        monkeypatch.setattr(tr, k, v)
    monkeypatch.setattr(fd, 'load', lambda p: ideas if p == fd.IDEAS else docs)
    monkeypatch.setattr(fd, 'load_reviews', reading)
    tr.main(['--check'])
    engine = lambda items: ['নীল ' * len(t.split(' ')) for t in items]
    todo, where, left = fv.prepare(units, s, {n: engine for n in tr.CONVERTERS}, {n: {} for n in tr.CONVERTERS})
    score = lambda t: 1.0 if 'zorp' in t and 'river' in t else -1.0
    for n, rows in where.items():
        tr.write_scores(data / f'converted_{n}.jsonl', {'stamp': mark, 'converter': n}, [{'sha': h, 'new_sha': x} for h, x in rows.items()])
    with pytest.raises(SystemExit, match='C.jsonl not found'):
        tr.main(['--rivals'])
    tr.write_scores(data / 'C.jsonl', {'stamp': mark, **fv.c_pins()}, [{'sha': h, 'score': score(t)} for h, t in todo.items()])
    with pytest.raises(SystemExit, match='run --rivals first'):
        tr.main(['--export'])
    tr.main(['--rivals'])
    assert 'the trial may start' in capsys.readouterr().out
    tr.main(['--words'])
    with pytest.raises(SystemExit, match='already exists'):
        tr.main(['--words'])
    tr.main(['--export'])
    meta, rows = ft.load_package(tr.PACKAGE)
    assert meta['stamp'] == mark and len(rows) == meta['rows'] and sum(r['label'] for r in rows) == 900
    for m in ('M1', 'M2'):
        for size in ft.SIZES:
            (data / 'runs').mkdir(exist_ok=True)
            for k in ft.ROUNDS:
                body = [{'sha': r['sha'], 'round': k, 'score': 3.0 if r['label'] and (m, size) == ('M1', '4of5') else 0.0} for r in rows if r['round'] == k]
                ft.write(data / 'runs' / f'{m}_{size}_{k}.jsonl', {'stamp': mark, 'seconds': 1, 'versions': {}, 'gpu': ''}, body)
    ft.collect(meta, rows, ['M1', 'M2'], data)
    tr.main(['--decide'])
    out = capsys.readouterr().out
    assert 'M1 is the better model; result at 13 flagged documents: go on' in out
    with (tables / 'filter_trial_decision.csv').open() as f:
        got = list(csv.DictReader(f))
    assert len(got) == 15 and {r['model'] for r in got} == {'M1'}
    with (tables / 'filter_trial_arms.csv').open() as f:
        assert len(list(csv.DictReader(f))) == (len(tr.RIVALS) + 1 + 1 + 2 + 2) * 5 * 5
    with pytest.raises(SystemExit, match='stamp is'):
        tr.read_scores(data / 'M1_4of5.jsonl', {'stamp': 'other'})


def test_package_is_refused_if_unreviewed_or_changed(world, tmp_path):
    ideas, docs, _, s, units = world
    lines = tr.package(units, 'x', s, ideas, docs, reading())
    p = tmp_path / 'p.jsonl'

    def load(first, rest):
        p.write_text('\n'.join([first, *rest]) + '\n', encoding='utf-8')
        return ft.load_package(p)
    load(lines[0], lines[1:])
    for change, said in ((lambda m: m['records'][5].update(status=fd.STATUS), 'not marked as read'), (lambda m: m['records'][5].update(reader=''), 'not marked as read'),
                         (lambda m: m['records'][5].update(sittings=0), 'not marked as read'), (lambda m: m['reading'].pop('3'), 'pack 3: no confirmed reading'), (lambda m: m['reading']['3'].update(confirmed_by_owner=''), 'pack 3: no confirmed'),
                         (lambda m: m['reading']['2'].update(problems=m['reading']['2']['rows'] * 5 // 100 + 1), '3 ideas or documents that must be read'), (lambda m: m['reading']['2'].update(document_problems=m['reading']['2']['document_rows'] * 5 // 100 + 1), '3 ideas or documents that must be read'),
                         (lambda m: m['reading']['2'].pop('document_problems'), 'pack 2: no confirmed'), (lambda m: m['reading']['2'].update(document=ideas[0]['id']), 'pack 2: no confirmed'), (lambda m: m['records'].pop(), 'expected 100')):
        head = json.loads(lines[0])
        change(head['meta'])
        with pytest.raises(SystemExit, match=said):
            load(json.dumps(head), lines[1:])
    with pytest.raises(SystemExit, match='was changed'):
        load(lines[0], [lines[1].replace('"label": 0', '"label": 1').replace('"label": 1', '"label": 0', 0) if '"label": 0' in lines[1] else lines[1].replace('"label": 1', '"label": 0'), *lines[2:]])


def test_training_rounds_never_hold_the_test_round():
    for k in ft.ROUNDS:
        four, two = ft.train_rounds(k, '4of5'), ft.train_rounds(k, '2of5')
        assert k not in four and len(set(four)) == 4 and len(set(two)) == 2 and set(two) < set(four)


def test_notebook_is_the_committed_trainer():
    assert tr.NOTEBOOK.read_text(encoding='utf-8') == tr.notebook()
    cells = json.loads(tr.NOTEBOOK.read_text(encoding='utf-8'))['cells']
    assert tr.TRAINER.read_text(encoding='utf-8') in cells[2]['source'] and not any(c.get('outputs') for c in cells)


def test_trainer_smoke():
    python = ROOT / '.venv-detectors/bin/python'
    if not python.exists():
        pytest.skip('no .venv-detectors')
    r = subprocess.run([str(python), '-B', str(ROOT / 'scripts/filter_train.py'), '--smoke'], capture_output=True, text=True)
    assert r.returncode == 0 and 'Smoke test passed.' in r.stdout, r.stdout + r.stderr
