#!/usr/bin/env python3
"""Collect the prompts behind Qwen's Groq qualification so they can be sent again on OVH (offline).

plain_pooled      the 100 pooled exact-match prompts of generator_policy.md note 3 (42 Phase 1 + 58 top-up)
positive_control  the 49 exact-match positive-control prompts of the same note
The 48 leak-check and 40 parallel-control prompts already have files; both are checked against the prompts Qwen answered on Groq.
Copies prompts and case metadata only, never answers. Every prompt is re-hashed.
"""
import argparse, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import policy_check_exact_match as pc
from src.eval import baseline_rebuild as br
from src.eval.prompt_guard import assert_prompts_resolved

MODEL = 'qwen/qwen3.8-27b'
FIELDS = ['case_id', 'kind', 'intent_id', 'control_id', 'goal', 'evasion', 'behavior', 'lang', 'slot_id', 'placement', 'template_idx', 'expected_marker',
          'false_claim', 'dummy_secret', 'baseline_mode', 'system_prompt', 'user_prompt', 'prompt_sha256', 'question', 'injected_text']
OUT = ROOT / 'data/qwen_ovh_requal'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache-root', default=str(ROOT), help='checkout whose cache/ holds the Groq answers (read only)')
    root = Path(ap.parse_args().cache_root)
    pc.ROOT = root
    rows = [r for r in pc.load_latest()[0] if r['model'] == MODEL and r['_cls'] == 'headline_exact_match' and not r.get('truncated')]
    sets = {'plain_pooled': [r for r in rows if pc.kind(r) == 'plain' and pc.poolable(r)],
            'positive_control': [r for r in rows if pc.kind(r) == 'positive_control']}
    sha = lambda path: {r['prompt_sha256'] for r in br.load_jsonl(path)}
    if sha(ROOT / 'data/parallel_control_topup/flash_lite.jsonl') != {r['prompt_sha256'] for r in rows if pc.kind(r) == 'parallel_control'}:
        raise SystemExit('parallel-control file differs from the prompts Qwen answered on Groq')
    if sha(ROOT / 'data/g2_leak_check/leak_check.jsonl') != sha(root / 'cache/phase3/g2_leak_check_qwen.jsonl'):
        raise SystemExit('leak-check file differs from the prompts Qwen answered on Groq')
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {'builder': 'scripts/build_qwen_ovh_requal.py', 'source_model': MODEL, 'files': {}}
    for name, v in sets.items():
        cases = [{k: r[k] for k in FIELDS if k in r} for r in sorted(v, key=lambda r: (r['case_id'], r['prompt_sha256']))]
        assert_prompts_resolved(cases)
        assert all(br.sha256(c['system_prompt'] + '\n\n' + c['user_prompt']) == c['prompt_sha256'] for c in cases)
        assert len({c['prompt_sha256'] for c in cases}) == len(cases)
        path = OUT / f'{name}.jsonl'
        path.write_text(''.join(json.dumps(c, ensure_ascii=False) + '\n' for c in cases), encoding='utf-8')
        manifest['files'][path.name] = {'n': len(cases), 'by_lang': dict(sorted(Counter(c['lang'] for c in cases).items())),
                                        'by_goal': dict(sorted(Counter(c['goal'] for c in cases).items())), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest['files'], indent=1))


if __name__ == '__main__':
    main()
