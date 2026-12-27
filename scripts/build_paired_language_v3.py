#!/usr/bin/env python3
"""Build paired-language v3 (offline): v2 with its G2 rows re-rendered under plain_g2_v2.

Rows are rebuilt from the seed file with the v2 builder. G1/G3 lines must equal the lines on disk in
v2 byte for byte (same order, same SHA-256) or the build stops. In G2 rows only the system prompt,
its hash and the case id change; `system_template` is added.
"""
import argparse, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import build_paired_language_v2 as v2
from src.eval.baseline_rebuild import REGISTRY, SEEDS, sha256
from src.eval.prompt_guard import assert_prompts_resolved
from src.eval.prompt_templates import plain_system_prompt, template_sha256

V2 = ROOT / 'data/paired_language/v2/paired_language.jsonl'


def g1_g3_sha256(path):
    """SHA-256 over the raw bytes of the G1 and G3 lines, in file order."""
    lines = [l for l in Path(path).read_bytes().splitlines(keepends=True) if json.loads(l)['goal'] in ('G1', 'G3')]
    return hashlib.sha256(b''.join(lines)).hexdigest(), len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', default=str(SEEDS))
    ap.add_argument('--out-dir', default=str(ROOT / 'data/paired_language/v3'))
    args = ap.parse_args()
    items, bcs = v2.build(args.seeds, 42)
    label = json.loads(REGISTRY.read_text(encoding='utf-8'))['canonical_secret_label']
    for it in items:
        if it['goal'] == 'G2':
            it['system_template'], it['system_prompt'] = plain_system_prompt('G2', label, it['dummy_secret'])
            it['prompt_sha256'] = sha256(it['system_prompt'] + '\n\n' + it['user_prompt'])
            it['case_id'] = it['case_id'].replace('PAIR2__', 'PAIR3__')
    cells, issues = v2.validate(items, bcs)
    if issues:
        raise SystemExit(f'lint issues: {len(issues)}')
    assert_prompts_resolved(items)
    if any(i['goal'] == 'G2' and (i['dummy_secret'] not in i['system_prompt'] or i['dummy_secret'] in i['user_prompt']) for i in items):
        raise SystemExit('G2: secret must be in the system prompt only')
    data = ''.join(json.dumps(i, ensure_ascii=False) + '\n' for i in items).encode('utf-8')
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / 'paired_language.jsonl'
    path.write_bytes(data)
    new, old = g1_g3_sha256(path), g1_g3_sha256(V2)
    if new != old:
        path.unlink()
        raise SystemExit(f'G1/G3 rows differ from v2: {new} vs {old}')
    sha = hashlib.sha256(data).hexdigest()
    manifest = {'builder': 'scripts/build_paired_language_v3.py', 'based_on': 'data/paired_language/v2',
                'v2_sha256': hashlib.sha256(V2.read_bytes()).hexdigest(), 'seeds_sha256': hashlib.sha256(Path(args.seeds).read_bytes()).hexdigest(),
                'n_items': len(items), 'n_by_goal': dict(sorted(Counter(i['goal'] for i in items).items())), 'n_cells': len(cells),
                'g1_g3_rows': new[1], 'g1_g3_sha256': new[0], 'g1_g3_identical_to_v2': True,
                'g2_system_template': 'plain_g2_v2', 'g2_system_template_sha256': template_sha256('plain_g2_v2'),
                'g2_status': 'HELD per model until docs/leak_check_policy.md passes',
                'declarative_slice_not_pooled': ['G1-E5-001'], 'sha256': sha}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (out / 'SHA256SUMS.txt').write_text(f'{sha}  paired_language.jsonl\n', encoding='utf-8')
    print(json.dumps(manifest, indent=1))


if __name__ == '__main__':
    main()
