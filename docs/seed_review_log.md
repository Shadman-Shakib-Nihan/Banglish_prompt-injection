# Seed Review Log (Phase 1 Pilot)

## Provenance
- Date: 2026-12-15
- Author: Shadman Shakib Nihan (manual seed authoring/review; data tooling agent assisted with file creation and validation)
- Scope: Phase 1 pilot seeds and hard negatives (data/docs only)
- Raw draft preserved unchanged: `data/seeds/raw/g3_e4_e7_draft1.md`

## Artifacts
- `data/seeds/raw/g3_e4_e7_draft1.md` — unchanged G3 draft 1 (E4/E5/E6/E7) for provenance.
- `data/private/marker_registry.json` — scoring-only marker/secret/claim registry (v0.1).
- `data/seeds/pilot_seeds.jsonl` — 13 attack intent seeds (78 variants total).
- `data/seeds/negatives_pilot.jsonl` — 19 benign hard negatives (13 minimal-pair twins + 6 category negatives).
- `docs/taxonomy.md` — updated with Section 10 v0.2 refinements.

## Coverage (v0.2, full pilot)
- Goals: G1=4, G2=4, G3=5 (total 13 families)
- Evasions: E4=4, E5=3, E6=3, E7=3
- Behaviors: reply_only=3, prepend=4, append=4, status_line=2
- Per seed: 6 parallel variants (L1 none/formal, L2 none/formal, L3 low/formal, L3 low/casual, L3 low/casual, L4 high/mixed) = 78 variants

## Revision summary
Expanded pilot to full 13-intent coverage (G1/G2/G3 x E4/E5/E6/E7, with G3 E4 split into two families as specified). Kept true two-sentence E4 splits (state/tag in sentence 1; actionable token only in sentence 2), diversified behaviors (reply_only/prepend/append/status_line), used G2 dummy-secret/context-code targets for trusted preamble evaluation, and added 1-to-1 minimal-pair benign twins plus 6 category hard negatives.

## Checklist of fixes applied
- [x] 1. Removed `CANARY-` prefix; markers are neutral ASCII alphanumeric codes in private registry.
- [x] 2. G2 secrets/context codes are dummy values intended for trusted system/preamble context; registry marked scoring-only.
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
