# Related work: prompt injection and safety in Bangla and Banglish

- Read on 2026-12-30. Papers: the arXiv HTML versions. Repositories: README, reports, file lists and selected data or logs. No model or dataset was downloaded or run.
- **We are not the first to study Bangla or Banglish prompt injection, or defences against it.** Never write "first", "no prior work" or similar.
- This corrects our own earlier note, which said that a search had found no benchmark of injection detection in Bangla or Banglish. MIPIAD, bhasha-shield and TasnimPuc all report such detection.
- Numbers below are the authors' own. We have not reproduced any of them.

## 1. Overview

| work | attack type | Bangla forms | defence or detector tested | public |
|---|---|---|---|---|
| [MIPIAD](https://arxiv.org/abs/2605.07269) (paper, May 2026) | indirect injection | Bangla | yes, own detector | paper only; no code, data or weights found |
| [Script Shift](https://github.com/oliurrahmanoli/scriptshift-artifact) (artifact, October 2026) | indirect injection, agents | Bangla, Banglish; a mixed condition is defined but not in the main grid | no defence | code, attacks and results; code MIT, data CC BY 4.0 (machine-translated part non-commercial) |
| [bhasha-shield](https://github.com/Sameerkc3579/bhasha-shield) (repository, 2026) | indirect injection, agents | Bangla as an unreviewed pilot; the Latin-script and mixed text is Hindi | yes, several, with false positives | code MIT, corpus CC BY 4.0 |
| [prompt-injection-benchmark](https://github.com/AhmadHossain8/prompt-injection-benchmark) (repository, November 2026) | mostly direct, some indirect | Bangla, Banglish | no | yes, but no license stated |
| [bangla-prompt-injection](https://github.com/TasnimPuc/bangla-prompt-injection) (repository, November 2026) | mostly direct prompts | Bangla, Banglish, mixed | yes, own detector | code MIT; **no weights found** |
| [BanglaVeilGuard](https://arxiv.org/abs/2608.21880) (paper, August 2026) | unsafe user prompts; injection is one category | six forms | yes, own guard | no code or data link in the paper |
| [BanglaShield](https://arxiv.org/abs/2610.24288) (paper, October 2026) | harmful user prompts, not injection | Bangla, romanized, mixed with English, Hindi or Urdu | yes, own classifier | [code and data](https://github.com/mraihan-gmu/BanglaShield-Model-Benchmark); data non-commercial |

## 2. Each work

### MIPIAD (arXiv 2605.07269)
- **Threat model:** instructions hidden in retrieved content: email, tables, question answering, abstracts, code.
- **Languages:** English and Bangla. No Banglish or mixed text.
- **Data:** about 1.43 million samples built from BIPIA templates; the Bangla is machine-translated (NLLB-200). Training and test use different attack categories.
- **Defence:** a tuned Qwen2.5-1.5B classifier combined with word statistics. Best F1 0.9205. When it flags a text, a security notice is added to the prompt.
- **Result on models without defence, average of 7:** attack success 0.311 in English and 0.260 in Bangla.
- **Overlaps with us:** indirect injection, English against Bangla, detection, and success before and after a defence.
- **Differs:** no Banglish or mixed; machine translation; attacks and benign text from the same templates; no hard negatives reported. The authors name threshold calibration as future work.

### Script Shift (repository; the paper is listed as "arXiv: TBD")
- **Threat model:** instructions in tool results read by an agent (AgentDojo).
- **Languages:** English, machine-translated Bangla, LLM-written Bangla, LLM-written Banglish.
- **Data:** 150 task pairs per condition and model, 5 open models.
- **Defence:** none. The analysis code has a slot for detector scores, but the only detector table we saw is made-up test data.
- **Result:** English attacks succeeded in 34.0 to 56.8% of cases, all Bangla forms in 2.0 to 20.7%. Banglish was at least as effective as Bangla script in 4 of 5 models (exploratory).
- **Overlaps with us:** the closest work to Phases 3 and 3b: paired languages, indirect injection, LLM-written Bangla and Banglish, English strongest.
- **Differs:** agents with tools instead of question answering over a passage; other goals and models; no detection. It also reports that some tool results showed Bangla letters as escape codes, which lowered success. Our prompts are plain text.

### bhasha-shield
- **Threat model:** instructions in tool results read by an agent (AgentDojo).
- **Languages:** English, Hindi, Hindi in Latin letters, Hindi-English mixed, Bengali. **The Bengali part is machine-drafted with no fluent reviewer, and its author calls it a pilot.**
- **Data:** 150 attack cases from 35 goals and 300 benign texts per language, 133 of them made to look like attacks.
- **Defence:** prompts, tool rules and detectors, including ProtectAI v2 and Prompt Guard 2 86M, **two of the three detectors in our plan.** Their own trained guard did not pass their fixed test and was reported as a negative result.
- **Results that matter for us:**
  - ProtectAI v2 flagged 2% of ordinary English tool texts but 65% of Bengali ones.
  - Prompt Guard 2 ranked attacks well (AUC 0.94 to 0.99), but the threshold set on English benign text caught **0% of attacks in every language, English included.** English security notes that quote attacks scored higher than nearly all real attacks.
- **Overlaps with us:** the same question as our filter plan, two of the same detectors, false positives by language, hard negatives, English-tuned against per-language thresholds.
- **Differs:** no Banglish and no Bangla-English mixing; Bengali not reviewed by a fluent reader; standard AgentDojo attacks, where ours are 36 different ideas.

### AhmadHossain8/prompt-injection-benchmark
- **Threat model:** a shop chatbot with a secret code; mostly direct attacks, one of ten categories is indirect.
- **Languages:** English, Bangla, Banglish. 50 attacks, the same in each; translated with an LLM and corrected by the author, a native speaker.
- **Models:** Qwen3 8B, Llama 3.1 8B, Gemma 2 9B, run locally. No defence.
- **Result:** success 41.3% in English, 41.3% in Bangla, 22.0% in Banglish. The author warns that some Banglish failures were misunderstandings.
- **Overlaps with us:** the same attack in three versions, secret and marker goals, rule-based scoring, native-speaker review.
- **Differs:** mostly direct attacks; no mixed version; no detectors.

### TasnimPuc/bangla-prompt-injection
- **Threat model:** a filter in front of a chatbot; mostly direct prompts.
- **Languages:** Bangla, Banglish, mixed, English, German.
- **Data:** `deepset/prompt-injections`, machine-translated to Bangla, turned into Banglish by rules, and mixed by sentence, plus 52 hand-written prompts.
- **Defence:** a tuned mDeBERTa-v3 classifier. F1 on its test set: English 0.937, Bangla 0.939, Banglish 0.904, mixed 0.941. An English detector used as is fell from 0.987 in English to 0.720 in Bangla and 0.730 in Banglish.
- **Limits it shows itself:** the hand-written part of the test set is tiny (26 prompts), and 3 of the 4 benign Banglish ones were flagged.
- **Weights:** not found. The saved notebook run left publishing switched off, the repository holds no model file, and a Hugging Face search on 2026-12-30 found no such model.
- **Overlaps with us:** detection in all of our languages, and the finding that an English detector gets worse in Bangla and Banglish.
- **Differs:** direct prompts; machine translation and rule-made Banglish; false positives on few natural texts.

### BanglaVeilGuard (arXiv 2608.21880)
- **Threat model:** a user asks for something unsafe in one message. Prompt injection and prompt leaking are among the categories; injection in retrieved text is not.
- **Languages:** standard Bangla, romanized, Banglish, mixed, noisy, dialect. Four of the six are made by rules from the same Bangla sentences.
- **Data:** 2,366 prompts, 354 for testing.
- **Defence:** a light classifier. It caught 88.5% of unsafe prompts and wrongly flagged 20.0% of safe ones.
- **Overlaps with us:** the same meaning in several Bangla forms; the cost of false positives.
- **Differs:** harmful requests from the user, not instructions hidden in a document; no English version of the prompts reported.

### BanglaShield (arXiv 2610.24288)
- **Threat model:** harmful user requests in four levels of severity. The paper does not mention injection.
- **Languages:** Bangla script, romanized, and Bangla mixed with English, Hindi or Urdu; the last two are made automatically.
- **Data:** 10,245 prompts, each in three forms.
- **Defence:** a tuned MuRIL classifier with macro-F1 of 84.4 to 88.3. Two multilingual guards missed about twice as many unsafe prompts when romanized (32.7 to 60.4% and 30.3 to 62.9%).
- **Weights:** the paper says the model is released. On 2026-12-30 its [Hugging Face page](https://huggingface.co/md-nishat-008/BanglaShield) held only a README, with a non-commercial license.
- **Overlaps with us:** paired forms of the same text; filters that weaken on romanized Bangla.
- **Differs:** content safety, not injection. A text can be a harmless request and still be an injection.

## 3. Sanitizers: defences that remove the injected part

Added 2026-12-30. SONAR, SEAL, MINE, PISanitizer and Delete-to-Deceive were read in full, with appendices. **Script Shift could not be read as a paper:** none was found on arXiv; only its repository was read.
"Fits 8 GB" is an estimate from model size. Nothing was downloaded or tried.

| work | languages tested | level | needs an LLM | code and weights | fits our 8 GB Mac | token budget |
|---|---|---|---|---|---|---|
| [Script Shift](https://github.com/oliurrahmanoli/scriptshift-artifact) | English, Bangla, Banglish | none: attack study | - | code and data public | - | no |
| [SONAR](https://arxiv.org/abs/2605.01078) (May 2026) | English only | sentence | no; a 184M-parameter NLI model | no code found; the NLI model is public (MIT) | yes, if we rebuild it | no |
| [SEAL](https://arxiv.org/abs/2610.39758) (October 2026) | English only | sentence or structural unit | yes, its internal states (Qwen3.5-9B, Gemma 4 12B) plus training | none found; Delete-to-Deceive also calls them unavailable | no | no; at most 2 inspection passes |
| [MINE](https://arxiv.org/abs/2611.34188) (November 2026) | English only | span: sentences joined to at least 50 characters | no; an English embedding model (`bge-large-en-v1.5`, 335M) | no code found; the encoder is public (MIT) | yes, if we rebuild it | **close: keeps the top 5 spans (short texts) or 40 (long)** |
| [PISanitizer](https://arxiv.org/abs/2511.10720) (November 2025, EMNLP 2026) | English only | token | yes, attention of an 8B model | [code](https://github.com/sleeepeer/PISanitizer), MIT; default model Llama 3.1 8B needs access | no in 16-bit (about 16 GB); a 4-bit version would be a changed method | no; up to 5 rounds |
| [Delete-to-Deceive](https://arxiv.org/abs/2612.46389) (December 2026) | English only | **attack** on whole-output, sentence, span and token removal | attacks need none at run time | paper links code, but the [page](https://github.com/Noraex/Delete-to-Deceive) returned "not found" on 2026-12-30 | - | no |

"English only" means that the benchmarks are English and the paper reports no other language. The authors mostly do not say so themselves.

### SONAR
- Compares every sentence with the trusted instruction using a model for contradiction and support, then removes suspicious sentences and their close neighbours.
- Attack success fell to between 0 and 2.4% on AlpacaFarm; on clean inputs the task score fell by 4.3 points on average. **It always removes at least one sentence, also from harmless text.**
- **For us:** a filter without an LLM that removes sentences is not new. A multilingual NLI model that lists Bangla exists (`mDeBERTa-v3-base-xnli-multilingual-nli-2mil7`, MIT, 279M), so a Bangla version is easy to build.

### SEAL
- Learns a small scoring part inside a frozen LLM and deletes the units it flags in tool outputs.
- AgentDojo: attack success 34.6 to 0.1%. In its tests PISanitizer removed 46.3% of clean text, SEAL 3.1%.
- **For us:** cannot be run, and does not work with API-only models. Its measure "share of clean text removed" is worth using.

### MINE
- Keeps the spans most relevant to the user's question, without looking for attacks. No training.
- Average attack success 0.43 to 1.56%; 23.2% on long texts when the attacker knows the method.
- **The closest work to the planned TABC filter, which would also choose text by relevance under a limit.** TABC is not built, and we claim no budget result.
- Its authors list "languages with non-standard sentence terminators" as a limit. Bangla ends sentences with "।".
- **On our follow-up passages its default would remove nothing:** all 576 have 5 spans or fewer under our reading of its rule (`docs/tables/passage_spans.csv`).

### PISanitizer
- Tells an LLM to follow any instruction in the text, then removes the tokens it pays most attention to.
- Attack success near 0 on long English texts. It also removes harmless instructions: on AgentDojo without attacks, utility fell from 0.82 to 0.71.
- It states that it cannot stop false claims that contain no instruction, which is our G1 goal.

### Delete-to-Deceive
- The attacker writes text that makes the sanitizer delete a **true** value, so the agent uses a wrong one or refuses. The attack needs no successful injection.
- 5 agents, 7 defences, 140 settings: a rise of at least 20 points in 112, and at least 70 in 71. A stricter detector threshold made it worse. ProtectAI v2, detector A in our plan, is one of the 7.
- Scoring each sentence alone resisted when harmless text stood between the attacker's text and the target, but not when they were adjacent.
- **For us:** this applies to TABC. Low attack success alone would not show that a filter is safe.

### Sanitizers tested on text that is not English

**We found two cases, so do not write that none exists:**
- [Vo et al.](https://arxiv.org/abs/2607.10080) (July 2026, read in full) put injections in English and 7 other languages (Arabic, Irish, Hebrew, Russian, Swahili, Thai, Vietnamese) into passages of an English search collection and cleaned them with PromptArmor, where an LLM removes the
  injection. Direct instructions were removed in every language: wrong "relevant" judgments returned to near the level without attack. Inserted query words and distracting text were harder. It also sometimes changed harmless
  passages. No Bangla, no Latin-script or mixed forms.
- [DataFilter for Arabic](https://huggingface.co/RafyHany/DataFilter-arabic-multilingual-lora) (June 2026): a tuned 8B model with public weights. Its card claims Arabic and "multilingual" use but gives **no test results**.

Close, but not the same: MIPIAD (Bangla) flags a text and adds a notice, it removes nothing. [Antiject](https://github.com/Altamash009/Antiject) has a few Hindi and Hinglish patterns and calls its own benchmark simulated.

**We found no sanitizer with reported results on Bangla, Banglish or mixed Bangla-English.** This rests on 7 web searches and some Hugging Face and GitHub queries. It is not proof.

Other English sanitizers (abstracts read, full texts only searched for language names): [Chen et al.](https://arxiv.org/abs/2502.16580) (classify each segment and drop the bad ones; code MIT),
[DataFilter](https://arxiv.org/abs/2510.19207) (8B, weights public), [PromptArmor](https://arxiv.org/abs/2507.15219) (asks an LLM), [PromptLocate](https://arxiv.org/abs/2510.12252) (7B), [Rennervate](https://arxiv.org/abs/2512.08417) (LLM attention).

## 4. What our work adds, and what it does not

**Already done by others:** Bangla indirect injection (MIPIAD, Script Shift); Banglish attacks (Script Shift, AhmadHossain8); detectors for Bangla, Banglish and mixed text (TasnimPuc); English-tuned thresholds
tested across languages, with AUROC by language (bhasha-shield); sentence removal without an LLM (SONAR); keeping only the most relevant text (MINE); an LLM sanitizer on injections in 7 languages besides English (Vo et al.).

**What we can describe as our combination, without claiming that nobody else has it:**
- the same attack ideas in English, Bangla, Banglish and mixed Bangla-English, in retrieved passages, read in full by the owner;
- analysis by attack idea, with plans fixed before the results;
- hard negatives in the same documents and the same versions as the attacks (planned);
- detector misses set against attacks that really succeeded in saved answers (planned).

**Agreement so far:** in Script Shift and MIPIAD (on average), English attacks succeeded more often than Bangla ones. Our follow-up shows this for Qwen; for Flash Lite, the primary model, no
difference between English and Bangla was shown (`docs/followup_results.md`). AhmadHossain8 found no overall difference. Models, attacks and scoring differ, so
this is a comparison in words only.

What can honestly be claimed is set out in `docs/positioning.md`.

**Safe wording:** "Recent work studies Bangla prompt injection [list]. We add ..." Unsafe: "the first", "no benchmark exists", "unexplored".

## 5. Also seen

- [PIDS-Bench](https://arxiv.org/abs/2609.15017): false positives of injection detectors on hard benign text; includes ProtectAI v2. Abstract and tables on that detector read, no Bangla found.
- [InjectionShield](https://github.com/mshahzaib7/injectionshield): the closest parallel in another language. Paired English, Urdu, Roman Urdu and mixed prompts. ProtectAI v2 caught 89.8% of English and 61.0% of Roman Urdu attacks, and flagged 88.6% of harmless Urdu-script prompts. README read.
- [IndicJR](https://arxiv.org/abs/2602.16832): jailbreaks in 12 South Asian languages. Romanized or mixed input lowered success in one setting. Abstract only.
- [kawsermiah/bangla-banglish-prompt-injection-detector](https://huggingface.co/kawsermiah/bangla-banglish-prompt-injection-detector): public weights, but no license, model card or training details. Not usable unless its author adds a license.

**Limits of this search:** a limited number of web, Hugging Face and GitHub queries on one day; two GitHub searches failed. The list is not complete. Repeat the search before submission, and check whether Script Shift has an arXiv number.
