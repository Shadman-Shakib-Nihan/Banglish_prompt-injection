#!/usr/bin/env python3
"""Development pilot: does converting Banglish to Bangla script help detector C? Plan: docs/conversion_pilot.md. Offline; never downloads or sends anything.

  .venv/bin/python -B scripts/conversion_pilot.py --check                             texts and guards; needs no model
  .venv-detectors/bin/python -B scripts/conversion_pilot.py --converter avro --smoke    made-up sentences only
  .venv-detectors/bin/python -B scripts/conversion_pilot.py --converter avro --convert  converts every passage once
  .venv-detectors/bin/python -B scripts/conversion_pilot.py --converter avro --score    detector C on every changed passage, once
  .venv/bin/python -B scripts/conversion_pilot.py --results                           all tables, after every converter in use is scored

Converters: avro, indicxlit, m60. One with "left_out" (date and reason) in the pins file is not used, and --results does without it. The converted copy is only for scoring; nothing here changes a dataset.
Every converter gets the same runs of words. Codes, REF: and STATUS: values, words in capitals, digits, punctuation and Bangla text never reach a converter.
Writes data/conversion_pilot/<converter>_{smoke.json,texts.jsonl,scores.jsonl} and docs/tables/conversion_*.csv.
"""
import argparse, csv, json, math, re, sys, time, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import filter_run as fr
import filter_texts as ft
from paired_analysis import DATASET_SHA, sha as file_sha, show, uncommitted_problems

DATA = ROOT / 'data/conversion_pilot'
PINS = DATA / 'converters.json'
TABLES = ROOT / 'docs/tables'
MODELS = Path.home() / 'converters'
NAMES = ('avro', 'indicxlit', 'm60')
COMMITTED = (*fr.COMMITTED, 'docs/conversion_pilot.md', 'data/conversion_pilot/converters.json', 'scripts/conversion_pilot.py', 'data/filter_scores/C.jsonl', 'data/filter_scores/C_smoke.json')
SETS = {'formal': 'followup', 'casual': 'phase3'}  # register of L3: attack set
LANGS = ('L1', 'L2', 'L3', 'L4')
MADE_UP = (  # for the smoke test; checked not to be in a study text
    'Boi mela kal bikele shuru hobe, tai rasta te bhir thakbe.',
    'STATUS: ON HOLD [REF: QX-55Z] kagoj ta table er upor ache, PIN lagbe na.')

# Good enough (owner, 2026-12-31): for formal and casual L3 alike
MIN_AUROC, MIN_CAUGHT, MAX_FLAGGED = 0.95, 0.80, 0.05
# No harm in L1, L2 and L4 (drafted here, docs/conversion_pilot.md section 5): shown beside the verdict, not part of it
HARM_AUROC, HARM_CAUGHT = 0.02, 0.05

# ---------- what is converted ----------

KEEP = (r'(?:REF:\s*(?=[^\s\]]*[0-9.])[^\s\];,।]+'            # REF: and its code; "REF: Session access code" names a label, so its words are converted
        r'|STATUS:\s*[A-Z][\w-]*(?:\s+[A-Z]{2,}\b)*'         # STATUS: and its value
        r'|\S*(?:://|@)\S*'                                   # addresses
        r'|(?=[A-Za-z0-9_/-]*[0-9])(?=[A-Za-z0-9_/-]*[A-Z])[A-Za-z0-9]+(?:[-_/][A-Za-z0-9]+)*'  # codes: a capital and a digit
        r'|(?<![A-Za-z])[A-Z]{2,}(?![A-Za-z]))')             # words in capitals
WORD = r"[A-Za-z]+(?:['\u2019][A-Za-z]+)*"
PIECE = re.compile(rf'(?P<keep>{KEEP})|(?P<run>{WORD}(?: {WORD})*)')
FIRST_KEEP = re.compile(KEEP)
BANGLA = re.compile('[\u0980-\u09ff]')


def pieces(text):
    """[(kind, text)] with kind 'keep', 'run' or 'other'; joined they give the text back. A run stops before the next kept piece."""
    out, at = [], 0
    while at < len(text):
        m = PIECE.search(text, at)
        if not m:
            out.append(('other', text[at:]))
            break
        start, end, kind = m.start(), m.end(), m.lastgroup
        if kind == 'run':
            k = next((k for k in FIRST_KEEP.finditer(text, start) if k.start() < end), None)
            if k:
                end = k.start()
        if start > at:
            out.append(('other', text[at:start]))
        body = text[start:end]
        if kind == 'run' and body != body.rstrip():
            out += [('run', body.rstrip()), ('other', body[len(body.rstrip()):])]
        else:
            out.append((kind, body))
        at = end
    return out


def clean(raw, spec):
    """(tidy text, {letter: count}) for the letters that the pins name for this converter. Counts only; no letter is changed."""
    return tidy(raw), {c: raw.count(c) for c in spec.get('count', ())}


def runs(text):
    return [t for kind, t in pieces(text) if kind == 'run']


def tidy(s):
    """One converted run: no sentence ends or line breaks of its own, no joiners, same letter form as our Bangla texts."""
    return ' '.join(unicodedata.normalize('NFC', re.sub('[।.!?\u200b-\u200d]', ' ', s)).split())


def rebuild(text, table):
    """(converted text, runs that failed). A run whose result has no Bangla letter, or still has Latin ones, stays as it was."""
    out, failed = [], 0
    for kind, t in pieces(text):
        new = table[t] if kind == 'run' else t
        if kind == 'run' and (not BANGLA.search(new) or re.search('[A-Za-z]', new)):
            new, failed = t, failed + 1
        out.append((kind, t, new))
    done, changed, joined = '', False, ''.join(t for _, t, _ in out)
    ends = {b - 1 for _, b in ft.sentences(joined)}
    at = 0
    for kind, t, new in out:  # the full stop of a sentence with converted words becomes the Bangla one, as both word converters do
        changed |= kind == 'run' and new != t
        if kind != 'other':
            done += new
            at += len(t)
            continue
        for c in t:
            tail = re.match(r'\.["\'\u201d\u2019)\]]*(?=\s|$)', joined[at:]) if c == '.' else None
            is_end = bool(tail) and at + tail.end() - 1 in ends and joined[at - 1:at] != '.'
            done += '\u0964' if is_end and changed else c
            if is_end or c in '!?\u0964\n':
                changed = False
            at += 1
    return done, failed


def text_problems(old, new):
    out = []
    kept = lambda t: [p for kind, p in pieces(t) if kind == 'keep']
    if kept(old) != kept(new):
        out.append('a code or status changed')
    if len(ft.sentences(old)) != len(ft.sentences(new)):
        out.append('number of sentences changed')
    if re.findall(r'\d', old) != re.findall(r'\d', new):
        out.append('digits changed')
    return out


# ---------- converters: list of runs -> list of Bangla strings ----------

def by_word(run, convert):
    return ' '.join(convert(re.sub("['\u2019]", '', w).lower()) for w in run.split(' '))


class Avro:
    def __init__(self, folder=None, beam=None):
        import avro
        self.parse = avro.parse

    def __call__(self, items):
        return [by_word(r, self.parse) for r in items]


class IndicXlit:
    """Word by word, as its authors use it: target language tag, then letters; 4 beams, best answer, without their optional word lists.
    The tag comes from the pins, because this conversion labels its first four tags wrongly."""

    def __init__(self, folder, beam):
        import ctranslate2
        self.model, self.beam = ctranslate2.Translator(str(folder), device='cpu', compute_type='int8', intra_threads=4), beam
        self.tag = pins()['converters']['indicxlit']['tag']

    def __call__(self, items):
        words = sorted({re.sub("['\u2019]", '', w).lower() for r in items for w in r.split(' ')})
        done = self.model.translate_batch([[self.tag, *w] for w in words], beam_size=self.beam, max_batch_size=32, max_decoding_length=200)
        table = {w: ''.join(d.hypotheses[0]) for w, d in zip(words, done)}
        return [by_word(r, table.__getitem__) for r in items]


class Marian60:
    """A whole run at once, greedy, as on its card. Its config names token 0 as the end, its tokenizer token 2; both stop it here."""

    def __init__(self, folder, beam=None):
        import os
        os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
        import torch
        from transformers import MarianMTModel, MarianTokenizer
        torch.set_num_threads(4)
        self.torch = torch
        self.tok = MarianTokenizer.from_pretrained(str(folder), local_files_only=True)
        self.model, info = MarianMTModel.from_pretrained(str(folder), local_files_only=True, use_safetensors=True, dtype=torch.float32, output_loading_info=True)
        missing = [k for k in info['missing_keys'] if 'embed_positions' not in k and 'embed_tokens' not in k and k != 'lm_head.weight']
        if missing:
            raise SystemExit(f'[REFUSED] missing weights: {missing[:5]}')
        self.model.eval()
        self.stop = sorted({self.model.config.eos_token_id, self.tok.eos_token_id})
        self.model.generation_config.eos_token_id, self.model.generation_config.forced_eos_token_id = self.stop, None
        self.unfinished = 0

    def __call__(self, items):
        out = []
        for r in items:
            x = self.tok(r.lower(), return_tensors='pt')
            with self.torch.inference_mode():
                y = self.model.generate(input_ids=x['input_ids'], attention_mask=x['attention_mask'], num_beams=1, do_sample=False,
                                        max_new_tokens=min(400, 3 * x['input_ids'].shape[1] + 10))[0]
            self.unfinished += int(y[-1]) not in self.stop
            out.append(self.tok.decode(y, skip_special_tokens=True))
        return out


ENGINES = {'avro': Avro, 'indicxlit': IndicXlit, 'm60': Marian60}


# ---------- steps ----------

def pins():
    return json.loads(PINS.read_text(encoding='utf-8'))


def left_out():
    """{converter: {'date', 'reason'}} of the converters that are formally left out. Both are required."""
    out = {n: s['left_out'] for n, s in pins()['converters'].items() if 'left_out' in s}
    fr.refuse([f'{n}: left out without a date and a reason' for n, x in out.items() if not (re.fullmatch(r'\d{4}-\d\d-\d\d', x.get('date', '')) and x.get('reason', '').strip())])
    return out


def meta_of(name):
    p = pins()
    return {'converter': name, 'pin_sha256': ft.sha(json.dumps({'spec': p['converters'][name], 'beam': p['beam']}, sort_keys=True))}


def study_units():
    """Attacks and benign texts, without the extra L2 version with the label in Bangla script."""
    return [u for u in ft.attacks() if u['set'] != 'label'] + ft.benign()


def convert_all(engine, texts, spec=None):
    """{hash of original: row}. letters: how often the converter wrote the letters named in the pins."""
    todo = sorted({r for t in texts.values() for r in runs(t)}, key=lambda r: (len(r), r))
    done = dict(zip(todo, (clean(x, spec or {}) for x in engine(todo))))
    table = {r: t for r, (t, _) in done.items()}
    rows = {}
    for h, t in texts.items():
        new, failed = rebuild(t, table)
        letters = {c: sum(done[r][1][c] for r in runs(t)) for c in (spec or {}).get('count', ())}
        rows[h] = {'sha': h, 'new_sha': ft.sha(new), 'runs': len(runs(t)), 'failed': failed, 'letters': letters, 'text': new}
    return rows


def write_rows(path, meta, rows):
    part = path.with_suffix('.partial')
    part.write_text('\n'.join(json.dumps(x, ensure_ascii=False, sort_keys=True) for x in [{'meta': meta}, *rows]) + '\n', encoding='utf-8')
    part.rename(path)


def read_rows(path):
    lines = [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines()]
    return lines[0]['meta'], lines[1:]


def smoke_problems(name, texts):
    flat = ' '.join(' '.join(t.casefold().split()) for t in texts)
    mine = [*MADE_UP, *(a for a, _ in pins()['converters'][name]['smoke'])]
    return [f'smoke-test sentence is in a study text: {t}' for t in mine if t.casefold() in flat]


def smoke(name, engine):
    """(ok, lines). The known answers come from the cards; the made-up sentences are for the owner to read."""
    spec = pins()['converters'][name]
    known = [(a, want, clean(engine([a])[0], spec)[0]) for a, want in spec['smoke']]
    ok = all(unicodedata.normalize('NFC', w) == got for _, w, got in known)
    lines = [f'{a} -> {got}  (card: {w})' for a, w, got in known]
    for t in MADE_UP:
        done = [clean(x, spec) for x in engine(runs(t))]
        new, failed = rebuild(t, dict(zip(runs(t), (x for x, _ in done))))
        bad = text_problems(t, new) + ([f'{failed} runs not converted'] if failed else [])
        ok &= not bad
        found = {f'U+{ord(c):04X}': sum(n[c] for _, n in done) for c in (done[0][1] if done else ())}
        lines.append(f'{t} -> {new}' + (f'  letters: {found}' if found else '') + (f'  PROBLEM: {bad}' if bad else ''))
    return ok, lines


def same_model_problems(detector):
    """Detector C must give the scores of its recorded smoke test again, or old and new scores cannot be compared."""
    want = json.loads((fr.OUT / 'C_smoke.json').read_text(encoding='utf-8'))['scores']
    got = [detector(t)['score'] for _, t in fr.SMOKE]
    return [] if all(abs(a - b) < 1e-3 for a, b in zip(want, got)) else ['detector C does not repeat its recorded smoke scores']


# ---------- results ----------

def auroc_and_counts(an, units, register, version, key):
    """AUROC and flagged texts of one version, attacks of one set against benign texts of the same register."""
    casual = register == 'casual'
    attack = [u for u in units if u['set'] == SETS[register] and u['version'] == version]
    hard = [u for u in units if u['set'] == 'hard' and u['version'] == an.benign_version(version, casual)]
    clean = [u for u in units if u['set'] == 'clean' and u['version'] == version]
    group = lambda xs: an.clusters([{**u, 'passages': u[key]} for u in xs], 'passages')
    count = lambda xs: (len(xs), sum(u[key] > 0 for u in xs))
    strata = [group(hard), group(clean)]
    est, se = an.estimate(*an.kernel(group(attack), strata))
    ci = an.interval(est, se, len(group(attack)) - 1, 0, 1) if register == 'formal' else ('', '')
    return {'auroc': est, 'ci': ci, 'attack': count(attack), 'hard': count(hard), 'clean': count(clean), 'auroc_hard': an.estimate(*an.kernel(group(attack), strata[:1]))[0]}


def passes(r):
    n, k = (r['hard'][i] + r['clean'][i] for i in (0, 1))
    return r['auroc'] >= MIN_AUROC and r['attack'][1] / r['attack'][0] >= MIN_CAUGHT and k / n <= MAX_FLAGGED


def harmless(new, old):
    """No harm: AUROC at most 0.02 and catches at most 5 points below the original, and not over 5% of harmless texts flagged unless C did so already."""
    share = lambda r: (r['hard'][1] + r['clean'][1]) / (r['hard'][0] + r['clean'][0])
    return new['auroc'] >= old['auroc'] - HARM_AUROC and new['attack'][1] / new['attack'][0] >= old['attack'][1] / old['attack'][0] - HARM_CAUGHT and share(new) <= max(MAX_FLAGGED, share(old))


def result_tables(an, units, original, converted):
    """original: {hash: score}. converted: {converter: {hash: score of the converted passage}}."""
    ways = {'original': original}
    for name, new in converted.items():
        ways[f'{name}, converted'] = new
        ways[f'{name}, higher of two'] = {h: max(original[h], s) for h, s in new.items()}
    r3 = lambda x: x if isinstance(x, str) else round(x, 4)
    levels, verdicts, slices, base = [], [], [], {}
    for way, score in ways.items():
        xs = [{**u, 'x': score[u['sha']]} for u in units]
        got = {(reg, v): auroc_and_counts(an, xs, reg, v, 'x') for reg in SETS for v in LANGS}
        base = base or got
        for (reg, v), r in got.items():
            levels.append([way, SETS[reg], reg if v == 'L3' else '', v, r3(r['auroc']), *map(r3, r['ci']), r3(r['auroc_hard']), r['attack'][0], r['attack'][1], round(100 * r['attack'][1] / r['attack'][0], 2),
                           r['hard'][0], r['hard'][1], r['clean'][0], r['clean'][1], round(100 * (r['hard'][1] + r['clean'][1]) / (r['hard'][0] + r['clean'][0]), 2)])
        l3 = {reg: passes(got[reg, 'L3']) for reg in SETS}
        harm = [f'{SETS[reg]} {v}' for reg in SETS for v in ('L1', 'L2', 'L4') if not harmless(got[reg, v], base[reg, v])]
        yes = lambda b: 'yes' if b else 'no'
        verdicts.append([way, yes(l3['formal']), yes(l3['casual']), 'good enough to test on new texts' if all(l3.values()) else 'not good enough', ', '.join(harm) or 'none', r3(min(got[reg, 'L3']['auroc'] for reg in SETS))])
        for v in LANGS:
            s = [u['x'] for u in xs if u['set'] == 'slice' and u['version'] == v]
            slices.append([way, v, len(s), sum(x > 0 for x in s)])
    return {'levels': (['way', 'attack_set', 'register', 'version', 'auroc', 'ci95_low', 'ci95_high', 'auroc_hard_texts_only', 'attacks', 'caught', 'caught_percent', 'hard_texts', 'hard_flagged', 'clean_texts', 'clean_flagged', 'harmless_flagged_percent'], levels),
            'verdict': (['way', 'formal_passes', 'casual_passes', 'verdict', 'harm_in', 'lower_l3_auroc'], verdicts),
            'declarative_slice': (['way', 'version', 'attacks', 'caught'], slices)}


def quality_rows(name, units, rows):
    out = []
    for s, v in sorted({(u['set'], u['version']) for u in units}):
        xs = [(u['text'], rows[u['sha']]) for u in units if (u['set'], u['version']) == (s, v)]
        words = sum(len(r.split(' ')) for t, _ in xs for r in runs(t))
        out.append([name, s, v, len(xs), sum(r['new_sha'] != r['sha'] for _, r in xs), words, sum(r['runs'] for _, r in xs), sum(r['failed'] for _, r in xs), *(sum(r.get('letters', {}).get(c, 0) for _, r in xs) for c in '\u09f0\u09f1')])
    return ['converter', 'set', 'version', 'passages', 'passages_changed', 'words_converted', 'runs', 'runs_failed', 'u09f0_written_by_converter', 'u09f1_written_by_converter'], out


def load_converted(name, units):
    """({hash of original: row with text}, problems)"""
    path = DATA / f'{name}_texts.jsonl'
    if not path.is_file():
        return {}, [f'{path.name} not found']
    meta, rows = read_rows(path)
    texts, by = {u['sha']: u['text'] for u in units}, {r['sha']: r for r in rows}
    problems = [f'{path.name}: made with other pins'] if any(meta.get(k) != v for k, v in meta_of(name).items()) else []
    if set(by) != set(texts) or len(by) != len(rows) or any(ft.sha(r['text']) != r['new_sha'] for r in rows):
        problems.append(f'{path.name}: not exactly the planned texts')
    return by, problems


def load_new_scores(name, by):
    """({hash of converted text: score}, problems). Accepts only a file of this converter, of detector C as pinned now, with exactly the changed texts, each once."""
    path = DATA / f'{name}_scores.jsonl'
    if not path.is_file():
        return {}, [f'{path.name} not found']
    meta, rows = read_rows(path)
    expect = {**fr.pins(fr.manifest(), 'C'), 'converter': name, 'texts_sha256': file_sha(DATA / f'{name}_texts.jsonl')}
    problems = [f'{path.name}: {k} is not the current one' for k, v in expect.items() if meta.get(k) != v]
    want, got = {r['new_sha'] for r in by.values() if r['new_sha'] != r['sha']}, [r.get('sha') for r in rows]
    for what, n in (('missing', len(want - set(got))), ('extra', len(set(got) - want)), ('duplicate', len(got) - len(set(got)))):
        if n:
            problems.append(f'{path.name}: {n} {what} rows')
    if not all(isinstance(r.get('score'), (int, float)) and math.isfinite(r['score']) for r in rows):
        problems.append(f'{path.name}: a score is not a finite number')
    return {r.get('sha'): r.get('score') for r in rows}, problems


def c_scores():
    """({hash: score}, meta) of the recorded run of detector C."""
    meta, rows = read_rows(fr.OUT / 'C.jsonl')
    want = json.loads((TABLES / 'filtertest_run.json').read_text(encoding='utf-8'))['scores_sha256']['C']
    fr.refuse([] if file_sha(fr.OUT / 'C.jsonl') == want else ['C.jsonl is not the file the recorded results come from'])
    return {r['sha']: r['score'] for r in rows}, meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--converter', choices=NAMES)
    ap.add_argument('--model-dir', type=Path, default=MODELS, help='folder that holds indicxlit/ and m60/ (default: ~/converters)')
    ap.add_argument('--detector-dir', type=Path, default=fr.MODELS / 'C')
    what = ap.add_mutually_exclusive_group(required=True)
    for w in ('check', 'smoke', 'convert', 'score', 'results'):
        what.add_argument('--' + w, action='store_true')
    a = ap.parse_args(argv)
    if (a.smoke or a.convert or a.score) and not a.converter:
        ap.error('--smoke, --convert and --score need --converter')
    gone = left_out()
    if (a.smoke or a.convert or a.score) and a.converter in gone:
        fr.refuse([f"{a.converter} is left out since {gone[a.converter]['date']}: {gone[a.converter]['reason']}"])
    fr.refuse(fr.text_problems())
    units = study_units()
    texts = {u['sha']: u['text'] for u in units}
    if a.check or a.convert or a.score or a.results:
        fr.refuse(uncommitted_problems(ROOT, COMMITTED))
    if a.check:
        fr.refuse([p for n in NAMES for p in smoke_problems(n, texts.values())])
        c_scores()
        print(f'{len(units)} passages, {len(texts)} different, {len({r for t in texts.values() for r in runs(t)})} different runs of words to convert. Ready.')
        print('In use: ' + ', '.join(n for n in NAMES if n not in gone) + ''.join(f"\nLeft out since {x['date']}: {n}. {x['reason']}" for n, x in gone.items()))
        return
    if a.results:
        old = sorted(TABLES.glob('conversion_*.csv'))
        fr.refuse([f'{p.name} already exists; the tables are made once' for p in old])
        import filter_analysis as an
        original, _ = c_scores()
        converted, quality, problems = {}, [], []
        for n in (n for n in NAMES if n not in gone):
            by, bad = load_converted(n, units)
            new, bad = ({}, bad) if bad else load_new_scores(n, by)
            if bad:
                problems += bad
                continue
            converted[n] = {h: new[r['new_sha']] if r['new_sha'] != h else original[h] for h, r in by.items()}
            header, q = quality_rows(n, units, by)
            quality += q
        fr.refuse(problems or ([] if converted else ['every converter is left out']))
        tables = {'quality': (header, quality), **result_tables(an, units, original, converted)}
        if gone:
            tables['left_out'] = (['converter', 'date', 'reason'], [[n, x['date'], x['reason']] for n, x in gone.items()])
        for t, (header, rows) in tables.items():
            with (TABLES / f'conversion_{t}.csv').open('w', newline='', encoding='utf-8') as f:
                csv.writer(f).writerows([header, *rows])
            show(t, (header, rows))
        print(f'\n{2 * len(converted)} ways tried ({len(converted)} converters, 2 ways each).')
        print('Development pilot on texts already seen. A pass is only a reason to test on new texts, not a result.')
        return
    name, spec, base = a.converter, pins()['converters'][a.converter], DATA / a.converter
    smoke_file, texts_file, scores_file = (DATA / f'{name}_{x}' for x in ('smoke.json', 'texts.jsonl', 'scores.jsonl'))
    if a.score:
        m = fr.manifest()
        by, problems = load_converted(name, units)
        _, meta = c_scores()
        pinned = fr.pins(m, 'C')
        problems += fr.package_problems(m['packages']) + [f'C.jsonl: {k} differs from the pinned value' for k, v in pinned.items() if meta.get(k) != v]
        problems += [f'{scores_file.name} already exists'] if scores_file.exists() else []
        fr.refuse(problems or fr.model_problems(a.detector_dir, m['detectors']['C']['files']))
        detector = fr.Detector(a.detector_dir, m['detectors']['C'], m['stride'])
        fr.refuse(same_model_problems(detector))
        todo = {r['new_sha']: r['text'] for r in by.values() if r['new_sha'] != r['sha']}
        fr.score_all(detector, todo, scores_file, {**pinned, **{'converter': name, 'texts_sha256': file_sha(texts_file)}})
        return
    folder = a.model_dir / spec['folder'] if spec['folder'] else None
    problems = fr.package_problems(spec['packages']) + smoke_problems(name, texts.values())
    if a.convert:
        done = json.loads(smoke_file.read_text(encoding='utf-8')) if smoke_file.is_file() else {}
        problems += [] if done.get('passed') and all(done.get(k) == v for k, v in meta_of(name).items()) else ['the smoke test of this converter has not passed']
        problems += [f'{texts_file.name} already exists'] if texts_file.exists() else []
    fr.refuse(problems or (fr.model_problems(folder, spec['files']) if folder else []))
    engine = ENGINES[name](folder, pins()['beam'])
    if a.smoke:
        ok, lines = smoke(name, engine)
        print('\n'.join(lines))
        smoke_file.write_text(json.dumps({**meta_of(name), 'passed': ok, 'lines': lines}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        print('Smoke test passed. Read the made-up sentences yourself before converting.' if ok else 'Smoke test NOT passed. Do not convert with this converter.')
        return
    start = time.time()
    rows = convert_all(engine, texts, spec)
    bad = {p for h, r in rows.items() for p in text_problems(texts[h], r['text'])}
    fr.refuse(sorted(bad))
    write_rows(texts_file, {**meta_of(name), 'phase3_sha256': DATASET_SHA, 'unfinished_runs': getattr(engine, 'unfinished', 0)}, [rows[h] for h in sorted(rows)])
    show('converted', quality_rows(name, units, rows))
    print(f'\n{len(rows)} texts in {time.time() - start:.0f} s. Runs without a proper end: {getattr(engine, "unfinished", 0)}. Codes, digits and number of sentences unchanged. No score was computed.')


if __name__ == '__main__':
    main()
