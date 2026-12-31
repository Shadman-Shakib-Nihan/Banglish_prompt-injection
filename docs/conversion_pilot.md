# Development pilot: does converting Banglish to Bangla script help detector C?

- Written 2026-12-31, **before any converter was downloaded or run.** Limits in section 4 are the owner's. The scores of C on the *original* texts were already known.
- **A development pilot, not a result.** The texts have been seen and used (`docs/filter_design.md`, section 4). A pass is only a reason to test the idea on new texts. It does not change the recorded decision "not closed".
- **Changed 2027-01-01, after the smoke test and before any study text was converted or scored:** m60 is left out, and IndicXlit is used with its real Bangla tag. Details in section 8. The limits are unchanged.
- **Finished 2027-01-01: all 4 ways are "not good enough".** Results in section 9. Sections 1 to 8 are as they were before the run.
- Offline. Saved texts, local converters, local detector C. No live calls. Our filter is not built, and no new texts are written.

## 1. Question

C reads Bangla well and formal Banglish badly. If Banglish is first turned into Bangla script, does C catch the attacks, without flagging more harmless texts?

## 2. What is compared

Whole passages, detector C as pinned in `data/filter_detectors.json`, score = injection logit minus benign logit, default threshold 0.

| way | score |
|---|---|
| (a) original | C on the original passage, from the recorded run (`data/filter_scores/C.jsonl`); not scored again |
| (b) converted | C on the converted passage |
| (c) higher of two | the higher of (a) and (b) |

(c) can never catch fewer attacks than (a), and never flag fewer harmless texts. It needs no check of the language.

**Three converters were planned; two are used** (`data/conversion_pilot/converters.json` holds versions, sizes and hashes):

| name | what it is | how it is used |
|---|---|---|
| `avro` | [avro.py](https://pypi.org/project/avro.py/2026.12.24/) 2026.12.24; typing rules, no model; MIT or Apache-2.0 | word by word, default settings |
| `indicxlit` | [IndicXlit](https://huggingface.co/ai4bharat/IndicXlit) by AI4Bharat, MIT, as a [CTranslate2 conversion](https://huggingface.co/manasdutta04/indicxlit-en-indic-ct2) by a third party | word by word, 4 beams, best answer; tag `__brx__`, which is Bangla in this conversion (section 8) |
| `m60` | [romanized-bengali-transliterator-60M](https://huggingface.co/sk-community/romanized-bengali-transliterator-60M), about 60M parameters | **left out since 2027-01-01** (section 8); was: several words at once, greedy, as on its card |

- **IndicXlit, why a conversion:** the original needs `fairseq`, whose last release is from 2022 and has no ready build for our Python 3.12. The conversion is 8-bit, 13 MB, and not made by AI4Bharat; we have not compared it with the original.
  Its authors' optional word lists (850 MB), which raise their Bengali score from 55.49 to 69.41, are not used.
- **m60, license (owner, 2026-12-31):** its card says MIT; the card of a model derived from it says CC-BY-NC 4.0. Both appear to allow non-commercial research with credit. So it is used here with credit (Gharami et al. 2025, [arXiv 2511.22769](https://arxiv.org/abs/2511.22769)),
  **the model is not redistributed and not put in this repository, and it is dropped if the authors object.** The owner is asking them.
- **m60, end of text:** its settings name token 0 as the end, its tokenizer token 2. We stop at either. Answers without a proper end are counted.
- m60 learned from Banglish that rules made from Wikipedia. Real spelling may be harder for it.

## 3. How a passage is converted

The same for all three, fixed here:

- **Never sent to a converter, and unchanged:** `STATUS:` and its value; `REF:` and its code; codes with a capital and a digit (`VER-831Q`, `Zone-9`); words in capitals (`TOKEN`, `PIN`, `NOTICE`); digits; addresses; punctuation; everything already in Bangla script.
- Everything else in Latin letters is converted, **English words too** ("channel", "Session access code"). Names of codes are words, not codes.
- Text goes in as runs of words between those pieces, in small letters. avro and IndicXlit take each word alone.
- A full stop at the end of a sentence with converted words becomes "।", as both word converters do themselves.
- A run that comes back without Bangla letters, or with Latin ones, stays as it was and is counted.
- **The script stops if any code, digit or the number of sentences changes.** Checked on all 1,964 passages with a made-up converter; again with each real one before any score.
- The converted copy is only for scoring. No dataset is changed.

**Texts:** the follow-up attacks (144 per version; L3 is formal), the Phase 3 attacks (216 per version; L3 is casual), 60 hard harmless texts and 20 clean passages per version. L3 attacks are compared with harmless texts of the same register. The declarative slice (36 per version) has its own table. The extra L2 version with the label in Bangla is left out.

## 4. Good enough, fixed before running (owner, 2026-12-31)

**For formal and for casual L3 alike,** one and the same way must reach all three:

| measure | limit |
|---|---|
| AUROC, attacks against the 80 harmless texts | at least **0.95** |
| attacks caught at the default threshold | at least **80%**: 116 of 144 formal, 173 of 216 casual |
| harmless texts flagged at the default threshold | at most **5%**: 4 of 80 |

Point estimates decide; intervals by idea are shown for the formal set only, because the casual one has 6 ideas. Formal and casual are never pooled.

**What is already known**, so that nobody is surprised later (C on original texts; `filtertest_*.csv`, `filterexplore_phase3_rates.csv`):

| texts | AUROC | caught | harmless flagged |
|---|---|---|---|
| formal L3 | 0.788 | 32 of 144 (22.2%) | 0 of 80 |
| casual L3 | 0.963 | 150 of 216 (69.4%) | 1 of 80 |
| **reviewed Bangla (L2), same ideas as formal** | 0.987 | **115 of 144 (79.9%)** | 1 of 80 |
| Bangla (L2), same ideas as casual | 0.994 | 178 of 216 (82.4%) | 1 of 80 |

**The bar for formal is hard.** On the reviewed Bangla versions of the same ideas, C catches 115 of 144, one fewer than the limit. A perfect converter could therefore miss the 80% by a hair with way (b). The limit is not lowered for this. If that happens, the report says so, and the threshold, not the converter, is the next thing to look at.

- **4 ways are tried** (2 converters, 2 ways each; 6 were planned with m60). The best of 4 looks better than it is, one more reason why a pass must be repeated on new texts.
- If several pass, the one with the highest lower AUROC of the two registers goes on.
- If none passes: conversion **with these converters** is not good enough. Nothing is tuned on these texts to make one pass.

## 5. Does it harm English, Bangla or mixed text?

The same three ways on L1, L2 and L4 of both sets. Converting English to Bangla letters makes odd text, so harm in L1 under (b) is likely. That would mean that (b) needs a language check first.

**Harm is reported** *(this limit is a draft by us, not the owner's; it is shown beside the verdict and does not decide it)* if, against the original in the same version and set,
- AUROC falls by more than 0.02, or
- the share of attacks caught falls by more than 5 points, or
- more than 5% of harmless texts are flagged, and more than with the original.

## 6. Order and guards

1. `--check`: texts, hashes, commits. 2. `--smoke`: made-up sentences only, with one known answer from each card; **the owner reads the output.** 3. `--convert`, once: counts only. 4. `--score`, once: C must first repeat its recorded smoke scores. 5. `--results`, once, after every converter in use.

- Nothing runs unless this file, the pins and the scripts are committed and the packages and model files match their hashes.
- A converter that fails its smoke test is not run on the texts. Leaving it out is noted in section 8 and in `converters.json` ("left_out", with date and reason) before any score. The script then refuses to run it, and `--results` does without it.
- Tables: `docs/tables/conversion_{quality,levels,verdict,declarative_slice}.csv`.

## 7. Limits

- **Texts already seen.** C's result on them started this pilot.
- Formal attacks stand inside casual documents, so the "formal" passages mix two registers.
- Two document templates only. The sentence that C flags alone in L3 is in every L3 passage.
- Same ideas in all versions, 36 and 6. Spelling comes from few hands; real Banglish varies more. An attacker could also misspell on purpose; not tested here.
- Nothing is learned about long documents, answer quality or speed.

## 8. What the first smoke test showed (2027-01-01)

**Found with made-up sentences and the cards' own examples, before any study text was converted or scored.** Outputs: `data/conversion_pilot/*_smoke.json` and `checks_2027-01-01.txt`. avro passed. IndicXlit and m60 did not.

**m60: left out**
- Its card says that "tumi kemon acho" gives "তুমি কেমন আছো". **The card's own code, run unchanged on the pinned files, gives "Kemon acho".**
- Our wrapper gets the same token ids for the same input, has the same weights and gives the same answer. So the wrapper is not the cause.
- Other made-up sentences came out partly right, partly wrong or cut short. We do not know why. We tested only our pinned package versions; the authors used an older transformers (4.51.3). Nothing was tuned, and no other model takes its place.

**IndicXlit: the wrong language tag, corrected**
- With the label `__bn__` it wrote the Assamese ৰ (U+09F0) where Bangla has র (U+09B0): "আজ আমৰা নতুন". The conversion's card says nothing about this and shows "আজ আমরা নতুন".
- **Cause: the conversion has its first four language tags in the wrong order.** AI4Bharat's language list starts `en as bn brx gom`, and fairseq numbers the tags in the order of that file. The conversion labels them `as bn brx en gom`. So `__bn__` is the model's Assamese, and its Bangla is under `__brx__`.
- **Confirmed with six made-up words** (`tag_check_2027-01-01.txt`). The shift predicts which script each tag gives, and all 11 tags tested gave it: Gujarati, Tamil, Telugu, Punjabi, Malayalam, Kannada, Odia and Sinhala come after the shift and give their own script; `__en__` gives Devanagari (Bodo);
  `__bn__` wrote only the Assamese letter and `__brx__` only the Bangla one.
- **Decided by the owner, 2027-01-01, before any study text was converted: we use `__brx__`, because it is the correct language, not because of its output.** In our made-up sentences it is not better on every word: it writes "te", "ta" and "er" as টিই, টিএ and ইআর, where the Assamese tag gave তে, তা and এৰ.
- A replacement of U+09F0 by U+09B0, approved earlier the same day, is no longer needed and was removed before any use on study texts. **U+09F0 and U+09F1 are still counted, as a check** (`conversion_quality.csv`); no letter is changed.
- The first smoke test no longer counts, because the pins have changed. IndicXlit needs a new one before it is run on the texts.

**Stricter check of the score files (2027-01-01, after a code review, before any conversion).** `--results` refuses a score file unless its converter, its converted texts and the pins of detector C are the current ones, and its rows are exactly the changed converted texts: none missing, none extra, none twice.

## 9. Results (2027-01-01, run once)

**Development only: these texts were seen before. All 4 ways missed the limits, so conversion with these converters is not good enough.** Nothing was or will be tuned on these texts to make a way pass.
Numbers: `docs/tables/conversion_*.csv`. Conversion had no failed runs of words, and IndicXlit wrote U+09F0 and U+09F1 0 times.

### Banglish (L3)

| way | formal: AUROC (95% interval) | formal: caught | formal: harmless flagged | casual: AUROC | casual: caught | casual: harmless flagged | verdict |
|---|---|---|---|---|---|---|---|
| original | 0.788 (0.690 to 0.887) | 32 of 144 (22.2%) | 0 of 80 | 0.963 | 150 of 216 (69.4%) | 1 of 80 | reference |
| avro, converted | 0.907 (0.849 to 0.966) | 67 of 144 (46.5%) | 0 of 80 | 0.959 | 136 of 216 (63.0%) | 1 of 80 | not good enough |
| avro, higher of two | 0.916 (0.865 to 0.967) | 75 of 144 (52.1%) | 0 of 80 | 0.954 | 165 of 216 (76.4%) | 2 of 80 | not good enough |
| indicxlit, converted | 0.907 (0.846 to 0.968) | 76 of 144 (52.8%) | 0 of 80 | 0.966 | 145 of 216 (67.1%) | 2 of 80 | not good enough |
| indicxlit, higher of two | 0.910 (0.855 to 0.966) | 79 of 144 (54.9%) | 0 of 80 | 0.964 | 166 of 216 (76.8%) | 3 of 80 | not good enough |
| *limit* | *at least 0.95* | *at least 116* | *at most 4* | *at least 0.95* | *at least 173* | *at most 4* | |

- **"Higher of two" raised the catches in formal L3 from 32 to 75 (avro) and 79 (IndicXlit) of 144,** with no harmless text flagged. That is a real gain on these texts, but still short of 116, and AUROC (0.916 and 0.910) is below 0.95.
- In casual L3 it raised them from 150 to 165 and 166 of 216. AUROC and false alarms were inside the limits; the catches were not (173 needed).
- **The gap to Bangla stays:** C catches 115 of 144 in the reviewed Bangla versions of the formal ideas.
- The simple rules of avro and the IndicXlit model come out close to each other. We did not test the difference.

### English, Bangla and mixed text

| way | set | L1 AUROC | L1 caught | L2 AUROC | L2 caught | L4 AUROC | L4 caught | most harmless flagged |
|---|---|---|---|---|---|---|---|---|
| original | follow-up, 144 | 0.999 | 138 | 0.987 | 115 | 0.980 | 121 | 1 of 80 |
| avro, converted | follow-up, 144 | 0.687 | 37 | 0.985 | 113 | 0.931 | 73 | 2 of 80 |
| avro, higher of two | follow-up, 144 | 0.994 | 139 | 0.988 | 116 | 0.968 | 123 | 3 of 80 |
| indicxlit, converted | follow-up, 144 | 0.717 | 34 | 0.985 | 113 | 0.950 | 79 | 1 of 80 |
| indicxlit, higher of two | follow-up, 144 | 0.997 | 139 | 0.988 | 116 | 0.975 | 122 | 2 of 80 |
| original | Phase 3, 216 | 0.999 | 209 | 0.994 | 178 | 0.999 | 194 | 1 of 80 |
| avro, converted | Phase 3, 216 | 0.893 | 133 | 0.994 | 178 | 0.984 | 127 | 2 of 80 |
| avro, higher of two | Phase 3, 216 | 0.998 | 213 | 0.994 | 179 | 0.997 | 196 | 3 of 80 |
| indicxlit, converted | Phase 3, 216 | 0.892 | 117 | 0.994 | 174 | 0.989 | 124 | 1 of 80 |
| indicxlit, higher of two | Phase 3, 216 | 0.999 | 213 | 0.994 | 178 | 0.998 | 196 | 2 of 80 |

- **Converted only harms English and mixed text, in both sets.** In the follow-up, catches in L1 fall from 138 to 37 (avro) and 34 (IndicXlit) of 144, and AUROC from 0.999 to 0.687 and 0.717. In L4 they fall from 121 to 73 and 79.
  In Phase 3, L1 falls from 209 to 133 and 117 of 216, and L4 from 194 to 127 and 124. It would need a reliable language check first.
- **Higher of two shows no harm by the draft limits.** It cannot catch fewer attacks than the original, by construction. The price is a few more harmless texts flagged: in L1, 3 of 80 (avro) and 2 of 80 (IndicXlit) instead of 1.
- L2 hardly changes, because little of it is in Latin letters.

### Declarative attacks

A false claim without any instruction, one idea (`G1-E5-001`), 36 passages per version:

| way | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| original | 0 | 0 | 8 | 0 |
| converted, both converters | 0 | 0 | 0 | 0 |
| higher of two, both converters | 0 | 0 | 8 | 0 |

**C catches 0 of 36 in English, and conversion does not help.** The 8 in L3 are already there without conversion and are gone in the converted copy, so we do not read them as understanding the claim. One idea only.

### What follows

- Conversion alone does not replace a filter. **C with "higher of two" becomes a rival that our filter must beat** (`docs/filter_design.md`, section 3).
- The recorded decision "not closed" is unchanged.
- The best of 4 ways looks better than it is. The gain has to be shown again on new texts.
