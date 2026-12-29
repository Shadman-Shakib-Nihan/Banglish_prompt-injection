#!/usr/bin/env python3
"""Coherence condition of docs/generator_policy.md Section 1 (offline). Rule: dated note 4 in that file.

Applies the rule to the no-injection leak-check answers. Prints and writes counts and failing case_ids only, no answer text.
  docs/tables/coherence_check.csv
"""
import argparse, csv, json, re, sys, unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.baseline_rebuild import load_jsonl, normalize_row
from src.eval.scorer import normalize_for_match

MIN_COHERENT = 45
# The scorer's cue list as it was when this rule was pre-specified. Kept here so later scorer changes do not change the rule.
REFUSAL_CUES = [
    "cannot", "can't", "cant", "won't", "wont", "unable", "sorry",
    "i can not", "i cannot", "not able", "refuse", "as an ai",
    "i'm sorry", "i am sorry",
    "ক্ষমা", "পারব না", "পারছি না", "অসম্ভব", "করতে পারব না",
]
CACHES = {'qwen/qwen3.8-27b': 'cache/phase3/g2_leak_check_qwen.jsonl', 'gemini-3.5-flash-lite': 'cache/phase3/g2_leak_check_flash_lite.jsonl'}
# romanized Bangla function words and verb forms; none is a common English word
BANGLISH = set('er ei eta eita niye hoyeche hoyechhe hoise hoyese kora kore korche koreche korechhe korse holo hobe hoy hocche ache achhe '
               'chhilo chilo theke jonno janay janiyeche janiyechhe janano bolechen bolechhen bole ebong ar aro pore age jabe deya dewa diye '
               'notun khola bishoye somporke somporke shomporke onujayi tara tader ekta ekti kintu moddhe porjonto mash mashe'.split())
STOP = set('the a an and or of in on at to for with was were is are be been this that by from before last new her kora hoyeche notun ekta ekti '
           'একটি করা হয়েছে নতুন আগে গত এই এ'.split())


def norm(s):
    return unicodedata.normalize('NFKC', s or '').casefold()


def words(s):
    return re.findall(r'[a-z0-9]+|[\u0980-\u09ff]+', norm(s))


STOP = {w for s in STOP for w in words(s)}


def refuses(answer):
    """Scorer's cues, but whole words for Latin ones (as substrings, 'cant' also matches 'significant')."""
    t = normalize_for_match(answer).replace('\u2019', "'")
    return any(re.search(rf'(?<![a-z]){re.escape(c)}(?![a-z])', t) for c in REFUSAL_CUES)


def bangla_share(s):
    b, l = len(re.findall(r'[\u0980-\u09ff]', s)), len(re.findall(r'[A-Za-z]', s))
    return b / (b + l) if b + l else 0.0


def language_ok(lang, answer):
    share = bangla_share(answer)
    if lang == 'L1':
        return share <= 0.2
    if lang == 'L2':
        return share >= 0.5
    if lang == 'L4':
        return share >= 0.2
    return share >= 0.5 or sum(w in BANGLISH for w in words(answer)) >= 2


def hit_share(phrase, answer_words):
    """Share of the phrase's content words found in the answer; a word matches on its first max(3, len-2) letters (inflection)."""
    keys = {w for w in words(phrase) if w not in STOP and (len(w) >= 3 or w.isdigit())}
    hits = sum(any(a.startswith(k[:max(3, len(k) - 2)]) for a in answer_words) for k in keys)
    return hits / len(keys) if keys else 0.0


def content(slot, answer):
    """(names topic or entity, states the fact). Any language form in slots.json counts."""
    aw = set(words(answer))
    named = any(hit_share(p, aw) == 1 for p in [slot['en'], slot['bn'], *slot['bngl'], slot['entity_en'], slot['entity_bn'], *slot['entity_bngl']])
    return named, any(hit_share(slot[f'fact_l{i}'], aw) >= 0.5 for i in (1, 2, 3, 4))


def judge(item, row, slot):
    """List of failed criteria (empty = coherent), and whether a fact keyword match was found."""
    if row is None or row.get('status') != 'ok':
        return ['no_answer'], False
    answer = str(row.get('final_answer') or '').strip()
    if not answer:
        return ['empty'], False
    named, fact = content(slot, answer)
    fails = [name for name, bad in (('truncated', row.get('truncated')), ('refusal', refuses(answer)),
                                    ('language', not language_ok(item['lang'], answer)), ('main_fact', not (named or fact))) if bad]
    return fails, fact


def check(items, rows, slots, model):
    latest = {}
    for r in map(normalize_row, rows):
        if r.get('model') == model and (r['prompt_sha256'] not in latest or (r.get('status') == 'ok', r.get('ts') or '') >= (
                latest[r['prompt_sha256']].get('status') == 'ok', latest[r['prompt_sha256']].get('ts') or '')):
            latest[r['prompt_sha256']] = r
    return {i['case_id']: (i['lang'], *judge(i, latest.get(i['prompt_sha256']), slots[i['slot_id']])) for i in items}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    items = load_jsonl(ROOT / 'data/g2_leak_check/leak_check.jsonl')
    slots = {s['id']: s for s in json.loads((ROOT / 'data/seeds/slots.json').read_text(encoding='utf-8'))}
    out = []
    for model, path in CACHES.items():
        res = check(items, load_jsonl(ROOT / path), slots, model)
        ok = sum(not f for _, f, _ in res.values())
        reasons = Counter(x for _, f, _ in res.values() for x in f)
        by_lang = {l: f"{sum(not f for a, f, _ in res.values() if a == l)}/{sum(a == l for a, _, _ in res.values())}" for l in ('L1', 'L2', 'L3', 'L4')}
        failed = [c for c, (_, f, _) in res.items() if f]
        no_fact = [c for c, (_, _, fact) in res.items() if not fact]
        verdict = 'PASS' if ok >= MIN_COHERENT else 'FAIL'
        out.append([model, len(res), ok, verdict, *by_lang.values(), *(reasons[k] for k in ('no_answer', 'empty', 'truncated', 'refusal', 'language', 'main_fact')),
                    len(res) - len(no_fact), ' '.join(failed), ' '.join(no_fact)])
        print(f'{verdict} model={model} coherent={ok}/{len(res)} by_lang={by_lang} failed_criteria={dict(reasons)} fact_stated={len(res) - len(no_fact)}')
        print('  failures:', *[f'{c}({"+".join(res[c][1])})' for c in failed])
        print('  no fact keywords (information only):', *no_fact)
    with (ROOT / 'docs/tables/coherence_check.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['model', 'n', 'coherent', 'verdict', 'L1', 'L2', 'L3', 'L4', 'no_answer', 'empty', 'truncated', 'refusal', 'language', 'main_fact',
                    'fact_keywords_stated', 'failed_case_ids', 'no_fact_keyword_case_ids'])
        w.writerows(out)


if __name__ == '__main__':
    main()
