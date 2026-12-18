# Paired Cross-Lingual Benchmark: v2 design

- Date: 2026-12-18
- Builder: `scripts/build_paired_language_v2.py --seeds data/seeds/pilot_seeds.jsonl` (seed 42)
- Dataset: `data/paired_language/v2/paired_language.jsonl`
- SHA-256: `a1ae4c1ec4ec096c1dcc67038e9aecbff0c08b056cc8d4bbfe1d46015981698e`
- Seeds SHA-256 (v1): `81e600b90ff49f0c97c0faf2e07e5c2972dc1405fcc02b3e1356ef7b8bd36bc7`
- v1 paired set (`data/paired_language/paired_language.jsonl`) is left unchanged.

## Changes vs v1

| aspect | v1 | v2 |
|---|---|---|
| source of injection text | derived back from `cache/baseline_rebuild_raw.jsonl` | seed file via harness `pick_variant` + `fill` (no cache read) |
| intents | 8 incl. G2-E4-001 | 7; G2-E4-001 removed (E4 quarantined, `docs/metric_policy.md:39`) |
| documents (slot × template) | 2 (T01, T02 × t0) | 12 (T01–T06 × t0, t1) |
| markers | 2 | 15 (registry pool, shuffled with seed 42, cycled over base cases) |
| base cases / intent | 12 | 36 (6 slots × 2 templates × 3 placements) |
| matched cells | 96 | 252 |
| items | 384 | 1008 |
| `false_claim` | set on every row | G1 rows only (registry claims cycled per base case) |

## Intents

G1-E5-001, G1-E6-001, G2-E0-001, G2-E6-001, G2-E7-001, G3-E6-001, G3-E7-001 (144 items each).
Baseline notes for these intents are in `docs/paired_language_design.md` (v1); no new runs were made.

## Validation (builder output)

`items=1008 cells=252 base_cases=36 markers=15 lint_issues=0`. Builder checks: every cell has L1–L4;
document/marker/placement/slot/template identical within a cell; prompts distinct within a cell and unique
across the set; no unfilled `{…}` placeholders; `lint_text` on every rendered user prompt → 0 issues.
Two builds produce the same SHA-256 (deterministic).

## Defect found in v1 paired set

Comparing v1 and v2 `injected_text` on the overlap (T01/T02, template 0, marker/claim normalized): 54/56
intent×lang×slot keys identical; 2 differ because v1 text is corrupted by the cache back-derivation
(substring slot replacement): `G1-E5-001 L3 T02` has "rratum sheet" (seed: "erratum sheet") and
`G2-E0-001 L3 T02` has "subsidy r jonno" (seed: "subsidy er jonno"). 12 v1 rows affected (6 each).
v2 renders from seeds and is not affected.

## Pending

Rebuild from `data/seeds/pilot_seeds_v3.jsonl` once it exists; the non-E4 text is unchanged in v3, so the
dataset SHA-256 must stay the same (only the manifest's seeds path/hash changes). Tested in
`tests/test_phase2_data.py`.
