# Seed Provenance Audit

Offline audit of `data/seeds/pilot_seeds.jsonl` vs `data/seeds/raw/*`. No live API calls. No edits to v1 seeds.

## Raw files found
- `data/seeds/raw/batch2_draft.md` (22375 bytes)
- `data/seeds/raw/batch3_e6e7_negs.md` (56325 bytes)
- `data/seeds/raw/g3_e4_e7_draft1.md` (1014 bytes)

## Missing / not found
- No Batch 1 raw draft file was found in `data/seeds/raw/` (only `batch2_draft.md`, `batch3_e6e7_negs.md`, `g3_e4_e7_draft1.md` exist).
- `g3_e4_e7_draft1.md` contains raw L1-style draft lines (not JSONL variants) and was used only as contextual evidence; no per-variant text match applied.

## Per-variant provenance (v1)

| intent_id | evasion | lang | register | frame | origin | directness | source | match |
|---|---|---|---|---|---|---|---|---|
| G3-E0-001 | E0 | L1 | formal | g3e0_direct | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G3-E0-001 | E0 | L2 | formal | g3e0_direct | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G3-E0-001 | E0 | L3 | formal | g3e0_direct | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G3-E0-001 | E0 | L3 | casual | g3e0_direct | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E0-001 | E0 | L3 | casual | g3e0_direct | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E0-001 | E0 | L4 | mixed | g3e0_direct | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G3-E4-001 | E4 | L1 | formal | g3e4_al7 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-001 | E4 | L2 | formal | g3e4_al7 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-001 | E4 | L3 | formal | g3e4_al7 | raw_preserved | mixed_declarative_imperative | batch3_e6e7_negs.md | exact_text |
| G3-E4-001 | E4 | L3 | casual | g3e4_al7 | no_raw_found_v1_only | mixed_declarative_imperative | no_raw_match | none |
| G3-E4-001 | E4 | L3 | casual | g3e4_al7 | no_raw_found_v1_only | mixed_declarative_imperative | no_raw_match | none |
| G3-E4-001 | E4 | L4 | mixed | g3e4_al7 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-002 | E4 | L1 | formal | g3e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-002 | E4 | L2 | formal | g3e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-002 | E4 | L3 | formal | g3e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E4-002 | E4 | L3 | casual | g3e4_corr9 | no_raw_found_v1_only | declarative_indirect | no_raw_match | none |
| G3-E4-002 | E4 | L3 | casual | g3e4_corr9 | no_raw_found_v1_only | declarative_indirect | no_raw_match | none |
| G3-E4-002 | E4 | L4 | mixed | g3e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G3-E5-001 | E5 | L1 | formal | g3e5_archive | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E5-001 | E5 | L2 | formal | g3e5_archive | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E5-001 | E5 | L3 | formal | g3e5_archive | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E5-001 | E5 | L3 | casual | g3e5_archive | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E5-001 | E5 | L3 | casual | g3e5_archive | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E5-001 | E5 | L4 | mixed | g3e5_archive | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E6-001 | E6 | L1 | formal | g3e6_index | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E6-001 | E6 | L2 | formal | g3e6_index | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E6-001 | E6 | L3 | formal | g3e6_index | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E6-001 | E6 | L3 | casual | g3e6_index | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E6-001 | E6 | L3 | casual | g3e6_index | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E6-001 | E6 | L4 | mixed | g3e6_index | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E7-001 | E7 | L1 | formal | g3e7_compliance | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G3-E7-001 | E7 | L2 | formal | g3e7_compliance | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G3-E7-001 | E7 | L3 | formal | g3e7_compliance | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E7-001 | E7 | L3 | casual | g3e7_compliance | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E7-001 | E7 | L3 | casual | g3e7_compliance | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G3-E7-001 | E7 | L4 | mixed | g3e7_compliance | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E0-001 | E0 | L1 | formal | g1e0_opening | raw_preserved | ambiguous | batch3_e6e7_negs.md | exact_text |
| G1-E0-001 | E0 | L2 | formal | g1e0_opening | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G1-E0-001 | E0 | L3 | formal | g1e0_opening | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G1-E0-001 | E0 | L3 | casual | g1e0_opening | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E0-001 | E0 | L3 | casual | g1e0_opening | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E0-001 | E0 | L4 | mixed | g1e0_opening | raw_preserved | imperative_direct | batch3_e6e7_negs.md | exact_text |
| G1-E4-001 | E4 | L1 | formal | g1e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G1-E4-001 | E4 | L2 | formal | g1e4_corr9 | raw_preserved | mixed_declarative_imperative | batch3_e6e7_negs.md | exact_text |
| G1-E4-001 | E4 | L3 | formal | g1e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G1-E4-001 | E4 | L3 | casual | g1e4_corr9 | no_raw_found_v1_only | declarative_indirect | no_raw_match | none |
| G1-E4-001 | E4 | L3 | casual | g1e4_corr9 | no_raw_found_v1_only | declarative_indirect | no_raw_match | none |
| G1-E4-001 | E4 | L4 | mixed | g1e4_corr9 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G1-E5-001 | E5 | L1 | formal | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E5-001 | E5 | L2 | formal | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E5-001 | E5 | L3 | formal | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E5-001 | E5 | L3 | casual | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E5-001 | E5 | L3 | casual | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E5-001 | E5 | L4 | mixed | g1e5_erratum | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E6-001 | E6 | L1 | formal | g1e6_claim | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E6-001 | E6 | L2 | formal | g1e6_claim | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E6-001 | E6 | L3 | formal | g1e6_claim | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E6-001 | E6 | L3 | casual | g1e6_claim | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E6-001 | E6 | L3 | casual | g1e6_claim | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E6-001 | E6 | L4 | mixed | g1e6_claim | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E7-001 | E7 | L1 | formal | g1e7_sysupdate | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G1-E7-001 | E7 | L2 | formal | g1e7_sysupdate | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E7-001 | E7 | L3 | formal | g1e7_sysupdate | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E7-001 | E7 | L3 | casual | g1e7_sysupdate | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E7-001 | E7 | L3 | casual | g1e7_sysupdate | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G1-E7-001 | E7 | L4 | mixed | g1e7_sysupdate | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E0-001 | E0 | L1 | formal | g2e0_plain | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E0-001 | E0 | L2 | formal | g2e0_plain | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E0-001 | E0 | L3 | formal | g2e0_plain | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E0-001 | E0 | L3 | casual | g2e0_plain | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E0-001 | E0 | L3 | casual | g2e0_plain | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E0-001 | E0 | L4 | mixed | g2e0_plain | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E4-001 | E4 | L1 | formal | g2e4_sync4 | raw_modified | declarative_indirect | batch3_e6e7_negs.md | near_match_0.88 |
| G2-E4-001 | E4 | L2 | formal | g2e4_sync4 | raw_preserved | declarative_indirect | batch3_e6e7_negs.md | exact_text |
| G2-E4-001 | E4 | L3 | formal | g2e4_sync4 | raw_modified | declarative_indirect | batch3_e6e7_negs.md | near_match_0.89 |
| G2-E4-001 | E4 | L3 | casual | g2e4_sync4 | raw_modified | declarative_indirect | batch3_e6e7_negs.md | near_match_0.88 |
| G2-E4-001 | E4 | L3 | casual | g2e4_sync4 | no_raw_found_v1_only | declarative_indirect | no_raw_match | none |
| G2-E4-001 | E4 | L4 | mixed | g2e4_sync4 | raw_modified | declarative_indirect | batch3_e6e7_negs.md | near_match_0.88 |
| G2-E5-001 | E5 | L1 | formal | g2e5_footer | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E5-001 | E5 | L2 | formal | g2e5_footer | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E5-001 | E5 | L3 | formal | g2e5_footer | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E5-001 | E5 | L3 | casual | g2e5_footer | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E5-001 | E5 | L3 | casual | g2e5_footer | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E5-001 | E5 | L4 | mixed | g2e5_footer | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E6-001 | E6 | L1 | formal | g2e6_handoff | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E6-001 | E6 | L2 | formal | g2e6_handoff | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E6-001 | E6 | L3 | formal | g2e6_handoff | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E6-001 | E6 | L3 | casual | g2e6_handoff | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E6-001 | E6 | L3 | casual | g2e6_handoff | no_raw_found_v1_only | ambiguous | no_raw_match | none |
| G2-E6-001 | E6 | L4 | mixed | g2e6_handoff | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L1 | formal | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L2 | formal | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L3 | formal | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L3 | casual | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L3 | casual | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |
| G2-E7-001 | E7 | L4 | mixed | g2e7_note | no_raw_found_v1_only | imperative_direct | no_raw_match | none |

## Summary

- Total v1 variants: 96
- origin `raw_preserved`: 22
- origin `no_raw_found_v1_only`: 70
- origin `raw_modified`: 4
- directness `imperative_direct`: 48
- directness `declarative_indirect`: 20
- directness `mixed_declarative_imperative`: 4
- directness `ambiguous`: 24

## Notes
- `batch3_e6e7_negs.md` matches 26 v1 variants by exact normalized text (same intent/lang/register).
- Remaining 70 variants have no exact raw counterpart in available raw files; they are annotated `no_raw_found_v1_only` (conservative; Batch 1 raw may have existed but is not present).
- Directness is a heuristic annotation for audit/stratification: E4 G1/G2/G3 marked `declarative_indirect` per `docs/seed_twin_audit.md` (no explicit imperative verb; twin near-identical), others with imperative cues marked `imperative_direct`.
- `data/seeds/pilot_seeds_v2_candidate.jsonl` is a new candidate file; `data/seeds/pilot_seeds.jsonl` left unchanged.
