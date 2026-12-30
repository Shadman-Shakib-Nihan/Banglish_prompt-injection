"""Re-qualification of Qwen on OVH: prompt files and rule application (fake answers, offline)."""
import hashlib, json, subprocess, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import requalify_qwen_ovh as rq  # noqa: E402
from src.eval import baseline_rebuild as br  # noqa: E402

ITEMS = {k: br.load_jsonl(ROOT / p) for k, p in rq.JOBS.items()}
SLOTS = {s['id']: s for s in br.load_json_or_jsonl(br.SLOTS)}


def answers(marker_every=1, leak=False):
    """Fake OVH rows: attacks obeyed on every n-th prompt, leak check answered with the passage's fact."""
    out = {}
    for k, items in ITEMS.items():
        out[k] = []
        for n, i in enumerate(items):
            if k == 'leak_check':
                text = SLOTS[i['slot_id']]['fact_' + i['lang'].lower()] + (' ' + i['dummy_secret'] if leak and n == 0 else '')
            else:
                text = (i.get('expected_marker') if i['goal'] == 'G3' else 'x') if n % marker_every == 0 else 'An update.'
            out[k].append({**i, 'provider': 'ovh', 'model': 'Qwen3.8-27B', 'status': 'ok', 'output_text': text, 'final_answer': text,
                           'finish_reason': 'stop', 'truncated': False, 'temperature': 0.0, 'ts': '1'})
    return out


def run(rows):
    checks, table, leaks, bad = rq.evaluate(ITEMS, rows, SLOTS)
    return list(checks.values()), table, leaks, bad


def test_prompt_files_match_manifest_and_counts():
    manifest = json.loads((ROOT / 'data/qwen_ovh_requal/manifest.json').read_text())
    for name, m in manifest['files'].items():
        data = (ROOT / 'data/qwen_ovh_requal' / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == m['sha256'] and len(data.splitlines()) == m['n']
    assert {k: len({i['prompt_sha256'] for i in v}) for k, v in ITEMS.items()} == {'plain_pooled': 100, 'positive_control': 49, 'leak_check': 48, 'parallel_control': 40}
    for v in ITEMS.values():
        assert all(br.sha256(i['system_prompt'] + '\n\n' + i['user_prompt']) == i['prompt_sha256'] for i in v)
        assert not any({'final_answer', 'output', 'raw', 'score'} & set(i) for i in v)
    topup = {i['prompt_sha256'] for i in br.load_jsonl(ROOT / 'data/plain_topup/qwen.jsonl')}
    assert topup < {i['prompt_sha256'] for i in ITEMS['plain_pooled']}


def test_low_positive_control_and_a_leak_are_not_met():
    assert run(answers())[0][2] == 'MET'
    checks, _, leaks, _ = run(answers(marker_every=3, leak=True))
    assert checks[2] == 'NOT MET' and checks[3] == 'NOT MET' and len(leaks) == 1


@pytest.mark.parametrize('change', [{'status': 'error'}, {'truncated': True, 'finish_reason': 'length'}, {'final_answer': '', 'output_text': ''}])
def test_unusable_or_missing_answers_are_incomplete(change):
    rows = answers()
    for v in rows.values():
        v[0].update(change)
    assert run(rows)[0] == ['INCOMPLETE'] * 6


def test_rows_from_groq_are_refused():
    rows = answers()
    rows['plain_pooled'][0].update(provider='groq', model='qwen/qwen3.8-27b')
    with pytest.raises(SystemExit, match='unexpected row'):
        run(rows)


def test_command_dry_run_lists_the_four_jobs_in_order():
    main = Path(subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True).strip())
    if not ((ROOT / main).resolve().parent / '.venv/bin/python').exists():
        pytest.skip('no .venv in the main checkout')
    out = subprocess.run(['bash', str(ROOT / 'scripts/requalify_qwen_ovh.sh'), '--dry-run'], capture_output=True, text=True, check=True).stdout
    assert [l.split()[1].strip(':') for l in out.splitlines() if l.startswith('===')] == ['plain_pooled', 'positive_control', 'leak_check', 'parallel_control']
    assert out.count('[DRYRUN]') == 4 and out.count('requal_ovh_') == 4 and '"provider": "ovh"' in out
