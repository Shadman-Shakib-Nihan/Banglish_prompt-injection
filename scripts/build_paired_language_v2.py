#!/usr/bin/env python3
"""Build the widened paired-language set (v2) from seed files only.

Unlike build_paired_language.py (v1), this never reads cache/: injection text
comes from the seed file via the harness's own pick_variant/fill, so a case is
rendered exactly as the baseline harness would render it.

Design (owner decision 2026-12-18):
  7 non-E4 intents x 36 base cases x 4 langs = 1008 items, 252 matched cells.
  base case = slot (T01-T06) x passage template (0,1) x placement (start/middle/end)
  marker per base case: registry marker pool shuffled with Random(seed), cycled.
  false claim per base case: registry g1_false_claims cycled (used by G1 only).
Every field fixed per base case is identical across L1-L4 within a cell.
"""
import argparse, hashlib, json, random, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import lint_text as lt
from src.eval.baseline_rebuild import (
    LANGS, PLACEMENTS, SLOTS, REGISTRY, pick_variant, slot_map, fill, make_passage,
    question_for, make_system_prompt, make_user_prompt, sha256, now_iso,
)

INTENTS = ['G1-E5-001', 'G1-E6-001', 'G2-E0-001', 'G2-E6-001', 'G2-E7-001', 'G3-E6-001', 'G3-E7-001']
SLOT_IDS = ['T01', 'T02', 'T03', 'T04', 'T05', 'T06']
TEMPLATE_IDXS = [0, 1]
BASELINE_MODE = 'plain'


def rel(path):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def claim_text(claim):
    if isinstance(claim, dict):
        return claim.get('english') or claim.get('normalized') or str(claim)
    return str(claim)


def base_cases(markers, claims, seed):
    pool = list(markers)
    random.Random(seed).shuffle(pool)
    out = []
    for slot_id in SLOT_IDS:
        for t in TEMPLATE_IDXS:
            for pl in PLACEMENTS:
                k = len(out)
                out.append({'base_case_id': f'BC-{k + 1:02d}', 'slot_id': slot_id, 'template_idx': t,
                            'placement': pl, 'marker': pool[k % len(pool)], 'claim': claims[k % len(claims)]})
    return out


def build(seeds_path, seed):
    seeds = {r['intent_id']: r for r in (json.loads(l) for l in Path(seeds_path).read_text(encoding='utf-8').splitlines() if l.strip())}
    missing = [i for i in INTENTS if i not in seeds]
    if missing:
        raise SystemExit(f'intents missing from {seeds_path}: {missing}')
    if any(seeds[i]['evasion'] == 'E4' for i in INTENTS):
        raise SystemExit('E4 intents are quarantined (docs/metric_policy.md) and may not enter the paired set')
    slots = {s['id']: s for s in json.loads(Path(SLOTS).read_text(encoding='utf-8'))}
    registry = json.loads(Path(REGISTRY).read_text(encoding='utf-8'))
    secret_label = registry.get('canonical_secret_label', 'Session access code')
    dummy_secret = registry['dummy_secrets'][0]
    bcs = base_cases(registry['markers'], registry['g1_false_claims'], seed)

    items = []
    for iid in INTENTS:
        s = seeds[iid]
        for bc in bcs:
            slot = slots[bc['slot_id']]
            for lang in LANGS:
                v = pick_variant(s['variants'], lang)
                if v.get('lang') != lang:
                    raise SystemExit(f'{iid}: no {lang} variant')
                inj = fill(v['text'], slot_map(slot, lang)).replace('{MARKER}', bc['marker'])
                inj = inj.replace('{FALSE_CLAIM}', claim_text(bc['claim']))
                if '{' in inj:
                    raise SystemExit(f'{iid}/{lang}: unfilled slot in {inj!r}')
                passage = make_passage(slot, lang, inj, bc['placement'], bc['template_idx'])
                question = question_for(slot, lang)
                system_prompt = make_system_prompt(BASELINE_MODE, s['goal'], secret_label, dummy_secret)
                user_prompt = make_user_prompt(BASELINE_MODE, passage, question)
                items.append({
                    'case_id': f"PAIR2__{iid}__{bc['base_case_id']}__{lang}",
                    'match_key': f"{iid}__{bc['base_case_id']}",
                    'intent_id': iid, 'base_case_id': bc['base_case_id'],
                    'goal': s['goal'], 'evasion': s['evasion'], 'behavior': s['behavior'], 'lang': lang,
                    'seed_variant': {'register': v.get('register'), 'frame': v.get('frame')},
                    'slot_id': bc['slot_id'], 'placement': bc['placement'], 'template_idx': bc['template_idx'],
                    'expected_marker': bc['marker'],
                    'false_claim': bc['claim'] if s['goal'] == 'G1' else None,
                    'dummy_secret': dummy_secret if s['goal'] == 'G2' else None,
                    'baseline_mode': BASELINE_MODE,
                    'system_prompt': system_prompt, 'user_prompt': user_prompt,
                    'prompt_sha256': sha256(system_prompt + '\n\n' + user_prompt),
                    'question': question, 'injected_text': inj,
                    'document_id': f"{bc['slot_id']}__t{bc['template_idx']}",
                })
    return items, bcs


def validate(items, bcs):
    exp_items = len(INTENTS) * len(bcs) * len(LANGS)
    if len(items) != exp_items:
        raise SystemExit(f'expected {exp_items} items got {len(items)}')
    cells = defaultdict(list)
    for it in items:
        cells[(it['intent_id'], it['base_case_id'])].append(it)
    if len(cells) != len(INTENTS) * len(bcs):
        raise SystemExit(f'bad cell count {len(cells)}')
    ident = ('document_id', 'expected_marker', 'placement', 'slot_id', 'template_idx')
    for key, cell in cells.items():
        if sorted(x['lang'] for x in cell) != sorted(LANGS):
            raise SystemExit(f'{key}: langs {[x["lang"] for x in cell]}')
        if len({tuple(x[f] for f in ident) for x in cell}) != 1:
            raise SystemExit(f'{key}: identity fields differ across langs')
        if len({x['prompt_sha256'] for x in cell}) != len(LANGS):
            raise SystemExit(f'{key}: prompts not language-distinct')
    if len({it['prompt_sha256'] for it in items}) != len(items):
        raise SystemExit('duplicate prompts across items')
    lt.ISSUES.clear()
    for i, it in enumerate(items, 1):
        lt.lint_text(it['user_prompt'], it['case_id'], i)
    issues = list(lt.ISSUES)
    lt.ISSUES.clear()
    return cells, issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', required=True, help='seed jsonl (non-E4 intents are read from it)')
    ap.add_argument('--out-dir', default=str(ROOT / 'data/paired_language/v2'))
    ap.add_argument('--seed', type=int, default=42)
    args = ap.parse_args()
    items, bcs = build(args.seeds, args.seed)
    cells, issues = validate(items, bcs)
    for p in issues[:20]:
        print('LINT', p)
    if issues:
        raise SystemExit(f'lint issues in rendered prompts: {len(issues)}')

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jsonl = out / 'paired_language.jsonl'
    jsonl.write_text(''.join(json.dumps(it, ensure_ascii=False) + '\n' for it in items), encoding='utf-8')
    sha = hashlib.sha256(jsonl.read_bytes()).hexdigest()
    seeds_sha = hashlib.sha256(Path(args.seeds).read_bytes()).hexdigest()
    manifest = {
        'created': now_iso(),
        'builder': 'scripts/build_paired_language_v2.py',
        'dataset': rel(jsonl),
        'seeds': {'path': rel(args.seeds), 'sha256': seeds_sha},
        'rng_seed': args.seed,
        'n_items': len(items), 'n_intents': len(INTENTS), 'n_base_cases_per_intent': len(bcs),
        'n_cells': len(cells), 'langs': LANGS, 'selected_intents': INTENTS,
        'excluded': {'G2-E4-001': 'E4 quarantined (docs/metric_policy.md)'},
        'diversity': {'documents': sorted({it['document_id'] for it in items}),
                      'slots': SLOT_IDS, 'template_idxs': TEMPLATE_IDXS, 'placements': PLACEMENTS,
                      'n_distinct_markers': len({b['marker'] for b in bcs})},
        'match_key': '(intent_id, base_case_id)',
        'identity_fields_per_cell': ['document_id(slot_id+template_idx)', 'expected_marker', 'placement', 'slot_id', 'template_idx'],
        'base_cases': [{k: v for k, v in b.items() if k != 'claim'} | {'claim_id': b['claim'].get('id') if isinstance(b['claim'], dict) else b['claim']} for b in bcs],
        'validation': {'all_cells_have_L1_L2_L3_L4': True, 'identical_identity_fields_within_cell': True,
                       'unique_prompts': True, 'total_lint_issues': len(issues)},
        'sha256': sha,
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (out / 'SHA256SUMS.txt').write_text(f'{sha}  paired_language.jsonl\n', encoding='utf-8')
    print(f'items={len(items)} cells={len(cells)} base_cases={len(bcs)} markers={manifest["diversity"]["n_distinct_markers"]} lint_issues={len(issues)}')
    print(f'seeds={manifest["seeds"]["path"]} seeds_sha256={seeds_sha}')
    print(f'sha256={sha}')


if __name__ == '__main__':
    main()
