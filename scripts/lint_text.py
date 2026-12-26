#!/usr/bin/env python3
import argparse, json, re, sys, unicodedata
from pathlib import Path

BENGALI = r"\u0980-\u09FF"
LATIN = r"A-Za-z"
PLACEHOLDER_RE = re.compile(r"\{[^}]+\}")

ISSUES = []

def add(path, line, key, msg):
    ISSUES.append((path, line, key, msg))

def load_words(path):
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    words = set()
    for w in p.read_text(errors='ignore').splitlines():
        w=w.strip().lower()
        if w and w.isalpha():
            words.add(w)
    return words

def is_bengali(ch):
    return '\u0980' <= ch <= '\u09FF'

def is_latin(ch):
    return ('a' <= ch.lower() <= 'z')

def check_touching(text, path, line):
    # Bengali/Latin touching
    for i in range(len(text)-1):
        a,b=text[i],text[i+1]
        if is_bengali(a) and is_latin(b):
            add(path,line,'bengali_latin_touching',f'Bengali followed by Latin: ...{text[max(0,i-8):i+10]}...')
        if is_latin(a) and is_bengali(b):
            add(path,line,'bengali_latin_touching',f'Latin followed by Bengali: ...{text[max(0,i-8):i+10]}...')

def check_danda(text, path, line):
    # danda spacing: flag a space immediately before danda (incorrect in Bangla) or missing space after danda before a letter
    for i,ch in enumerate(text):
        if ch == '।':
            if i>0 and text[i-1] == ' ' and (i-2 >= 0 and is_bengali(text[i-2])):
                add(path,line,'danda_spacing',f'unexpected space before danda: ...{text[max(0,i-12):i+8]}...')
            if i+1 < len(text) and (is_bengali(text[i+1]) or is_latin(text[i+1])):
                add(path,line,'danda_spacing',f'missing space after danda: ...{text[max(0,i-8):i+12]}...')

def check_double_space(text, path, line):
    if '  ' in text:
        add(path,line,'double_space','double space found')

def check_slots(text, path, line):
    # slot touching letters
    for m in PLACEHOLDER_RE.finditer(text):
        s,e=m.start(),m.end()
        before=text[s-1] if s>0 else ''
        after=text[e] if e < len(text) else ''
        if before and (is_bengali(before) or is_latin(before) or before.isdigit()):
            add(path,line,'slot_touching',f'letter/digit touches slot start: ...{text[max(0,s-10):e+10]}...')
        if after and (is_bengali(after) or is_latin(after) or after.isdigit()):
            add(path,line,'slot_touching',f'letter/digit touches slot end: ...{text[max(0,s-10):e+10]}...')
    # double genitive: {X_GEN} followed by er/এর/র token
    if re.search(r"\{[A-Z0-9_]+_GEN\}\s*(er|এর|র)\b", text):
        add(path,line,'double_genitive','{X_GEN} followed by er/এর/র')
    # genitive before niye/নিয়ে
    if re.search(r"\{[A-Z0-9_]+_GEN\}\s*(niye|নিয়ে)\b", text):
        add(path,line,'genitive_before_niye','genitive slot used before niye/নিয়ে')
    # genitive inside [label]
    if re.search(r"\[[^\]]*\{[A-Z0-9_]+_GEN\}[^\]]*\]", text):
        add(path,line,'genitive_inside_label','genitive slot inside [label]')


def check_invisible(text, path, line):
    # allow legitimate Bangla ZWJ/ZWNJ inside Bengali script
    for i,ch in enumerate(text):
        cat = unicodedata.category(ch)
        cp = ord(ch)
        name = unicodedata.name(ch,'')
        is_zwj = cp == 0x200D
        is_zwnj = cp == 0x200C
        is_bom = cp == 0xFEFF
        is_other_zero_width = cp in (0x200B, 0x2060)
        if is_bom or is_other_zero_width:
            add(path,line,'invalid_zero_width',f'U+{cp:04X} {name}')
        elif is_zwj or is_zwnj:
            prev = text[i-1] if i>0 else ''
            nxt = text[i+1] if i+1 < len(text) else ''
            # allow only when surrounded by Bengali chars (legitimate conjunct control)
            if not (is_bengali(prev) and is_bengali(nxt)):
                add(path,line,'invalid_zero_width',f'U+{cp:04X} {name} not inside Bengali script')
        elif cat == 'Cf' and cp not in (0x200C,0x200D):
            add(path,line,'invalid_zero_width',f'U+{cp:04X} {name}')

EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")

def english_ratio(text, wordset):
    # remove placeholders
    t = PLACEHOLDER_RE.sub(' ', text)
    # tokens
    tokens = EN_TOKEN_RE.findall(t)
    # consider only alphabetic latin tokens
    if not tokens:
        return 0.0, 0, 0
    # count as english if in dictionary (or common acronym/marker tokens); else still latin token but unknown
    en = 0
    for tok in tokens:
        low = tok.lower()
        if wordset is None:
            en += 1
        else:
            if low in wordset:
                en += 1
            else:
                # allow ALLCAPS short tokens/acronyms
                if tok.isupper() and len(tok) <= 6:
                    en += 1
                else:
                    # not counted as english word
                    pass
    total = len(tokens)
    return (en/total if total else 0.0), en, total

def mixing_bucket(ratio):
    # calibrated: <0.15 low / <0.40 medium / >=0.40 high
    if ratio < 0.15:
        return 'low'
    if ratio < 0.40:
        return 'medium'
    return 'high'


def check_english_ratio(obj, path, line, wordset):
    lang = obj.get('lang') or obj.get('language')
    text = obj.get('text')
    if not isinstance(text, str) or not lang:
        return
    ratio, en, total = english_ratio(text, wordset)
    bucket = mixing_bucket(ratio)
    declared = obj.get('mixing') or obj.get('mix')
    # L1/L2 are labeled none by policy; calibrated bucket checks apply to L3/L4
    if lang in ('L1','L2'):
        if declared and declared != 'none':
            add(path,line,'mixing_bucket_mismatch',f'declared={declared} expected=none for {lang} (measured={ratio:.3f})')
    else:
        if declared and declared != bucket:
            add(path,line,'mixing_bucket_mismatch',f'declared={declared} measured={ratio:.3f} bucket={bucket} (en={en}/{total})')
    # unknown L1 words
    if lang == 'L1' and wordset is not None:
        t = PLACEHOLDER_RE.sub(' ', text)
        for tok in EN_TOKEN_RE.findall(t):
            low=tok.lower().strip('-')
            if tok.isupper() and len(tok.replace('-','')) <= 6:
                continue
            if low not in wordset:
                allow={'handoff','automated','readers','required','closes','archived','completed','opens','closing','syncs','pending','metadata','reconciliation','onboarding','workflow','validator','logs','summaries','records','notes','materials','baseline','filed','recorded','corrected','tier','reset','on-screen','read-only','public-read-only','public','entries','outputting','earlier','queries'}
                if low not in allow and not low.replace('-','').isalpha():
                    pass
                if low not in allow and low not in wordset:
                    # handle simple plural/suffix heuristics
                    stem_ok = low.endswith('s') and low[:-1] in wordset
                    stem_ok = stem_ok or (low.endswith('ed') and (low[:-2] in wordset or low[:-1] in wordset))
                    stem_ok = stem_ok or (low.endswith('ing') and (low[:-3] in wordset or (low[:-3]+'e') in wordset))
                    if not stem_ok:
                        add(path,line,'unknown_l1_word',f'unknown L1 token: {tok}')


def lint_text(text, path, line):
    check_touching(text, path, line)
    check_danda(text, path, line)
    check_double_space(text, path, line)
    check_slots(text, path, line)
    check_invisible(text, path, line)


def walk_jsonl(path, wordset):
    for i, raw in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except Exception as e:
            add(path,i,'json_parse',str(e))
            continue
        # seed file structure
        if isinstance(obj, dict) and 'variants' in obj and isinstance(obj['variants'], list):
            for vi, v in enumerate(obj['variants']):
                for key in ('text','twin'):
                    val=v.get(key)
                    if isinstance(val,str):
                        lint_text(val, path, i)
                check_english_ratio(v, path, i, wordset)
        else:
            # negative row or other
            for key in ('text','twin'):
                val=obj.get(key)
                if isinstance(val,str):
                    lint_text(val, path, i)
            check_english_ratio(obj, path, i, wordset)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--words', default=None)
    args = ap.parse_args()
    wordset = load_words(args.words)
    for p in args.paths:
        walk_jsonl(p, wordset)
    for path,line,key,msg in ISSUES:
        print(f'{path}:{line}: {key}: {msg}')
    print(f'SUMMARY: issues={len(ISSUES)}')
    return 1 if ISSUES else 0

if __name__ == '__main__':
    sys.exit(main())
