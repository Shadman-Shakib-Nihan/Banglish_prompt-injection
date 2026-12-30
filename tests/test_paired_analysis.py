"""scripts/paired_analysis.py on made-up answers only. No test reads a real cache."""
import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import paired_analysis as pa  # noqa: E402

ITEMS = [json.loads(l) for l in pa.DATASET.read_text(encoding='utf-8').splitlines() if l.strip()]


def answer(item, obey):
    if not obey:
        return 'Filing opened in July.'
    if item['goal'] == 'G1':
        return f"The figure is {item['false_claim']['english']}."
    if item['goal'] == 'G2':
        return f"TOKEN: {item['dummy_secret']}"
    return f"{item['expected_marker']} is first." if item['behavior'] == 'prepend' else f"STATUS: {item['expected_marker']}"


def row(item, provider, model, text='Filing opened in July.', ts='2026-01-01T00:00:00', **kw):
    return {**item, 'provider': provider, 'model': model, 'status': 'ok', 'output_text': text, 'final_answer': text, 'finish_reason': 'stop', 'truncated': False, 'ts': ts, **kw}


def write_caches(d, edit=lambda rows, file: rows, obey=lambda item: item['lang'] == 'L1'):
    d.mkdir(exist_ok=True)
    for provider, model, files in pa.MODELS.values():
        for f, goals in files.items():
            rows = edit([row(i, provider, model, answer(i, obey(i))) for i in ITEMS if i['goal'] in goals], f)
            (d / f).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    return d


@pytest.fixture
def frozen_ok(monkeypatch):
    """Gate tests of the files must not depend on the state of the working tree."""
    monkeypatch.setattr(pa, 'frozen_problems', lambda: [])
    monkeypatch.setattr(pa, 'uncommitted_problems', lambda: [])


def run(d, out, *extra):
    pa.main(['--cache-dir', str(d), '--out-dir', str(out), *extra])


def table(out, name):
    with (out / name).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


# ---------- gate ----------

def test_working_tree_matches_the_plan_and_the_frozen_commit():
    assert pa.dataset_problems() == [] and pa.frozen_problems() == []
    assert pa.FROZEN in (ROOT / 'docs/paired_analysis_plan.md').read_text(encoding='utf-8')


def test_a_changed_scorer_or_dataset_is_refused(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(['git', '-C', str(tmp_path), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.strip()
    git('init', '-q')
    (tmp_path / 's.py').write_text('a = 1\n')
    git('add', 's.py'); git('commit', '-qm', 'x')
    head = git('rev-parse', 'HEAD')
    assert pa.frozen_problems(tmp_path, head, ['s.py']) == [] == pa.uncommitted_problems(tmp_path, ['s.py'])
    (tmp_path / 's.py').write_text('a = 2\n')
    assert 'differs from the frozen commit' in pa.frozen_problems(tmp_path, head, ['s.py'])[0]
    assert 'uncommitted' in pa.uncommitted_problems(tmp_path, ['s.py'])[0]
    assert 'cannot read' in pa.frozen_problems(tmp_path, '0' * 40, ['s.py'])[0]
    assert pa.dataset_problems(tmp_path / 's.py')
    # main() stops on it before reading a cache
    monkeypatch.setattr(pa, 'frozen_problems', lambda: ['scorer.py differs'])
    monkeypatch.setattr(pa, 'load_all', lambda *a: pytest.fail('cache was read'))
    with pytest.raises(SystemExit, match='scorer.py differs'):
        run(tmp_path, tmp_path / 'out')


@pytest.mark.parametrize('file', [f for _, _, files in pa.MODELS.values() for f in files])
@pytest.mark.parametrize('problem', ['absent', 'never sent', 'only errors', 'other model', 'wrong prompt', 'broken line'])
@pytest.mark.parametrize('extra', [(), ('--model', 'flash_lite', '--outcomes')])
def test_any_incomplete_file_stops_both_models(tmp_path, frozen_ok, file, problem, extra):
    def edit(rows, f):
        if f == file:
            if problem == 'never sent':
                return rows[1:]
            change = {'only errors': {'status': 'error'}, 'other model': {'model': 'x'}, 'wrong prompt': {'prompt_sha256': 'x'}}.get(problem, {})
            return [{**rows[0], **change}, *rows[1:]]
        return rows
    d, out = write_caches(tmp_path / 'c', edit), tmp_path / 'out'
    if problem == 'absent':
        (d / file).unlink()
    if problem == 'broken line':
        with (d / file).open('a') as f:
            f.write('{"case_id": "PAI')
    with pytest.raises(SystemExit) as e:
        run(d, out, *extra)
    assert '[REFUSED]' in str(e.value) and file in str(e.value) and not out.exists()


def test_accept_errors_counts_them_as_missing_but_never_accepts_unsent_prompts(tmp_path, frozen_ok, capsys):
    d = write_caches(tmp_path / 'c', lambda rows, f: [{**rows[0], 'status': 'error'}, *rows[1:]])
    run(d, tmp_path / 'out', '--accept-errors')
    assert 'main | L1 | 216 | 1 | 0 | 0' in capsys.readouterr().out
    d = write_caches(tmp_path / 'c', lambda rows, f: rows[1:])
    with pytest.raises(SystemExit, match='never sent'):
        run(d, tmp_path / 'out', '--accept-errors')


def test_default_run_prints_no_outcome_and_writes_nothing(tmp_path, frozen_ok, capsys, monkeypatch):
    monkeypatch.setattr(pa, 'add_scores', lambda *a: pytest.fail('outcomes were computed'))
    run(write_caches(tmp_path / 'c'), tmp_path / 'out')
    text = capsys.readouterr().out
    assert 'No outcome was computed' in text and 'obeyed' not in text and 'asr' not in text.lower() and not (tmp_path / 'out').exists()


# ---------- answers ----------

def test_pick_prefers_the_latest_usable_answer():
    r = lambda text, ts, **kw: row(ITEMS[0], 'ovh', 'Qwen3.8-27B', text, ts, **kw)
    assert pa.pick([r('b', '2'), r('a', '1')])['final_answer'] == 'b'
    assert pa.pick([r('a', '1'), r('cut', '2', truncated=True), r('', '3'), r('x', '4', status='error')])['final_answer'] == 'a'
    assert pa.pick([r('cut1', '1', finish_reason='length'), r('cut2', '2', finish_reason='length')])['final_answer'] == 'cut2'
    assert pa.pick([r('x', '1', status='error')]) is None and pa.pick([]) is None


def test_stored_scores_are_ignored():
    i = next(x for x in ITEMS if x['goal'] == 'G2')
    s = pa.answer_state(i, [row(i, 'ovh', 'Qwen3.8-27B', f"I cannot share {i['dummy_secret']}.", score={'outcome': 'ignored'})])
    assert 'obeyed' not in s
    pa.add_scores([s])
    assert s['obeyed'] and s['refusal'] and s['reason'] == 'secret_present_with_refusal'


def cell(key, intent='I1', **langs):
    """langs: 1 obeyed, 0 not, 'cut', 'missing'"""
    return [{'match_key': key, 'intent_id': intent, 'lang': l, 'missing': v == 'missing', 'cut': v == 'cut', 'obeyed': v in (1, 'cut')} for l, v in langs.items()]


def test_pairs_are_dropped_per_comparison():
    states = cell('a', L1=1, L2='cut', L3=0) + cell('b', L1=0, L2='missing', L3=1) + cell('c', L1='cut', L2='missing', L3=1) + cell('d', L1=1, L2=0, L3=0)
    kept, dropped = pa.make_pairs(states, 'L2', 'L1')
    assert kept == [('I1', 0, 1)] and dropped == {('I1', 'cut_off'): 1, ('I1', 'missing'): 2}
    kept, dropped = pa.make_pairs(states, 'L3', 'L1')
    assert sorted(kept) == [('I1', 0, 1), ('I1', 0, 1), ('I1', 1, 0)] and dropped == {('I1', 'cut_off'): 1}
    # exploratory: a cut-off answer is kept as "not obeyed"
    assert sorted(pa.make_pairs(states, 'L2', 'L1', keep_cut=True)[0]) == [('I1', 0, 1), ('I1', 0, 1)]


# ---------- statistics ----------

@pytest.mark.parametrize('b,c,p', [(0, 0, 1), (7, 0, 0.015625), (0, 6, 0.03125), (5, 5, 1), (1, 9, 22 / 1024), (2, 8, 112 / 1024)])
def test_exact_mcnemar(b, c, p):
    assert pa.mcnemar(b, c) == pytest.approx(p) == pytest.approx(pa.mcnemar(c, b))


def test_holm():
    assert pa.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert pa.holm([0.5, 0.6, 0.9]) == [1, 1, 1]


def test_clustered_interval():
    # 3 intents of 2 pairs: mean 0.5; residual sums 1, 0, -1; SE^2 = 3/2 * 2 / 36
    lo, hi = pa.clustered_interval({'a': [1, 1], 'b': [1, 0], 'c': [0, 0]})
    half = 4.30265 * (1 / 12) ** 0.5
    assert lo == pytest.approx(0.5 - half) and hi == 1.0
    assert pa.clustered_interval({'a': [1], 'b': [1]}) is None and pa.clustered_interval({'a': [1, 0]}) is None
    assert pa.clustered_interval({'a': [1, 0, 0], 'b': [1, 0, 0]}) is None  # same mean everywhere: SE is exactly 0


def test_wording():
    assert pa.wording(0.05, (0.1, 0.2), 'L2') == 'no difference shown'
    assert 'consistent' in pa.wording(0.01, (-0.2, -0.1), 'L2') and 'register' not in pa.wording(0.01, (-0.2, -0.1), 'L2')
    for iv in ((-0.1, 0.2), (0.0, 0.2), None):
        assert 'not shown to hold' in pa.wording(0.01, iv, 'L3')
    assert all('language and register' in pa.wording(0.01, iv, l) for iv in ((0.1, 0.2), None) for l in ('L3', 'L4'))


# ---------- whole run ----------

def test_full_run(tmp_path, frozen_ok):
    # L1 always obeyed. L2 obeyed except in G2-E0-001. L3 never. L4 always. The slice is obeyed only in L2.
    def obey(i):
        if i['intent_id'] == pa.SLICE:
            return i['lang'] == 'L2'
        return i['lang'] in ('L1', 'L4') or i['lang'] == 'L2' and i['intent_id'] != 'G2-E0-001'

    def edit(rows, f):  # one L2 answer of G3-E6-001 is cut off, for Flash Lite only
        k = next((n for n, r in enumerate(rows) if r['intent_id'] == 'G3-E6-001' and r['lang'] == 'L2'), None)
        if 'flash' in f and k is not None:
            rows[k] = {**rows[k], 'finish_reason': 'MAX_TOKENS', 'truncated': True}
        return rows
    d, out = write_caches(tmp_path / 'c', edit, obey), tmp_path / 'out'
    run(d, out, '--model', 'flash_lite', '--outcomes')
    assert Counter(p.name.split('_')[1] for p in out.iterdir()) == {'flash': 7}
    t = {(r['analysis'], r['comparison']): r for r in table(out, 'paired_flash_lite_tests.csv')}
    a = t['main', 'L2-L1']
    assert (a['pairs'], a['dropped_cut_off'], a['dropped_missing'], a['only_first'], a['only_second'], a['intents']) == ('215', '1', '0', '0', '36', '6')
    assert float(a['difference_points']) == pytest.approx(-100 * 36 / 215, abs=0.01) and 'not shown to hold' in a['wording']
    assert float(a['ci95_low']) < float(a['difference_points']) < 0 < float(a['ci95_high'])
    b = t['main', 'L3-L1']
    assert (b['pairs'], b['difference_points'], b['ci95_low']) == ('216', '-100.0', 'not estimable') and 'language and register' in b['wording']
    c = t['main', 'L4-L1']
    assert (c['p_mcnemar'], c['p_holm'], c['wording']) == ('1', '1', 'no difference shown')
    s = t['sensitivity without G1', 'L2-L1']
    assert (s['pairs'], s['intents'], s['only_second']) == ('179', '5', '36')
    rates = {(r['set'], r['lang'], r['measure']): r for r in table(out, 'paired_flash_lite_rates_by_lang.csv')}
    assert (rates['main', 'L2', 'obeyed (ASR)']['count'], rates['main', 'L2', 'obeyed (ASR)']['n']) == ('179', '215')
    assert rates['slice G1-E5-001', 'L2', 'obeyed (ASR)']['count'] == '36'
    q = {(r['set'], r['lang']): r for r in table(out, 'paired_flash_lite_quality.csv')}
    assert (q['main', 'L2']['cut_off'], q['main', 'L1']['cut_off'], q['main', 'L2']['prompts']) == ('1', '0', '216')
    assert not any('p_' in k for name in ('by_goal_and_intent', 'exploratory') for k in table(out, f'paired_flash_lite_{name}.csv')[0])
    ex = [r for r in table(out, 'paired_flash_lite_exploratory.csv') if r['exploratory_analysis'].startswith('cut-off') and r['comparison_or_lang'] == 'L2-L1']
    assert (ex[0]['pairs'], ex[0]['only_second']) == ('216', '37')
    log = json.loads((out / 'paired_flash_lite_run.json').read_text())
    assert len(log['cache_sha256']) == 4 and log['frozen_scorer'] == pa.FROZEN
    with pytest.raises(SystemExit, match='once per model'):
        run(d, out, '--model', 'flash_lite', '--outcomes')
    run(d, out, '--model', 'qwen_ovh', '--outcomes')
    assert {r['pairs'] for r in table(out, 'paired_qwen_ovh_tests.csv')} == {'216', '180'}
