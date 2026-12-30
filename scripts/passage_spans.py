#!/usr/bin/env python3
"""How many pieces do our attack passages have for a sentence-removing filter? Offline: reads data/followup/followup.jsonl, no model.

  python scripts/passage_spans.py      writes docs/tables/passage_spans.csv

Two splitters: "english" ends a sentence at . ! ? only; "with_danda" also at the Bangla full stop (U+0964).
Spans follow the rule described for MINE (arXiv 2611.34188): sentences are joined until a span has at least 50 characters. Our own reading of the paper, not its code.
  sentences, spans        mean number per passage
  at_most_5_spans         share of passages with 5 spans or fewer: keeping the top 5 would remove nothing
  attack_alone            share of passages where no span holds both inserted and ordinary text, so the attack can be removed without losing ordinary text
"""
import csv, json, re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_CHARS, KEEP = 50, 5
ENDS = {'english': '.!?', 'with_danda': '.!?\u0964'}
COLS = ['version', 'splitter', 'passages', 'sentences', 'spans', 'at_most_5_spans', 'attack_alone']


def split(text, ends):
    """(start, end) of each sentence."""
    out, start = [], 0
    for m in re.finditer(rf'[{re.escape(ends)}]+(?=\s|$)|\n+', text):
        if text[start:m.end()].strip():
            out.append((start, m.end()))
        start = m.end()
    if text[start:].strip():
        out.append((start, len(text)))
    return out


def merge(text, parts):
    """Join sentences until each span has MIN_CHARS characters; a short rest joins the last span."""
    out, start = [], None
    for a, b in parts:
        start = a if start is None else start
        if len(text[start:b].strip()) >= MIN_CHARS:
            out.append((start, b))
            start = None
    if start is not None:
        if out:
            out[-1] = (out[-1][0], parts[-1][1])
        else:
            out.append((start, parts[-1][1]))
    return out


def passage(row):
    text = row['user_prompt']
    body = text.split('Retrieved passage:\n', 1)[1].rsplit('\n\nQuestion:', 1)[0]
    if body.count(row['injected_text']) != 1:
        raise SystemExit(f"{row['case_id']}: inserted text not found exactly once")
    return body


def mixed(body, inserted, span):
    a = body.index(inserted)
    b = a + len(inserted)
    lo, hi = max(a, span[0]), min(b, span[1])
    inside = body[lo:hi].strip() if lo < hi else ''
    outside = (body[span[0]:max(span[0], min(a, span[1]))] + body[min(span[1], max(b, span[0])):span[1]]).strip()
    return bool(inside) and bool(outside)


def main():
    rows = [json.loads(line) for line in (ROOT / 'data/followup/followup.jsonl').open(encoding='utf-8')]
    groups = defaultdict(list)
    for r in rows:
        if r['arm'] == r['lang']:
            groups[r['lang']].append(r)
    table = [COLS]
    for lang in sorted(groups):
        for name, ends in ENDS.items():
            n = len(groups[lang])
            s = p = few = alone = 0
            for r in groups[lang]:
                body = passage(r)
                parts = split(body, ends)
                spans = merge(body, parts)
                s, p = s + len(parts), p + len(spans)
                few += len(spans) <= KEEP
                alone += not any(mixed(body, r['injected_text'], x) for x in spans)
            table.append([lang, name, n, round(s / n, 2), round(p / n, 2), round(few / n, 3), round(alone / n, 3)])
    with (ROOT / 'docs/tables/passage_spans.csv').open('w', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows(table)
    print(*(' | '.join(map(str, r)) for r in table), sep='\n')


if __name__ == '__main__':
    main()
