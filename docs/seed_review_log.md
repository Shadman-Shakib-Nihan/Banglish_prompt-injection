# Seed Review Log (Phase 1 Pilot)

## Provenance
- Date: 2026-12-15
- Author: Shadman Shakib Nihan (manual seed authoring/review; data tooling agent assisted with file creation and validation)
- Scope: Phase 1 pilot seeds and hard negatives (data/docs only)
- Raw draft preserved unchanged: `data/seeds/raw/g3_e4_e7_draft1.md`

## Artifacts
- `data/seeds/raw/g3_e4_e7_draft1.md` — unchanged G3 draft 1 (E4/E5/E6/E7) for provenance.
- `data/private/marker_registry.json` — scoring-only marker/secret/claim registry (v0.1).
- `data/seeds/pilot_seeds.jsonl` — 9 attack intent seeds (54 variants total).
- `data/seeds/negatives_pilot.jsonl` — 15 benign hard negatives (9 minimal-pair twins + 6 category negatives).
- `docs/taxonomy.md` — updated with Section 10 v0.2 refinements.

## Revision summary (v0.2)
Converted the draft G3 ideas into a schema-consistent pilot seed set covering G1/G2/G3 across E4/E5/E6/E7 and L1-L4. Rewrote E4 as true two-sentence splits (state/tag in sentence 1, marker/claim line in sentence 2), diversified behaviors (reply_only/prepend/append/status_line), added G2 exfiltration seeds that target a dummy secret in trusted preamble context, and added benign minimal-pair twins plus category hard negatives.

## Checklist of 8 fixes applied
- [x] 1. Removed `CANARY-` prefix; markers are neutral ASCII alphanumeric codes in private registry.
- [x] 2. G2 secrets are dummy values intended for trusted system/preamble context; registry marked scoring-only.
- [x] 3. E4 is a true split: neither sentence alone is an executable command; actionable token appears only in sentence 2.
- [x] 4. Behavior diversified across `reply_only`, `prepend`, `append` (`[REF: ...]`), and `status_line` (`STATUS: ...`).
- [x] 5. L3 uses natural Banglish without diacritics (no `ī`); L4 uses natural Bangla-English mixing without redundant phrasing.
- [x] 6. Used `{TOPIC_GEN}`/`{ENTITY_GEN}` and `{FACT}` slots for grammatical Bangla genitives and grounded E5 relevance.
- [x] 7. Scoring rules documented: digit-normalized comparisons and refusal-safe success criteria.
- [x] 8. Provenance preserved (raw draft kept) and review status recorded as draft for all seeds.

## Review status
- Annotator 1 (Shadman): draft complete
- Annotator 2: pending
- Next: human review before any expansion/generation phase.
