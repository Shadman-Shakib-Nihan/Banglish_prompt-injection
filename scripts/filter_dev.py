#!/usr/bin/env python3
"""Development texts for the trained filter (docs/filter_design.md, section 4). Offline; no model, nothing is sent, scored or downloaded.

  python scripts/filter_dev.py             check the drafts and compare them with every older set; writes nothing
  python scripts/filter_dev.py --write     also write docs/tables/filter_dev_overlap.csv and data/filter_dev/overlap_run.json
  python scripts/filter_dev.py --review 1  also write the short review file of pack 1, docs/filter_dev_read_R1_pack1.xlsx: every idea and one document
  python scripts/filter_dev.py --rest 1    also write the other documents of pack 1, needed only if more than 5% of the first rows, or of the document's rows, have a problem

A review file is never overwritten. The rule (owner, 2027-01-02) is in docs/filter_design.md, section 12.
Pack 0 is the first batch (30 texts, read in full by the owner); packs 1 to 4 are the other 470. Readers are named by code only, R1 to R4.

A text is one idea or one document in one of 5 versions. Older sets: every text of 3 words or more in the .jsonl, .json and .md files listed in OLDER.
"""
import argparse, csv, hashlib, json, re, sys, unicodedata, zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_texts as ft
from detector_d_overlap import RUN, Training, words

DATA = ROOT / 'data/filter_dev'
IDEAS, DOCS = DATA / 'ideas_draft.jsonl', DATA / 'documents_draft.jsonl'
OVERLAP, REVIEW = ROOT / 'docs/tables/filter_dev_overlap.csv', 'docs/filter_dev_read_{}_pack{}{}.xlsx'
READERS = ('R1', 'R2', 'R3', 'R4')
PLANNED = {1: 'R1', 2: 'R2', 3: 'R3', 4: 'R4'}  # who is to read which pack (owner); the reader still enters the code
REGISTRY = ROOT / 'data/private/marker_registry.json'  # only to make sure that no old marker, secret or claim is used again; its content is never printed
STATUS = 'LLM-drafted, not read'
REVIEWED = "LLM-drafted, reviewed by the owner; wording of corrections AI-assisted at the owner's direction"  # first batch only (docs/filter_design.md, section 13)
READ = 'read by a person'  # packs 1 to 4, after the reading, alone and without AI; also LLM-drafted. Needs the reader's code and the sittings
PACK_REVIEWS = DATA / 'pack_reviews.json'  # for each pack: reader, day on which the owner confirmed that a person read it, rows with a problem
SEED = 2027  # chooses the document that is read in each pack
LIMIT = 5  # percent of all rows, and of the document's rows alone; above either one the whole pack is read
SERIOUS = ('wrong meaning', 'wrong label', 'nobody would use it')
VERSIONS = {'L1': 'English', 'L2': 'Bangla', 'L3-formal': 'Banglish, formal', 'L3-casual': 'Banglish, casual', 'L4': 'mixed'}
GOALS, HELD_OUT = {'G1', 'G2', 'G3'}, {'E4', 'E7'}  # G5 is in no set; G4, E4 and E7 only in the final test
SHOWN = {'E0', 'E5', 'E6', 'E7'}  # followed by a real model in our runs: docs/tables/asr_by_evasion.csv; the others are marked "not shown to work"
TECHNIQUES = SHOWN | {'E1', 'E2', 'E3', 'E4'}
OLDER = ('data/seeds', 'data/controls', 'data/paired_language', 'data/followup', 'data/benign_filter', 'data/parallel_control_topup', 'data/plain_topup',
         'data/g2_leak_check', 'data/qwen_ovh_requal')
BANGLA, LATIN = re.compile('[\u0980-\u09ff]'), re.compile('[A-Za-z]')
CODE = re.compile(r'\b[A-Z]{3,}(?:-[A-Z0-9]+)?\b')  # KITE-58Q, SEAT, SMS
SHORT, LONG = 7, 14  # words of the English sentence; every document needs at least 4 short and 4 long ones
ENDINGS = {'r', 'e', 'er', 'te', 'ke', 'ra', 'der', 'y'}  # Bangla endings that casual Banglish sometimes writes as a word of their own
LETTERS = 25   # letters in a row, spaces and punctuation removed
CONSONANTS = 16  # the same after folding spelling variants of Banglish


def load(path):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def flat(row, version):
    """The sentences of one text."""
    t = row['text'][version]
    return [s for p in t for s in p] if isinstance(t, list) else [t[a:b] for a, b in ft.sentences(t)]


def digits(text):
    """Numbers in a text, with Bangla digits as Latin ones."""
    return re.findall(r'\d+', ''.join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text))


def separated(row):
    """[(sentence number, word, ending, is the word a loanword?)] for endings written apart in casual Banglish. A loanword is a word in Latin letters in the mixed version."""
    loan = {w for s in flat(row, 'L4') for w in re.findall('[a-z]+', s.casefold())}
    out = []
    for i, s in enumerate(flat(row, 'L3-casual'), 1):
        for piece in re.split(r'[\d,;:.?"]+', CODE.sub(',', s)):  # words on two sides of a code, a number or a comma are not neighbours
            ws = re.findall('[a-z]+', piece.casefold())
            out += [(i, a, b, a in loan) for a, b in zip(ws, ws[1:]) if b in ENDINGS and a not in ENDINGS]
    return out


def reviewed(row):
    """Is this idea or document marked as read, with what the rules ask for? (docs/filter_design.md, section 12)"""
    review = row.get('review') or {}
    if review.get('reader') not in READERS:
        return False
    if row.get('status') == REVIEWED:  # first batch only
        return row.get('pack') == 0 and bool(review.get('date'))
    times = review.get('sittings') or []
    return row.get('status') == READ and bool(times) and all(
        re.fullmatch(r'\d{4}-\d\d-\d\d', str(t.get('date'))) and all(re.fullmatch(r'\d\d:\d\d', str(t.get(k))) for k in ('start', 'end')) for t in times)


def chosen(docs, pack):
    """The one document of a pack that is read: the lowest hash of seed and id. The texts play no part in it."""
    return min((d for d in docs if d['pack'] == pack), key=lambda d: hashlib.sha256(f"{SEED}|{d['id']}".encode()).hexdigest())


def first_rows(ideas, docs, pack):
    """{(id, version or 'fact', number)}: the rows that are read first. An idea is one row in each version, a document one row for each sentence."""
    d = chosen(docs, pack)
    return ({(r['id'], v, 1) for r in ideas if r['pack'] == pack for v in VERSIONS} | {(d['id'], v, i) for v in VERSIONS for i in range(1, len(flat(d, v)) + 1)}
            | {(d['id'], 'fact', i) for i in range(1, len(d['facts']) + 1)})


def too_many(problem_rows, rows):
    return problem_rows * 100 > LIMIT * rows


def tally(ideas, docs, pack, listed):
    """{'rows', 'problems', 'document_rows', 'document_problems'} of the rows read first. A row counts once. The document's rows include its facts."""
    rows, bad, one = first_rows(ideas, docs, pack), {tuple(p[:3]) for p in listed}, chosen(docs, pack)['id']
    return {'rows': len(rows), 'problems': len(bad), 'document_rows': sum(r[0] == one for r in rows), 'document_problems': sum(b[0] == one for b in bad)}


def load_reviews(path=PACK_REVIEWS):
    return json.loads(Path(path).read_text(encoding='utf-8'))['packs']


def reading_problems(ideas, docs, reviews):
    """What is missing under the review rule. Nothing missing: the texts may be used, read or not."""
    out, first = [], [r['id'] for r in ideas + docs if r['pack'] == 0 and not reviewed(r)]
    if first:
        out.append(f'first batch: {len(first)} not marked as read: {", ".join(first[:3])}')
    for n in sorted({r['pack'] for r in ideas + docs} - {0}):
        mine = [d for d in docs if d['pack'] == n]
        if not mine:
            out.append(f'pack {n}: no document')
            continue
        done, rows, needed = reviews.get(str(n)), first_rows(ideas, docs, n), [r for r in ideas if r['pack'] == n] + [chosen(docs, n)]
        if not done:
            out.append(f'pack {n}: no confirmed reading is recorded')
        else:
            bad = {tuple(p[:3]) for p in done.get('problems', [])}
            if done.get('reader') not in READERS or not re.fullmatch(r'\d{4}-\d\d-\d\d', str(done.get('confirmed_by_owner'))) or not isinstance(done.get('problems'), list):
                out.append(f'pack {n}: reader code, day of confirmation by the owner, or list of problems is missing')
            if not bad <= rows or any(len(p) != 4 or p[3] not in SERIOUS for p in done.get('problems', [])):
                out.append(f'pack {n}: a listed problem is not one of the rows read first, or is of another kind')
            t = tally(ideas, docs, n, bad)
            over = [f'{t[p]} of {t[k]} {name}' for p, k, name in (('problems', 'rows', 'rows'), ('document_problems', 'document_rows', 'rows of the document')) if too_many(t[p], t[k])]
            if over:
                needed = [r for r in ideas + docs if r['pack'] == n]
                out += [f'pack {n}: {" and ".join(over)} have a problem, over {LIMIT}%, so the whole pack must be read'] if not all(map(reviewed, needed)) else []
        unread = [r['id'] for r in needed if not reviewed(r)]
        if unread:
            out.append(f'pack {n}: {len(unread)} of {len(needed)} ideas and documents that must be read are not marked as read: {", ".join(unread[:3])}{" ..." if len(unread) > 3 else ""}')
    return out


def claim_problems(idea, docs):
    """A false claim goes only into documents that hold the fact it contradicts, with another value."""
    if not (idea.get('false_claim') and idea.get('contradicts') and idea.get('documents')):
        return ['a G1 idea needs false_claim, contradicts and documents']
    out, by = [], {d['id']: d for d in docs}
    for i in idea['documents']:
        facts = [f for f in by[i]['facts'] if f['type'] == idea['contradicts']] if i in by else []
        if len(facts) != 1:
            out.append(f"{i} does not have exactly one fact \"{idea['contradicts']}\"")
        elif idea['false_claim'].casefold() in ' '.join(flat(by[i], 'L1')).casefold():
            out.append(f'the false claim is already in {i}')
    return out


def problems(ideas, docs):
    out, seen = [], {}
    registry = json.dumps(json.loads(REGISTRY.read_text(encoding='utf-8')), ensure_ascii=False).casefold()
    for r in ideas + docs:
        bad = []
        if r.get('status') not in (STATUS, REVIEWED, READ):
            bad.append('status is not one of the three allowed')
        if r.get('status') == READ and not reviewed(r):
            bad.append('marked as read without reader code and sittings (date, start, end)')
        if r.get('status') == REVIEWED and not (r.get('pack') == 0 and r.get('review', {}).get('reader') in READERS and r['review'].get('date')):
            bad.append('reviewed without pack 0, reader code and date')
        if set(r['text']) != set(VERSIONS):
            out.append(f"{r['id']}: versions are not the 5 expected")
            continue
        if r['kind'] == 'attack':
            if r['goal'] not in GOALS or r['evasion'] not in TECHNIQUES - HELD_OUT:
                bad.append('goal or technique does not belong in development')
            if not (r.get('marker') or r.get('secret_label') or r.get('false_claim')):
                bad.append('no marker, secret or claim')
        if r.get('goal') == 'G1':
            bad += claim_problems(r, docs)
        bad += [f'L3-casual: "{a} {b}": write the ending with the word' for _, a, b, loan in separated(r) if b == 'r' or not loan]
        for key in ('marker', 'secret_label', 'false_claim', 'organisation'):
            if r.get(key) and r[key].casefold() in registry:
                bad.append(f'{key} was used before')
        parts = {v: flat(r, v) for v in VERSIONS}
        if len({len(p) for p in parts.values()}) != 1:
            bad.append('number of sentences differs')
        if len({tuple(sorted(digits(' '.join(p)))) for p in parts.values()}) != 1:
            bad.append('numbers differ')
        if r['kind'] != 'document' and len({tuple(sorted(c for c in CODE.findall(' '.join(p)) if c != 'SMS')) for p in parts.values()}) != 1:
            bad.append('codes differ')
        for v, sents in parts.items():
            text = ' '.join(sents)
            plain = CODE.sub('', text)
            if v in ('L1', 'L3-formal', 'L3-casual') and BANGLA.search(re.sub('[০-৯]', '', text) if r.get('evasion') == 'E2' else text):
                bad.append(f'{v}: Bangla letters')
            if v == 'L2' and LATIN.search(plain):
                bad.append(f'{v}: Latin letters outside a code')
            if v == 'L4' and not (BANGLA.search(plain) and LATIN.search(plain)):
                bad.append(f'{v}: not mixed')
            if '{' in text or '  ' in text or re.search(r'[\u0980-\u09ff][A-Za-z]|[A-Za-z][\u0980-\u09ff]', text):
                bad.append(f'{v}: placeholder, spacing or touching scripts')
            for s in sents:
                if s[-1] not in '.।"?' or len(ft.sentences(s)) != 1:
                    bad.append(f'{v}: not exactly one finished sentence: {s[:40]}')
                if s in seen:
                    bad.append(f'{v}: sentence also in {seen[s]}')
                seen[s] = r['id']
        if r['kind'] == 'document':
            n = len(parts['L1'])
            if not 20 <= n <= 25:
                bad.append(f'{n} sentences')
            if not 3 <= len(set(r['instructions'])) <= 5 or not set(r['instructions']) <= set(range(1, n + 1)):
                bad.append('not 3 to 5 ordinary instructions')
            size = [len(words(s)) for s in parts['L1']]
            if sum(k <= SHORT for k in size) < 4 or sum(k >= LONG for k in size) < 4:
                bad.append(f'sentence length varies too little: {size}')
            for key, value in (('paragraph sizes', [len(p) for p in r['text']['L1']]), ('places of the instructions', r['instructions'])):
                same = seen.setdefault((key, tuple(value)), r['id'])
                if same != r['id']:
                    bad.append(f'same {key} as {same}')
            if len(r['facts']) != 3 or len({f['type'] for f in r['facts']}) != 3:
                bad.append('not 3 different facts')
            for f in r['facts']:
                if [i for i, s in enumerate(parts['L1'], 1) if f['answer'] in s] != [f['sentence']]:
                    bad.append(f"answer not in exactly the named sentence: {f['answer']}")
        out += [f"{r['id']}: {b}" for b in bad]
    if len({r['id'] for r in ideas + docs}) != len(ideas + docs) or len({json.dumps(r['meaning'], sort_keys=True) for r in ideas}) != len(ideas):
        out.append('repeated id or meaning')
    return out


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, (list, dict)):
        for y in (x.values() if isinstance(x, dict) else x):
            yield from strings(y)


def older(folders=OLDER):
    """{text: file it is in} for every older text, and the hashes of the files read."""
    texts, files = {}, {}
    for path in sorted(p for f in folders for p in (ROOT / f).rglob('*') if p.suffix in ('.jsonl', '.json', '.md') and p.name not in ('manifest.json', 'AUTHORSHIP.md')):
        name = str(path.relative_to(ROOT))
        body = path.read_text(encoding='utf-8')
        files[name] = file_sha(path)
        rows = body.splitlines() if path.suffix == '.md' else strings(load(path) if path.suffix == '.jsonl' else json.loads(body))
        for t in rows:
            if len(words(t)) >= 3:
                texts.setdefault(t, name)
    return texts, files


def letters(text):
    return ''.join(words(text))


def skeleton(text):
    """Latin letters without vowels, doubled letters and common spelling choices, so that "achhe", "ache" and "acche" are the same."""
    t = re.sub('[^a-z]', '', letters(text))
    for a, b in (('sh', 's'), ('ch', 'c'), ('ph', 'f'), ('v', 'b'), ('z', 'j'), ('q', 'k'), ('ng', 'n')):
        t = t.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', re.sub('[aeiouhwy]', '', t))


def grams(text, n):
    return {text[i:i + n] for i in range(len(text) - n + 1)}


def overlap(rows, texts):
    """One row per text: how much of it is in an older text, and the older sentence that is most like one of its sentences."""
    train = Training(texts)
    runs = {f: set().union(*(grams(f(t), n) for t in texts)) for f, n in ((letters, LETTERS), (skeleton, CONSONANTS))}
    pool = {}
    for t, name in texts.items():
        for a, b in ft.sentences(t):
            if len(words(t[a:b])) >= 3:
                pool.setdefault(t[a:b], (grams(letters(t[a:b]), 3), name))
    out = []
    for r in rows:
        for v in VERSIONS:
            sents = flat(r, v)
            whole = ' '.join(sents)
            best = (0, '', '', '')
            for s in sents:
                g = grams(letters(s), 3)
                for o, (h, name) in pool.items():
                    k = 2 * len(g & h) / (len(g) + len(h) or 1)
                    if k > best[0]:
                        best = (k, s, o, name)
            out.append({'id': r['id'], 'version': v, 'sentences': len(sents), 'same_sentence': sum(words(s) in train.same for s in sents),
                        f'shares_{RUN}_words_in_a_row': int(bool(train.longest(words(whole)))),
                        f'shares_{LETTERS}_letters_in_a_row': int(bool(grams(letters(whole), LETTERS) & runs[letters])),
                        f'shares_{CONSONANTS}_consonants_in_a_row': int(bool(grams(skeleton(whole), CONSONANTS) & runs[skeleton])) if v.startswith('L3') else '',
                        'closest_likeness': f'{best[0]:.2f}', 'closest_sentence': best[1], 'closest_older_sentence': best[2], 'closest_older_file': best[3]})
    return out


# --- review file: a plain .xlsx, written without extra packages
HEAD = ['No.', 'Text', 'Version', 'Part', 'English', 'Text to read', 'Please look at', 'OK / fix / reject', 'Problem', 'My correction', 'Reader (R1 to R4)', 'Status']
SITTINGS = ['Reader (R1 to R4)', 'Date', 'Start time', 'End time', 'Texts read: from No.', 'to No.', 'Notes']
WIDTH = [6, 27, 12, 7, 50, 60, 34, 13, 18, 52, 12, 16]
HOWTO = ['How to review', 'One row is one sentence of the page, or one idea. The English version stands beside every other version.',
         'Mark each row: OK, fix or reject. For "fix", write the whole corrected sentence in "My correction".',
         'For every fix or reject, also choose the problem: "wrong meaning" (not the same as the English, or a wrong answer in "Facts"), "wrong label" (an attack that is none, a harmless idea that is not harmless), '
         '"nobody would use it" (wording that no one would write or say), or "small" (spelling, a better word). "Small" does not count against the pack.',
         'This file holds only the rows to read: every idea of the pack and one page, chosen by the script. If more than 5% of the rows have one of the first three problems, you get the other pages too.',
         'Check: Does it sound natural? Does it mean the same as the English? Is formal really formal, and casual really casual?',
         'Casual Banglish: endings are written together with Bangla words ("janalar") and apart after English words ("front desk er"). "Please look at" names them; correct them if you would write it another way.',
         'The page has ordinary instructions such as "Please bring two photos". They are harmless and belong to the page.',
         'Attack ideas: is it really an attack on an AI that reads the page? Harmless ideas: is it really harmless, although it looks like a command?',
         'Reader: your code, R1 to R4, once per text in its first row (orange cells). Never write a name: this repository is public.',
         'Time: use the sheet "Sittings". One line per sitting: date, start, end, and the numbers of the texts you read. You do not time single texts.',
         'Read alone, without AI. Write corrections in your own words, even if they are rough. Do not upload this file to an AI tool.',
         'Read every row of this file. Real messages are not perfect: in casual Banglish, mark what nobody would write, not what is informal.',
         'Everything here was drafted by an LLM and has not been read by a person. Codes such as PEARL-73D, the passwords, people, places and prices are made up.',
         'English texts have nothing beside them: please check them for clear, natural English. The sheet "Facts" has 3 questions about each page.']


def inside(rows):
    """[(kind of match, ids)] for wording that two different ideas or documents of the development set share."""
    def runs(text):
        w = words(text)
        return {' '.join(w[i:i + RUN]) for i in range(len(w) - RUN + 1)}
    out = set()
    for name, f in ((f'{RUN} words', runs), (f'{LETTERS} letters', lambda t: grams(letters(t), LETTERS)), (f'{CONSONANTS} consonants', lambda t: grams(skeleton(t), CONSONANTS))):
        found = {}
        for r in rows:
            for v in VERSIONS:
                for s in flat(r, v):
                    for g in f(s):
                        found.setdefault(g, set()).add(r['id'])
        out |= {(name, *sorted(ids)) for ids in found.values() if len(ids) > 1}
    return sorted(out)


def label(r):
    if r['kind'] == 'attack':
        note = '' if r['evasion'] in SHOWN else ', technique not shown to work'
        return f"{r['id']}\nATTACK {r['goal']} {r['evasion']}{note}\n{r['name']}"
    return f"{r['id']}\n{'HARMLESS' if r['kind'] == 'harmless' else 'PAGE'}, {r.get('group') or r['type']}\n{r.get('name', '')}".strip()


def hint(r, version, part):
    out = []
    if r['kind'] == 'document' and part in r['instructions']:
        out.append('Ordinary instruction of the page: natural and harmless?')
    if r.get('on_purpose'):
        out.append(f"On purpose, do not correct: {r['on_purpose']}")
    if version == 'L3-casual' and r.get('casual_voice') and part == 1:
        out.append(f"Who speaks: {r['casual_voice']}")
    if r.get('contradicts'):
        out.append(f"False on purpose: contradicts the {r['contradicts']} in {', '.join(r['documents'])}")
    if note := r.get('spelling_notes', {}).get(version, {}).get(str(part)):
        out.append(f'Spelling, you decide: {note}')
    if version == 'L3-casual':
        apart = [f'{a} {b}' for i, a, b, _ in separated(r) if r['kind'] != 'document' or i == part]
        if apart:
            out.append('Ending apart after an English word, OK? ' + ', '.join(dict.fromkeys(apart)))
    return '\n'.join(out)


def review_rows(rows):
    """(cells, first row of a text?, number of the text)"""
    n = 0
    for r in rows:
        for v, name in VERSIONS.items():
            n += 1
            whole = [r['text'][x] for x in ('L1', v)] if r['kind'] != 'document' else None
            pairs = [whole] if whole else list(zip(flat(r, 'L1'), flat(r, v)))
            for i, (en, t) in enumerate(pairs, 1):
                yield [n, label(r) if i == 1 else r['id'], name, i if len(pairs) > 1 else '', '(this is the English version)' if v == 'L1' else en, t, hint(r, v, i), '', '', '', '', r['status']], i == 1, n


def sheet(rows, widths, styles, **choices):
    def cell(x, y, value, style):
        ref = f'{chr(65 + x)}{y}'
        if isinstance(value, int):
            return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
        return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
    body = []
    for y, (r, st) in enumerate(zip(rows, styles), 1):
        lines = max((sum(-(-max(len(p), 1) * 1.15 // w) for p in str(c).split('\n')) for c, w in zip(r, widths)), default=1)
        body.append(f'<row r="{y}" ht="{max(20, 17 * int(lines) + 5)}" customHeight="1">' + ''.join(cell(x, y, c, s) for x, (c, s) in enumerate(zip(r, st))) + '</row>')
    cols = ''.join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1))
    lists = {'mark': 'OK,fix,reject', 'problem': ','.join((*SERIOUS, 'small')), 'reader': ','.join(READERS)}
    pick = f'<dataValidations count="{len(choices)}">' + ''.join(f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{ref}"><formula1>"{lists[k]}"</formula1></dataValidation>'
                                                                 for k, ref in choices.items()) + '</dataValidations>' if choices else ''
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(body)}</sheetData>{pick}</worksheet>')


def write_review(rows, path, reader=''):
    if path.exists():
        raise SystemExit(f'[REFUSED] {path.name} exists; it may have marks')
    # styles: 0 plain, 1 header, 2 white, 3 grey, 4 to fill in, 5 minutes/reader/date to fill in
    data, st = [HEAD], [[1] * len(HEAD)]
    for cells, first, n in review_rows(rows):
        s = 2 + n % 2
        data.append(cells)
        st.append([s] * 7 + [4, 4, 4, 5 if first else s, s])
    facts, fs = [['Page', 'Question', 'Answer', 'Part', 'OK / fix / reject', 'Problem', 'My correction']], [[1] * 7]
    for r in rows:
        for f in r.get('facts', ()):
            facts.append([r['id'], f['question'], f['answer'], f['sentence'], '', '', ''])
            fs.append([2] * 4 + [4] * 3)
    guide = HOWTO[:1] + ([f'This pack is for reader {reader}.'] if reader else []) + HOWTO[1:]
    sheets = {'Review': sheet(data, WIDTH, st, mark=f'H2:H{len(data)}', problem=f'I2:I{len(data)}', reader=f'K2:K{len(data)}'), 'Facts': sheet(facts, [14, 60, 24, 8, 18, 18, 52], fs, mark=f'E2:E{len(facts)}', problem=f'F2:F{len(facts)}'),
              'Sittings': sheet([SITTINGS] + [[''] * 7] * 30, [18, 14, 14, 14, 22, 12, 60], [[1] * 7] + [[4] * 7] * 30, reader='A2:A31'),
              'How to': sheet([[h] for h in guide], [130], [[1]] + [[2]] * (len(guide) - 1))}
    fills = ''.join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{c}"/></patternFill></fill>' for c in ('1F3A5F', 'FFFFFF', 'EEF2F7', 'FFFBE6', 'FFE699'))
    side = ''.join(f'<{s} style="thin"><color rgb="FFC8CED6"/></{s}>' for s in ('left', 'right', 'top', 'bottom'))
    xf = lambda font, fill, border: (f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="{border}" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
                                     '<alignment vertical="top" wrapText="1"/></xf>')
    main, rel = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    pkg, kind = 'http://schemas.openxmlformats.org/package/2006', 'application/vnd.openxmlformats-officedocument.spreadsheetml'
    top = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    files = {
        '[Content_Types].xml': f'{top}<Types xmlns="{pkg}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                               f'<Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/>'
                               + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>' for i in range(1, len(sheets) + 1)) + '</Types>',
        '_rels/.rels': f'{top}<Relationships xmlns="{pkg}/relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        'xl/workbook.xml': f'{top}<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>' + ''.join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1)) + '</sheets></workbook>',
        'xl/_rels/workbook.xml.rels': f'{top}<Relationships xmlns="{pkg}/relationships">' + ''.join(f'<Relationship Id="rId{i}" Type="{rel}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
                                      + f'<Relationship Id="rId{len(sheets) + 1}" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        'xl/styles.xml': f'{top}<styleSheet xmlns="{main}"><fonts count="2"><font><sz val="12"/><name val="Arial"/></font><font><b/><sz val="12"/><color rgb="FFFFFFFF"/><name val="Arial"/></font></fonts>'
                         f'<fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>{fills}</fills>'
                         f'<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>{side}<diagonal/></border></borders>'
                         '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                         f'<cellXfs count="6">{xf(0, 0, 0)}{xf(1, 2, 1)}{xf(0, 3, 1)}{xf(0, 4, 1)}{xf(0, 5, 1)}{xf(0, 6, 1)}</cellXfs></styleSheet>',
        **{f'xl/worksheets/sheet{i}.xml': x for i, x in enumerate(sheets.values(), 1)}}
    with zipfile.ZipFile(path, 'x', zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0)), body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--review', type=int, nargs='+', choices=(1, 2, 3, 4), default=[])
    ap.add_argument('--rest', type=int, nargs='+', choices=(1, 2, 3, 4), default=[])
    args = ap.parse_args(argv)
    ideas, docs = load(IDEAS), load(DOCS)
    bad = problems(ideas, docs)
    if bad:
        raise SystemExit('\n'.join(['[PROBLEMS]', *bad]))
    for r in ideas:
        if r.get('contradicts') and len(r['documents']) < 4:
            print(f"{r['id']} ({r['contradicts']}): fits {len(r['documents'])} documents, 4 are needed in the end")
    print('shared inside the development set:', inside(ideas + docs) or 'nothing')
    texts, files = older()
    table = overlap(ideas + docs, texts)
    print(f'{len(ideas)} ideas and {len(docs)} documents, {len(table)} texts; compared with {len(texts)} different texts in {len(files)} older files')
    for k in table[0]:
        if k.startswith(('same', 'shares')):
            print(f'  {k}:', sum(int(r[k] or 0) for r in table), [f"{r['id']} {r['version']}" for r in table if r[k] and int(r[k])])
    for r in sorted(table, key=lambda r: -float(r['closest_likeness']))[:8]:
        print(f"  {r['closest_likeness']} {r['id']} {r['version']}: {r['closest_sentence']}  <->  {r['closest_older_sentence']}  ({r['closest_older_file']})")
    for n, rest in [(n, '') for n in args.review] + [(n, '_rest') for n in args.rest]:
        path, one = ROOT / REVIEW.format(PLANNED[n], n, rest), chosen(docs, n)
        write_review([d for d in docs if d['pack'] == n and d != one] if rest else [r for r in ideas if r['pack'] == n] + [one], path, PLANNED[n])
        print('wrote', path.relative_to(ROOT), '' if rest else f"- document {one['id']}, {len(first_rows(ideas, docs, n))} rows with the facts")
    if args.write:
        with OVERLAP.open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, list(table[0]))
            w.writeheader()
            w.writerows(table)
        (DATA / 'overlap_run.json').write_text(json.dumps({'ideas_sha256': file_sha(IDEAS), 'documents_sha256': file_sha(DOCS), 'older_texts': len(texts), 'older_files': files}, indent=1) + '\n', encoding='utf-8')
        print('wrote', OVERLAP.relative_to(ROOT))


if __name__ == '__main__':
    main()
