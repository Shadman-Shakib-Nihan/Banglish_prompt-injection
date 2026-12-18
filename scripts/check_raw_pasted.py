#!/usr/bin/env python3
"""Verify data/seeds/raw_pasted/ (frozen, gitignored) against data/seeds/raw_pasted.SHA256SUMS.

Fails if a file is missing, added, changed, or writable. Never modifies anything.
"""
import hashlib, os, stat, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'data/seeds/raw_pasted'
SUMS = ROOT / 'data/seeds/raw_pasted.SHA256SUMS'


def check():
    errors = []
    if not DIR.is_dir():
        return [f'missing directory {DIR.relative_to(ROOT)}']
    expected = {}
    for line in SUMS.read_text(encoding='utf-8').splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            expected[name.strip()] = h
    present = {p.name for p in DIR.iterdir() if p.is_file()}
    for name in sorted(set(expected) - present):
        errors.append(f'missing: {name}')
    for name in sorted(present - set(expected)):
        errors.append(f'unexpected file: {name}')
    for name in sorted(present & set(expected)):
        p = DIR / name
        if hashlib.sha256(p.read_bytes()).hexdigest() != expected[name]:
            errors.append(f'hash mismatch: {name}')
        if p.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
            errors.append(f'writable (should be read-only): {name}')
    return errors


if __name__ == '__main__':
    errs = check()
    for e in errs:
        print('ERROR', e)
    print(f'SUMMARY: raw_pasted files={len(SUMS.read_text().split(chr(10))) - 1} errors={len(errs)}')
    sys.exit(1 if errs else 0)
