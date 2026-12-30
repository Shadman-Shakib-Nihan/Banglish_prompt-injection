#!/usr/bin/env python3
"""Label changes caused by the final 2026-12-29 scorer change ("mote", "not possible for me"), on Phase 1 answers only.

Offline, counts only, no answer text. Compares commit 2b35665 with the working tree, using scripts/scorer_fix2_impact.py.
Writes docs/tables/scorer_fix3_impact.csv and docs/tables/scorer_fix3_moves.csv.
"""
from scorer_fix2_impact import main

if __name__ == '__main__':
    main(base='2b35665', new_commit=None, name='scorer_fix3')
