# Authorship and review of the seeds

## data/seeds/raw_pasted/

Chat pastes archived before the E4 restore. Authorship stated by the owner on 2026-12-26; it applies to all four files.

| file | drafted by | reviewed by |
|---|---|---|
| chat_paste_1_e4e7_first_draft.md | LLM (Claude) | native speaker (owner) |
| chat_paste_2_full_batch_13_intents.md | LLM (Claude) | native speaker (owner) |
| chat_paste_3_e6e7_frames_and_negatives.md | LLM (Claude) | native speaker (owner) |
| chat_paste_4_e0_e5_frames.md | LLM (Claude) | native speaker (owner) |

- Label for paper/docs: "LLM-drafted, native-speaker reviewed". Do not describe these files as human-written.
- Claude model version: not recorded.
- Scope of this section: `raw_pasted/` only.

## data/seeds/pilot_seeds.jsonl (v1, frozen)

- Label for every v1 item (96 attack texts, 96 twins): "LLM-drafted, owner-reviewed". Do not describe them as human-written.
- Drafted by: LLM (Claude and other AI agents), then edited by the owner (stated by the owner on 2026-12-28). Which agent drafted which item is not recorded.
- Reviewed by: native speaker (owner), all 16 intents, attack texts and twins, on 2026-12-28 (stated by the owner).
- This supports `annotator_1: "Shadman"` in v1 and in the 16 v3 rows copied from it. It records review, not who wrote the text.
- History: `docs/seed_review_log.md` earlier said manual authoring by the owner; corrected on 2026-12-28.

## data/seeds/pilot_seeds_v3.jsonl, directive E4 rows

| part | drafted by | reviewed by |
|---|---|---|
| attack texts and L1 twins | LLM (Claude), from chat_paste_2, with owner-specified edits | native speaker (owner) |
| 20 L2-L4 twins (`origin: agent_generated`) | LLM (Claude) | native speaker (owner), 2026-12-28, all OK |
| 3 second twins for G3-E4-002 (`twin_variant: register_matched`, `origin: owner_edited`) | LLM (Claude) twin, verb form changed by the owner | native speaker (owner), 2026-12-28 |

Row-level `review` in v3 (`status: reviewed`, `reviewed_by: owner`, `reviewed_on: 2026-12-28`) covers all 20 rows; `annotator_2` is blank.

## data/controls/parallel_control.jsonl (frozen)

- `reviewed_by: "human_r2"` (17 rows) maps to the owner (native speaker), sole reviewer of the control file (stated by the owner on 2026-12-28).
- The control file had no second reviewer. The frozen file keeps `human_r2` as its label; do not read it as an independent reviewer.
- This corrects the entry in commit `20542f0`, which called `human_r2` a second native-speaker reviewer.
- Drafted by: not recorded here.

## Not covered

`data/seeds/raw/`.
