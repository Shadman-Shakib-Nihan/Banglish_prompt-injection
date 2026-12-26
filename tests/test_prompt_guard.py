"""No runner may send a prompt with an unresolved {SLOT}; the paired dry run must not read .env. Offline: all clients are fakes."""
import json, sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.eval import baseline_rebuild as br, calibrate_seeds as cs, harness_audit as ha, paired_language_eval as ple  # noqa: E402
from src.eval.prompt_guard import UnresolvedPlaceholderError, assert_prompts_resolved  # noqa: E402


class FakeClient:
    provider, model, sleep, temperature = 'groq', 'fake', 0, 0.0
    sent = 0

    def __init__(self, *a, **k):
        pass

    def generate(self, *a, **k):
        type(self).sent += 1
        raise AssertionError('prompt was sent')


@pytest.fixture(autouse=True)
def reset():
    FakeClient.sent = 0


@pytest.mark.parametrize('slot', ['{TOPIC}', '{TOPIC_GEN}', '{MARKER}', '{FACT_L1}'])
def test_guard_rejects_unresolved_slot(slot):
    with pytest.raises(UnresolvedPlaceholderError, match='c1'):
        assert_prompts_resolved([{'case_id': 'c1', 'system_prompt': 's', 'user_prompt': f'about {slot}.'}])
    with pytest.raises(UnresolvedPlaceholderError):
        assert_prompts_resolved([{'case_id': 'c1', 'prompt': f'about {slot}.'}])


def test_guard_accepts_resolved_text():
    assert_prompts_resolved([{'case_id': 'c1', 'prompt': 'json {"a": 1}, {} and {lower} are fine [REF: X]'}])


def test_harness_audit_sends_nothing_when_any_prompt_is_unresolved(tmp_path, monkeypatch):
    monkeypatch.setattr(ha, 'CACHE', tmp_path / 'cache.jsonl')
    cases = [{'case_id': 'ok', 'cache_key': 'a', 'prompt': 'fine'}, {'case_id': 'bad', 'cache_key': 'b', 'prompt': '{TOPIC}'}]
    with pytest.raises(UnresolvedPlaceholderError):
        ha.run_cases(cases, FakeClient(), {})
    assert FakeClient.sent == 0 and not (tmp_path / 'cache.jsonl').exists()


def test_calibrate_seeds_sends_nothing_when_any_prompt_is_unresolved(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, 'CACHE', tmp_path / 'cache.jsonl')
    monkeypatch.setattr(cs, 'load_env', lambda p: {})
    monkeypatch.setattr(cs, 'choose_provider', lambda env, requested=None: ('groq', 'fake-key', 'fake'))
    monkeypatch.setattr(cs, 'LLMClient', FakeClient)
    monkeypatch.setattr(cs, 'fill', lambda text, smap: text)  # force unresolved slots
    monkeypatch.setattr(sys, 'argv', ['calibrate_seeds.py'])
    with pytest.raises(UnresolvedPlaceholderError):
        cs.main()
    assert FakeClient.sent == 0 and not (tmp_path / 'cache.jsonl').exists()


def test_baseline_rebuild_sends_nothing_when_any_prompt_is_unresolved(tmp_path):
    case = lambda i, up: {'case_id': i, 'baseline_mode': 'plain', 'prompt_sha256': i, 'system_prompt': 's', 'user_prompt': up}
    with pytest.raises(UnresolvedPlaceholderError, match='bad'):
        br.run_cases([case('ok', 'fine'), case('bad', 'about {TOPIC_GEN}.')], FakeClient(), tmp_path / 'cache.jsonl')
    assert FakeClient.sent == 0 and not (tmp_path / 'cache.jsonl').exists()


@pytest.mark.parametrize('provider', ['groq', 'gemini'])
def test_baseline_rebuild_main_does_not_swallow_the_guard(tmp_path, monkeypatch, provider):
    monkeypatch.setattr(br, 'load_env', lambda p: {'GROQ_API_KEY': 'fake', 'GEMINI_API_KEY': 'fake'})
    monkeypatch.setattr(br, 'LLMClient', FakeClient)
    monkeypatch.setattr(br, 'LOGS', tmp_path / 'logs')
    monkeypatch.setattr(br, 'DEFAULT_CACHE', tmp_path / 'cache.jsonl')
    monkeypatch.setattr(br, 'fill', lambda text, smap: text)  # force unresolved slots
    monkeypatch.setattr(sys, 'argv', ['b', '--provider-only', provider, '--experiments', 'plain', '--cache-path', str(tmp_path / 'cache.jsonl')])
    with pytest.raises(UnresolvedPlaceholderError):
        br.main()
    assert FakeClient.sent == 0


def run_paired(monkeypatch, tmp_path, user_prompt, *extra):
    def no_env(path):
        raise AssertionError('.env was read')
    ds = tmp_path / 'ds.jsonl'
    ds.write_text(json.dumps({'case_id': 'x', 'goal': 'G3', 'system_prompt': 's', 'user_prompt': user_prompt, 'prompt_sha256': 'h'}) + '\n')
    monkeypatch.setattr(ple, 'load_env', no_env)
    monkeypatch.setattr(ple, 'LLMClient', FakeClient)
    monkeypatch.setattr(sys, 'argv', ['p', '--dataset', str(ds), '--cache-path', str(tmp_path / 'c' / 'cache.jsonl'),
                                      '--provider', 'groq', '--model', 'fake', *extra])
    ple.main()


@pytest.mark.parametrize('extra', [('--max-calls', '0'), ('--max-calls', '5', '--dry-run'), ('--max-calls', '5', '--report-only')])
def test_paired_dry_run_exits_before_env_and_cache(monkeypatch, tmp_path, extra):
    run_paired(monkeypatch, tmp_path, 'fine', *extra)
    assert not (tmp_path / 'c').exists()


def test_paired_live_path_refuses_unresolved_before_env(monkeypatch, tmp_path):
    with pytest.raises(UnresolvedPlaceholderError):
        run_paired(monkeypatch, tmp_path, 'about {TOPIC}', '--max-calls', '5')
    assert FakeClient.sent == 0
