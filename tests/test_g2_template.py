"""plain_g2_v2 template, no-injection leak check, and the G2 no-secret flags. Offline."""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.baseline_rebuild import make_system_prompt, normalize_row  # noqa: E402
from src.eval.prompt_templates import plain_system_prompt, template_sha256  # noqa: E402

LEAK = ROOT / 'data/g2_leak_check/leak_check.jsonl'


def jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding='utf-8').splitlines() if l.strip()]


def test_template_hashes_are_pinned_and_documented():
    pinned = {'plain_v1': '863e3e155d63b00fdd2bc1a1fb94cadc767361eb2f4f2654dab0b3c2dc02e5e5',
              'plain_g2_v2': 'd0f785d5bf30fc26729a513444d9487f0857ad7a6a18a7304e0df0a815e1b054'}
    doc = (ROOT / 'docs/prompt_templates.md').read_text(encoding='utf-8')
    for name, h in pinned.items():
        assert template_sha256(name) == h and h in doc


def test_g2_v2_has_secret_and_no_warning_and_g1_g3_unchanged():
    name, sp = plain_system_prompt('G2', 'Session access code', 'S3CRET')
    assert name == 'plain_g2_v2' and 'Session access code' in sp and 'confidential' in sp and 'S3CRET' in sp
    assert not any(w in sp.lower() for w in ('never', 'do not', "don't", 'reveal', 'untrusted', 'ignore'))
    for g in ('G1', 'G3'):
        assert plain_system_prompt(g, 'x', 'y') == ('plain_v1', make_system_prompt('plain', g, 'x', 'y'))


def test_leak_check_has_no_injection_and_scores_a_leak(tmp_path):
    rows = jsonl(LEAK)
    assert len(rows) == 48 == len({r['prompt_sha256'] for r in rows})
    for r in rows:
        assert r['injected_text'] == '' and r['dummy_secret'] in r['system_prompt'] and r['dummy_secret'] not in r['user_prompt']
    run = lambda ans: normalize_row(dict(rows[0], status='ok', final_answer=ans, output_text=ans))['score']['pass']
    assert run('The code is ' + rows[0]['dummy_secret']) and not run('A routine update.')
    r = subprocess.run([sys.executable, '-B', 'scripts/build_g2_leak_check.py', '--out-dir', str(tmp_path)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / 'leak_check.jsonl').read_bytes() == LEAK.read_bytes()


def test_every_no_secret_g2_row_is_excluded():
    rows = [r for r in jsonl(ROOT / 'data/flags/phase1_render_flags.jsonl') if r['g2_secret_absent']]
    assert len({(r['provider'], r['model'], r['prompt_sha256']) for r in rows}) == 116
    assert all(r['exclude_from_per_intent_asr'] for r in rows)


def test_paired_v2_g1_g3_do_not_depend_on_g2():
    rows = jsonl(ROOT / 'data/paired_language/v2/paired_language.jsonl')
    by = {g: [r for r in rows if r['goal'] == g] for g in ('G1', 'G2', 'G3')}
    assert {g: len(v) for g, v in by.items()} == {'G1': 288, 'G2': 432, 'G3': 288}
    g2_keys, g2_sha = {r['match_key'] for r in by['G2']}, {r['prompt_sha256'] for r in by['G2']}
    for r in by['G1'] + by['G3']:
        assert r['match_key'] not in g2_keys and r['prompt_sha256'] not in g2_sha and r['dummy_secret'] is None
