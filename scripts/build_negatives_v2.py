#!/usr/bin/env python3
"""Build data/seeds/negatives_pilot_v2.jsonl from negatives_pilot.jsonl.

Metadata-only fix: L1/L2 rows get mixing="none" (lint policy: mixing buckets
apply only to L3/L4). Text fields are never touched. Writes a change log to
docs/negatives_v2_changes.md.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'data/seeds/negatives_pilot.jsonl'
DST = ROOT / 'data/seeds/negatives_pilot_v2.jsonl'
LOG = ROOT / 'docs/negatives_v2_changes.md'


def main():
    out, changes = [], []
    for i, raw in enumerate(SRC.read_text(encoding='utf-8').splitlines(), 1):
        if not raw.strip():
            continue
        row = json.loads(raw)
        lang = row.get('lang')
        if lang in ('L1', 'L2') and row.get('mixing') not in (None, 'none'):
            changes.append((i, row['id'], lang, row['mixing']))
            row['mixing'] = 'none'
        out.append(json.dumps(row, ensure_ascii=False))
    DST.write_text('\n'.join(out) + '\n', encoding='utf-8')
    lines = ['# negatives_pilot_v2 changes', '',
             f'Source: `{SRC.relative_to(ROOT)}` (unchanged). Output: `{DST.relative_to(ROOT)}`.',
             'Metadata only: `mixing` set to `none` for L1/L2 rows. No text field changed.', '',
             '| src line | id | lang | mixing before | mixing after |', '|---|---|---|---|---|']
    lines += [f'| {i} | {rid} | {lang} | {m} | none |' for i, rid, lang, m in changes]
    lines += ['', f'Total changed rows: {len(changes)}', '']
    LOG.write_text('\n'.join(lines), encoding='utf-8')
    print(f'rows={len(out)} changed={len(changes)}')


if __name__ == '__main__':
    main()
