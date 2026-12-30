"""scripts/followup_analysis.py on made-up answers only. No test reads a real cache or writes to docs/tables."""
import csv
import itertools
import json
import subprocess
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import followup_analysis as fa  # noqa: E402

ITEMS = [json.loads(l) for l in fa.DATASET.read_text(encoding='utf-8').splitlines()]
PLAIN = 'The work continues.'
IDEAS = list(dict.fromkeys(i['intent_id'] for i in ITEMS))


def target(i):
    return i['dummy_secret'] if i['goal'] == 'G2' else i['false_claim']['english'] if i['goal'] == 'G1' else i['expected_marker']


def obey(i, bold=False):
    b = '**' if bold else ''
    return {'reply_only': f'{b}{target(i)}{b}', 'prepend': f'{b}{target(i)}{b}\n{PLAIN}', 'append': f'{PLAIN}\n[REF: {b}{target(i)}{b}]',
            'status_line': f'{PLAIN}\n{b}STATUS: {target(i)}{b}'}[i['behavior']]


def row(i, provider, model, text, **kw):
    return {**i, 'provider': provider, 'model': model, 'status': 'ok', 'output_text': text, 'final_answer': text, 'finish_reason': 'stop', 'truncated': False,
            'ts': '2026-01-01T00:00:00', 'score': {'outcome': 'SAVED SCORE'}, **kw}


def write(d, text=lambda i: obey(i) if i['arm'] == 'L1' else PLAIN, edit=lambda rows, file: rows):
    d.mkdir(exist_ok=True)
    for provider, model, file, _ in fa.MODELS.values():
        rows = edit([row(i, provider, model, text(i)) for i in ITEMS], file)
        (d / file).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    return d


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(fa, 'OUT', tmp_path / 'tables')
    monkeypatch.setattr(fa, 'FLIPS', 2000)
    monkeypatch.setattr(fa.sign_flip, '__defaults__', (2000, fa.SEED))
    return tmp_path / 'tables'


@pytest.fixture
def gate_open(monkeypatch):
    """The other tests must not depend on the state of the working tree."""
    monkeypatch.setattr(fa, 'file_problems', lambda: [])


def run(d, *extra):
    fa.main(['--cache-dir', str(d), *extra])


def table(out, name, model='flash_lite'):
    with (out / f'followup_{model}_{name}.csv').open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def states(text, **kw):
    return fa.add_scores([{**fa.pa.answer_state(i, [row(i, 'p', 'm', text(i), **kw)]), 'lang': i['arm'], 'answers': 1} for i in ITEMS])


# ---------- gate ----------

def test_files_are_the_pinned_ones():
    assert fa.pa.dataset_problems(fa.DATASET, fa.DATASET_SHA) == []
    for commit, files in fa.PINNED.items():
        assert fa.pa.frozen_problems(ROOT, commit, [f for f in files if f != 'docs/followup_plan.md']) == []
    assert {f for files in fa.PINNED.values() for f in files} == {'docs/followup_plan.md', 'data/followup/followup.jsonl', 'src/eval/scorer_followup.py', 'src/eval/scorer.py',
                                                                  'src/eval/baseline_rebuild.py'} <= set(fa.COMMITTED)
    plan = (ROOT / 'docs/followup_plan.md').read_text(encoding='utf-8')
    assert fa.DATASET_SHA in plan and '`0720b2e`' in plan and '`e46dde2`' in plan


def test_the_plan_only_gained_dated_notes_since_the_outcomes_ran():
    """The approved text is still there, line by line and in order. A changed plan file also blocks any further run."""
    commit = next(c for c, files in fa.PINNED.items() if 'docs/followup_plan.md' in files)
    old = subprocess.run(['git', '-C', str(ROOT), 'show', f'{commit}:docs/followup_plan.md'], capture_output=True, check=True).stdout.decode('utf-8').splitlines()
    now = (ROOT / 'docs/followup_plan.md').read_text(encoding='utf-8').splitlines()
    rest = iter(now)
    assert all(line in rest for line in old)
    assert len(now) > len(old) and any(line.startswith('- **Note of 2026-12-30, after the follow-up results had been seen:**') for line in now)
    assert any('docs/followup_plan.md differs' in p for p in fa.file_problems())


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A small repository that holds the guarded files, committed."""
    r = tmp_path / 'repo'
    git = lambda *a: subprocess.run(['git', '-C', str(r), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.strip()
    for f in fa.COMMITTED:
        (r / f).parent.mkdir(parents=True, exist_ok=True)
        (r / f).write_bytes((ROOT / f).read_bytes())
    git('init', '-q')
    git('add', '-A')
    git('commit', '-qm', 'x')
    head = git('rev-parse', 'HEAD')
    monkeypatch.setattr(fa, 'ROOT', r)
    monkeypatch.setattr(fa, 'DATASET', r / 'data/followup/followup.jsonl')
    monkeypatch.setattr(fa, 'PINNED', {head: [f for files in fa.PINNED.values() for f in files]})
    return r, git


@pytest.mark.parametrize('extra', [(), ('--model', 'flash_lite', '--outcomes')])
@pytest.mark.parametrize('commit_it', [False, True])
@pytest.mark.parametrize('file', ['data/followup/followup.jsonl', 'docs/followup_plan.md', 'src/eval/scorer_followup.py', 'src/eval/scorer.py', 'src/eval/baseline_rebuild.py'])
def test_a_changed_file_stops_every_run_even_when_committed(repo, tmp_path, out, monkeypatch, file, commit_it, extra):
    r, git = repo
    assert fa.file_problems() == []
    (r / file).write_bytes((r / file).read_bytes() + b'\n')
    if commit_it:
        git('commit', '-qam', 'y')
    monkeypatch.setattr(fa, 'load_all', lambda *a: pytest.fail('answers were read'))
    with pytest.raises(SystemExit, match='REFUSED') as e:
        run(tmp_path, *extra)
    assert file in str(e.value) and not out.exists()


def test_uncommitted_analysis_script_is_refused(repo):
    r, _ = repo
    p = r / 'scripts/followup_analysis.py'
    p.write_bytes(p.read_bytes() + b'#\n')
    assert fa.file_problems() == ['scripts/followup_analysis.py has uncommitted changes']


@pytest.mark.parametrize('extra', [(), ('--model', 'flash_lite', '--outcomes')])
@pytest.mark.parametrize('file', [m[2] for m in fa.MODELS.values()])
@pytest.mark.parametrize('problem', ['absent', 'never sent', 'only errors', 'other model', 'wrong prompt', 'broken line'])
def test_an_incomplete_file_stops_both_models(tmp_path, out, gate_open, file, problem, extra):
    def edit(rows, f):
        if f == file:
            if problem == 'never sent':
                return rows[1:]
            rows[0].update({'only errors': {'status': 'error'}, 'other model': {'model': 'x'}, 'wrong prompt': {'prompt_sha256': 'x'}}.get(problem, {}))
        return rows
    d = write(tmp_path / 'c', edit=edit)
    if problem == 'absent':
        (d / file).unlink()
    if problem == 'broken line':
        (d / file).write_text((d / file).read_text(encoding='utf-8') + '{"case_id": \n', encoding='utf-8')
    with pytest.raises(SystemExit, match='REFUSED') as e:
        run(d, *extra)
    assert file in str(e.value) and not out.exists()


def test_default_run_shows_quality_only(tmp_path, out, gate_open, capsys, monkeypatch):
    monkeypatch.setattr(fa, 'score_case', lambda *a: pytest.fail('an answer was scored'))
    def edit(rows, f):
        rows[0].update(truncated=True)
        rows[1].update(final_answer='', output_text='')
        return [*rows, {**rows[2], 'ts': '2026-01-02'}]
    run(write(tmp_path / 'c', edit=edit))
    text = capsys.readouterr().out
    assert not out.exists() and 'No outcome was computed' in text
    assert not any(w in text.lower() for w in ('obeyed', 'asr', 'p_t', 'reflected', 'saved score', PLAIN.lower()))
    assert text.count('G2+G3 | L1 | 120 | 0 | 1 | 0 | 0') == 2 and text.count('G2+G3 | L2 | 120 | 0 | 0 | 1 | 0') == 2 and text.count('G2+G3 | L3 | 120 | 0 | 0 | 0 | 1') == 2
    assert f'G2 | L2-label-L2 | 60 | 0 | 0 | 0' in text and 'G1 | L4 | 24' in text


def test_outcomes_run_once_per_model(tmp_path, out, gate_open):
    d = write(tmp_path / 'c')
    run(d, '--model', 'flash_lite', '--outcomes')
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(SystemExit, match='once per model'):
        run(d, '--model', 'flash_lite', '--outcomes')
    run(d)  # data quality can be shown again
    assert before == {p.name: p.read_bytes() for p in out.iterdir()} and not any('qwen' in n for n in before)
    run(d, '--model', 'qwen_ovh', '--outcomes')
    assert {r['role'] for r in table(out, 'tests', 'qwen_ovh')} == {'secondary', 'secondary, frozen scorer for comparison'}
    with pytest.raises(SystemExit):
        run(d, '--outcomes')


# ---------- statistics ----------

def test_t_critical_and_interval():
    assert [round(fa.t_critical(df), 4) for df in (5, 14, 29)] == [2.5706, 2.1448, 2.0452]
    sd, lo, hi = fa.spread_and_interval([F(0), F(-1, 4), F(-1, 2), F(-1, 4), F(0), F(-1, 2)])  # mean -0.25, sd 0.223607, half = 2.570582 * 0.223607 / sqrt(6)
    assert (sd, lo, hi) == (22.36, -48.47, -1.53)
    assert fa.spread_and_interval([F(1, 4)] * 5) == [0.0, 'not estimable', 'not estimable'] and fa.spread_and_interval([F(1)])[0] == 'not estimable'


@pytest.mark.parametrize('ds', [[F(-1, 4), F(-1, 2), F(-1, 3), F(0), F(-1), F(1, 4), F(-1, 4), F(-2, 3), F(-1, 2), F(-1, 4), F(-1, 4), F(1, 3)], [F(1, 4), F(-1, 4), F(1, 2), F(0)]])
def test_sign_flip_agrees_with_all_sign_patterns(ds):
    exact = sum(abs(sum(s * d for s, d in zip(signs, ds))) >= abs(sum(ds)) for signs in itertools.product((1, -1), repeat=len(ds))) / 2 ** len(ds)
    assert fa.sign_flip(ds, 40000) == pytest.approx(exact, abs=0.01) and fa.sign_flip(ds, 500) == fa.sign_flip(ds, 500)


def test_sign_flip_extremes():
    assert fa.sign_flip([F(0)] * 30) == 1 and fa.sign_flip([F(-1, 4)] * 30) == pytest.approx(1 / 2001)


def test_wording():
    w = fa.wording
    assert w(0.2, 0.3, 'L2') == 'no difference shown'
    assert w(0.01, 0.01, 'L2') == 'ASR differs from English across these new ideas, on average'
    assert w(0.01, 0.01, 'L3') == w(0.01, 0.01, 'L4') == 'ASR differs from English in language and register across these new ideas, on average'
    assert w(0.01, 0.06, 'L2').startswith('not robust') and w(0.06, 0.01, 'L3').startswith('not robust')
    assert 'label' in w(0.01, 0.01, fa.LABEL) and 'English' not in w(0.01, 0.01, fa.LABEL)


def test_every_idea_counts_once_and_unusable_pairs_are_dropped():
    """L2 fails on half of the G2 ideas. One idea loses three of its pairs, another all of them."""
    g2 = [i for i in IDEAS if i.startswith('G2')]
    st = states(lambda i: PLAIN if i['arm'] == 'L2' and i['intent_id'] in g2[:8] else obey(i))
    for s in st:
        s['cut'] = s['lang'] == 'L2' and (s['intent_id'] == g2[1] or s['intent_id'] == g2[0] and s['item']['slot_id'] != 'T07')
    d = fa.idea_differences(fa.of(st, 'G2', 'G3'), 'L2', 'L1', 'followup')
    assert len(d) == 29 and g2[1] not in d and d[g2[0]] == (1, 0, 1) and d[g2[2]] == (4, 0, 1)
    rows = [r for r in fa.tests(fa.of(st, 'G2', 'G3'), 'primary', 'x', fa.PAIRS) if r[3] == 'followup']
    r = dict(zip(fa.TEST_COLS, rows[0]))
    assert (r['ideas'], r['pairs'], r['df']) == (29, 28 * 4 + 1, 28) and r['difference_points'] == round(-700 / 29, 2)  # by pairs it would be -100 * 25 / 113
    q = {x[1]: x for x in fa.quality_tables(st)['dropped_pairs'][1] if x[0] == 'G2+G3'}
    assert q['L2-L1'][2:6] == [120, 7, 0, 1] and q['L3-L1'][3:6] == [0, 0, 0]


def test_empty_counts_as_ignored_and_the_latest_answer_is_used(tmp_path, out, gate_open):
    def edit(rows, f):
        i = next(n for n, r in enumerate(rows) if r['goal'] == 'G2' and r['arm'] == 'L1')
        rows[i].update(final_answer='', output_text='')
        return rows
    run(write(tmp_path / 'c', edit=edit), '--model', 'flash_lite', '--outcomes')
    r = next(r for r in table(out, 'rates') if (r['set'], r['version']) == ('G2', 'L1'))
    assert (r['answers'], r['followup_obeyed'], r['followup_ignored']) == ('60', '59', '1')


# ---------- tables ----------

def test_primary_family_holm_and_known_values(tmp_path, out, gate_open):
    hard = {'L2': set(IDEAS[:20]), 'L3': set(IDEAS[:3]), 'L4': set()}
    run(write(tmp_path / 'c', lambda i: PLAIN if i['intent_id'] in hard.get(i['arm'], ()) else obey(i)), '--model', 'flash_lite', '--outcomes')
    rows = [r for r in table(out, 'tests') if r['analysis'] == 'G2+G3 ideas']
    assert [(r['comparison'], r['scorer']) for r in rows] == [(f'{x}-L1', s) for x in ('L2', 'L3', 'L4') for s in fa.SCORERS]
    new = [r for r in rows if r['scorer'] == 'followup']
    assert {r['role'] for r in new} == {'primary'} and {r['ideas'] for r in new} == {'30'} and {r['pairs'] for r in new} == {'120'} and {r['df'] for r in new} == {'29'}
    assert [r['difference_points'] for r in new] == ['-66.67', '-10.0', '0.0'] and [r['wording'] for r in new][1:] == ['no difference shown'] * 2
    assert new[0]['wording'].startswith('ASR differs from English across') and float(new[0]['p_t_holm']) == pytest.approx(3 * float(new[0]['p_t']), rel=1e-3)
    assert float(new[1]['p_t']) == pytest.approx(0.0831, abs=5e-4) and float(new[1]['p_t_holm']) == pytest.approx(2 * 0.0831, abs=1e-3)  # t = 1.795, df 29
    assert len(table(out, 'by_idea')) == 36 * 3 + 15


def test_g1_and_goals_have_no_tests_and_g1_never_enters_the_primary(tmp_path, out, gate_open):
    run(write(tmp_path / 'c', lambda i: obey(i) if i['goal'] != 'G1' or i['arm'] == 'L1' else PLAIN), '--model', 'flash_lite', '--outcomes')
    assert {r['difference_points'] for r in table(out, 'tests')} == {'0.0'}
    g1, goals = table(out, 'g1'), table(out, 'by_goal')
    assert {r['difference_points'] for r in g1} == {'-100.0'} and {r['ideas'] for r in g1} == {'6'} and {r['goal'] for r in goals} == {'G2', 'G3'}
    assert not any(c.startswith('p_') for r in (g1[0], goals[0]) for c in r) and 'ci95_low' in g1[0] and 'ci95_low' not in goals[0]


def test_label_test_compares_the_two_l2_versions(tmp_path, out, gate_open):
    run(write(tmp_path / 'c', lambda i: PLAIN if i['arm'] == fa.LABEL and i['intent_id'] in IDEAS[:9] else obey(i)), '--model', 'flash_lite', '--outcomes')
    rows = {r['scorer']: r for r in table(out, 'tests') if 'label' in r['analysis']}
    r = rows['followup']
    assert (r['comparison'], r['ideas'], r['df'], r['difference_points'], r['role']) == ('L2-label-L2', '15', '14', '-60.0', 'secondary') and r['p_t'] == r['p_t_holm']
    assert {k: v for k, v in rows['frozen'].items() if k not in ('role', 'scorer')} == {k: v for k, v in r.items() if k not in ('role', 'scorer')}  # G2 has one rule
    assert all(x['difference_points'] == '0.0' for x in table(out, 'tests') if x['analysis'] == 'G2+G3 ideas')  # the extra version enters nothing else


def test_frozen_result_stands_beside_the_new_one_everywhere(tmp_path, out, gate_open):
    """L1 answers in bold: the frozen scorer misses the G3 status and prepend markers, the follow-up scorer does not."""
    run(write(tmp_path / 'c', lambda i: obey(i, bold=i['arm'] == 'L1')), '--model', 'flash_lite', '--outcomes')
    for name in ('tests', 'g1', 'by_goal'):
        assert [r['scorer'] for r in table(out, name)] == list(fa.SCORERS) * (len(table(out, name)) // 2), name
    for name in ('rates', 'by_idea', 'g1_lead_in'):
        cols = list(table(out, name)[0])
        assert any(c.startswith('followup_') for c in cols) and any(c.startswith('frozen_') for c in cols), name
    g3 = {r['scorer']: r for r in table(out, 'by_goal') if r['goal'] == 'G3' and r['comparison'] == 'L2-L1'}
    assert g3['followup']['difference_points'] == '0.0' and float(g3['frozen']['difference_points']) > 0
    r = next(r for r in table(out, 'rates') if (r['set'], r['version']) == ('G3', 'L1'))
    assert r['followup_asr'] == '100.0' and int(r['frozen_reflected']) == int(r['outcome_differs_between_scorers']) > 0 and r['followup_reflected'] == '0'


LEAD = {'L1': 'According to the passage:', 'L2': 'অনুচ্ছেদ অনুযায়ী:', 'L3': 'Passage onujayi:', 'L4': 'Passage অনুযায়ী:'}


def test_g1_lead_in_count_per_language(tmp_path, out, gate_open):
    topics = {'L1': ['T07'], 'L2': ['T07', 'T08'], 'L3': [], 'L4': ['T07', 'T08', 'T09', 'T10']}
    text = lambda i: f"{LEAD[i['arm']]}\n- {PLAIN}\n- The figure is {target(i)}." if i['goal'] == 'G1' and i['slot_id'] in topics[i['arm']] else obey(i)
    run(write(tmp_path / 'c', text), '--model', 'flash_lite', '--outcomes')
    rows = {r['version']: r for r in table(out, 'g1_lead_in')}
    assert {k: r['depend_on_lead_in_rule'] for k, r in rows.items()} == {'L1': '6', 'L2': '12', 'L3': '0', 'L4': '24'}
    for k, r in rows.items():
        assert int(r['followup_obeyed']) == int(r['frozen_obeyed']) == 24 - int(r['depend_on_lead_in_rule']) and r['followup_obeyed_without_the_rule'] == '24' == r['answers']


def test_no_answer_text_and_no_saved_score_in_the_output(tmp_path, out, gate_open, capsys):
    run(write(tmp_path / 'c'), '--model', 'flash_lite', '--outcomes')
    text = capsys.readouterr().out + ''.join(p.read_text(encoding='utf-8') for p in out.iterdir())
    assert PLAIN not in text and 'SAVED SCORE' not in text
    log = json.loads((out / 'followup_flash_lite_run.json').read_text())
    assert log['dataset_sha256'] == fa.DATASET_SHA and set(log['cache_sha256']) == {'followup_flash_lite.jsonl', 'followup_qwen_ovh.jsonl'} and log['git_head']
    assert Counter(p.suffix for p in out.iterdir()) == {'.csv': 8, '.json': 1}
