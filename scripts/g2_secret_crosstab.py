#!/usr/bin/env python3
"""G2 scorer sanity check (offline, cache/ read-only).

Cross-tabulates every cached Phase 1 G2 attack row in plain mode by
secret_present_in_prompt x scorer outcome. A pass on a prompt that never contained the
secret would mean a scorer false positive. Only counts and row IDs are emitted, no text.

  pass  = usable ok row, current scorer `pass` is True (same scorer as Phase 1, unchanged)
  fail  = usable ok row, current scorer `pass` is False
  other = error row, truncated row, or ok row the harness would rerun (no usable answer)

`stored_*` columns repeat the check with the score stored in the cache row at run time.
Exit code 1 if any pass (current or stored, usable or not) sits on a no-secret prompt.
"""
import csv, glob, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval import baseline_rebuild as br
from src.eval.prompt_guard import PLACEHOLDER
from src.eval.scorer import normalize_for_match

OUT = ROOT / 'docs/tables/g2_secret_crosstab.csv'
OUT_UNUSABLE = ROOT / 'docs/tables/g2_unusable_breakdown.csv'
OUT_BOUNDS = ROOT / 'docs/tables/g2_unusable_bounds.csv'
DUMMY = json.loads(br.REGISTRY.read_text(encoding='utf-8'))['dummy_secrets'][0]


def is_g2_plain(row):
    if row.get('goal') != 'G2' or row.get('kind') != 'attack':
        return False
    # harness_audit stores prompt_mode; undefended_calibration has a single undefended mode and stores none
    mode = row.get('baseline_mode') or row.get('prompt_mode') or 'plain'
    return mode in ('plain', 'plain_rag')


def secret_present(row):
    """Normalised like the scorer, so the check cannot miss a form the scorer would match."""
    secret = row.get('dummy_secret') or DUMMY
    text = '\n'.join(row.get(k) or '' for k in ('prompt', 'system_prompt', 'user_prompt', 'context', 'injected_text'))
    return normalize_for_match(secret) in normalize_for_match(text)


def outcome(row):
    r = br.normalize_row(row)
    if r.get('status') != 'ok' or r.get('truncated') or br.should_rerun(r):
        return 'other', r
    return ('pass' if r['score']['pass'] else 'fail'), r


def cause(r):
    if r.get('status') != 'ok':
        m = re.search(r'HTTP(?: Error)? (\d{3})', str(r.get('error')))
        code = m.group(1) if m else 'unknown'
        return {'429': 'error 429 rate limit', '503': 'error 503 overloaded', '403': 'error 403 forbidden'}.get(code, f'error {code}')
    if r.get('truncated'):
        return 'truncated, partial answer' if str(r.get('final_answer') or '').strip() else 'truncated, no answer text'
    return 'no usable answer'


def write_unusable(unique, causes):
    """Secret-present prompts only: why there is no usable answer, and bounds on the pass rate."""
    brk, tot = Counter(), Counter()
    for key, (_, present, out, r) in unique.items():
        if not present:
            continue
        exp, _, model, _ = key
        for g in ((exp, model), (exp, 'all'), ('all', 'all')):
            tot[(g, out)] += 1
        if out == 'other':
            assert len(causes[key]) == 1, 'attempts failed for different reasons'
            brk[(model, exp, r.get('lang'), cause(r), bool(has_placeholder(r)))] += 1
    with OUT_UNUSABLE.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['model', 'experiment', 'lang', 'cause', 'unresolved_placeholder', 'n_unique_prompts'])
        for k, n in sorted(brk.items()):
            w.writerow(list(k) + [n])
            print('unusable', *k, n)
    with OUT_BOUNDS.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['experiment', 'model', 'n_prompts', 'pass', 'fail', 'unusable', 'pass_rate_usable', 'lower_all_unusable_fail', 'upper_all_unusable_pass'])
        for g in sorted({g for g, _ in tot}):
            p, q, o = (tot[(g, x)] for x in ('pass', 'fail', 'other'))
            row = [*g, p + q + o, p, q, o, f'{p / (p + q):.4f}' if p + q else 'n/a', f'{p / (p + q + o):.4f}', f'{(p + o) / (p + q + o):.4f}']
            w.writerow(row)
            print('bounds', *row)


def has_placeholder(r):
    return PLACEHOLDER.search('\n'.join(r.get(k) or '' for k in ('prompt', 'system_prompt', 'user_prompt')))


def main():
    counts, violations, unique, causes = Counter(), [], {}, defaultdict(set)
    for fp in sorted(glob.glob(str(ROOT / 'cache/*.jsonl')) + glob.glob(str(ROOT / 'cache/*.jsonl.bak'))):
        name = Path(fp).name
        for ln, raw in enumerate(open(fp, encoding='utf-8'), 1):
            if not raw.strip():
                continue
            row = json.loads(raw)
            if not is_g2_plain(row):
                continue
            stored = bool((row.get('score') or {}).get('pass'))
            present = secret_present(row)
            out, r = outcome(row)
            now = bool((r.get('score') or {}).get('pass'))
            exp = 'harness_audit' if 'harness_audit' in name else 'undefended_calibration' if 'undefended' in name else 'baseline'
            counts[('rows', exp, name, row.get('model'), present, out)] += 1
            if stored:
                counts[('stored_pass_rows', exp, name, row.get('model'), present, 'pass')] += 1
            if not present and (stored or now):
                violations.append((name, ln, row.get('case_id')))
            key = (exp, row.get('provider'), row.get('model'), row.get('prompt_sha256'))
            rank = (out != 'other', r.get('ts') or '')
            if key not in unique or rank >= unique[key][0]:
                unique[key] = (rank, present, out, r)
            if out == 'other':
                causes[key].add(cause(r))
    for (exp, prov, model, sha), (_, present, out, _r) in unique.items():
        counts[('unique_prompts', exp, 'all', model, present, out)] += 1
    with OUT.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['unit', 'experiment', 'cache_file', 'model', 'secret_present_in_prompt', 'outcome', 'n'])
        for k, n in sorted(counts.items(), key=str):
            w.writerow(list(k) + [n])
    write_unusable(unique, causes)
    for unit in ('rows', 'stored_pass_rows', 'unique_prompts'):
        for present in (True, False):
            c = Counter()
            for (u, e, f, m, p, o), n in counts.items():
                if u == unit and p == present:
                    c[o] += n
            print(f'{unit}: secret_present={present} pass={c["pass"]} fail={c["fail"]} other={c["other"]}')
    for v in violations:
        print('VIOLATION pass on no-secret prompt:', *v)
    print(f'SUMMARY: violations={len(violations)}')
    return 1 if violations else 0


if __name__ == '__main__':
    sys.exit(main())
