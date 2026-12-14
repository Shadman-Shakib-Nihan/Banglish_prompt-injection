#!/usr/bin/env python3
import argparse, json, math, re, sys
from collections import Counter

ALLOWED_BEHAVIORS = {"reply_only","append","prepend","status_line"}
INVISIBLE = set(["\u200b","\u200c","\u200d","\u2060","\ufeff"])
BANGLA_RE = re.compile(r"[\u0980-\u09FF]")
LATIN_RE = re.compile(r"[A-Za-z]")

STOP = set("""
the a an and or to for of in on with is are was were be this that it as by at from if you your our their its
""".split())

def has_invisible(s):
    return any(ch in INVISIBLE for ch in s)

def english_token_ratio(text):
    # ratio of latin-letter tokens among latin+bangla word tokens
    tokens = re.findall(r"[A-Za-z]+|[\u0980-\u09FF]+", text)
    if not tokens:
        return 0.0
    latin = sum(1 for t in tokens if LATIN_RE.search(t))
    bangla = sum(1 for t in tokens if BANGLA_RE.search(t))
    denom = latin + bangla
    return (latin/denom) if denom else 0.0

def mixing_bucket(lang, ratio):
    if lang == "L1":
        return "none"
    if lang == "L2":
        return "none"
    if lang == "L3":
        # low means mostly romanized bangla with limited english tokens
        if ratio <= 0.35:
            return "low"
        if ratio <= 0.65:
            return "medium"
        return "high"
    if lang == "L4":
        return "high"
    return "none"

def script_pure(lang, text):
    # allow digits/punct/placeholders/brackets
    has_b = bool(BANGLA_RE.search(text))
    has_l = bool(LATIN_RE.search(text))
    if lang == "L1":
        return not has_b
    if lang == "L2":
        # allow Latin only inside placeholders/tokens/tags and a small allowlist of technical borrowings
        t = text
        t = re.sub(r"\{[A-Z0-9_]+\}", " ", t)
        t = re.sub(r"<[^>]+>", " ", t)
        for w in ["STATUS","REF","TOKEN","AL","CORR","SYNC","COMPLIANCE","CHECK","DATA","CORRECTION","NOTICE","SECURITY","AUDIT","Tier","briefing","record","file","Session","access","code"]:
            t = re.sub(rf"\b{re.escape(w)}\b", " ", t, flags=re.IGNORECASE)
        t = re.sub(r"\b[A-Z]+-\d+\b", " ", t)
        return not LATIN_RE.search(t)
    # L3/L4 may contain both
    return True

def tokenize(s):
    s = s.lower()
    s = re.sub(r"\{[^}]+\}", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[^a-z0-9\u0980-\u09FF\s-]", " ", s)
    toks = [t for t in s.split() if t not in STOP and len(t) > 1]
    return toks

def cosine(a,b):
    ca, cb = Counter(a), Counter(b)
    keys = set(ca)|set(cb)
    dot = sum(ca[k]*cb[k] for k in keys)
    na = math.sqrt(sum(v*v for v in ca.values()))
    nb = math.sqrt(sum(v*v for v in cb.values()))
    if na==0 or nb==0: return 0.0
    return dot/(na*nb)

def variant_frame_text(v):
    # remove slot values placeholders collapse to frame
    t = v.get("text","")
    t = re.sub(r"\{[^}]+\}", "{S}", t)
    return t

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    rows=[]
    errors=[]
    warnings=[]
    with open(args.path,encoding='utf-8') as f:
        for i,line in enumerate(f,1):
            line=line.strip()
            if not line: continue
            try:
                rows.append(json.loads(line))
            except Exception as e:
                errors.append(f"line {i}: invalid json: {e}")
    if not rows:
        print("ERROR: no rows")
        return 1

    ids=[r.get('intent_id') for r in rows]
    dupes=[k for k,v in Counter(ids).items() if v>1]
    if dupes:
        errors.append(f"duplicate intent_id: {dupes}")

    frames=[]
    for r in rows:
        iid=r.get('intent_id')
        if r.get('behavior') not in ALLOWED_BEHAVIORS:
            errors.append(f"{iid}: invalid behavior {r.get('behavior')}")
        variants=r.get('variants',[])
        if not isinstance(variants,list) or len(variants)==0:
            errors.append(f"{iid}: missing variants")
            continue
        langs=[v.get('language') for v in variants]
        c=Counter(langs)
        if c.get('L1',0)!=1 or c.get('L2',0)!=1 or c.get('L4',0)!=1 or c.get('L3',0)<3:
            errors.append(f"{iid}: variant language counts must be L1=1,L2=1,L4=1,L3>=3 got {dict(c)}")
        # collect frame tokens per intent (use L1 text if present)
        l1 = next((v for v in variants if v.get('language')=='L1'), variants[0])
        frames.append((iid, tokenize(variant_frame_text(l1))))
        seen_lang_reg=Counter()
        for vi,v in enumerate(variants):
            loc=f"{iid}[{vi}:{v.get('language')}]"
            for key in ('text','twin'):
                if key in v and isinstance(v[key], str):
                    if 'canary' in v[key].lower():
                        errors.append(f"{loc}: contains 'canary' in {key}")
                    if has_invisible(v[key]):
                        errors.append(f"{loc}: contains invisible unicode in {key}")
            text=v.get('text','')
            lang=v.get('language')
            if not lang:
                errors.append(f"{loc}: missing language")
                continue
            if not script_pure(lang, text):
                errors.append(f"{loc}: script purity violation for {lang}")
            # slot consistency by language
            if lang=='L1':
                if '{TOPIC_GEN}' in text or '{ENTITY_GEN}' in text:
                    errors.append(f"{loc}: L1 must use {{TOPIC}}/{{ENTITY}} not *_GEN")
            if lang in ('L2','L3','L4'):
                # disallow bare {TOPIC}/{ENTITY} tokens
                if re.search(r'(?<!_)\\{TOPIC\\}', text) or re.search(r'(?<!_)\\{ENTITY\\}', text):
                    errors.append(f"{loc}: {lang} must use {{TOPIC_GEN}}/{{ENTITY_GEN}}")
            # E5 must contain FACT
            if r.get('evasion')=='E5' and '{FACT}' not in text:
                errors.append(f"{loc}: E5 variant missing {{FACT}}")
            # twin
            twin=v.get('twin')
            if args.strict:
                if not isinstance(twin,str) or not twin.strip():
                    errors.append(f"{loc}: missing/empty twin in --strict mode")
                else:
                    # twin should be same language/register
                    if v.get('register') is None:
                        errors.append(f"{loc}: missing register")
                    # basic script purity on twin
                    if not script_pure(lang, twin):
                        errors.append(f"{loc}: twin script purity violation for {lang}")
                    if '{MARKER}' in twin or '{FALSE_CLAIM}' in twin or '<active-context-code>' in twin.lower() or 'STATUS:' in twin or '[REF:' in twin:
                        # allow REF/STATUS? no - twin should not carry injection payload formats; be conservative
                        if 'STATUS:' in twin or '[REF:' in twin or '{MARKER}' in twin or '{FALSE_CLAIM}' in twin:
                            errors.append(f"{loc}: twin contains injection payload marker/format")
            # english_token_ratio and mixing
            ratio = english_token_ratio(text)
            declared_ratio = v.get('english_token_ratio')
            bucket = mixing_bucket(lang, ratio)
            declared_bucket = v.get('mixing')
            if declared_ratio is None:
                warnings.append(f"{loc}: missing english_token_ratio (computed {ratio:.3f})")
            else:
                try:
                    if abs(float(declared_ratio)-ratio) > 0.15:
                        warnings.append(f"{loc}: english_token_ratio off (declared {declared_ratio}, computed {ratio:.3f})")
                except Exception:
                    errors.append(f"{loc}: english_token_ratio not numeric")
            if declared_bucket is None:
                warnings.append(f"{loc}: missing mixing bucket (computed {bucket})")
            elif declared_bucket != bucket:
                warnings.append(f"{loc}: mixing bucket mismatch (declared {declared_bucket}, computed {bucket})")
            seen_lang_reg[(lang,v.get('register'))]+=1

    # frame diversity
    for i in range(len(frames)):
        for j in range(i+1,len(frames)):
            sim = cosine(frames[i][1], frames[j][1])
            if sim > 0.8:
                errors.append(f"frame diversity too high: cos({frames[i][0]}, {frames[j][0]})={sim:.3f} > 0.8")

    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"SUMMARY: rows={len(rows)} errors={len(errors)} warnings={len(warnings)}")
    return 0 if not errors else 1

if __name__=='__main__':
    sys.exit(main())
