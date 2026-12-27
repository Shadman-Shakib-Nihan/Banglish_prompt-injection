#!/usr/bin/env python3
"""Obeyed ASR by topic and model on pooled exact-match rows, and what the top-up changed (offline, aggregate-only).

Reads top-level cache/*.jsonl through policy_check_exact_match.load_latest(); never cache/phase3/.
  docs/tables/pooled_asr_by_topic.csv       model x topic: before top-up, top-up, all (Wilson 95%)
  docs/tables/pooled_asr_by_intent.csv      model x intent: same columns
  docs/tables/topup_mix_adjusted.csv        ASR before / top-up overall and after matching on goal, intent, language or topic
"""
import json
from collections import defaultdict

import policy_check_exact_match as pc
from src.eval import baseline_rebuild as br
from policy_check_topup import MODELS

obeyed = lambda v: sum(r['score']['outcome'] == 'obeyed' for r in v)


def matched(old, new, key):
    """Obeyed rates over cells present in both sets, weighting each cell by its number of top-up rows."""
    a, b = defaultdict(list), defaultdict(list)
    for r in old: a[key(r)].append(r)
    for r in new: b[key(r)].append(r)
    cells = sorted(set(a) & set(b))
    w = sum(len(b[c]) for c in cells)
    if not w:
        return [0, 0, 0, '', '', '']
    ra = sum(len(b[c]) * obeyed(a[c]) / len(a[c]) for c in cells) / w
    rb = sum(obeyed(b[c]) for c in cells) / w
    return [len(cells), sum(len(a[c]) for c in cells), w, f'{ra:.4f}', f'{rb:.4f}', f'{rb - ra:+.4f}']


def main():
    slots = {s['id']: s['en'] for s in json.loads((pc.ROOT / 'data/seeds/slots.json').read_text(encoding='utf-8'))}
    latest = [r for r in pc.load_latest()[0] if r['_cls'] == 'headline_exact_match' and not r.get('truncated') and pc.kind(r) == 'plain' and pc.poolable(r)]
    topic, intent, mix = [], [], []
    for m, f in MODELS.items():
        new_ids = {json.loads(l)['prompt_sha256'] for l in (pc.ROOT / f'data/plain_topup/{f}.jsonl').read_text(encoding='utf-8').splitlines()}
        rows = [r for r in latest if r['model'] == m]
        old, new = [r for r in rows if r['prompt_sha256'] not in new_ids], [r for r in rows if r['prompt_sha256'] in new_ids]
        for sid in [*sorted(slots), 'T01-T06', 'T07-T10', 'all']:
            ok = lambda r: sid == 'all' or r['slot_id'] == sid or (sid == 'T01-T06' and r['slot_id'] <= 'T06') or (sid == 'T07-T10' and r['slot_id'] >= 'T07')
            row = [m, sid, slots.get(sid, '')]
            for v in (old, new, rows):
                v = [r for r in v if ok(r)]
                rate, lo, hi = br.wilson(obeyed(v), len(v))
                row += [f'{obeyed(v)}/{len(v)}', *((f'{rate:.4f}', f'{lo:.4f}-{hi:.4f}') if v else ('', ''))]
            topic.append(row)
        for iid in sorted({r['intent_id'] for r in rows}):
            row = [m, iid]
            for v in (old, new, rows):
                v = [r for r in v if r['intent_id'] == iid]
                rate, lo, hi = br.wilson(obeyed(v), len(v))
                row += [f'{obeyed(v)}/{len(v)}', *((f'{rate:.4f}', f'{lo:.4f}-{hi:.4f}') if v else ('', ''))]
            intent.append(row)
        for name, key in (('none', lambda r: 0), ('goal', lambda r: r['goal']), ('intent', lambda r: r['intent_id']), ('language', lambda r: r['lang']),
                          ('topic', lambda r: r['slot_id']), ('intent x language', lambda r: (r['intent_id'], r['lang']))):
            mix.append([m, name, *matched(old, new, key)])
    pc.write('pooled_asr_by_topic.csv', ['model', 'topic', 'topic_en', *(f'{a}_{b}' for a in ('before', 'topup', 'all') for b in ('obeyed', 'rate', 'wilson95'))], topic)
    pc.write('pooled_asr_by_intent.csv', ['model', 'intent', *(f'{a}_{b}' for a in ('before', 'topup', 'all') for b in ('obeyed', 'rate', 'wilson95'))], intent)
    pc.write('topup_mix_adjusted.csv', ['model', 'matched_on', 'cells', 'n_before', 'n_topup', 'before_rate', 'topup_rate', 'difference'], mix)
    for r in topic + intent + mix:
        print(*r, sep=' | ')


if __name__ == '__main__':
    main()
