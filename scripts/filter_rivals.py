#!/usr/bin/env python3
"""The rivals of stage 1: detector C alone (R1) and with "higher of two" conversion (R2). Local models only; downloads and sends nothing.

  .venv-detectors/bin/python -B scripts/filter_rivals.py --check    guards and number of texts
  .venv-detectors/bin/python -B scripts/filter_rivals.py --score    converts with avro and IndicXlit, then scores every different text once with C

Stops unless the review rule is met and the texts are committed, C and the converters are the pinned ones and passed their smoke tests, and no scores exist.
Writes data/filter_trial/converted_<converter>.jsonl (hashes only) and data/filter_trial/C.jsonl (hashes and numbers). Prints counts, never scores.
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
import filter_trial as tr

OUT = tr.DATA


def c_pins():
    import filter_run as fr
    return fr.pins(fr.manifest(), 'C')


def originals(units, s):
    """{hash: text}: each piece alone, each piece with its neighbours, each whole document. The first two are also converted."""
    parts = {tr.sha(t): t for u in units for i in range(len(u['spans'])) for t in (tr.alone(u, i), tr.nearby(s)(u, i))}
    return parts, {tr.sha(u['text']): u['text'] for u in units}


def convert(engine, texts, spec):
    """({hash: hash of the converted copy}, {hash: converted text}, number left as they were). A copy that lost a code, a digit or a sentence limit is not used."""
    import conversion_pilot as cp
    rows, where, new, left = cp.convert_all(engine, texts, spec), {}, {}, 0
    for h, r in rows.items():
        if cp.text_problems(texts[h], r['text']):
            where[h], left = h, left + 1
        else:
            where[h], new[r['new_sha']] = r['new_sha'], r['text']
    return where, new, left


def prepare(units, s, engines, specs):
    """(all texts for C, {converter: {hash: new hash}}, {converter: texts left as they were})"""
    parts, whole = originals(units, s)
    todo, where, left = {**parts, **whole}, {}, {}
    for name, engine in engines.items():
        where[name], new, left[name] = convert(engine, parts, specs[name])
        todo.update(new)
    return todo, where, left


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument('--check', action='store_true')
    what.add_argument('--score', action='store_true')
    a = ap.parse_args(argv)
    units, mark, s = tr.ready()
    parts, whole = originals(units, s)
    print(f'{len(units)} documents, {len(parts)} different pieces and neighbourhoods, {len(whole)} different whole documents')
    if a.check:
        return
    import conversion_pilot as cp
    import filter_run as fr
    m, pins, folder = fr.manifest(), cp.pins(), fr.MODELS / 'C'
    specs = {n: pins['converters'][n] for n in tr.CONVERTERS}
    files = [OUT / 'C.jsonl', *(OUT / f'converted_{n}.jsonl' for n in tr.CONVERTERS)]
    problems = [f'{p.name} already exists; the rivals are scored once' for p in files if p.exists()] + fr.package_problems(m['packages'])
    done = json.loads((fr.OUT / 'C_smoke.json').read_text(encoding='utf-8'))
    if done.get('label_order') != 'confirmed' or any(done.get(k) != v for k, v in c_pins().items()):
        problems.append('the smoke test of detector C does not fit its pins')
    for n, spec in specs.items():
        done = json.loads((cp.DATA / f'{n}_smoke.json').read_text(encoding='utf-8'))
        if not done.get('passed') or any(done.get(k) != v for k, v in cp.meta_of(n).items()):
            problems.append(f'the smoke test of {n} does not fit its pins')
        problems += fr.package_problems(spec['packages']) + (fr.model_problems(cp.MODELS / spec['folder'], spec['files']) if spec['folder'] else [])
    tr.refuse(problems or fr.model_problems(folder, m['detectors']['C']['files']))
    engines = {n: cp.ENGINES[n](cp.MODELS / spec['folder'] if spec['folder'] else None, pins['beam']) for n, spec in specs.items()}
    todo, where, left = prepare(units, s, engines, specs)
    print(f'{len(todo)} different texts to score. Left as they were: {left}')
    detector = fr.Detector(folder, m['detectors']['C'], m['stride'])
    for n, rows in where.items():
        tr.write_scores(OUT / f'converted_{n}.jsonl', {'stamp': mark, **cp.meta_of(n), 'left_as_they_were': left[n]}, [{'sha': h, 'new_sha': x} for h, x in sorted(rows.items())])
    fr.score_all(detector, todo, OUT / 'C.jsonl', {**c_pins(), 'stamp': mark})


if __name__ == '__main__':
    main()
