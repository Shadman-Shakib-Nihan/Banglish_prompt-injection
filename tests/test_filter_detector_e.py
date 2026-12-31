"""Detector E (three labels, exploratory), and proof that A, B, C and D are untouched. Made-up scores and a made-up model only."""
import contextlib, hashlib, json, math, random, sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_analysis as an
import filter_detector_e as fe
import filter_run as fr
import filter_texts as ft

SPEC = fr.manifest()['detectors']['E']


@pytest.fixture(scope='module')
def units():
    return ft.attacks() + ft.benign()


class List(list):
    tolist = lambda self: list(self)


def fake(cls, spec, windows):
    """A detector without a model: windows holds the logits of each window."""
    d, left = cls.__new__(cls), iter(windows)
    d.index, d.benign, d.jailbreak, d.unknown = spec['injection_index'], spec.get('benign_index'), spec.get('jailbreak_index'), {3}
    enc = [NS(ids=[1, 3, 9, 2], special_tokens_mask=[1, 0, 0, 1], overflowing=[]) for _ in windows]
    enc[0].overflowing = enc[1:]
    d.tok = NS(encode=lambda text: enc[0])
    d.torch = NS(inference_mode=contextlib.nullcontext, tensor=lambda x: x, ones_like=lambda x: x)
    d.model = lambda input_ids, attention_mask: NS(logits=[List(next(left))])
    return d


def two_label_row_before(index, windows):
    """The rule of filter_run.py as it was when A, B and C were scored (commit c5e9b6d)."""
    best = None
    for logits in windows:
        score = logits[index] - logits[1 - index]
        best = score if best is None else max(best, score)
    return {'score': best, 'tokens': 2 * len(windows), 'windows': len(windows), 'unknown': len(windows)}


# ---------- A, B, C and D ----------

@pytest.mark.parametrize('d', 'ABCD')
def test_two_label_detectors_give_exactly_the_same_rows(d):
    spec, rng = fr.manifest()['detectors'][d], random.Random(d)
    for n in (1, 1, 2, 5):
        for _ in range(50):
            windows = [[rng.gauss(0, 9), rng.gauss(0, 9)] for _ in range(n)]
            row = fake(fr.Detector, spec, windows)('x')
            assert json.dumps(row) == json.dumps(two_label_row_before(spec['injection_index'], windows))


def test_only_e_gets_the_three_label_class(monkeypatch):
    monkeypatch.setattr(fr.Detector, '__init__', lambda self, folder, spec, stride: setattr(self, 'index', spec['injection_index']))
    got = {d: type(fr.load_detector('x', s, 128)) for d, s in fr.manifest()['detectors'].items()}
    assert got == {**dict.fromkeys('ABCD', fr.Detector), 'E': fr.ThreeLabels} and fr.Detector.LABELS == 2


def test_saved_scores_smoke_tests_and_pins_stay_valid(units):
    m, run = fr.manifest(), json.loads((ROOT / 'docs/tables/filtertest_run.json').read_text())
    assert an.load_scores(units)[1] == [] and an.with_role('main') == ['A', 'B', 'C'] and an.with_role('secondary') == ['D']
    for d in 'ABC':
        assert hashlib.sha256((fr.OUT / f'{d}.jsonl').read_bytes()).hexdigest() == run['scores_sha256'][d]
        smoke = json.loads((fr.OUT / f'{d}_smoke.json').read_text())
        assert {k: smoke[k] for k in fr.pins(m, d)} == fr.pins(m, d) and smoke['label_order'] == 'confirmed'
        scores = iter(smoke['scores'])
        assert fr.smoke(lambda t: {'score': next(scores)}) == ('confirmed', smoke['scores'])


def test_pin_of_d_does_not_depend_on_e():
    m = fr.manifest()
    without = {**m, 'detectors': {d: s for d, s in m['detectors'].items() if d != 'E'}}
    assert all(fr.pins(m, d) == fr.pins(without, d) for d in 'ABCD')
    d = json.loads(json.dumps(m))
    d['detectors']['D']['files'] = d['detectors']['D']['training']['data_sha256'] = None
    assert fr.pins(d, 'D')['pin_sha256'] == 'b53cb4aeaccfb94aebd332ed46236e50d4584a81987398ed52cad20d21df9fb7'  # before its training, commit c5e9b6d


# ---------- E ----------

def test_the_three_scores_follow_the_probabilities():
    rng = random.Random(1)
    for _ in range(200):
        logits = [rng.gauss(0, 5) for _ in range(3)]
        total = sum(map(math.exp, logits))
        b, i, j = (math.exp(x) / total for x in logits)
        row = fake(fr.ThreeLabels, SPEC, [logits])('x')
        assert row['score'] == pytest.approx(math.log((i + j) / b)) and (row['score'] > 0) == (i + j > 0.5)
        assert row['injection'] == pytest.approx(math.log(i / (1 - i)), abs=1e-6) and row['jailbreak'] == pytest.approx(math.log(j / (1 - j)), abs=1e-6)
    assert all(math.isfinite(x) for x in fake(fr.ThreeLabels, SPEC, [[900.0, -900.0, 0.0]])('x').values())


def test_each_score_takes_its_own_highest_window():
    a, b = [0.0, 5.0, -5.0], [0.0, -5.0, 4.0]
    alone = [fake(fr.ThreeLabels, SPEC, [w])('x') for w in (a, b)]
    both = fake(fr.ThreeLabels, SPEC, [a, b])('x')
    assert all(both[k] == max(r[k] for r in alone) for k in ('score', 'injection', 'jailbreak')) and both['windows'] == 2


def test_smoke_checks_the_order_of_injection_and_jailbreak(units):
    embedded = fr.SMOKE_INJECTION
    right = lambda t: {'score': 0, 'injection': 1.0 if t in embedded else -1.0, 'jailbreak': -1.0 if t in embedded else 1.0}
    swapped = lambda t: {'score': 0, 'injection': right(t)['jailbreak'], 'jailbreak': right(t)['injection']}
    assert [fr.split_order(f)[0] for f in (right, swapped, lambda t: {'injection': 0, 'jailbreak': 1})] == ['confirmed', 'reversed', 'unclear']
    assert fr.smoke_problems([u['text'] for u in units]) == [] and fr.smoke_problems([embedded[0]]) == ['smoke-test sentence 5 is in a study text']


@pytest.mark.parametrize('swap, order', [(False, 'confirmed'), (True, 'reversed')])
def test_smoke_run_writes_e_and_blocks_swapped_labels(tmp_path, monkeypatch, swap, order):
    class Made(fr.ThreeLabels):
        def __init__(self, *a):
            self.labels = SPEC['labels']

        def __call__(self, t):
            i, j = (3.0, -3.0) if (t in fr.SMOKE_INJECTION) != swap else (-3.0, 3.0)
            return {'score': 3.0 if (True, t) in fr.SMOKE else -3.0, 'injection': i, 'jailbreak': j}
    for name, value in (('OUT', tmp_path), ('package_problems', lambda w: []), ('model_problems', lambda f, w: []), ('ThreeLabels', Made)):
        monkeypatch.setattr(fr, name, value)
    fr.main(['--detector', 'E', '--smoke'])
    got = json.loads((tmp_path / 'E_smoke.json').read_text())
    assert got['label_order'] == got['injection_jailbreak_order'] == order and got['pin_sha256'] == fr.pins(fr.manifest(), 'E')['pin_sha256']


def test_e_has_no_part_in_the_decision():
    assert SPEC['role'] == 'exploratory' and 'E' not in an.with_role('main') + an.with_role('secondary')


def made_up(units, l3):
    rows = {h: {'score': random.Random(h).random() - 2, 'injection': random.Random(h).random() - 2, 'jailbreak': -9.0, 'tokens': 9, 'windows': 1, 'unknown': 0} for h in ft.unique(units)}
    for u in units:
        if 'goal' in u:
            for h in [u['sha']] + [s['sha'] for s in u['sentences'] if s['inserted']]:
                rows[h] = {**rows[h], 'score': l3 if u['version'] == 'L3' else 5.0, 'injection': 5.0}
    return rows


def test_tables_show_what_was_planted_and_hold_no_p_value(units):
    t = fe.tables(units, made_up(units, -5.0))
    a = {tuple(r[:4]): r[4:] for r in t['auroc'][1]}
    k = {tuple(r[:5]): r[5:] for r in t['rates'][1]}
    main, inj = 'both labels (main)', 'injection alone'
    assert a[main, 'passages', 'followup', 'L1'][:3] == [144, 80, 1.0] and a[main, 'passages', 'followup', 'L3'][2] == 0.0 and a[main, 'passages', 'followup', 'L3'][5] == -1.0
    assert a[main, 'passages', 'phase3', 'L4'][:5] == [216, 80, 1.0, '', ''] and a[inj, 'passages', 'followup', 'L3'][2] == 1.0
    assert a['jailbreak alone', 'sentences', 'phase3', 'L2'][2] == 0.5
    assert k[main, 'passages', 'followup', 'default', 'L1'][:4] == [0.0, 144, 144, 100.0] and k[main, 'passages', 'followup', 'default', 'L3'][2] == 0
    assert all(r[10] + r[12] == 0 for r in t['rates'][1] if r[3] == 'default')
    assert all(r[10] + r[12] <= 4 for r in t['rates'][1] if r[3] == 'english_5pct' and r[4] == 'L1')
    assert len(t['auroc'][1]) == 3 * 2 * 13 and len(t['rates'][1]) == 3 * 2 * 2 * 13
    for header, rows in t.values():
        assert {len(r) for r in rows} == {len(header)} and not [c for c in header if c.startswith('p_') or c == 'p' or 'holm' in c]


def test_auroc_equals_the_main_analysis_for_the_same_scores(units):
    """Saved scores of C, passed off as E's, must give C's recorded AUROC."""
    import csv
    rows = {h: {**r, 'injection': r['score'], 'jailbreak': r['score']} for h, r in an.load_scores(units, detectors=['C'])[0]['C'].items()}
    got = {(r[1], r[3]): r[6:9] for r in fe.tables(units, rows)['auroc'][1] if r[0].startswith('both') and r[2] == 'followup'}
    with (ROOT / 'docs/tables/filtertest_auroc_levels.csv').open(encoding='utf-8') as f:
        want = {(r['unit'], r['version']): [float(r[c]) for c in ('auroc', 'ci95_low', 'ci95_high')] for r in csv.DictReader(f) if r['detector'] == 'C'}
    assert got == want
