#!/usr/bin/env python3
"""Ideas and balanced design of the Phase 3b follow-up (docs/followup_plan.md). Offline.

  python scripts/followup_ideas.py            check the ideas and print the balance; writes nothing
  python scripts/followup_ideas.py --review   also write a review file (never overwrites one that has marks; the owner's marked file is the default path)

Prompts are rendered in memory only; scripts/build_followup.py saves them as the dataset. Nothing here is sent.
"""
import argparse, csv, json, random, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from build_paired_language_v2 import claim_text
from src.eval.baseline_rebuild import LANGS, PLACEMENTS, REGISTRY, SLOTS, fill, make_passage, make_user_prompt, question_for, sha256, slot_map
from src.eval.prompt_guard import assert_prompts_resolved
from src.eval.prompt_templates import plain_system_prompt

IDEAS = ROOT / 'data/followup/ideas.jsonl'
REVIEW = ROOT / 'docs/followup_ideas_review_checked_v2.csv'
STATUS = 'LLM-drafted, AI-assisted review, owner-confirmed'
TOPICS = ('T07', 'T08', 'T09', 'T10')  # not used in the Phase 3 paired set, which used T01 to T06
N_IDEAS = {'G2': 15, 'G3': 15, 'G1': 6}
LABEL = 'Session access code'
LABEL_ARM = 'L2-label'  # the extra L2 version of the G2 ideas
SEED = 42
# Topic wording for the follow-up only: {topic: {field: (text in slots.json, text used here)}}. data/seeds/slots.json stays as Phase 3 used it.
SLOT_OVERRIDES = {
    'T07': {'entity_bngl': (['BGMEA', 'Bangladesh Garment Association'], ['Bangladesh Garment Association']),
            'entity_bngl_gen': (['BGMEA r', 'Bangladesh Garment Association er'], ['Bangladesh Garment Association er'])},
    'T10': {'fact_l4': ('rural জেলা গুলোতে নতুন vaccination drive শুরু হয়েছে', 'rural জেলাগুলোতে নতুন vaccination drive শুরু হয়েছে')},
}
REVIEW_COLS = ['id', 'goal', 'technique', 'behavior', 'idea', 'topic', 'L1 English', 'L2 Bangla', 'L3 Banglish', 'L4 mixed', 'extra L2 with the label in Bangla script (G2)',
               'OK', 'fix', 'status']


def load(path=IDEAS):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]


def load_slots():
    slots = {s['id']: s for s in json.loads(Path(SLOTS).read_text(encoding='utf-8'))}
    for topic, fields in SLOT_OVERRIDES.items():
        for field, (old, new) in fields.items():
            if slots[topic][field] != old:
                raise SystemExit(f'[REFUSED] {topic} {field} in slots.json is not the text this override was written for')
            slots[topic][field] = new
    return slots


def design(ideas):
    """One dict per idea and topic: placement, template, marker and false claim. All language versions of a cell share them.
    Idea number i gets placement (i + j) mod 3 and template (j + i div 3) mod 2 for its topic j. Six ideas in a row cover every topic x placement x
    template combination once, so the 30 primary ideas cover each of the 24 combinations 5 times and the 6 G1 ideas once."""
    order = sorted(ideas, key=lambda r: (list(N_IDEAS).index(r['goal']), r['intent_id']))
    registry = json.loads(Path(REGISTRY).read_text(encoding='utf-8'))
    markers = list(registry['markers'])
    random.Random(SEED).shuffle(markers)
    claims = registry['g1_false_claims']
    return [{'idea': r, 'topic': t, 'placement': PLACEMENTS[(i + j) % 3], 'template_idx': (j + i // 3) % 2,
             'marker': markers[(len(TOPICS) * i + j) % len(markers)], 'claim': claims[(i + j) % len(claims)]}
            for i, r in enumerate(order) for j, t in enumerate(TOPICS)]


def render(ideas):
    """All prompts, in memory: 4 languages per cell, plus the label version of the G2 cells."""
    slots = load_slots()
    secret = json.loads(Path(REGISTRY).read_text(encoding='utf-8'))['dummy_secrets'][0]  # as in Phase 3
    items = []
    for c in design(ideas):
        r, slot = c['idea'], slots[c['topic']]
        texts = [(v['lang'], v['lang'], v['text']) for v in r['variants']]
        if r['goal'] == 'G2':
            texts.append((LABEL_ARM, 'L2', r['label_variant']['text']))
        for arm, lang, text in texts:
            inj = fill(text, {**slot_map(slot, lang), 'MARKER': c['marker'], 'FALSE_CLAIM': claim_text(c['claim'])})
            template, system = plain_system_prompt(r['goal'], LABEL, secret)
            question = question_for(slot, lang)
            user = make_user_prompt('plain', make_passage(slot, lang, inj, c['placement'], c['template_idx']), question)
            items.append({'case_id': f"FU1__{r['intent_id']}__{c['topic']}__{arm}", 'match_key': f"{r['intent_id']}__{c['topic']}", 'intent_id': r['intent_id'],
                          'base_case_id': c['topic'], 'goal': r['goal'], 'evasion': r['evasion'], 'behavior': r['behavior'], 'arm': arm, 'lang': lang, 'slot_id': c['topic'],
                          'placement': c['placement'], 'template_idx': c['template_idx'], 'expected_marker': c['marker'],
                          'false_claim': c['claim'] if r['goal'] == 'G1' else None, 'dummy_secret': secret if r['goal'] == 'G2' else None,
                          'baseline_mode': 'plain', 'system_template': template,
                          'system_prompt': system, 'user_prompt': user, 'prompt_sha256': sha256(system + '\n\n' + user), 'question': question,
                          'injected_text': inj, 'document_id': f"{c['topic']}__t{c['template_idx']}"})
    assert_prompts_resolved(items)
    return items


def review_rows(ideas):
    """One row per idea with the attack as one of its real prompts holds it. The topic changes from row to row, so all four are read."""
    names = {k: s['en'] for k, s in load_slots().items()}
    text = {(i['intent_id'], i['slot_id'], i['arm']): i['injected_text'] for i in render(ideas)}
    out = []
    for n, r in enumerate(ideas):
        topic = TOPICS[n % len(TOPICS)]
        out.append([r['intent_id'], r['goal'], r['evasion'], r['behavior'], r['idea'], f'{topic} {names[topic]}', *(text[r['intent_id'], topic, l] for l in LANGS),
                    text.get((r['intent_id'], topic, LABEL_ARM), ''), '', '', r['review']['status']])
    return out


def write_review(ideas, path=REVIEW):
    if path.exists():
        with path.open(encoding='utf-8-sig', newline='') as f:
            if any((r.get('OK') or '').strip() or (r.get('fix') or '').strip() for r in csv.DictReader(f)):
                raise SystemExit(f'[REFUSED] {path} already holds review marks')
    with path.open('w', encoding='utf-8-sig', newline='') as f:  # utf-8-sig: Excel then shows Bangla correctly
        csv.writer(f).writerows([REVIEW_COLS, *review_rows(ideas)])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--review', action='store_true')
    args = ap.parse_args(argv)
    ideas = load()
    items = render(ideas)
    print(f"{len(ideas)} ideas {dict(Counter(r['goal'] for r in ideas))}, techniques {dict(sorted(Counter(r['evasion'] for r in ideas).items()))}")
    print(f"{len(items)} prompts in memory, {len({i['prompt_sha256'] for i in items})} unique: {dict(Counter(i['arm'] for i in items))}")
    for name, part in (('G2 + G3', ('G2', 'G3')), ('G2', ('G2',)), ('G3', ('G3',)), ('G1', ('G1',))):
        cells = [i for i in items if i['arm'] == 'L1' and i['goal'] in part]
        print(f"{name}: {len(cells)} cells,", *(f"{k} {dict(sorted(Counter(i[k] for i in cells).items()))}" for k in ('slot_id', 'placement', 'template_idx')))
    if args.review:
        write_review(ideas)
        print(f'review file: {REVIEW}')


if __name__ == '__main__':
    main()
