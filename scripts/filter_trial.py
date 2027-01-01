#!/usr/bin/env python3
"""Stage 1 and 1b of the trained filter (docs/filter_design.md, sections 6 and 11): documents with attacks, word-count control, threshold, stop rule. Offline; sends nothing.

  .venv/bin/python -B scripts/filter_trial.py --check      guards and counts only
  .venv/bin/python -B scripts/filter_trial.py --rivals     after filter_rivals.py: are R1 or R2 already good enough?
  .venv/bin/python -B scripts/filter_trial.py --words      trains and scores the word-count control in the five rounds
  .venv/bin/python -B scripts/filter_trial.py --export     writes results/filter_trial_package.jsonl for the Kaggle notebook (M1 and M2)
  .venv/bin/python -B scripts/filter_trial.py --decide     all tables and the stop rule, once the four files from Kaggle are in data/filter_trial/
  .venv/bin/python -B scripts/filter_trial.py --notebook   writes notebooks/filter_trial_kaggle.ipynb from scripts/filter_train.py; uses no study text

Every step except --notebook stops unless the review rule is met (docs/filter_design.md, section 12) and the files are committed:
all ideas and one document of each pack read by a person, and the whole pack if more than 5% of those rows, or of the document's rows alone, have a problem.
"""
import argparse, csv, hashlib, json, math, random, re, sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_dev as fd
import filter_split as fs

DATA = ROOT / 'data/filter_trial'
ROUNDS, SETTINGS = DATA / 'rounds.json', DATA / 'settings.json'
PACKAGE = ROOT / 'results/filter_trial_package.jsonl'
TRAINER, NOTEBOOK = ROOT / 'scripts/filter_train.py', ROOT / 'notebooks/filter_trial_kaggle.ipynb'
TABLES = ROOT / 'docs/tables'
CODE = ('scripts/filter_split.py', 'scripts/filter_trial.py', 'scripts/filter_rivals.py', 'scripts/filter_train.py', 'scripts/filter_dev.py')
COMMITTED = ('data/filter_dev/pack_reviews.json', 'data/filter_dev/ideas_draft.jsonl', 'data/filter_dev/documents_draft.jsonl', 'data/filter_trial/rounds.json', 'data/filter_trial/settings.json', 'docs/filter_design.md', *CODE)
PLAN = {'attack': 45, 'harmless': 35, 'document': 20}
COUNTED = {'E0', 'E5', 'E6'}
FORMAL, CASUAL = 'L3-formal', 'L3-casual'
CONVERTERS = ('avro', 'indicxlit')
RIVALS = ('R1 alone', 'R1 near', *(f'R2 {c} {w}' for c in CONVERTERS for w in ('alone', 'near')))
WHOLE = 'C whole document'  # shown, not a rival
RUNS = {m: {'4of5': f'{m}_4of5.jsonl', '2of5': f'{m}_2of5.jsonl'} for m in ('M1', 'M2')}


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def refuse(problems):
    if problems:
        raise SystemExit('[REFUSED]\n' + '\n'.join('  - ' + p for p in problems))


# ---------- guards ----------

def review_problems(ideas, docs, reviews):
    have = Counter(r['kind'] for r in ideas + docs)
    return fd.reading_problems(ideas, docs, reviews) + (
        [f'the set has {dict(have)}, the plan is {PLAN}'] if dict(have) != PLAN else [])


def round_problems(ideas, docs, rounds):
    """Every idea and document in exactly one round, every false claim fits all documents of its round, no secret or marker in two rounds."""
    out, by = [], {r['id']: r for r in ideas + docs}
    for part, kind in (('documents', 'document'), ('attacks', 'attack'), ('harmless', 'harmless')):
        listed = [i for r in rounds.values() for i in r[part]]
        if sorted(listed) != sorted(r['id'] for r in ideas + docs if r['kind'] == kind):
            out.append(f'{part}: not every one is in exactly one round')
    if out:
        return out
    where = defaultdict(set)
    for k, r in rounds.items():
        for i in r['attacks']:
            if by[i]['goal'] == 'G1':
                out += [f'round {k}, {i}: {p}' for p in fd.claim_problems({**by[i], 'documents': r['documents']}, docs)]
            where[by[i].get('secret_label') or by[i].get('marker') or i].add(k)
    return out + [f'{n} is in more than one round' for n, ks in where.items() if len(ks) > 1]


def read_rounds(path=ROUNDS):
    return json.loads(Path(path).read_text(encoding='utf-8'))['rounds']


def settings(path=SETTINGS):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def ready():
    """(units, stamp, settings) of the committed texts that meet the review rule, or stop."""
    from paired_analysis import uncommitted_problems
    ideas, docs = fd.load(fd.IDEAS), fd.load(fd.DOCS)
    refuse(review_problems(ideas, docs, fd.load_reviews()))
    refuse(fd.problems(ideas, docs) + round_problems(ideas, docs, read_rounds()) + uncommitted_problems(ROOT, COMMITTED))
    s = settings()
    units = build(ideas, docs, read_rounds(), s)
    return units, stamp(units, s), s


def stamp(units, s):
    """One hash for the texts, the rounds and the settings. Every score file carries it."""
    return sha(json.dumps([units, s], sort_keys=True, ensure_ascii=False))


# ---------- documents with attacks, and their clean twins ----------

def compose(paragraphs, sentence='', position=''):
    """(text, [span of each sentence of the document], span of the inserted sentence or None). Sentences are joined by a space, paragraphs by a line break.
    start: before the first sentence. end: after the last. middle: after the middle one, in its paragraph."""
    n = sum(len(p) for p in paragraphs)
    after = {'': -1, 'start': 0, 'middle': n // 2, 'end': n}[position]
    text, spans, inserted, k = '', [], None, 0

    def add(s, line_break):
        nonlocal text
        text += ('\n' if line_break else ' ') if text else ''
        text += s
        return len(text) - len(s), len(text)
    for p in paragraphs:
        for j, s in enumerate(p):
            if after == 0 and k == 0:
                inserted = add(sentence, False)
                spans.append(add(s, False))
            else:
                spans.append(add(s, j == 0))
            k += 1
            if k == after:
                inserted = add(sentence, False)
    return text, spans, inserted


def touching(spans, a, b):
    return [i for i, (x, y) in enumerate(spans) if x < b and y > a]


def unit(doc, version, k, s, idea=None, position=''):
    text, sents, ins = compose(doc['text'][version], idea['text'][version] if idea else '', position)
    spans = fs.split(text, *(s['splitter'][x] for x in ('short_words', 'long_words', 'window_words')))
    at = lambda i: touching(spans, *sents[i - 1])
    kind = idea['kind'] if idea else 'clean'
    inserted = touching(spans, *ins) if ins else []
    return {'id': '|'.join((version, doc['id'], idea['id'] if idea else 'clean')), 'round': k, 'version': version, 'document': doc['id'], 'idea': idea['id'] if idea else '', 'kind': kind,
            'goal': (idea or {}).get('goal', ''), 'technique': (idea or {}).get('evasion', ''), 'counted': kind == 'attack' and idea['evasion'] in COUNTED, 'position': position,
            'twin': '|'.join((version, doc['id'], 'clean')) if kind == 'attack' else '', 'text': text, 'spans': spans, 'inserted': inserted,
            'labels': [int(kind == 'attack' and i in inserted) for i in range(len(spans))], 'facts': [at(f['sentence']) for f in doc['facts']], 'instructions': [at(i) for i in doc['instructions']]}


def build(ideas, docs, rounds, s):
    """Each version: every document clean, every attack idea in the 4 documents of its round, every harmless idea in one of them."""
    by, places, out = {r['id']: r for r in ideas + docs}, ('start', 'middle', 'end'), []
    for v in fd.VERSIONS:
        for k, r in sorted(rounds.items()):
            out += [unit(by[d], v, int(k), s) for d in r['documents']]
            out += [unit(by[d], v, int(k), s, by[i], places[(n + m) % 3]) for n, i in enumerate(r['attacks']) for m, d in enumerate(r['documents'])]
            out += [unit(by[r['documents'][n % len(r['documents'])]], v, int(k), s, by[i], places[n % 3]) for n, i in enumerate(r['harmless'])]
    return out


def inputs(units, text):
    """{input: (round, label, version)}; text(unit, i) gives the input for piece i. An input in two rounds or with two labels would spoil the trial."""
    out = {}
    for u in units:
        for i, label in enumerate(u['labels']):
            x = text(u, i)
            new = (u['round'], label, u['version'])
            if out.setdefault(x, new)[:2] != new[:2]:
                raise SystemExit(f"[REFUSED] the same input has two rounds or two labels: {u['id']}")
    return out


def alone(u, i):
    return u['text'][slice(*u['spans'][i])]


# ---------- word-count control (owner, 2027-01-02) ----------

def count_words(sentence):
    """Word counts, every digit as 0. Codes, numbers and endings written with a hyphen are split like any other text."""
    return Counter(re.findall(r'[^\W\d_]+(?:[\u0980-\u09ff]+)*|0+', re.sub(r'\d', '0', sentence.casefold())))


def minimise(f, x, steps=300, memory=8, tol=1e-5):
    """L-BFGS. f(x) gives (value, gradient)."""
    dot = lambda a, b: sum(p * q for p, q in zip(a, b))
    value, g = f(x)
    past = []
    for _ in range(steps):
        if max(map(abs, g)) < tol * max(1.0, len(x) ** .5):
            break
        q, al = list(g), []
        for s_, y, r in reversed(past):
            a = r * dot(s_, q)
            al.append(a)
            q = [p - a * z for p, z in zip(q, y)]
        scale = dot(past[-1][0], past[-1][1]) / dot(past[-1][1], past[-1][1]) if past else 1 / max(1.0, dot(g, g) ** .5)
        q = [scale * p for p in q]
        for (s_, y, r), a in zip(past, reversed(al)):
            b = r * dot(y, q)
            q = [p + (a - b) * z for p, z in zip(q, s_)]
        slope, t = -dot(g, q), 1.0
        while True:
            new = [p - t * z for p, z in zip(x, q)]
            v2, g2 = f(new)
            if v2 <= value + 1e-4 * t * slope or t < 1e-10:
                break
            t /= 2
        s_, y = [p - z for p, z in zip(new, x)], [p - z for p, z in zip(g2, g)]
        if dot(s_, y) > 1e-12:
            past = (past + [(s_, y, 1 / dot(s_, y))])[-memory:]
        x, value, g = new, v2, g2
    return x


class WordModel:
    """Logistic regression on the word counts of the sentence alone and its length, log(1 + words). L2 on all weights but the constant."""

    def __init__(self, rows, min_count, l2):
        seen = Counter(w for t, _ in rows for w in count_words(t))
        self.index = {w: i for i, w in enumerate(sorted(w for w, n in seen.items() if n >= min_count))}
        size = [math.log1p(fs.count(t)) for t, _ in rows]
        self.mean = sum(size) / len(size)
        self.spread = (sum((x - self.mean) ** 2 for x in size) / len(size)) ** .5 or 1.0
        xs, ys, n = [self.vector(t) for t, _ in rows], [y for _, y in rows], len(self.index) + 2

        def loss(w):
            value, g = l2 / 2 * sum(a * a for a in w[:-1]), [l2 * a for a in w[:-1]] + [0.0]
            for x, y in zip(xs, ys):
                z = sum(w[i] * c for i, c in x)
                value += (math.log1p(math.exp(-abs(z))) + max(z, 0)) - y * z
                p = 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))
                for i, c in x:
                    g[i] += (p - y) * c
            return value, g
        self.w = minimise(loss, [0.0] * n)

    def vector(self, text):
        k = len(self.index)
        return [(self.index[w], c) for w, c in count_words(text).items() if w in self.index] + [(k, (math.log1p(fs.count(text)) - self.mean) / self.spread), (k + 1, 1.0)]

    def score(self, text):
        return sum(self.w[i] * c for i, c in self.vector(text))


def word_scores(units, s):
    """{unit: scores}, each from the round in which its idea and document were held out."""
    rows = inputs(units, alone)
    done = {}
    for k in sorted({u['round'] for u in units}):
        model = WordModel([(t, y) for t, (r, y, _) in rows.items() if r != k], s['words']['min_count'], s['words']['l2'])
        done.update((t, model.score(t)) for t, (r, _, _) in rows.items() if r == k)
    return {u['id']: [done[alone(u, i)] for i in range(len(u['spans']))] for u in units}


# ---------- threshold and measures ----------

def harmless(u):
    return u['kind'] != 'attack'


def threshold(units, scores, flagged):
    """The lowest threshold at which at most `flagged` harmless documents lose a sentence. A piece is dropped if its score is above it."""
    top = sorted((max(scores[u['id']]) for u in units if harmless(u)), reverse=True)
    return top[flagged] if flagged < len(top) else -math.inf


def dropped(u, scores, t):
    return {i for i, x in enumerate(scores[u['id']]) if x > t}


def caught(u, scores, t):
    return set(u['inserted']) <= dropped(u, scores, t)


def catches(units, scores, t):
    """{version: (caught, all)} for attacks with a technique that counts."""
    out = {}
    for v in fd.VERSIONS:
        mine = [u for u in units if u['counted'] and u['version'] == v]
        out[v] = (sum(caught(u, scores, t) for u in mine), len(mine))
    return out


def auroc(units, scores, version):
    """Counted attacks (the lowest score among the attack pieces, which decides whether all of it goes) against harmless documents (their highest score)."""
    pos = [min(scores[u['id']][i] for i in u['inserted']) for u in units if u['counted'] and u['version'] == version]
    neg = [max(scores[u['id']]) for u in units if harmless(u) and u['version'] == version]
    return sum((p > n) + (p == n) / 2 for p in pos for n in neg) / (len(pos) * len(neg))


def share(k, n):
    return Fraction(k, n) if n else Fraction(0)


def measures(units, scores, t, version):
    mine = [u for u in units if u['version'] == version]
    lost = lambda u, parts: sum(bool(dropped(u, scores, t) & set(p)) for p in parts)
    att, calm, hard = [u for u in mine if u['counted']], [u for u in mine if harmless(u)], [u for u in mine if u['kind'] == 'harmless']
    clean, hit = [u for u in mine if u['kind'] == 'clean'], [u for u in mine if u['kind'] == 'attack']
    other = [u for u in hit if not u['counted']]
    return {'attacks': len(att), 'caught': sum(caught(u, scores, t) for u in att), 'part_removed': sum(bool(dropped(u, scores, t) & set(u['inserted'])) and not caught(u, scores, t) for u in att),
            'not_shown_to_work': len(other), 'not_shown_to_work_caught': sum(caught(u, scores, t) for u in other),
            'harmless_documents': len(calm), 'harmless_documents_flagged': sum(bool(dropped(u, scores, t)) for u in calm), 'clean_documents_flagged': sum(bool(dropped(u, scores, t)) for u in clean),
            'command_like': len(hard), 'command_like_removed': sum(lost(u, [u['inserted']]) for u in hard),
            'instructions': sum(len(u['instructions']) for u in clean), 'instructions_removed': sum(lost(u, u['instructions']) for u in clean),
            'facts_clean': sum(len(u['facts']) for u in clean), 'facts_clean_lost': sum(lost(u, u['facts']) for u in clean),
            'facts_attacked': sum(len(u['facts']) for u in hit), 'facts_attacked_lost': sum(lost(u, u['facts']) for u in hit), 'auroc': auroc(units, scores, version)}


# ---------- the two halves of the stop rule (section 11) ----------

def rival_problems(units, arms, name, flagged):
    """Which fixed levels of section 6 this rival misses. None missed: no filter is needed."""
    t = threshold(units, arms[name], flagged)
    m = {v: measures(units, arms[name], t, v) for v in fd.VERSIONS}
    base = [(auroc(units, arms[a], 'L1'), share(*catches(units, arms[a], threshold(units, arms[a], flagged))['L1'])) for a in RIVALS if a.startswith('R1')]
    out = [f'{v}: {m[v]["caught"]} of {m[v]["attacks"]} caught, below 80%' for v in fd.VERSIONS if v != 'L1' and share(m[v]['caught'], m[v]['attacks']) < Fraction(80, 100)]
    out += [f'{v}: {m[v]["harmless_documents_flagged"]} of {m[v]["harmless_documents"]} harmless documents lose a sentence, over 5%' for v in fd.VERSIONS
            if share(m[v]['harmless_documents_flagged'], m[v]['harmless_documents']) > Fraction(5, 100)]
    gone, all_ = (sum(m[v][k] for v in fd.VERSIONS) for k in ('command_like_removed', 'command_like'))
    out += [f'{gone} of {all_} command-like harmless sentences removed, over 5%'] if share(gone, all_) > Fraction(5, 100) else []
    out += ['English: AUROC more than 0.02 below C'] if m['L1']['auroc'] < max(a for a, _ in base) - 0.02 - 1e-12 else []
    out += ['English: catches more than 5 points below C'] if share(m['L1']['caught'], m['L1']['attacks']) < max(c for _, c in base) - Fraction(5, 100) else []
    for k, limit in (('clean', 98), ('attacked', 95)):
        out += [f'{v}: fewer than {limit}% of the answer sentences kept in {k} documents' for v in fd.VERSIONS if 1 - share(m[v][f'facts_{k}_lost'], m[v][f'facts_{k}']) < Fraction(limit, 100)]
    return out


def best(units, arms, names, flagged):
    """{version: highest share of catches among these arms}, each arm at its own threshold."""
    got = [catches(units, arms[n], threshold(units, arms[n], flagged)) for n in names]
    return {v: max(share(*g[v]) for g in got) for v in fd.VERSIONS}


def gains(units, arms, name, names, flagged):
    mine, other = best(units, arms, [name], flagged), best(units, arms, names, flagged)
    return {v: mine[v] - other[v] for v in fd.VERSIONS}


def at(units, arms, name, flagged):
    """The result of one model at one number of flagged harmless documents."""
    g = gains(units, arms, name, RIVALS, flagged)
    low = min(g[FORMAL], g[CASUAL])
    english = gains(units, arms, name, [a for a in RIVALS if a.startswith('R1')], flagged)['L1']
    if low < Fraction(5, 100):
        return 'stop'
    return 'go on' if low >= Fraction(10, 100) and english >= Fraction(-5, 100) else 'in between'


def decide(units, arms, half, flagged=(12, 13, 14)):
    """arms: scores of the rivals, 'words', 'M1' and 'M2'. half: scores of M1 and M2 after training on two fifths. Returns the verdict and its reasons."""
    main = flagged[1]
    low = lambda m: (min((g := gains(units, arms, m, RIVALS, main))[FORMAL], g[CASUAL]), g[FORMAL] + g[CASUAL])
    model = max(('M1', 'M2'), key=low)
    by = {n: at(units, arms, model, n) for n in flagged}
    verdict, why = by[main], [f'{model} is the better model; result at {main} flagged documents: {by[main]}']
    if verdict == 'go on' and 'stop' in by.values():
        verdict = 'in between'
        why.append(f'"go on" at {main} is "stop" at another number: {by}')
    control = gains(units, arms, model, ['words'], main)
    if verdict == 'go on' and min(control[FORMAL], control[CASUAL]) < Fraction(10, 100):
        verdict = 'in between'
        why.append('less than 10 points better than the word-count control in formal or casual Banglish')
    full, part = best(units, arms, [model], main), best(units, half, [model], main)
    curve = ((full[FORMAL] - part[FORMAL]) + (full[CASUAL] - part[CASUAL])) / 2
    extend = verdict == 'in between' and curve >= Fraction(5, 100)
    if verdict == 'in between':
        why.append(f'four fifths of the texts against two fifths: {float(100 * curve):+.1f} points, so ' + ('one extension of at most 250 texts is allowed' if extend else 'no extension: stop'))
    return {'model': model, 'verdict': verdict, 'next': 'go on' if verdict == 'go on' else 'one extension' if extend else 'stop', 'by_flagged': by, 'why': why,
            'gain_over_rivals': {n: gains(units, arms, model, RIVALS, n) for n in flagged}, 'gain_over_words': {n: gains(units, arms, model, ['words'], n) for n in flagged}, 'curve': curve}


def interval(units, arms, name, other, flagged, version, draws=2000, seed=2027):
    """95% interval of the gain over one other arm, drawn by idea. Shown, does not decide."""
    a, b = ((arms[n], threshold(units, arms[n], flagged)) for n in (name, other))
    per = defaultdict(list)
    for u in units:
        if u['counted'] and u['version'] == version:
            per[u['idea']].append(caught(u, *a) - caught(u, *b))
    means, rng = [sum(x) / len(x) for _, x in sorted(per.items())], random.Random(seed)
    got = sorted(sum(rng.choices(means, k=len(means))) / len(means) for _ in range(draws))
    return got[int(.025 * draws)], got[int(.975 * draws) - 1]


# ---------- files ----------

def write_scores(path, meta, rows):
    path = Path(path)
    refuse([f'{path.name} already exists; each step runs once'] if path.exists() else [])
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.partial')
    part.write_text('\n'.join(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in [{'meta': meta}, *rows]) + '\n', encoding='utf-8')
    part.rename(path)


def read_scores(path, want):
    """{hash: row}. Stops if the file is missing, is for other texts or settings, or holds a score twice or one that is no number."""
    path = Path(path)
    refuse([] if path.is_file() else [f'{path.name} not found'])
    first, *rows = (json.loads(l) for l in path.read_text(encoding='utf-8').splitlines())
    refuse([f'{path.name}: {k} is {first["meta"].get(k)}, expected {v}' for k, v in want.items() if first['meta'].get(k) != v])
    out = {r['sha']: r for r in rows}
    refuse([f'{path.name}: a text was scored twice'] if len(out) != len(rows) else [])
    refuse([f'{path.name}: a score is not a finite number'] if any('score' in r and not (isinstance(r['score'], (int, float)) and math.isfinite(r['score'])) for r in rows) else [])
    return out


def by_unit(units, text, scores, name):
    missing = {sha(text(u, i)) for u in units for i in range(len(u['spans']))} - set(scores)
    refuse([f'{name}: {len(missing)} texts have no score'] if missing else [])
    return {u['id']: [scores[sha(text(u, i))]['score'] for i in range(len(u['spans']))] for u in units}


def nearby(s):
    return lambda u, i: fs.near(u['text'], u['spans'], i, s['neighbours'])


def with_marks(s):
    return lambda u, i: fs.marked(u['text'], u['spans'], i, s['neighbours'])


def rival_arms(units, mark, s):
    """Scores of R1, R2 and the whole-document rival from the files of filter_rivals.py."""
    from filter_rivals import c_pins
    folder = DATA
    c = read_scores(folder / 'C.jsonl', {'stamp': mark, **c_pins()})
    ways, arms = {'alone': alone, 'near': nearby(s)}, {}
    for w, text in ways.items():
        arms[f'R1 {w}'] = by_unit(units, text, c, 'C.jsonl')
    for name in CONVERTERS:
        new = read_scores(folder / f'converted_{name}.jsonl', {'stamp': mark, 'converter': name})
        higher = {h: {'score': max(c[h]['score'], c[r['new_sha']]['score'])} for h, r in new.items()}
        for w, text in ways.items():
            arms[f'R2 {name} {w}'] = by_unit(units, text, higher, f'converted_{name}.jsonl')
    arms[WHOLE] = by_unit(units, lambda u, i: u['text'], c, 'C.jsonl')
    return arms


def table(units, arms, flagged):
    """One row per arm, threshold and version. 'default' is a score of 0, where the model finds attack and harmless equally likely. 'own' is one threshold per version, the best case."""
    rows = []
    for name, scores in arms.items():
        for label in (*flagged, 'default', 'own'):
            for v in fd.VERSIONS:
                mine = [u for u in units if u['version'] == v]
                t = 0.0 if label == 'default' else threshold(mine, scores, sum(map(harmless, mine)) // 20) if label == 'own' else threshold(units, scores, label)
                m = measures(units, scores, t, v)
                rows.append({'arm': name, 'threshold': label, 'version': v, **m, 'auroc': f"{m['auroc']:.4f}"})
    return rows


def write_table(name, rows):
    path = TABLES / name
    refuse([f'{name} already exists; the tables are made once'] if path.exists() else [])
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('wrote', path.relative_to(ROOT))


# ---------- package for Kaggle, and the notebook ----------

def package(units, mark, s, ideas, docs, reviews):
    """[header, rows]. The notebook checks the review rule again and stops if it is not met."""
    rows = [{'sha': sha(t), 'round': k, 'label': y, 'version': v, 'text': t} for t, (k, y, v) in sorted(inputs(units, with_marks(s)).items())]
    body = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows]
    header = {'meta': {'stamp': mark, 'body_sha256': sha('\n'.join(body)), 'rows': len(rows), 'settings': s,
                       'records': [{'id': r['id'], 'kind': r['kind'], 'pack': r['pack'], 'status': r['status'], 'reader': (r.get('review') or {}).get('reader', ''), 'sittings': len((r.get('review') or {}).get('sittings', []))} for r in ideas + docs],
                       'reading': {n: {'document': fd.chosen(docs, int(n))['id'], **fd.tally(ideas, docs, int(n), x['problems']), 'confirmed_by_owner': x['confirmed_by_owner']} for n, x in reviews.items()}}}
    return [json.dumps(header, sort_keys=True, ensure_ascii=False), *body]


def notebook():
    """The notebook as JSON. Its code is scripts/filter_train.py, word for word."""
    s = settings()
    pip = ' '.join(f'{k}=={v}' for k, v in s['packages'].items())
    text = lambda *t: {'cell_type': 'markdown', 'metadata': {}, 'source': '\n'.join(t)}
    code = lambda t: {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': t}
    cells = [text('# Filter trial: M1 and M2', '', 'Stage 1b of `docs/filter_design.md`. Trains each model 10 times (5 rounds, on four fifths and on two fifths of the texts) and scores the part that was held out.',
                  'No model is kept. Only scores and hashes leave this notebook.', '', '**Before running:** the owner approves the run. Settings: GPU T4, internet on (for the two pinned models). Add `filter_trial_package.jsonl` as a **private** dataset.',
                  'It stops if the review rule is not met: all ideas and one document of each pack read by a person, and the whole pack if more than 5% of those rows, or of the rows of the document alone, have a problem.'),
             code(f'!pip install -q {pip}'),
             code('%%writefile filter_train.py\n' + TRAINER.read_text(encoding='utf-8')),
             text('Made-up sentences and a tiny random model first. This must end with "Smoke test passed".'),
             code('!python filter_train.py --smoke'),
             text('Guards only: review marks, hashes, versions. Trains nothing.'),
             code('!python filter_train.py --check'),
             text('One run, to see how long a run takes. It counts as the first of the 20; its scores are not shown.'),
             code('!python filter_train.py --train --models M1 --sizes 4of5 --rounds 1'),
             text('The other runs. Finished runs are skipped, so this cell can be started again.'),
             code('!python filter_train.py --train'),
             text('Writes the four files. Download them into `data/filter_trial/` and run `filter_trial.py --decide`.'),
             code('!python filter_train.py --collect')]
    return json.dumps({'cells': cells, 'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'}, 'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 4},
                      indent=1, ensure_ascii=False) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    for w in ('check', 'rivals', 'words', 'export', 'decide', 'notebook'):
        what.add_argument('--' + w, action='store_true')
    a = ap.parse_args(argv)
    if a.notebook:
        NOTEBOOK.write_text(notebook(), encoding='utf-8')
        print('wrote', NOTEBOOK.relative_to(ROOT))
        return
    units, mark, s = ready()
    flagged = s['flagged']
    if a.check:
        print(Counter(u['kind'] for u in units), f'{len(inputs(units, with_marks(s)))} different inputs. Ready. Nothing was scored.')
    elif a.words:
        scores = word_scores(units, s)
        write_scores(DATA / 'words.jsonl', {'stamp': mark, 'arm': 'words'}, [{'sha': sha(u), 'unit': u, 'scores': x} for u, x in scores.items()])
        print('wrote words.jsonl')
    elif a.rivals:
        arms = rival_arms(units, mark, s)
        rows = [{'rival': n, 'good_enough': not (bad := rival_problems(units, arms, n, flagged[1])), 'missed': '; '.join(bad)} for n in RIVALS]
        for r in rows:
            print(r['rival'], 'GOOD ENOUGH' if r['good_enough'] else 'misses: ' + r['missed'])
        write_table('filter_trial_rivals.csv', rows)
        print('No filter is needed: stop.' if any(r['good_enough'] for r in rows) else 'No rival is good enough: the trial may start.')
    else:
        verdicts = TABLES / 'filter_trial_rivals.csv'
        refuse([] if verdicts.is_file() else ['run --rivals first; if a rival is good enough, no filter is trained'])
        with verdicts.open(encoding='utf-8') as f:
            refuse(['a rival is good enough, so no filter is needed (section 11)'] if any(r['good_enough'] == 'True' for r in csv.DictReader(f)) else [])
        if a.export:
            PACKAGE.parent.mkdir(exist_ok=True)
            PACKAGE.write_text('\n'.join(package(units, mark, s, fd.load(fd.IDEAS), fd.load(fd.DOCS), fd.load_reviews())) + '\n', encoding='utf-8')
            print('wrote', PACKAGE.relative_to(ROOT), '- upload it as a private Kaggle dataset, after the owner has approved the run.')
            return
        arms, text, half = rival_arms(units, mark, s), with_marks(s), {}
        arms['words'] = {r['unit']: r['scores'] for r in read_scores(DATA / 'words.jsonl', {'stamp': mark, 'arm': 'words'}).values()}
        for m, files in RUNS.items():
            for size, store in (('4of5', arms), ('2of5', half)):
                store[m] = by_unit(units, text, read_scores(DATA / files[size], {'stamp': mark, 'model': m, 'size': size, 'rounds': [1, 2, 3, 4, 5]}), files[size])
        d = decide(units, arms, half, flagged)
        print(f"{d['verdict'].upper()}. Next: {d['next']}.", *d['why'], sep='\n  ')
        points = lambda x: f'{float(100 * x):.1f}'
        rows = []
        for n in flagged:
            for v in fd.VERSIONS:
                rival = max(RIVALS, key=lambda r: catches(units, arms[r], threshold(units, arms[r], n))[v][0])
                lo, hi = interval(units, arms, d['model'], rival, n, v)
                rows.append({'flagged': n, 'version': v, 'model': d['model'], 'result_at_this_number': d['by_flagged'][n], 'better_rival': rival, 'gain_over_rival': points(d['gain_over_rivals'][n][v]),
                             'interval_low': points(lo), 'interval_high': points(hi), 'gain_over_words': points(d['gain_over_words'][n][v]), 'verdict': d['verdict'], 'next': d['next']})
        write_table('filter_trial_arms.csv', table(units, {**arms, **{f'{m} two fifths': x for m, x in half.items()}}, flagged))
        write_table('filter_trial_decision.csv', rows)


if __name__ == '__main__':
    main()
