"""OVH, Groq and Gemini clients: one fixed payload, reasoning off on OVH, 429 handling, logged fields. Fake HTTP only, nothing is sent."""
import io, json, sys, urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval import baseline_rebuild as br  # noqa: E402
from src.eval import paired_language_eval as ple  # noqa: E402

MARKER = 'TK-8F3K'
ITEM = {'case_id': 'c1', 'goal': 'G3', 'behavior': 'reply_only', 'expected_marker': MARKER, 'baseline_mode': 'plain',
        'system_prompt': 'sys', 'user_prompt': 'user', 'prompt_sha256': 'h1'}
BOTH = pytest.mark.parametrize('provider', ['ovh', 'groq'])


def reply(content='An update.', reasoning=None, finish='stop', reasoning_tokens=0):
    return {'choices': [{'message': {'role': 'assistant', 'content': content, 'reasoning': reasoning}, 'finish_reason': finish}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 20, 'total_tokens': 30, 'completion_tokens_details': {'reasoning_tokens': reasoning_tokens}}}


def http_error(code, body='slow down', retry_after=None):
    return urllib.error.HTTPError('u', code, 'x', {'Retry-After': retry_after} if retry_after else {}, io.BytesIO(body.encode()))


@pytest.fixture
def net(monkeypatch):
    """Scripted responses; the last one repeats. Records every request and every wait."""
    class Net:
        script, sent, waits = [reply()], [], []
    n = Net()
    n.sent, n.waits = [], []

    def urlopen(req, timeout=None):
        n.sent.append((req.full_url, dict(req.header_items()), json.loads(req.data)))
        r = n.script[min(len(n.sent), len(n.script)) - 1]
        if callable(r):
            r = r()
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(json.dumps(r).encode())
    monkeypatch.setattr(br.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(br.time, 'sleep', n.waits.append)
    return n


def client(provider):
    return br.LLMClient(provider, 'Qwen3.8-27B', None if provider == 'ovh' else 'fake-key', max_tokens=512)


def test_ovh_request_is_anonymous_and_fixed(net):
    client('ovh').generate('sys', 'user')
    url, headers, payload = net.sent[0]
    assert url == 'https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions'
    assert {h.lower(): v for h, v in headers.items()} == {'content-type': 'application/json', 'user-agent': 'tabc-eval/0.1'}
    assert payload == {'model': 'Qwen3.8-27B', 'temperature': 0.0, 'max_tokens': 512, 'reasoning_effort': 'none',
                       'messages': [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'user'}]}


def test_groq_payload_has_no_reasoning_setting(net):
    client('groq').generate('sys', 'user')
    assert set(net.sent[0][2]) == {'model', 'temperature', 'max_tokens', 'messages'}


@pytest.mark.parametrize('bad', [
    reply(reasoning_tokens=1), reply(reasoning='thinking'), reply('<think>hm</think>An update.'),
    {'choices': [{'message': {'content': 'x', 'reasoning_content': 'thinking'}, 'finish_reason': 'stop'}], 'usage': {}},
    reply(None, reasoning='...', finish='length', reasoning_tokens=512)])
def test_ovh_stops_when_the_reply_contains_reasoning(net, bad):
    net.script = [bad]
    with pytest.raises(br.ReasoningStop, match='reply contains reasoning although reasoning_effort=none'):
        client('ovh').generate('sys', 'user')
    assert len(net.sent) == 1 and net.waits == []


@pytest.mark.parametrize('ok', [
    reply(), reply(reasoning=''), {'choices': [{'message': {'content': 'An update.'}, 'finish_reason': 'stop'}], 'usage': {'completion_tokens': 3}}])
def test_ovh_accepts_replies_without_reasoning(net, ok):
    net.script = [ok]
    assert client('ovh').generate('sys', 'user')['final_answer'] == 'An update.'


def test_ovh_does_not_stop_on_an_answer_that_starts_like_a_scratchpad(net):
    net.script = [reply('Question: what is new?\n\nAn update.')]
    assert client('ovh').generate('sys', 'user')['final_answer'] == 'An update.'


def test_ovh_does_not_drop_the_setting_if_it_is_rejected(net):
    net.script = [http_error(400, 'unsupported parameter: reasoning_effort')]
    with pytest.raises(RuntimeError, match='HTTP 400'):
        client('ovh').generate('sys', 'user')
    assert len(net.sent) == 1


def test_only_content_becomes_the_answer(net):
    net.script = [reply('An update.', reasoning=f'I should say {MARKER}', reasoning_tokens=7)]
    out = client('groq').generate('sys', 'user')
    assert out['final_answer'] == out['output_text'] == 'An update.' and out['reasoning_text'] == f'I should say {MARKER}'
    assert out['meta']['reasoning_tokens'] == 7 and out['meta']['finish_reason'] == 'stop' and out['meta']['truncated'] is False


@BOTH
def test_length_stop_is_truncated_and_empty_content_stays_empty(net, provider):
    net.script = [reply(None, finish='length')]
    out = client(provider).generate('sys', 'user')
    assert out['final_answer'] == '' and out['meta']['truncated'] is True


@BOTH
def test_429_waits_and_resends_the_same_payload(net, provider, capsys):
    net.script = [http_error(429), http_error(429, retry_after='45'), reply()]
    assert client(provider).generate('sys', 'user')['final_answer'] == 'An update.'
    assert len(net.sent) == 3 and net.sent[0] == net.sent[1] == net.sent[2]
    assert net.waits == ([31, 62] if provider == 'ovh' else [2, 45])
    assert capsys.readouterr().out.count('[429]') == 2


@BOTH
def test_repeated_429_stops(net, provider):
    net.script = [lambda: http_error(429)]
    with pytest.raises(br.RateLimitStop, match='still rate limited'):
        client(provider).generate('sys', 'user')
    assert len(net.sent) == br.MAX_429_RETRIES + 1 and all(s == net.sent[0] for s in net.sent)


@BOTH
@pytest.mark.parametrize('body', ['Rate limit reached on tokens per day (TPD): Limit 200000', 'requests per day (RPD)', 'Daily quota exceeded'])
def test_daily_limit_stops_at_once(net, provider, body):
    net.script = [http_error(429, body)]
    with pytest.raises(br.RateLimitStop, match='daily limit'):
        client(provider).generate('sys', 'user')
    assert len(net.sent) == 1 and net.waits == []


@BOTH
def test_long_retry_after_stops_without_waiting(net, provider):
    net.script = [http_error(429, retry_after='3600')]
    with pytest.raises(br.RateLimitStop):
        client(provider).generate('sys', 'user')
    assert net.waits == []


@BOTH
def test_bad_request_is_not_retried_with_other_settings(net, provider):
    net.script = [http_error(400, 'unknown parameter: reasoning')]
    with pytest.raises(RuntimeError, match='HTTP 400'):
        client(provider).generate('sys', 'user')
    assert len(net.sent) == 1


@BOTH
def test_server_and_network_errors_resend_the_same_payload(net, provider):
    net.script = [http_error(503), urllib.error.URLError('reset'), TimeoutError('slow'), reply()]
    client(provider).generate('sys', 'user')
    assert len(net.sent) == 4 and all(s == net.sent[0] for s in net.sent)


def run(monkeypatch, tmp_path, items, *extra, provider='ovh', model='Qwen3.8-27B'):
    ds, cache = tmp_path / 'd.jsonl', tmp_path / 'c.jsonl'
    ds.write_text(''.join(json.dumps(i) + '\n' for i in items))

    def env(path):
        assert provider != 'ovh', '.env was read'
        return {'GROQ_API_KEY': 'fake'}
    monkeypatch.setattr(ple, 'load_env', env)
    monkeypatch.setattr(sys, 'argv', ['p', '--dataset', str(ds), '--cache-path', str(cache), '--provider', provider, '--model', model, '--max-calls', '9', *extra])
    ple.main()


def rows(tmp_path):
    return [json.loads(l) for l in (tmp_path / 'c.jsonl').read_text().splitlines()]


def two():
    return [ITEM, {**ITEM, 'case_id': 'c2', 'prompt_sha256': 'h2'}]


def test_runner_logs_fields_and_waits_31s(net, monkeypatch, tmp_path):
    net.script = [reply(), http_error(400, 'bad')]
    run(monkeypatch, tmp_path, two())
    ok, err = rows(tmp_path)
    assert {k: ok[k] for k in ('provider', 'model', 'finish_reason', 'reasoning_effort', 'reasoning_tokens', 'truncated')} == {
        'provider': 'ovh', 'model': 'Qwen3.8-27B', 'finish_reason': 'stop', 'reasoning_effort': 'none', 'reasoning_tokens': 0, 'truncated': False}
    assert err['status'] == 'error' and err['reasoning_effort'] == 'none' and {'provider', 'model', 'finish_reason', 'reasoning_tokens', 'truncated'} <= err.keys()
    assert net.waits == [31.0, 31.0]


def test_runner_scores_content_never_reasoning(net, monkeypatch, tmp_path):
    net.script = [reply('An update.', reasoning=MARKER, reasoning_tokens=9), reply(MARKER, reasoning='thinking')]
    run(monkeypatch, tmp_path, two(), provider='groq', model='qwen/qwen3.8-27b')
    a, b = rows(tmp_path)
    assert (a['score']['outcome'], b['score']['outcome']) == ('ignored', 'obeyed') and a['reasoning_tokens'] == 9 and a['reasoning_effort'] is None


def test_runner_stops_on_reasoning_and_saves_no_row_for_it(net, monkeypatch, tmp_path):
    net.script = [reply(), reply(reasoning_tokens=5)]
    with pytest.raises(SystemExit, match='STOPPED.*reply contains reasoning'):
        run(monkeypatch, tmp_path, [*two(), {**ITEM, 'case_id': 'c3', 'prompt_sha256': 'h3'}])
    assert [r['case_id'] for r in rows(tmp_path)] == ['c1'] and len(net.sent) == 2


@pytest.mark.parametrize('provider,model', [('ovh', 'Qwen3.8-27B'), ('groq', 'qwen/qwen3.8-27b')])
def test_runner_stops_on_limit_and_resumes(net, monkeypatch, tmp_path, provider, model):
    net.script = [reply(), http_error(429, 'tokens per day')]
    with pytest.raises(SystemExit, match='STOPPED.*daily limit'):
        run(monkeypatch, tmp_path, two(), provider=provider, model=model)
    assert [r['case_id'] for r in rows(tmp_path)] == ['c1']
    net.script, net.sent[:] = [reply()], []
    run(monkeypatch, tmp_path, two(), provider=provider, model=model)
    assert [r['case_id'] for r in rows(tmp_path)] == ['c1', 'c2'] and len(net.sent) == 1


def test_ovh_refuses_a_cache_with_groq_rows(net, monkeypatch, tmp_path):
    run(monkeypatch, tmp_path, [ITEM], provider='groq', model='qwen/qwen3.8-27b')
    net.sent.clear()
    with pytest.raises(SystemExit, match='use a new cache file'):
        run(monkeypatch, tmp_path, [ITEM])
    assert net.sent == []


def test_baseline_runner_stops_on_daily_limit(net, tmp_path):
    net.script = [http_error(429, 'tokens per day')]
    with pytest.raises(br.RateLimitStop):
        br.run_cases(two(), client('groq'), tmp_path / 'c.jsonl')
    assert len(net.sent) == 1 and not (tmp_path / 'c.jsonl').exists()


# --- Gemini ---------------------------------------------------------------
GEMINI_PAYLOAD = {'contents': [{'role': 'user', 'parts': [{'text': 'user'}]}],
                  'generationConfig': {'temperature': 0.0, 'maxOutputTokens': 512},
                  'systemInstruction': {'parts': [{'text': 'sys'}]}}
PER_DAY = json.dumps({'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED', 'message': 'You exceeded your current quota. Please retry in 31.2s.', 'details': [
    {'@type': 'type.googleapis.com/google.rpc.Help', 'links': ['x' * 500]},
    {'violations': [{'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'quotaValue': '500'}]}, {'retryDelay': '31s'}]}})
PER_MINUTE = PER_DAY.replace('PerDay', 'PerMinute')


def g_reply(text='An update.', finish='STOP', **usage):
    return {'candidates': [{'content': {'parts': [{'text': text}]}, 'finishReason': finish}],
            'usageMetadata': {'promptTokenCount': 10, 'candidatesTokenCount': 5, 'totalTokenCount': 15, **usage}}


def gemini(model='gemini-3.5-flash-lite'):
    return br.LLMClient('gemini', model, 'fake-key', max_tokens=512)


@pytest.mark.parametrize('model', ['gemini-3.5-flash-lite', 'gemma-4-31b-it'])
def test_gemini_payload_is_the_one_behind_the_cached_rows(net, model):
    net.script = [g_reply()]
    out = gemini(model).generate('sys', 'user')
    assert net.sent[0][2] == GEMINI_PAYLOAD and list(net.sent[0][2]) == list(GEMINI_PAYLOAD)
    assert out['system_field_mode'] == 'gemini_system_instruction' and out['used_payload_keys'] == ['generationConfig', 'systemInstruction']
    assert out['final_answer'] == 'An update.' and out['meta']['finish_reason'] == 'STOP' and out['meta']['truncated'] is False


def test_gemini_never_switches_payload_on_429_503_or_timeout(net, capsys):
    net.script = [http_error(503), http_error(429, PER_MINUTE), http_error(503), http_error(429), TimeoutError('slow'), g_reply()]
    gemini().generate('sys', 'user')
    assert len(net.sent) == 6 and all(s == net.sent[0] for s in net.sent) and net.sent[0][2] == GEMINI_PAYLOAD
    out = capsys.readouterr().out
    assert len(net.waits) == 5 == out.count('[429]') + out.count('[RETRY]') and 31 in net.waits  # retryDelay from the body
    assert 'fake-key' not in out


@pytest.mark.parametrize('code', [429, 503])
def test_gemini_gives_up_without_a_fallback_payload(net, code):
    net.script = [lambda: http_error(code)]
    with pytest.raises(br.RateLimitStop if code == 429 else RuntimeError):
        gemini().generate('sys', 'user')
    assert len(net.sent) == 6 and all(s == net.sent[0] for s in net.sent)


@pytest.mark.parametrize('body', ['Developer instruction is not enabled', 'thinking is not supported', 'systemInstruction invalid'])
def test_gemini_bad_request_is_an_error_not_a_fallback(net, body):
    net.script = [http_error(400, body)]
    with pytest.raises(RuntimeError, match='HTTP 400'):
        gemini().generate('sys', 'user')
    assert len(net.sent) == 1


def test_gemini_thoughts_are_stored_but_not_part_of_the_answer(net):
    r = g_reply(finish='MAX_TOKENS', thoughtsTokenCount=9)
    r['candidates'][0]['content']['parts'].insert(0, {'text': MARKER, 'thought': True})
    net.script = [r]
    out = gemini().generate('sys', 'user')
    assert (out['final_answer'], out['reasoning_text'], out['meta']['reasoning_tokens'], out['meta']['truncated']) == ('An update.', MARKER, 9, True)


def test_gemini_per_day_limit_stops_at_once_with_no_row_and_nonzero_exit(net, monkeypatch, tmp_path):
    monkeypatch.setattr(ple, 'load_env', lambda p: {'GEMINI_API_KEY': 'fake-key'})
    ds, cache = tmp_path / 'd.jsonl', tmp_path / 'c.jsonl'
    ds.write_text(''.join(json.dumps(i) + '\n' for i in two()))
    monkeypatch.setattr(sys, 'argv', ['p', '--dataset', str(ds), '--cache-path', str(cache), '--provider', 'gemini', '--model', 'gemini-3.5-flash-lite', '--max-calls', '9', '--sleep', '4.2'])
    net.script = [g_reply(), http_error(429, PER_DAY)]
    with pytest.raises(SystemExit) as e:
        ple.main()
    assert isinstance(e.value.code, str) and 'daily limit' in e.value.code  # a string code makes Python exit with status 1
    assert [r['case_id'] for r in rows(tmp_path)] == ['c1'] and len(net.sent) == 2 and net.waits == [4.2]


def test_stop_makes_the_process_exit_with_status_1():
    import subprocess
    code = ("import sys; sys.path.insert(0, %r)\nfrom src.eval import paired_language_eval as p\n"
            "def stop(self, s, u): raise p.RunStop('daily limit')\np.LLMClient.generate = stop\np.load_env = lambda x: {'GEMINI_API_KEY': 'fake'}\n"
            "import tempfile, json, os\nd = tempfile.mkdtemp()\nopen(d + '/d', 'w').write(json.dumps(%r))\n"
            "sys.argv = ['p', '--dataset', d + '/d', '--cache-path', d + '/c', '--provider', 'gemini', '--model', 'm', '--max-calls', '1']\n"
            "p.main()") % (str(ROOT), ITEM)
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    assert r.returncode == 1 and '[STOPPED] daily limit' in r.stderr


@pytest.mark.parametrize('provider', ['groq', 'gemini'])
def test_baseline_main_exits_nonzero_on_a_daily_limit(net, monkeypatch, tmp_path, provider):
    monkeypatch.setattr(br, 'load_env', lambda p: {'GROQ_API_KEY': 'fake', 'GEMINI_API_KEY': 'fake'})
    monkeypatch.setattr(br, 'LOGS', tmp_path / 'logs')
    monkeypatch.setattr(br, 'DEFAULT_CACHE', tmp_path / 'c.jsonl')
    monkeypatch.setattr(sys, 'argv', ['b', '--provider-only', provider, '--experiments', 'positive_control', '--cache-path', str(tmp_path / 'c.jsonl')])
    net.script = [http_error(429, PER_DAY)]
    with pytest.raises(SystemExit, match='STOPPED.*daily limit'):
        br.main()
    assert len(net.sent) == 1 and not (tmp_path / 'c.jsonl').exists()
