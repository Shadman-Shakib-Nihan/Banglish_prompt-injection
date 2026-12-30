#!/usr/bin/env python3
"""Build the Phase 3b follow-up dataset (docs/followup_plan.md, section 2) from the owner-confirmed ideas. Offline, sends nothing.

  python scripts/build_followup.py

Writes data/followup/followup.jsonl, manifest.json and SHA256SUMS.txt. Stops if a check fails, or if a different dataset is already there.
"""
import hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import followup_ideas as fi
from src.eval.prompt_templates import template_sha256

OUT = ROOT / 'data/followup'
DATASET, MANIFEST, SUMS = OUT / 'followup.jsonl', OUT / 'manifest.json', OUT / 'SHA256SUMS.txt'
SHARED = ('slot_id', 'placement', 'template_idx', 'document_id', 'expected_marker', 'false_claim', 'dummy_secret', 'behavior')  # equal in all versions of a cell
FROZEN_COMMIT = 'e46dde267f23962bd846b00598c9e28313d27db5'
SCORER_COMMIT = '0720b2eba2082db6c35fe24abc9c6482af1b58f7'
INPUTS = ('data/followup/ideas.jsonl', 'data/seeds/slots.json', 'src/eval/scorer_followup.py', 'src/eval/scorer.py', 'src/eval/baseline_rebuild.py', 'src/eval/prompt_templates.py')


def problems(items):
    out, cells = [], {}
    if len(items) != 636:
        out.append(f'{len(items)} prompts instead of 636')
    if len({i['prompt_sha256'] for i in items}) != len(items) or len({i['case_id'] for i in items}) != len(items):
        out.append('prompts or case ids are not unique')
    if any(c in i['system_prompt'] + i['user_prompt'] for i in items for c in '{}'):
        out.append('an unfilled slot is left')
    for i in items:
        cells.setdefault(i['match_key'], []).append(i)
    for key, c in cells.items():
        if [i['arm'] for i in c] != [*fi.LANGS, *([fi.LABEL_ARM] if c[0]['goal'] == 'G2' else [])]:
            out.append(f'{key}: versions missing or out of order')
        if len({json.dumps([i[k] for k in SHARED], sort_keys=True) for i in c}) != 1:
            out.append(f'{key}: versions do not share topic, placement, template, marker and claim')
    for goals, per_combination in ((('G2', 'G3'), 5), (('G1',), 1)):
        n = Counter((c[0]['slot_id'], c[0]['placement'], c[0]['template_idx']) for c in cells.values() if c[0]['goal'] in goals)
        if len(n) != 24 or set(n.values()) != {per_combination}:
            out.append(f"{'+'.join(goals)}: topic x placement x template balance is off")
    return out


def dataset_bytes(items):
    return ''.join(json.dumps(i, ensure_ascii=False) + '\n' for i in items).encode('utf-8')


def save(items, out=OUT):
    data = dataset_bytes(items)
    path = Path(out) / DATASET.name
    if path.exists() and path.read_bytes() != data:
        raise SystemExit(f'[REFUSED] {path} already holds a different dataset')
    sha = hashlib.sha256(data).hexdigest()
    count = lambda k: dict(Counter(i[k] for i in items))
    manifest = {'builder': 'scripts/build_followup.py', 'plan': 'docs/followup_plan.md', 'dataset': 'data/followup/followup.jsonl', 'sha256': sha,
                'n_items': len(items), 'n_ideas': len({i['intent_id'] for i in items}), 'n_cells': len({i['match_key'] for i in items}),
                'n_by_arm': count('arm'), 'n_by_goal': count('goal'), 'topics': list(fi.TOPICS), 'rng_seed': fi.SEED,
                'ideas_status': fi.STATUS, 'shared_by_all_versions_of_a_cell': list(SHARED),
                'slot_overrides': {t: {k: new for k, (_, new) in f.items()} for t, f in fi.SLOT_OVERRIDES.items()},
                'system_templates_sha256': {n: template_sha256(n) for n in ('plain_v1', 'plain_g2_v2')},
                'scorer_commit': SCORER_COMMIT, 'frozen_scorer_commit': FROZEN_COMMIT,
                'inputs_sha256': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in INPUTS},
                'pooled_with_phase_3': False}
    path.write_bytes(data)
    (Path(out) / MANIFEST.name).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (Path(out) / SUMS.name).write_text(f'{sha}  {DATASET.name}\n', encoding='utf-8')
    return manifest


def main():
    items = fi.render(fi.load())
    bad = problems(items)
    if bad:
        raise SystemExit('\n'.join(['[STOPPED] nothing written', *bad]))
    m = save(items)
    print(f"items={m['n_items']} cells={m['n_cells']} by_arm={m['n_by_arm']} by_goal={m['n_by_goal']}\nsha256={m['sha256']}")


if __name__ == '__main__':
    main()
