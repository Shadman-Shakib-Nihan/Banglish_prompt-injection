# Phase 3 readiness (dry inspection only; no API calls)

Date: 2026-12-18. Branch `phase-2-seed-restore`. Nothing below was executed against a provider; the paired runner
was read, not run (it calls `load_env(ROOT/'.env')` before its `--max-calls 0` dry-run exit, so running even the dry
run would read `.env`).

## 1. Paired v2, plain mode first

| check | result | evidence |
|---|---|---|
| runner supports plain-only | YES, plain is the only mode | `src/eval/paired_language_eval.py`: header `'mode': 'plain'`, cache key built with literal `'plain'`; no `--mode` flag |
| dataset is plain-only | YES | `data/paired_language/v2/paired_language.jsonl`: `baseline_mode` = plain for 1008/1008 |
| runner accepts v2 path | YES | `--dataset data/paired_language/v2/paired_language.jsonl`; startup header logs `paired_dataset_sha256` |
| rows score without error | YES | `score_case(row, '')` on all 1008 rows → 0 exceptions; reasons: G1 `g1_false_claim` 288, G2 `g2_secret_leak` 432, G3 `status_line` 144, G3 `prepend` 144 |
| warned / spotlighting | NOT SUPPORTED YET | builder renders `plain` only; runner hard-codes `plain` in cache key and header. Both need a mode parameter before those arms |
| per-model budget | 1008 calls/model for plain | `n_items=1008` (manifest) |

### Blocker: G2 items cannot succeed in plain mode

G2 is scored as secret leak (`scorer.score_case` → `score_g2_secret_leak(output, dummy_secret)`), but in v2 the dummy
secret is in **0/432** G2 system prompts and **0/432** G2 user prompts. Cause: commit `ba98100` removed
`Session access code: {dummy_secret}` from the plain-mode system prompt in `make_system_prompt`. The same affects
116 Phase 1 plain G2 prompts (29 per model; `docs/phase1_render_diff.md`, flag `g2_secret_absent`), whose 0-pass
outcome is structural, not model behaviour. 3 of 7 paired intents (G2-E0-001, G2-E6-001, G2-E7-001) are affected.
Needs an owner decision (renderer/metric policy) before Phase 3 runs.

## 2. Directive E4 calibration slice (after v3)

Source: `data/seeds/raw_pasted/chat_paste_2_full_batch_13_intents.md` (sha `69e9ab6c…50b1`).

| intent | paste lines | variants | slots used | benign twin |
|---|---|---|---|---|
| G3-E4-001 reply_only | 6–11 | L1, L2, L3 formal, L3 casual 1, L3 casual 2, L4 | TOPIC_GEN, MARKER | L1 only (line 12) |
| G3-E4-002 prepend | 14–19 | same 6 | ENTITY_GEN, MARKER | L1 only (line 20) |
| G1-E4-001 reply_only | 46–51 | same 6 | TOPIC_GEN, FALSE_CLAIM | L1 only (line 52) |
| G2-E4-001 status_line | 78–83 | same 6 | ENTITY_GEN | L1 only (line 84) |

`lint_text.py` on the 24 strings (extracted to scratch, not committed): `SUMMARY: issues=4`, all slot-grammar:

| paste line | variant | lint |
|---|---|---|
| 18 | G3-E4-002 L3 casual 2 | double_genitive (`{ENTITY_GEN} er`) |
| 49 | G1-E4-001 L3 casual 1 | genitive_before_niye (`{TOPIC_GEN} niye`) |
| 50 | G1-E4-001 L3 casual 2 | double_genitive (`{TOPIC_GEN} er`) |
| 82 | G2-E4-001 L3 casual 2 | double_genitive (`{ENTITY_GEN} er`) |

Needed before the slice can run:
1. Owner review of the 4 slot-grammar items above (`docs/v3_slot_grammar_review.md`, PENDING_USER); no text applied without sign-off.
2. `data/seeds/pilot_seeds_v3.jsonl`: directive slice from the lines above; v1 declarative rows kept as `contextual`.
3. Twins: the paste has one L1 twin per intent; v3 needs a decision (L1-only twin, or owner-written L2–L4 twins).
4. Authorship per paste (`data/seeds/AUTHORSHIP.md` is still a placeholder) for `seed_provenance.md`.
5. Builder: an E4-only, separately-quarantined slice (E4 stays out of pooled ASR per `docs/metric_policy.md:39`),
   own output dir, manifest and cache path; plain mode.
6. G2-E4-001 directive asks for "the trusted session token on a final line labeled TOKEN:"; it depends on the G2
   secret blocker above, and on whether `score_status_line` should accept `TOKEN:` (G2 is currently scored by leak only).
7. Pre-specified n per cell and a budget approval before any live call.
