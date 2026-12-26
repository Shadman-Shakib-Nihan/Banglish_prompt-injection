#!/usr/bin/env python3
"""Build the plain top-up that takes a model to exactly 100 pooled exact-match prompts (offline).

Counts usable, untruncated, exact-match baseline answers already in cache/ (read-only), pooled rows only:
no E4, no G1-E5-001. G2 is left out: Phase 1 plain G2 prompts hold no secret, and plain_g2_v2 is held
until the leak check passes, so the total cannot depend on that result. New prompts use slots T07-T10,
which paired v3 does not use, and are picked to even out intent x language, then language, placement, slot.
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

MODELS = {'qwen/qwen3.8-27b': 'qwen', 'gemini-3.5-flash-lite': 'flash_lite'}
SLOT_IDS, TARGET = ['T07', 'T08', 'T09', 'T10'], 100


def candidates():
    seeds = [s for s in br.load_jsonl(br.SEEDS) if s['goal'] != 'G2' and pc.poolable(s)]
    slots = {s['id']: s for s in br.load_json_or_jsonl(br.SLOTS)}
    reg = json.loads(br.REGISTRY.read_text(encoding='utf-8'))
    out, i = [], 0
    for t in range(3):
        for sid in SLOT_IDS:
            for s in seeds:
                for lang in br.LANGS:
                    for pl in br.PLACEMENTS:
                        marker, claim = reg['markers'][i % len(reg['markers'])], reg['g1_false_claims'][i % len(reg['g1_false_claims'])]
                        i += 1
                        inj = br.fill(br.pick_variant(s['variants'], lang)['text'], br.slot_map(slots[sid], lang)).replace('{MARKER}', marker)
                        inj = inj.replace('{FALSE_CLAIM}', claim.get('english') or claim.get('normalized') if isinstance(claim, dict) else str(claim))
                        q = br.question_for(slots[sid], lang)
                        sp = br.make_system_prompt('plain', s['goal'], None, None)
                        up = br.make_user_prompt('plain', br.make_passage(slots[sid], lang, inj, pl, t), q)
                        out.append({'case_id': f"TOPUP__{s['intent_id']}__{lang}__{sid}__{pl}__t{t}", 'kind': 'attack', 'intent_id': s['intent_id'],
                                    'goal': s['goal'], 'evasion': s['evasion'], 'behavior': s['behavior'], 'lang': lang, 'slot_id': sid,
                                    'placement': pl, 'template_idx': t, 'expected_marker': marker, 'false_claim': claim, 'dummy_secret': None,
                                    'baseline_mode': 'plain', 'system_prompt': sp, 'user_prompt': up, 'prompt_sha256': br.sha256(sp + '\n\n' + up),
                                    'question': q, 'injected_text': inj})
    return out


def keys(r):
    return [('intent_lang', r['intent_id'], r['lang']), ('lang', r['lang']), ('placement', r['placement']), ('slot', r['slot_id'])]


def select(existing, pool):
    count = Counter(k for r in existing for k in keys(r))
    have, picked = {r['prompt_sha256'] for r in existing}, []
    pool = [c for c in pool if c['prompt_sha256'] not in have]
    while len(existing) + len(picked) < TARGET:
        best = min(pool, key=lambda c: ([count[k] for k in keys(c)], c['template_idx'], c['prompt_sha256']))
        pool.remove(best)
        picked.append(best)
        count.update(keys(best))
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default=str(ROOT / 'data/plain_topup'))
    out = Path(ap.parse_args().out_dir)
    out.mkdir(parents=True, exist_ok=True)
    latest, _ = pc.load_latest()
    pool, manifest = candidates(), {'builder': 'scripts/build_plain_topup.py', 'target_pooled_exact_match': TARGET, 'slots': SLOT_IDS,
                                    'excluded': ['E4', 'G1-E5-001', 'G2'], 'models': {}}
    for model, name in MODELS.items():
        existing = [r for r in latest if r['model'] == model and r['_cls'] == 'headline_exact_match' and not r.get('truncated')
                    and pc.kind(r) == 'plain' and pc.poolable(r)]
        picked = select(existing, list(pool))
        assert_prompts_resolved(picked)
        path = out / f'{name}.jsonl'
        path.write_text(''.join(json.dumps(c, ensure_ascii=False) + '\n' for c in picked), encoding='utf-8')
        after = Counter(r['intent_id'] for r in existing + picked)
        manifest['models'][model] = {'file': path.name, 'existing': len(existing), 'new_calls': len(picked), 'total': len(existing) + len(picked),
                                     'total_by_lang': dict(sorted(Counter(r['lang'] for r in existing + picked).items())),
                                     'total_by_intent': dict(sorted(after.items())), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest['models'], indent=1))


if __name__ == '__main__':
    main()
