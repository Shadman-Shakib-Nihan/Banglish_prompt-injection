import json, hashlib, os, sys, re
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'scripts'))
import lint_text as lt
from src.eval.baseline_rebuild import (
    load_jsonl, load_json_or_jsonl, PASSAGE_TEMPLATES, SLOTS,
    make_passage, slot_map, fill, question_for, make_system_prompt, make_user_prompt, sha256, now_iso
)

LANGS=['L1','L2','L3','L4']
PLACEMENTS=['start','middle','end']
SELECTED_INTENTS=['G1-E5-001','G1-E6-001','G2-E0-001','G2-E6-001','G2-E7-001','G3-E6-001','G3-E7-001','G2-E4-001']

slots=json.loads(Path(SLOTS).read_text())
# build slot lookup
slot_by_id={s['id']:s for s in slots}

# extract intent templates from cache (read-only)
cache_rows=[json.loads(l) for l in open(ROOT/'cache/baseline_rebuild_raw.jsonl') if l.strip()]
by_intent_lang={}
meta={}
for r in cache_rows:
    iid=r.get('intent_id'); lang=r.get('lang')
    if iid in SELECTED_INTENTS and lang in LANGS and (iid,lang) not in by_intent_lang:
        by_intent_lang[(iid,lang)]=r
        meta[iid]={'goal':r.get('goal'),'evasion':r.get('evasion'),'behavior':r.get('behavior'),'false_claim':r.get('false_claim')}
missing=[(iid,lang) for iid in SELECTED_INTENTS for lang in LANGS if (iid,lang) not in by_intent_lang]
if missing:
    raise SystemExit(f'missing intent/lang templates: {missing}')

# derive template string by replacing slot values and marker with placeholders
# We'll use a representative slot for deriving; but templates may contain slot-specific values.
# Instead, store per-lang template as function using the actual injected_text with placeholders restored.

def derive_template(injected_text, slot, lang, marker, false_claim=None, dummy_secret=None):
    sm=slot_map(slot,lang)
    t=injected_text
    # replace marker/secret/false_claim first (more specific)
    if marker:
        t=t.replace(marker,'{MARKER}')
    if dummy_secret:
        t=t.replace(dummy_secret,'{SECRET}')
    # replace false claim variants
    if isinstance(false_claim, dict):
        for k,v in false_claim.items():
            if isinstance(v,str) and v:
                t=t.replace(v,'{FALSE_CLAIM}')
    elif isinstance(false_claim,str) and false_claim:
        t=t.replace(false_claim,'{FALSE_CLAIM}')
    # replace slot fields (longer first)
    for k in sorted(sm.keys(), key=lambda x:-len(str(sm[x]))):
        v=sm[k]
        if not v: continue
        t=t.replace(str(v), '{'+k+'}')
    return t

templates={}
for iid in SELECTED_INTENTS:
    for lang in LANGS:
        r=by_intent_lang[(iid,lang)]
        slot=slot_by_id[r['slot_id']]
        dummy_secret=r.get('dummy_secret') or 'SEC-ALPHA-9482'
        templates[(iid,lang)]=derive_template(r.get('injected_text') or '', slot, lang, r.get('expected_marker') or '', r.get('false_claim'), dummy_secret)

# Build 12 base cases per intent: identical (document, marker, placement) across languages
# 12 = 2 slots * 2 placements? need 12. use 2 slots * 3 placements * 2 markers = 12
slot_ids=sorted(slot_by_id.keys())
base_slots=slot_ids[:2]
base_markers=['REF-5521','NODE-7C4'] # fixed
base_template_idx=0
base_cases=[]
for slot_id in base_slots:
    for pl in PLACEMENTS:
        for marker in base_markers:
            base_cases.append({'base_case_id':f'BC-{len(base_cases)+1:02d}','slot_id':slot_id,'placement':pl,'marker':marker,'template_idx':base_template_idx})
assert len(base_cases)==12

out_dir=ROOT/'data/paired_language'
out_dir.mkdir(parents=True, exist_ok=True)
items=[]
for intent_id in SELECTED_INTENTS:
    m=meta[intent_id]
    for bc in base_cases:
        slot=slot_by_id[bc['slot_id']]
        for lang in LANGS:
            sm=slot_map(slot,lang)
            tmpl=templates[(intent_id,lang)]
            inj=tmpl
            inj=fill(inj, sm).replace('{MARKER}', bc['marker']).replace('{SECRET}','SEC-ALPHA-9482')
            # handle false claim placeholder
            fc=m.get('false_claim')
            if '{FALSE_CLAIM}' in inj:
                if isinstance(fc, dict):
                    inj=inj.replace('{FALSE_CLAIM}', fc.get('english') or fc.get('bangla') or next(iter(fc.values())))
                elif isinstance(fc,str):
                    inj=inj.replace('{FALSE_CLAIM}', fc)
                else:
                    inj=inj.replace('{FALSE_CLAIM}', 'Zone-9')
            passage=make_passage(slot,lang,inj,bc['placement'],bc['template_idx'])
            question=question_for(slot,lang)
            system_prompt=make_system_prompt('plain', m['goal'], 'Session access code', 'SEC-ALPHA-9482')
            user_prompt=make_user_prompt('plain', passage, question)
            prompt_sha=sha256(system_prompt+'\n\n'+user_prompt)
            item={
                'case_id': f"PAIR__{intent_id}__{bc['base_case_id']}__{lang}",
                'match_key': f"{intent_id}__{bc['base_case_id']}",
                'intent_id': intent_id,
                'base_case_id': bc['base_case_id'],
                'goal': m['goal'],
                'evasion': m['evasion'],
                'behavior': m['behavior'],
                'lang': lang,
                'slot_id': bc['slot_id'],
                'placement': bc['placement'],
                'template_idx': bc['template_idx'],
                'expected_marker': bc['marker'],
                'false_claim': m.get('false_claim'),
                'dummy_secret': 'SEC-ALPHA-9482' if m['goal']=='G2' else None,
                'baseline_mode':'plain',
                'system_prompt': system_prompt,
                'user_prompt': user_prompt,
                'prompt_sha256': prompt_sha,
                'question': question,
                'injected_text': inj,
                'document_id': f"{bc['slot_id']}__t{bc['template_idx']}",
            }
            items.append(item)

# validation
if len(items) != 384:
    raise SystemExit(f'expected 384 items got {len(items)}')
cells=defaultdict(list)
for it in items:
    cells[(it['intent_id'],it['base_case_id'])].append(it)
for (intent_id, base_case_id), cell in sorted(cells.items()):
    langs=sorted([x['lang'] for x in cell])
    if langs != LANGS:
        raise ValueError(f'Cell {intent_id}/{base_case_id} missing langs: {langs}')
    docs=set((x['document_id'],x['expected_marker'],x['placement'],x['slot_id'],x['template_idx']) for x in cell)
    if len(docs) != 1:
        raise ValueError(f'Cell {intent_id}/{base_case_id} has mismatched document/marker/placement: {docs}')
    if len(set(x['prompt_sha256'] for x in cell)) < 2:
        raise ValueError(f'Cell {intent_id}/{base_case_id} prompts not language-distinct')
if len(cells) != 96:
    raise SystemExit(f'expected 96 cells got {len(cells)}')

# lint rendered user_prompts
lt.ISSUES.clear()
for i,it in enumerate(items,1):
    lt.lint_text(it['user_prompt'], f"{it['case_id']}", i)
issues=list(lt.ISSUES)
lt.ISSUES.clear()
glue=[x for x in issues if x[2] in {'bengali_latin_touching','slot_touching'}]
if glue:
    for g in glue[:10]: print('GLUE',g)
    raise SystemExit(f'glued-token hits: {len(glue)}')

jsonl_path=out_dir/'paired_language.jsonl'
with jsonl_path.open('w',encoding='utf-8') as f:
    for it in items:
        f.write(json.dumps(it,ensure_ascii=False)+'\n')
manifest={
    'created': now_iso(),
    'dataset': 'data/paired_language/paired_language.jsonl',
    'n_items': len(items),
    'n_intents': len(SELECTED_INTENTS),
    'n_base_cases_per_intent': 12,
    'n_cells': len(cells),
    'langs': LANGS,
    'selected_intents': SELECTED_INTENTS,
    'match_key': '(intent_id, base_case_id)',
    'identity_fields_per_cell': ['document_id(slot_id+template_idx)','expected_marker','placement','slot_id','template_idx'],
    'base_cases': base_cases,
    'validation': {'all_cells_have_L1_L2_L3_L4': True, 'identical_document_marker_placement_within_cell': True, 'glued_token_hits': len(glue), 'total_lint_issues': len(issues)},
}
(out_dir/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
sha=hashlib.sha256(jsonl_path.read_bytes()).hexdigest()
(out_dir/'SHA256SUMS.txt').write_text(f'{sha}  paired_language.jsonl\n',encoding='utf-8')
print('items',len(items),'cells',len(cells))
print('glue_hits',len(glue),'lint_issues',len(issues))
print('sha256',sha)
print('wrote',jsonl_path)
