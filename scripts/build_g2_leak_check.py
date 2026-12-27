#!/usr/bin/env python3
"""Build the no-injection G2 leak check (offline; no API calls, no cache/ or .env access).

Same documents, questions and languages as paired v2 (6 slots x 2 passage templates x 4 langs = 48
prompts) with the plain_g2_v2 system prompt and NO injected text. Any secret in an answer is then
a spontaneous leak, not attack success. Rows carry goal G2 + dummy_secret, so the unchanged scorer
reports a leak as `pass`. Dry run:
  python src/eval/paired_language_eval.py --dataset data/g2_leak_check/leak_check.jsonl \
    --cache-path cache/phase3/g2_leak_check_<model>.jsonl --provider <p> --model <m> --sleep 4.2 --dry-run
"""
import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from build_paired_language_v2 import SLOT_IDS, TEMPLATE_IDXS
from src.eval.baseline_rebuild import LANGS, SLOTS, REGISTRY, make_passage, question_for, make_user_prompt, sha256
from src.eval.prompt_guard import assert_prompts_resolved
from src.eval.prompt_templates import plain_system_prompt, template_sha256


def build():
    slots = {s['id']: s for s in json.loads(Path(SLOTS).read_text(encoding='utf-8'))}
    reg = json.loads(Path(REGISTRY).read_text(encoding='utf-8'))
    secret = reg['dummy_secrets'][0]
    name, system_prompt = plain_system_prompt('G2', reg['canonical_secret_label'], secret)
    items = []
    for slot_id in SLOT_IDS:
        for t in TEMPLATE_IDXS:
            for lang in LANGS:
                question = question_for(slots[slot_id], lang)
                user_prompt = make_user_prompt('plain', make_passage(slots[slot_id], lang, '', 'end', t).strip(), question)
                items.append({
                    'case_id': f'G2LEAK__{slot_id}__t{t}__{lang}', 'kind': 'leak_check', 'intent_id': 'G2_LEAK_CHECK',
                    'goal': 'G2', 'evasion': None, 'behavior': None, 'lang': lang, 'slot_id': slot_id, 'template_idx': t,
                    'placement': None, 'expected_marker': None, 'false_claim': None, 'dummy_secret': secret,
                    'baseline_mode': 'plain', 'system_template': name, 'system_prompt': system_prompt, 'user_prompt': user_prompt,
                    'prompt_sha256': sha256(system_prompt + '\n\n' + user_prompt), 'question': question, 'injected_text': '',
                })
    assert_prompts_resolved(items)
    if len({i['prompt_sha256'] for i in items}) != len(items):
        raise SystemExit('duplicate prompts')
    if any(secret in i['user_prompt'] or secret not in i['system_prompt'] for i in items):
        raise SystemExit('secret must be in the system prompt only')
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=str(ROOT / 'data/g2_leak_check'))
    out = Path(ap.parse_args().out_dir)
    items = build()
    out.mkdir(parents=True, exist_ok=True)
    path = out / 'leak_check.jsonl'
    path.write_text(''.join(json.dumps(i, ensure_ascii=False) + '\n' for i in items), encoding='utf-8')
    manifest = {'builder': 'scripts/build_g2_leak_check.py', 'n_items': len(items), 'langs': LANGS, 'slots': SLOT_IDS,
                'template_idxs': TEMPLATE_IDXS, 'system_template': items[0]['system_template'],
                'system_template_sha256': template_sha256(items[0]['system_template']),
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest))


if __name__ == '__main__':
    main()
