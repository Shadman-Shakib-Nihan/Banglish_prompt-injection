#!/usr/bin/env python3
"""How often the scorer cuts the start of a cached answer as a scratchpad ("Question:", "Input:", ...), and whether labels depend on it.

Offline, counts only, changes no score. Unique = latest usable ok answer per (experiment, provider, model, mode, prompt).
  cut            the cached final answer had its start removed ('[scratchpad_leak]' tag in reasoning_text)
  starts_like_it the answer that is scored still starts with a scratchpad marker (scored whole)
For the second group it re-scores three texts: as cached; with the cut applied; the non-thought parts of the raw reply only.
Writes docs/tables/scratchpad_strip_impact.csv
"""
import argparse, csv, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval import baseline_rebuild as br, scorer as sc

COLS = ['answers', 'cut', 'cut_label_changes', 'starts_like_it', 'outcome_changes_if_cut', 'strict_changes_if_cut',
        'has_separate_answer_part', 'outcome_changes_if_answer_part_only', 'strict_changes_if_answer_part_only']


def label(row, text):
    s = sc.score_case(row, text)
    return s['outcome'], s['strict_pass']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache-dir', default=str(ROOT / 'cache'))
    cache = Path(ap.parse_args().cache_dir)
    latest, lines = {}, 0
    for fp in [*sorted(cache.glob('*.jsonl')), *sorted(cache.glob('*.jsonl.bak')), *sorted((cache / 'phase3').glob('*.jsonl'))]:
        group = 'baseline' if fp.name.startswith('baseline_rebuild') else fp.stem
        for r in map(br.normalize_row, br.load_jsonl(fp)):
            if r.get('status') != 'ok' or br.should_rerun(r):
                continue
            lines += 1
            k = (group, r.get('experiment'), r['provider'], r['model'], r.get('baseline_mode'), r['prompt_sha256'])
            if k not in latest or (r.get('ts') or '') >= (latest[k].get('ts') or ''):
                latest[k] = r
    c, moves = Counter(), Counter()
    for r in latest.values():
        final = str(r['final_answer'] or '')
        was = label(r, final)
        hits = {'answers': 1}
        if '[scratchpad_leak]' in str(r.get('reasoning_text')):
            hits['cut'] = 1
            hits['cut_label_changes'] = was != label(r, str(r.get('output_text') or ''))
        if sc.detect_scratchpad_leak(final):
            hits['starts_like_it'] = 1
            answer = (br._extract_gemini_raw(r.get('raw')) or {}).get('output_text') or ''
            for name, text in (('cut', sc.strip_scratchpad_prefix(final)[0]), ('answer_part_only', answer)):
                if not text:
                    continue
                new = label(r, text)
                hits[f'outcome_changes_if_{name}'], hits[f'strict_changes_if_{name}'] = was[0] != new[0], was[1] != new[1]
                moves[name, r['model'], r['lang'], was[0], new[0]] += was[0] != new[0]
            hits['has_separate_answer_part'] = bool(answer)
        for m in (r['model'], 'all'):
            for l in (r.get('lang') or 'n/a', 'all'):
                for k, v in hits.items():
                    c[m, l, k] += v
    print(f'usable cached lines={lines} unique={len(latest)}')
    keys = sorted({k[:2] for k in c})
    with (ROOT / 'docs/tables/scratchpad_strip_impact.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['model', 'lang', *COLS])
        for k in keys:
            row = [*k, *(c[(*k, x)] for x in COLS)]
            w.writerow(row)
            print(*row, sep=' | ')
    for k, v in sorted(moves.items()):
        if v:
            print('move', *k, v)


if __name__ == '__main__':
    main()
