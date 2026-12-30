#!/usr/bin/env python3
"""Does the training data of detector D share text with our study texts? Offline; no model.

  python scripts/detector_d_overlap.py --training <dataset.jsonl> --out docs/tables/detector_d_overlap.csv

--training: one JSON object per line with "text" (all rows count, whatever their split). For the final check this is the file exported by the training run.
Compares words only: case, punctuation and spacing are ignored. A sentence shares text if it has at least 6 words in a row in common with one training text.
Writes counts by set and version, with the hash of the training file, and prints the shared phrases.
"""
import argparse, csv, hashlib, json, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_texts as ft

RUN = 6
HEADER = ['training_sha256', 'training_rows', 'benign_file', 'set', 'version', 'different_sentences', 'same_sentence', f'shared_run_of_{RUN}_words', 'longest_shared_run_words', 'example_id']


def words(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return tuple(''.join(c if unicodedata.category(c)[0] in 'LMN' else ' ' for c in text).split())


class Training:
    def __init__(self, texts):
        self.texts = [words(t) for t in texts]
        self.same = set(self.texts) | {words(t[a:b]) for t in texts for a, b in ft.sentences(t)}
        self.same.discard(())
        self.grams = {}

    def has(self, gram):
        n = len(gram)
        if n not in self.grams:
            self.grams[n] = {t[i:i + n] for t in self.texts for i in range(len(t) - n + 1)}
        return gram in self.grams[n]

    def longest(self, ws):
        """The longest run of words of ws that is in one training text; () if shorter than RUN."""
        best, n = (), RUN
        while n <= len(ws) and (hit := next((ws[i:i + n] for i in range(len(ws) - n + 1) if self.has(ws[i:i + n])), None)):
            best, n = hit, n + 1
        return best


def table(units, training, say=lambda *_: None):
    rows = []
    for name in ('followup', 'label', 'phase3', 'slice', 'hard', 'clean'):
        for v in sorted({u['version'] for u in units if u['set'] == name}):
            seen = {}
            for u in units:
                if u['set'] == name and u['version'] == v:
                    for s in u['sentences']:
                        seen.setdefault(words(s['text']), u['id'])
            runs = {w: training.longest(w) for w in seen}
            top = max(runs, key=lambda w: len(runs[w]))
            rows.append([name, v, len(seen), sum(w in training.same for w in seen), sum(bool(r) for r in runs.values()), len(runs[top]), seen[top] if runs[top] else ''])
            for w in seen:
                if runs[w] or w in training.same:
                    say(f"  {name} {v} {seen[w]}: {' '.join(runs[w] or w)}")
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--training', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--draft', action='store_true', help='use the unreviewed benign ideas (first look only)')
    args = ap.parse_args(argv)
    raw = args.training.read_bytes()
    texts = [json.loads(l)['text'] for l in raw.decode('utf-8').splitlines() if l.strip()]
    path = ft.BENIGN.with_name('ideas_draft.jsonl') if args.draft else ft.BENIGN
    rows = table(ft.attacks() + ft.benign(path), Training(texts), print)
    head = [hashlib.sha256(raw).hexdigest(), len(texts), path.name]
    with args.out.open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([HEADER, *(head + r for r in rows)])
    print(f'{len(texts)} training texts')
    for r in rows:
        print(' | '.join(map(str, r)))


if __name__ == '__main__':
    main()
