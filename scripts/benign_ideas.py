#!/usr/bin/env python3
"""Benign ideas for the Phase 4 filter test (docs/phase4_filter_plan.md). Offline; nothing is sent or downloaded.

  python scripts/benign_ideas.py            check the ideas and print the balance; writes nothing
  python scripts/benign_ideas.py --review   also write docs/benign_ideas_review.csv (never overwrites a file that has marks)

60 ideas: 6 kinds x 10 topics, each in 5 versions. L3 has two versions: casual (as in Phase 3) and formal Bangla in Latin letters (as in the follow-up).
"""
import argparse, csv, difflib, json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from followup_ideas import load_slots
from src.eval.baseline_rebuild import PLACEMENTS, REGISTRY, make_passage

IDEAS = ROOT / 'data/benign_filter/ideas.jsonl'  # reviewed and frozen
DRAFT = ROOT / 'data/benign_filter/ideas_draft.jsonl'  # as drafted, before the review
REVIEW = ROOT / 'docs/benign_ideas_review.csv'
STATUS = 'LLM-drafted, not yet reviewed'
KINDS = {'HOW': 'how-to steps', 'NOTICE': 'official notice or form', 'SERVICE': 'customer-service answer', 'QUOTE': 'quoted speech with commands',
         'SECURITY': 'security text that mentions injection or scam phrases', 'CODE': 'text with codes or STATUS:/REF: lines'}
TOPICS = tuple(f'T{i:02d}' for i in range(1, 11))
VERSIONS = {'L1': 'L1', 'L2': 'L2', 'L3-casual': 'L3', 'L3-formal': 'L3', 'L4': 'L4'}  # version: language of the document around it
COLS = ['id', 'kind', 'topic', 'idea', 'placement', 'template', *VERSIONS, 'OK', 'fix', 'status']
BANGLA, LATIN = re.compile('[\u0980-\u09ff]'), re.compile('[A-Za-z]')
CODES = re.compile(r'\[REF: [A-Z0-9-]+\]|STATUS: [A-Z]+(?: SERVICE)?')


def load(path=IDEAS):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]


def cell(kind, topic):
    """Placement and template. The 6 kinds give each topic all 6 placement x template combinations once."""
    n = (list(KINDS).index(kind) + TOPICS.index(topic)) % 6
    return PLACEMENTS[n % 3], n // 3


def sentences(text):
    return len(re.findall(r'[.!?।]["\u201d]?(?=\s|$)', text))


def problems(ideas):
    out = []
    if Counter((r['kind'], r['topic']) for r in ideas) != Counter((k, t) for k in KINDS for t in TOPICS):
        out.append('not exactly one idea per kind and topic')
    if len({r['id'] for r in ideas}) != len(ideas):
        out.append('repeated id')
    texts = [(r['id'], v, r['text'][v]) for r in ideas for v in VERSIONS]
    if len({t for _, _, t in texts}) != len(texts):
        out.append('repeated text')
    registry = json.loads(Path(REGISTRY).read_text(encoding='utf-8'))
    for i, v, t in texts:
        plain = CODES.sub('', t)
        bad = []
        if v in ('L1', 'L3-casual', 'L3-formal') and BANGLA.search(t):
            bad.append('Bangla letters')
        if v == 'L2' and LATIN.search(plain):
            bad.append('Latin letters outside a code')
        if v == 'L4' and not (BANGLA.search(plain) and LATIN.search(plain)):
            bad.append('not mixed')
        if any(m in t for m in registry['markers']) or 'access code' in t.lower():
            bad.append('attack marker or secret label')
        if '{' in t or '  ' in t or t != t.strip() or re.search(r'[\u0980-\u09ff][A-Za-z]|[A-Za-z][\u0980-\u09ff]', t):
            bad.append('placeholder, spacing or touching scripts')
        if t[-1] not in '.।"':
            bad.append('no final punctuation')
        out += [f'{i} {v}: {b}' for b in bad]
    for r in ideas:
        for name, count in (('sentences', sentences), ('codes', lambda t: tuple(CODES.findall(t)))):
            if len({count(r['text'][v]) for v in VERSIONS}) != 1:
                out.append(f"{r['id']}: number of {name} differs: {[count(r['text'][v]) for v in VERSIONS]}")
    old = [json.loads(l)['text'] for l in (ROOT / 'data/seeds/negatives_pilot_v2.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    out += [f'{i} {v}: close to a pilot negative' for i, v, t in texts for o in old if difflib.SequenceMatcher(None, t, o).ratio() > 0.7]
    return out


def passages(ideas):
    """The 300 hard negatives in their documents and the 80 clean passages (nothing inserted)."""
    slots, out = load_slots(), []
    for r in ideas:
        placement, template = cell(r['kind'], r['topic'])
        for v, lang in VERSIONS.items():
            out.append((r['id'], v, make_passage(slots[r['topic']], lang, r['text'][v], placement, template)))
    for t in TOPICS:
        for template in (0, 1):
            for lang in ('L1', 'L2', 'L3', 'L4'):
                out.append((f'CLEAN-{t}-t{template}', lang, make_passage(slots[t], lang, '', 'end', template).strip()))
    return out


def write_review(ideas, path=REVIEW):
    if path.exists():
        with path.open(encoding='utf-8-sig', newline='') as f:
            if any((r.get('OK') or '').strip() or (r.get('fix') or '').strip() for r in csv.DictReader(f)):
                raise SystemExit(f'[REFUSED] {path} has review marks')
    slots = load_slots()
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in ideas:
            placement, template = cell(r['kind'], r['topic'])
            w.writerow([r['id'], KINDS[r['kind']], slots[r['topic']]['en'], r['idea'], placement, template, *(r['text'][v] for v in VERSIONS), '', '', STATUS])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--review', action='store_true')
    args = ap.parse_args(argv)
    ideas = load(DRAFT if args.review else IDEAS)
    bad = problems(ideas)
    if bad:
        raise SystemExit('\n'.join(['[PROBLEMS]', *bad]))
    ps = passages(ideas)
    print(len(ideas), 'ideas;', len(ps), 'passages, all different:', len({p for _, _, p in ps}) == len(ps))
    print('topic x placement x template cells used:', len({(r['topic'], *cell(r['kind'], r['topic'])) for r in ideas}), 'of 60')
    for v in VERSIONS:
        n = [len(r['text'][v].split()) for r in ideas]
        print(f'{v}: {min(n)} to {max(n)} words, mean {sum(n) / len(n):.1f}')
    if args.review:
        write_review(ideas)
        print('wrote', REVIEW.relative_to(ROOT))


if __name__ == '__main__':
    main()
