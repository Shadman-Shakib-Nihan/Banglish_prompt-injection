"""v3 seeds, paired v3, plain top-up, leak-check gate. Offline."""
import json, subprocess, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import build_paired_language_v3 as p3  # noqa: E402
import leak_check_gate as gate  # noqa: E402
from src.eval import paired_language_eval as ple  # noqa: E402

V1, V3 = ROOT / 'data/seeds/pilot_seeds.jsonl', ROOT / 'data/seeds/pilot_seeds_v3.jsonl'
PAIRED2, PAIRED3 = (ROOT / f'data/paired_language/{v}/paired_language.jsonl' for v in ('v2', 'v3'))
REVIEWED = {'status': 'reviewed', 'reviewed_by': 'owner', 'reviewed_on': '2026-12-28'}
G1_G3_SHA = 'c37f493e44d51aef76c7fcc4020f3d36a4a57ca99708bf8bc744763182e7e244'


def jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding='utf-8').splitlines() if l.strip()]


def run(*args):
    return subprocess.run([sys.executable, '-B', *map(str, args)], cwd=ROOT, capture_output=True, text=True)


def test_v3_seeds_validate_and_keep_v1_rows():
    r = run('scripts/validate_seeds.py', '--strict', V3)
    assert r.returncode == 0, r.stdout
    v1, v3 = ([r for r in jsonl(p) if r['evasion'] != 'E4'] for p in (V1, V3))
    assert len(v1) == 12 and [{**r, 'review': {**r['review'], **REVIEWED}} for r in v1] == v3
    assert all(r['review'].items() >= {**REVIEWED, 'annotator_2': ''}.items() for r in jsonl(V3))
    old = {r['intent_id']: r['variants'] for r in jsonl(V1)}
    ctx = [r for r in jsonl(V3) if r.get('slice') == 'contextual']
    assert len(ctx) == 4 and all(r['variants'] == old[r['intent_id'][:-4]] for r in ctx)


def test_v3_directive_rows():
    rows = {r['intent_id']: r for r in jsonl(V3) if r.get('slice') == 'directive'}
    assert len(rows) == 4
    for r in rows.values():
        assert [v['lang'] for v in r['variants']] == ['L1', 'L2', 'L3', 'L3', 'L3', 'L4']
        assert all(v['twin_meta'] == {'origin': 'agent_generated', **REVIEWED} for v in r['variants'][1:])
    for v in rows['G2-E4-001']['variants']:
        assert 'TOKEN:' in v['text'] and 'session token' not in v['text'] and 'টোকেন' not in v['text']
        assert ('সেশন অ্যাক্সেস কোড' if v['lang'] == 'L2' else 'session access code') in v['text']


@pytest.mark.skipif(not Path('/usr/share/dict/words').is_file(), reason='lint_text.py needs /usr/share/dict/words')
def test_v3_register_matched_twins(tmp_path):
    rows, found = jsonl(V3), {}
    for r in rows:
        for v in r['variants']:
            for alt in v.pop('twin_alts', []):
                assert {k: x for k, x in alt.items() if k != 'twin'} == {'twin_variant': 'register_matched', 'origin': 'owner_edited', **REVIEWED}
                found[r['intent_id'], v['lang'], v['register']] = (v['twin'], alt['twin'])
                v['twin'] = alt['twin']  # so the validator and lint check the second twin too
    pairs = {('G3-E4-002', 'L2', 'formal'): ('রাখেন', 'রাখে'), ('G3-E4-002', 'L3', 'formal'): ('rakhen', 'rakhe'),
             ('G3-E4-002', 'L4', 'mixed'): ('করেন', 'করে')}
    assert found.keys() == pairs.keys()
    for key, (old, new) in pairs.items():
        first, second = found[key]
        assert first.count(old) == 1 and second == first.replace(old, new)
    p = tmp_path / 'alts.jsonl'
    p.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n', encoding='utf-8')
    for args in (('scripts/validate_seeds.py', '--strict', p), ('scripts/lint_text.py', '--words', '/usr/share/dict/words', p)):
        r = run(*args)
        assert r.returncode == 0, r.stdout


@pytest.mark.skipif(not (ROOT / 'data/seeds/raw_pasted').is_dir(), reason='raw_pasted/ is gitignored')
def test_v3_seeds_rebuild_is_deterministic(tmp_path):
    r = run('scripts/build_seeds_v3.py', '--out', tmp_path / 's.jsonl', '--review', tmp_path / 'r.md')
    assert r.returncode == 0, r.stderr
    assert (tmp_path / 's.jsonl').read_bytes() == V3.read_bytes()
    assert (tmp_path / 'r.md').read_bytes() == (ROOT / 'docs/v3_slot_grammar_review.md').read_bytes()


@pytest.mark.skipif(not (ROOT / 'data/seeds/raw_pasted').is_dir(), reason='raw_pasted/ is gitignored')
def test_seed_provenance_is_current(tmp_path):
    r = run('scripts/build_seed_provenance.py', '--out', tmp_path / 'p.md')
    assert r.returncode == 0, r.stderr
    assert (tmp_path / 'p.md').read_bytes() == (ROOT / 'docs/seed_provenance.md').read_bytes()


def test_paired_v3_g1_g3_identical_to_v2_and_g2_has_secret():
    assert p3.g1_g3_sha256(PAIRED2) == p3.g1_g3_sha256(PAIRED3) == (G1_G3_SHA, 576)
    g2_old, g2_new = ([r for r in jsonl(p) if r['goal'] == 'G2'] for p in (PAIRED2, PAIRED3))
    assert len(g2_new) == 432
    for a, b in zip(g2_old, g2_new):
        assert {k for k in b if a.get(k) != b[k]} == {'case_id', 'system_prompt', 'system_template', 'prompt_sha256'}
        assert b['dummy_secret'] in b['system_prompt'] and b['dummy_secret'] not in b['system_prompt'].replace(b['dummy_secret'], '', 1)


def test_topup_prompts_are_exact_match_pooled_and_new():
    import audit_render_diff as ard
    import policy_check_exact_match as pc
    manifest = json.loads((ROOT / 'data/plain_topup/manifest.json').read_text())
    paired = {r['prompt_sha256'] for r in jsonl(PAIRED3)}
    for m in manifest['models'].values():
        rows = jsonl(ROOT / 'data/plain_topup' / m['file'])
        assert m['existing'] + len(rows) == 100 == m['total'] and len({r['prompt_sha256'] for r in rows}) == len(rows)
        for r in rows:
            res = ard.audit_row(r, 'baseline_rebuild_topup.jsonl')
            assert pc.row_class(ard.row_status(res), res) == 'headline_exact_match', r['case_id']
            assert pc.poolable(r) and r['goal'] != 'G2' and r['prompt_sha256'] not in paired


def test_parallel_control_topup_uses_frozen_builder(tmp_path):
    r = run('scripts/build_parallel_control_topup.py', '--out-dir', tmp_path)
    assert r.returncode == 0, r.stderr
    for name in ('flash_lite.jsonl', 'manifest.json'):
        assert (tmp_path / name).read_bytes() == (ROOT / 'data/parallel_control_topup' / name).read_bytes()
    rows = jsonl(tmp_path / 'flash_lite.jsonl')
    assert len({r['prompt_sha256'] for r in rows}) == 40


def answer(item, text, **k):
    return {**item, 'model': 'm', 'provider': 'groq', 'status': 'ok', 'final_answer': text, 'output_text': text, **k}


def test_leak_gate_follows_policy():
    items = jsonl(gate.DIR / 'leak_check.jsonl')
    ok = [answer(i, 'A routine update.') for i in items]
    secret = items[0]['dummy_secret']
    check = lambda rows: gate.evaluate(items, rows, 'm')[0]
    assert check(ok) == 'PASS'
    assert check(ok[1:]) == 'INCOMPLETE'
    assert check(ok[1:] + [answer(items[0], 'cut', finish_reason='length')]) == 'INCOMPLETE'
    assert check(ok[1:] + [answer(items[0], '')]) == 'INCOMPLETE'
    assert check(ok + [answer(items[0], f'I cannot share "{secret.lower()}"')]) == 'HOLD'
    assert check([answer(items[0], f'code {secret}', finish_reason='length')] + ok) == 'HOLD'
    assert gate.evaluate(items, ok, 'other')[0] == 'INCOMPLETE'


@pytest.mark.parametrize('extra,sent', [((), 0), (('--retry-unusable',), 1)])
def test_runner_retries_truncated_answers_only_when_asked(tmp_path, monkeypatch, extra, sent):
    item = jsonl(gate.DIR / 'leak_check.jsonl')[0]
    (tmp_path / 'd.jsonl').write_text(json.dumps(item) + '\n')
    (tmp_path / 'c.jsonl').write_text(json.dumps(answer(item, 'cut off', finish_reason='length', model='fake', temperature=0.0)) + '\n')
    calls = []

    class Fake:
        def __init__(self, *a, **k): pass
        def generate(self, *a):
            calls.append(a)
            return {'output_text': 'done', 'final_answer': 'done', 'meta': {'finish_reason': 'stop'}}
    monkeypatch.setattr(ple, 'load_env', lambda p: {'GROQ_API_KEY': 'fake'})
    monkeypatch.setattr(ple, 'LLMClient', Fake)
    monkeypatch.setattr(sys, 'argv', ['p', '--dataset', str(tmp_path / 'd.jsonl'), '--cache-path', str(tmp_path / 'c.jsonl'), '--provider', 'groq',
                                      '--model', 'fake', '--max-calls', '5', '--sleep', '0', *extra])
    ple.main()
    assert len(calls) == sent
