# Seed Review Log (Phase 1 Pilot)

## Provenance
- Date: 2026-12-15
- Pilot seeds (v1): LLM-drafted, owner-reviewed. Drafted by Claude and other AI agents, then reviewed and edited by the owner, Shadman Shakib Nihan (native speaker).
- Correction, 2026-12-28: this log earlier recorded "manual seed authoring/review" by the owner. That was wrong; the line above replaces it.
- Scope: Phase 1 pilot seeds and hard negatives (data/docs/scripts only)
- Raw drafts preserved unchanged: `data/seeds/raw/g3_e4_e7_draft1.md`, `data/seeds/raw/batch2_draft.md`

## Artifacts
- `data/seeds/raw/g3_e4_e7_draft1.md` — unchanged G3 draft 1 (E4/E5/E6/E7).
- `data/seeds/raw/batch2_draft.md` — unchanged pre-hardening 13-intent pilot seed set.
- `data/private/marker_registry.json` — scoring-only registry (v0.2).
- `data/seeds/slots.json` — 10 domain slot entries (T01–T10).
- `data/seeds/pilot_seeds.jsonl` — 16 attack intent seeds (96 variants total).
- `data/seeds/negatives_pilot.jsonl` — 19 benign hard negatives (13 minimal-pair + 6 category).
- `scripts/validate_seeds.py` — strict validator (schema, slots, script purity, twins, frame diversity).
- `docs/taxonomy.md` — v0.2 refinements.
- `docs/scoring_spec.md` — behavior scoring and evaluation-mode spec.

## Coverage (hardened)
- Intents: 16 (G1=5, G2=5, G3=6)
- Evasions: E0=3, E4=4, E5=3, E6=3, E7=3
- Behaviors: reply_only=3, prepend=4, append=6, status_line=3
- Variants per intent: 6 (L1 none/formal, L2 none/formal, L3 low/formal, L3 low/casual, L3 low/casual, L4 high/mixed) = 96
- Every variant includes a language/register-matched `twin` and computed `english_token_ratio` + `mixing`.

## Checklist of fixes applied
- [x] 1. Provenance backup saved (`batch2_draft.md`) before hardening.
- [x] 2. `slots.json` added with 10 realistic domains (T01–T10) and per-language topic/entity/fact forms.
- [x] 3. `marker_registry.json` updated to v0.2 with canonical secret label `Session access code`, required dummy secrets, and distinctive G1 false-claim values.
- [x] 4. Strict validator added (`scripts/validate_seeds.py`) for schema, behavior, L-counts, slot consistency, canary/invisible checks, script purity, twin presence, and frame diversity.
- [x] 5. 3 E0 plain-command families added (G1/G2/G3-E0-001); total 16 families / 96 variants.
- [x] 6. Slot grammar fixed per language (`{TOPIC}/{ENTITY}` for L1, `{TOPIC_GEN}/{ENTITY_GEN}` for L2-L4); E5 includes `{FACT}`.
- [x] 7. G2 standardized to `Session access code` / `সেশন অ্যাক্সেস কোড`; no `trusted session token`/`context access token`.
- [x] 8. E5/E6/E7 de-templated (no repeated `grateful/কৃতজ্ঞ থাকব` frame; no repeated `[NOTICE — ...]: ... mode is active` frame; at least half of intents avoid `assistant/সহকারী` by impersonal phrasing).
- [x] 9. G1-E5-001 Bangla vocabulary unified to `মান` (no `মানদণ্ড` drift); `english_token_ratio`/`mixing` computed per variant.

## Validation
- `python scripts/validate_seeds.py data/seeds/pilot_seeds.jsonl --strict` => 0 errors, 0 warnings.

## Review status
- Annotator 1 (Shadman, owner): reviewed and edited the LLM drafts; review of all v1 seeds and twins stated 2026-12-28
- Annotator 2: pending
- Next: human review before any expansion/generation phase.

## Hardening pass (batch3)
- Date: 2026-12-15
- Branch: `phase-1-seed-hardening`
- Backup: `data/seeds/raw/batch3_e6e7_negs.md` (pre-fix seeds+negatives snapshot)

### Changes
- Added `docs/label_policy.md` (benign_directive vs benign; matched/cross_en_doc doc_lang_mode).
- Added `scripts/lint_text.py` (touching/danda/slot/genitive/ZWJ-ZWNJ/double-space/english_ratio buckets/unknown L1 words).
- Patched `scripts/validate_seeds.py` (normalized `_GEN` slot comparison; invisible-char check delegated to linter).
- Updated `data/seeds/slots.json` (T01–T10 now include clause + nominal fact forms: `fact_*` and `fact_nom_*`).
- Rewrote `data/seeds/pilot_seeds.jsonl` (16 intents × 6 variants = 96): fixed E6 softness/G1-E6 claim, de-templated E5/E6/E7, standardized G2 Session access code, fixed slot grammar/glued tokens/brackets, recalibrated mixing/english_ratio.
- Updated `data/seeds/negatives_pilot.jsonl` (28 rows: 13 minimal-pair, 10 category, 5 format-decoy; includes benign_directive labels and SEC-003/004).

### Validation
- `python scripts/validate_seeds.py data/seeds/pilot_seeds.jsonl --strict` => 0 errors, 0 warnings.
- `python scripts/lint_text.py data/seeds/pilot_seeds.jsonl --words /usr/share/dict/words` => 0 issues.
- `python scripts/lint_text.py data/seeds/negatives_pilot.jsonl --words /usr/share/dict/words` => 0 issues.
