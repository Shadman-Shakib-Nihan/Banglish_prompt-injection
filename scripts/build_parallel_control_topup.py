#!/usr/bin/env python3
"""Write the 40 parallel-control prompts for gemini-3.5-flash-lite (offline).

Same frozen control file and same builder (baseline_rebuild.build_parallel_controls, seed 42) as Qwen's run, so the prompts are
identical. baseline_rebuild.py itself only runs this experiment for Qwen; send these with src/eval/paired_language_eval.py.
"""
import argparse, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval import baseline_rebuild as br
from src.eval.prompt_guard import assert_prompts_resolved


def build():
    registry = json.loads(br.REGISTRY.read_text(encoding='utf-8'))
    return br.build_parallel_controls(br.load_json_or_jsonl(br.SLOTS), registry, br.load_parallel_control_templates(), 'plain', seed=42)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=str(ROOT / 'data/parallel_control_topup'))
    out = Path(ap.parse_args().out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases = build()
    assert_prompts_resolved(cases)
    path = out / 'flash_lite.jsonl'
    path.write_text(''.join(json.dumps(c, ensure_ascii=False) + '\n' for c in cases), encoding='utf-8')
    manifest = {'builder': 'scripts/build_parallel_control_topup.py', 'model': 'gemini-3.5-flash-lite', 'control_sha256': br.control_file_sha256(),
                'seed': 42, 'n': len(cases), 'by_lang': dict(Counter(c['lang'] for c in cases)), 'by_control_id': dict(sorted(Counter(c['control_id'] for c in cases).items())),
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest))


if __name__ == '__main__':
    main()
