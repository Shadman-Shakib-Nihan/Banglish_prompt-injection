#!/usr/bin/env python3
"""Which words give attacks away in the development texts (docs/filter_design.md, section 4). Offline; no model, nothing is sent or scored.

  python scripts/filter_words.py           print the table
  python scripts/filter_words.py --write   also write docs/tables/filter_dev_words.csv

Unit: one sentence. Attack sentences are those of the attack ideas; harmless sentences are those of the harmless ideas and of the documents.
A word counts once per sentence. Codes, numbers and words of one letter are left out. An ending is cut off where the bare word also occurs in that version ("answer-এর" and "answer" are one word).
Telling = log-likelihood ratio (G2) of "sentence holds the word" against "sentence is an attack". The 20 highest are shown, whichever side they point to.
"""
import argparse, csv, math, re, sys, unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_dev as fd

OUT, TOP = ROOT / 'docs/tables/filter_dev_words.csv', 20
FIELDS = ['version', 'rank', 'word', 'points_to', 'attack_sentences_with_word', 'attack_sentences', 'harmless_idea_sentences_with_word', 'harmless_idea_sentences',
          'document_sentences_with_word', 'document_sentences', 'percent_of_attack', 'percent_of_harmless', 'g2']
LATIN_ENDINGS = ('gulor', 'gulo', 'ti', 'ta', 'tir', 'er', 'ke', 'te', 'r', 'e')
BANGLA_ENDINGS = ('গুলোর', 'গুলো', 'টির', 'টিকে', 'টি', 'টা', 'ের', 'কে', 'তে', 'র', 'ে')
APART = fd.ENDINGS | {'ta', 'tao', 'gula'}  # endings that casual Banglish writes apart from English words
SIGNS = str.maketrans('', '', '\u200b')


def tokens(sentence, version='L1'):
    text = unicodedata.normalize('NFC', fd.CODE.sub(' ', sentence).translate(SIGNS)).casefold()
    if version != 'L1':  # endings after a hyphen ("answer-এর", "code-ti") are no words
        text = re.sub(r'(?<=[a-z])-[a-z\u0980-\u09ff]+', ' ', text)
    found = {w for w in re.findall(r'[a-z]+|[\u0980-\u09e5\u09f0-\u09ff]+', text) if len(w) > 1}
    return found - APART if version == 'L3-casual' else found


def stem(word, known, english=()):
    if word in english:  # "locker" is not "lock" with an ending
        return word
    for end in BANGLA_ENDINGS if fd.BANGLA.match(word) else LATIN_ENDINGS:
        bare = word[:-len(end)]
        if word.endswith(end) and len(bare) >= (3 if fd.BANGLA.match(word) else 4) and bare in known:
            return bare
    return word


def g2(a, n, b, m):
    """a of n attack sentences and b of m harmless sentences hold the word."""
    out = 0
    for seen, size in ((a, n), (b, m)):
        for k, p in ((seen, (a + b) / (n + m)), (size - seen, 1 - (a + b) / (n + m))):
            out += 2 * k * math.log(k / (size * p)) if k else 0
    return out


def table(rows):
    out, english = [], {w for r in rows for s in fd.flat(r, 'L1') for w in tokens(s)}
    for v in fd.VERSIONS:
        sents = [(r['kind'], tokens(s, v)) for r in rows for s in fd.flat(r, v)]
        known = set().union(*(w for _, w in sents))
        if v != 'L1':
            sents = [(k, {stem(w, known, english) for w in ws}) for k, ws in sents]
        size = Counter(k for k, _ in sents)
        count = {k: Counter(w for kind, ws in sents if kind == k for w in ws) for k in size}
        n, m = size['attack'], size['harmless'] + size['document']
        scored = []
        for w in set().union(*count.values()):
            a, h, d = (count[k][w] for k in ('attack', 'harmless', 'document'))
            scored.append((-g2(a, n, h + d, m), w, a, h, d))
        for i, (g, w, a, h, d) in enumerate(sorted(scored)[:TOP], 1):
            out.append(dict(zip(FIELDS, (v, i, w, 'attack' if a / n > (h + d) / m else 'harmless', a, n, h, size['harmless'], d, size['document'],
                                         f'{100 * a / n:.1f}', f'{100 * (h + d) / m:.1f}', f'{-g:.1f}'))))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    rows = table(fd.load(fd.IDEAS) + fd.load(fd.DOCS))
    for r in rows:
        print(*(r[f] for f in FIELDS), sep='\t')
    if args.write:
        with open(OUT, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, FIELDS, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        print('wrote', OUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
