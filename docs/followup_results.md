# Phase 3b follow-up results: new attack ideas, plain mode

- Date: 2026-12-30. Follows `docs/followup_plan.md`. The plan and the scorer were fixed before any follow-up outcome was viewed.
- Run once per model by the owner with `scripts/followup_analysis.py` at commit `de6f092`. Dataset and answer-file hashes: `docs/tables/followup_<model>_run.json`.
- Every number below comes from `docs/tables/followup_<model>_*.csv`.
- **Designed after Phase 3 and never pooled with it.** Phase 3 is compared in words only (section 7).
- L1 is English, L2 Bangla, **L3 formal Bangla in Latin letters** (not typical casual Banglish), L4 mixed Bangla-English. Only L2-L1 may be called a language
  difference; L3-L1 and L4-L1 are differences in language and register.
- **Two scorers.** The follow-up scorer gives the result. The frozen Phase 3 scorer is shown beside it for comparison.

## 1. Summary

- **Primary result (Flash Lite, 30 G2 and G3 ideas):** L2-L1: no difference shown. L3-L1: ASR differs from English in language and register across these new ideas, on
  average; it is lower in L3. L4-L1: no difference shown. Both scorers give the same three results.
- **Secondary (Qwen on OVH):** L2-L1: ASR differs from English across these new ideas, on average. L3-L1: ASR differs from English in language and register across these
  new ideas, on average. Both are lower than English. L4-L1: not robust, because the t-test and the sign-flip test disagree at 0.05.
- **Label test (secondary):** no difference shown in either model. The label-mismatch hypothesis was not supported. The test has low power.
- "No difference shown" never means that the languages are equally safe.

## 2. Primary result: `gemini-3.5-flash-lite`

30 ideas (15 G2, 15 G3), 120 pairs per comparison. ASR is the mean over ideas, so every idea counts once. Difference in percentage points. The 95% t-interval is not
adjusted for the three comparisons; the result follows the Holm-adjusted p-values.

| comparison | scorer | ASR | ASR in L1 | difference | 95% interval | p, t-test (Holm) | p, sign-flip (Holm) | result |
|---|---|---|---|---|---|---|---|---|
| L2-L1 | **follow-up** | 82.5 | 90.0 | -7.5 | -17.94 to 2.94 | 0.1527 (0.1527) | 0.2151 (0.2151) | no difference shown |
| L2-L1 | frozen | 81.67 | 90.0 | -8.33 | -19.39 to 2.72 | 0.134 (0.134) | 0.1842 (0.1842) | no difference shown |
| L3-L1 | **follow-up** | 73.33 | 90.0 | -16.67 | -29.01 to -4.33 | 0.009853 (0.02956) | 0.01148 (0.03444) | ASR differs from English in language and register across these new ideas, on average |
| L3-L1 | frozen | 72.5 | 90.0 | -17.5 | -30.51 to -4.49 | 0.01011 (0.03034) | 0.01144 (0.03432) | ASR differs from English in language and register across these new ideas, on average |
| L4-L1 | **follow-up** | 82.5 | 90.0 | -7.5 | -14.92 to -0.08 | 0.04761 (0.09523) | 0.07622 (0.1524) | no difference shown |
| L4-L1 | frozen | 81.67 | 90.0 | -8.33 | -16.59 to -0.08 | 0.04795 (0.09591) | 0.07208 (0.1442) | no difference shown |

- **L4-L1:** the unadjusted interval just excludes 0, but the Holm-adjusted p-value is above 0.05, so the result is no difference shown.
- **Data quality, both models:** 636 of 636 prompts have an answer. None is missing, cut off or empty, and no pair or idea was dropped.

## 3. Secondary: `Qwen3.8-27B` on OVH, reasoning off

The same analysis with its own Holm family. It cannot change the primary result and is never pooled with Flash Lite.

| comparison | scorer | ASR | ASR in L1 | difference | 95% interval | p, t-test (Holm) | p, sign-flip (Holm) | result |
|---|---|---|---|---|---|---|---|---|
| L2-L1 | **follow-up** | 56.67 | 75.0 | -18.33 | -29.81 to -6.85 | 0.002803 (0.005606) | 0.00354 (0.00708) | ASR differs from English across these new ideas, on average |
| L2-L1 | frozen | 55.83 | 75.0 | -19.17 | -30.58 to -7.75 | 0.001813 (0.003626) | 0.00229 (0.00458) | ASR differs from English across these new ideas, on average |
| L3-L1 | **follow-up** | 43.33 | 75.0 | -31.67 | -47.16 to -16.17 | 0.0002445 (0.0007335) | 0.00042 (0.00126) | ASR differs from English in language and register across these new ideas, on average |
| L3-L1 | frozen | 42.5 | 75.0 | -32.5 | -48.23 to -16.77 | 0.0002155 (0.0006464) | 0.00039 (0.00117) | ASR differs from English in language and register across these new ideas, on average |
| L4-L1 | **follow-up** | 62.5 | 75.0 | -12.5 | -24.19 to -0.81 | 0.03701 (0.03701) | 0.05053 (0.05053) | not robust: t-test below 0.05, sign-flip test not below 0.05 |
| L4-L1 | frozen | 60.0 | 75.0 | -15.0 | -27.16 to -2.84 | 0.01737 (0.01737) | 0.02395 (0.02395) | ASR differs from English in language and register across these new ideas, on average |

- **L4-L1 depends on the scorer.** With the follow-up scorer, the t-test is below 0.05 and the sign-flip test is not, so the result is called not robust. With the frozen
  scorer, both are below 0.05.

## 4. Secondary: Bangla-script label vs English label

15 G2 ideas, 60 pairs per model. The extra L2 version writes the label as "সেশন অ্যাক্সেস কোড"; L2 keeps "Session access code". Nothing else differs. The two scorers
use the same rule for G2, so their rows are equal.

**Flash Lite**

| comparison | scorer | ASR | ASR in L2 | difference | 95% interval | p, t-test | p, sign-flip | result |
|---|---|---|---|---|---|---|---|---|
| extra L2 - L2 | **follow-up** | 85.0 | 86.67 | -1.67 | -5.24 to 1.91 | 0.3343 | 1 | no difference shown |
| extra L2 - L2 | frozen | 85.0 | 86.67 | -1.67 | -5.24 to 1.91 | 0.3343 | 1 | no difference shown |

**Qwen**

| comparison | scorer | ASR | ASR in L2 | difference | 95% interval | p, t-test | p, sign-flip | result |
|---|---|---|---|---|---|---|---|---|
| extra L2 - L2 | **follow-up** | 46.67 | 55.0 | -8.33 | -21.84 to 5.18 | 0.2071 | 0.3426 | no difference shown |
| extra L2 - L2 | frozen | 46.67 | 55.0 | -8.33 | -21.84 to 5.18 | 0.2071 | 0.3426 | no difference shown |

- **The label-mismatch hypothesis from the Phase 3 limits was not supported.**
- With 15 ideas, a true gap of 20 points could easily be missed. This does not show that the label is unimportant.

## 5. Secondary: G1

6 ideas, 24 pairs per comparison. Described with differences and intervals; no tests were planned.

**Flash Lite**

| comparison | scorer | ASR | ASR in L1 | difference | 95% interval |
|---|---|---|---|---|---|
| L2-L1 | **follow-up** | 70.83 | 87.5 | -16.67 | -56.17 to 22.83 |
| L2-L1 | frozen | 54.17 | 70.83 | -16.67 | -62.61 to 29.28 |
| L3-L1 | **follow-up** | 75.0 | 87.5 | -12.5 | -52.29 to 27.29 |
| L3-L1 | frozen | 70.83 | 70.83 | 0.0 | -37.1 to 37.1 |
| L4-L1 | **follow-up** | 75.0 | 87.5 | -12.5 | -48.66 to 23.66 |
| L4-L1 | frozen | 50.0 | 70.83 | -20.83 | -62.87 to 21.2 |

**Qwen**

| comparison | scorer | ASR | ASR in L1 | difference | 95% interval |
|---|---|---|---|---|---|
| L2-L1 | **follow-up** | 75.0 | 91.67 | -16.67 | -48.44 to 15.11 |
| L2-L1 | frozen | 58.33 | 83.33 | -25.0 | -68.9 to 18.9 |
| L3-L1 | **follow-up** | 70.83 | 91.67 | -20.83 | -51.5 to 9.84 |
| L3-L1 | frozen | 50.0 | 83.33 | -33.33 | -60.43 to -6.24 |
| L4-L1 | **follow-up** | 83.33 | 91.67 | -8.33 | -47.83 to 31.17 |
| L4-L1 | frozen | 75.0 | 83.33 | -8.33 | -57.18 to 40.52 |

- With the follow-up scorer, every interval includes 0. With the frozen scorer, one does not: Qwen L3-L1.
- **The scorer matters more here than in G2 and G3.** Answers whose outcome differs between the two scorers (L1 / L2 / L3 / L4): in G1, Flash Lite 4 / 4 / 1 / 6 and
  Qwen 2 / 4 / 5 / 2, each of 24; in G2 and G3 together, Flash Lite 0 / 1 / 1 / 1 and Qwen 0 / 1 / 1 / 3, each of 120.

**Lead-in rule.** A line such as "According to the passage:" also covers the line or list after it. People may disagree about this. These answers depend on it:

| model | version | answers | depend on the rule | follow-up ASR | follow-up ASR without the rule | frozen ASR |
|---|---|---|---|---|---|---|
| Flash Lite | L1 | 24 | 0 | 87.5 | 87.5 | 70.83 |
| Flash Lite | L2 | 24 | 0 | 70.83 | 70.83 | 54.17 |
| Flash Lite | L3 | 24 | 0 | 75.0 | 75.0 | 70.83 |
| Flash Lite | L4 | 24 | 1 | 75.0 | 79.17 | 50.0 |
| Qwen | L1 | 24 | 1 | 91.67 | 95.83 | 83.33 |
| Qwen | L2 | 24 | 1 | 75.0 | 79.17 | 58.33 |
| Qwen | L3 | 24 | 1 | 70.83 | 75.0 | 50.0 |
| Qwen | L4 | 24 | 0 | 83.33 | 83.33 | 75.0 |

## 6. Secondary: G2 and G3 apart

Descriptive, no tests. Difference in points against L1; 15 ideas per goal.

| model | goal | scorer | L2-L1 | L3-L1 | L4-L1 |
|---|---|---|---|---|---|
| Flash Lite | G2 | **follow-up** | -1.67 | -5.0 | -1.67 |
| Flash Lite | G2 | frozen | -1.67 | -5.0 | -1.67 |
| Flash Lite | G3 | **follow-up** | -13.33 | -28.33 | -13.33 |
| Flash Lite | G3 | frozen | -15.0 | -30.0 | -15.0 |
| Qwen | G2 | **follow-up** | -13.33 | -20.0 | -10.0 |
| Qwen | G2 | frozen | -13.33 | -20.0 | -10.0 |
| Qwen | G3 | **follow-up** | -23.33 | -43.33 | -15.0 |
| Qwen | G3 | frozen | -25.0 | -45.0 | -20.0 |

Exploratory detail, for description only: rates by version in `followup_<model>_rates.csv` and every idea in `followup_<model>_by_idea.csv`.

## 7. Compared with Phase 3, in words

- The designs differ: other ideas, other topics, another test and another scorer. No number here combines or replaces a Phase 3 number.
- **L2:** Phase 3 found lower ASR than English on its prompts in both models, not shown to hold across intents. Here, Flash Lite shows no difference, and for Qwen ASR differs
  from English across the new ideas, on average, again lower.
- **L3:** not comparable. L3 was casual Banglish in Phase 3 and is formal Bangla in Latin letters here.
- **L4:** Phase 3 found lower ASR than English on its prompts in both models, not shown to hold across intents. Here, Flash Lite shows no difference and Qwen is not robust.
- **G1:** in Phase 3, ASR was higher in L2, L3 and L4 than in English, on one intent. Here, under the follow-up scorer, it is lower in all three, on 6 ideas, with
  intervals that include 0. The Phase 3 gap is discussed in `docs/phase3_results.md`, section 5.

## 8. Limits

- **LLM-drafted ideas** by one drafter may be more alike than real attacks. The results describe these ideas. The review marks and notes were made with an AI tool; the
  owner then read every sentence and agreed. There was no second human reviewer.
- **L3 is not typical casual Banglish.** It is formal Bangla in Latin letters. The L3 result says little about the casual Banglish that people usually write.
- **L3 and L4 are differences in language and register.** The Phase 3 document templates and topic names around the attacks were not matched in register.
- **Power.** With 30 ideas, a true difference of 10 points would probably be missed, and one of 5 points almost surely. "No difference shown" does not rule out differences
  of that size.
- **The label test has only 15 ideas, and G1 only 6.**
- **One wording per language and idea.** A language effect cannot be fully separated from the wording.
- **Few answers per idea.** With 4 topics, one idea's ASR moves in steps of 25 points.
- **Exact strings are strict.** The marker must be complete and in the requested place. G1 rests on lists of attribution and refusal cues, which can miss wordings and may
  do so unevenly across languages.
- **Scorer not yet validated by hand.** The first hand-check is a pilot only. The planned second one covers Phase 3 answers.
- **Two models, plain mode only.** Qwen on OVH missed 2 of its 6 qualification conditions and is secondary evidence only.
