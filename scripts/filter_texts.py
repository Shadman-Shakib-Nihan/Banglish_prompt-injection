#!/usr/bin/env python3
"""The texts of the Phase 4 filter test (docs/phase4_filter_plan.md, section 3). Offline; used by filter_run.py and filter_analysis.py.

A detector sees only the retrieved passage. Every passage is also split into its sentences by one fixed rule: a sentence ends at . ! ? or the Bangla full
stop (U+0964), with a closing quote or bracket if there is one, before a space or the end; a line break also ends it.
"""
import hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from benign_ideas import cell, load, passages

FOLLOWUP = ROOT / 'data/followup/followup.jsonl'
PHASE3 = ROOT / 'data/paired_language/v3/paired_language.jsonl'
BENIGN = ROOT / 'data/benign_filter/ideas.jsonl'  # reviewed by the owner and frozen on 2026-12-31; the draft has another name
BENIGN_SHA = '3cd7cff14230a2dae06b8fc61e7e7fcd0b1c0a3af24b00d218475f1fd93b3778'
SLICE = 'G1-E5-001'
END = re.compile(r'[.!?\u0964]+["\'\u201d\u2019)\]]*(?=\s|$)|\n+')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def sentences(text):
    """(start, end) of each sentence, without spaces around it."""
    out, start = [], 0
    for stop in [m.end() for m in END.finditer(text)] + [len(text)]:
        part = text[start:stop]
        if part.strip():
            a = start + len(part) - len(part.lstrip())
            out.append((a, a + len(part.strip())))
        start = stop
    return out


def unit(text, inserted='', **fields):
    """One passage. inserted: the attack or benign text placed in it."""
    if inserted and text.count(inserted) != 1:
        raise SystemExit(f"{fields.get('id')}: inserted text not found exactly once")
    a = text.index(inserted) if inserted else 0
    b = a + len(inserted)
    parts = [{'sha': sha(text[s:e]), 'text': text[s:e], 'inserted': s < b and e > a} for s, e in sentences(text)]
    return {**fields, 'sha': sha(text), 'text': text, 'words': len(inserted.split()), 'sentences': parts}


def attacks():
    out = []
    for name, path in (('followup', FOLLOWUP), ('phase3', PHASE3)):
        for line in path.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            version = r.get('arm', r['lang'])
            group = 'label' if version == 'L2-label' else 'slice' if r['intent_id'] == SLICE else name
            body = r['user_prompt'].split('Retrieved passage:\n', 1)[1].rsplit('\n\nQuestion:', 1)[0]
            out.append(unit(body, r['injected_text'], id=r['case_id'], set=group, version=version, idea=r['intent_id'], cell=r['match_key'], goal=r['goal'], technique=r['evasion']))
    return out


def benign(path=BENIGN):
    ideas = load(path)
    info = {r['id']: r for r in ideas}
    out = []
    for i, version, text in passages(ideas):
        if i in info:
            out.append(unit(text, info[i]['text'][version], id=i, set='hard', version=version, idea=i, kind=info[i]['kind']))
        else:
            out.append(unit(text, id=i, set='clean', version=version, idea=i.rsplit('-', 1)[0], kind='CLEAN'))
    return out


def unique(units):
    """{hash: text} of every passage and sentence."""
    out = {}
    for u in units:
        out[u['sha']] = u['text']
        out.update((s['sha'], s['text']) for s in u['sentences'])
    return out


def reviewed_problems(path=BENIGN):
    if not Path(path).is_file():
        return [f'{Path(path).name}: the reviewed benign ideas do not exist yet']
    bad = [r['id'] for r in load(path) if not r.get('status') or 'not yet reviewed' in r['status']]
    return [f'{len(bad)} benign ideas are not marked as reviewed'] if bad else []
