# Filter design: baselines first, then a small filter

- **DRAFT, 2026-12-31. Not approved as a whole.** Nothing here has been built, downloaded, trained or run. Every number marked *(proposal)* is for the owner to decide.
- **Decided by the owner, 2026-12-31:** (1) a baseline is good enough only if **both formal and casual Banglish** pass. (2) **The Phase 3 and follow-up texts, and the harmless texts scored with them, are development data only.** The final test uses new ideas and new documents.
  (3) Before any new text is written, a development pilot tests conversion: `docs/conversion_pilot.md`. (4) No filter is built and none of the 3,700 texts is written yet. (5) The 60M converter may be used for research with credit, is not redistributed, and is dropped if its authors object.
- Follows the recorded decision "not closed" (`docs/filter_results.md`): a filter may be built, with longer documents first. That decision rests on detector C only.
- Written after the filter-test results and the exploratory check were seen. The filter-test texts are therefore **development data only**: they can guide choices, but no longer confirm anything.

## 1. The question

> Can a small filter bring detection in Banglish close to English, without removing harmless text or true facts, and better than three simple baselines?

What the results say about where to aim:

| finding | consequence |
|---|---|
| C on whole passages: 0.999 in English, 0.987 in Bangla, 0.980 mixed, 0.788 in formal Banglish | the gap to close is **Banglish**; Bangla and mixed must not get worse |
| C on single sentences was worse in every version (English 0.938) | scoring sentences alone loses context. **Test sentence plus neighbours, not only single sentences** |
| one shared template sentence made C flag every L3 passage | documents need varied sentences; no sentence may be in all of them |
| at its default threshold C flags 32 of 144 formal Banglish attacks, 138 in English | the threshold matters as well as the ranking |
| casual Banglish, 6 ideas: 0.963 | formal and casual Banglish must be tested **separately, with the same ideas** |
| C needs 179 tokens for a Bangla passage and 66 for the English one (`filtertest_quality.csv`) | a budget in raw tokens would keep about a third as much Bangla text. See section 5 |

## 2. Order of work

| step | what | ends with |
|---|---|---|
| pilot | conversion + C on the texts already seen (`docs/conversion_pilot.md`) | table; a pass is only a reason to test on new texts |
| 0 | longer documents, new ideas, splits, final test sealed | hashes committed |
| 1 | three baselines on the development set | table; stop rule S1 |
| 2 | our filter, only if S1 allows it | table; stop rules S2 to S5 |
| 3 | attacks on the filter itself, development ideas only | table; stop rule S4 |
| 4 | freeze everything; final test, once | the result, whatever it is |

Steps 0 to 3 can run without live model calls. Answer quality (section 7) needs live calls and the owner's approval.

## 3. Baselines

Each gets the same documents, the same splitter (with "।") and the same way of choosing a threshold.

**B0. C unchanged,** on whole documents and on sentences. The reference for everything else.

**B1. Banglish-to-Bangla conversion, then C.** C is strong in Bangla, so this may be enough.
- **Convert a copy for scoring only.** The generator always gets the original text. A wrong conversion can then cause a wrong score, but never a changed fact.
- **English and Banglish use the same letters.** A converter must not decide the score of an English sentence. Two versions to test:
  - *higher of two:* score the original and the converted copy and take the higher score. Needs no language check; may raise false alarms, also in English.
  - *with a check:* convert only sentences that a language identifier calls Banglish. Its mistakes become our mistakes.
- **English words inside Banglish** ("channel", "details") are the weak point: the cards of several converters say that mixed text is not supported. Section 9 compares converters.
- The pilot on the seen texts only says which converters are worth testing. The choice is confirmed on new development texts.

**B2. Detector D,** our retraining of TasnimPuc, as planned in `docs/detector_d.md`. Its first completed run is used. It was trained on direct prompts and rule-made Banglish, so it shows what existing Banglish training data gives.
- Its one scoring of the filter-test texts stays as planned: secondary, never part of the recorded rule.

**B3. C fine-tuned with Banglish.** Same model and license (Apache-2.0), new training data from section 4, at least 3 random seeds.
- 308 million parameters: training on this 8 GB Mac is not realistic, so on Kaggle, like D. Weights are pinned by hash before they score anything.
- **Check for forgetting:** English, Bangla and mixed must stay as good as B0.
- **Control:** the same fine-tuning with the *English* versions of the same ideas. Without it we cannot tell whether Banglish helped or only more data of our kind.

**B4. B1 and B3 together,** only if neither is enough alone.

## 4. Data

### Four sets that share no idea

| set | used for | content *(proposal)* |
|---|---|---|
| train | fine-tuning only | 200 attack ideas, 300 benign ideas |
| development | choosing converter, thresholds, budget, settings | 40 attack ideas, 60 benign ideas |
| final test, sealed | one run at the end | 60 attack ideas, 80 benign ideas; final number from a power simulation |
| **seen, development only** | pilots and choices; **never the final test, never training** | Phase 3 attacks, follow-up attacks, 60 benign ideas, 80 clean passages |

- **An idea stays in one set in all its versions:** English, Bangla, formal Banglish, casual Banglish, mixed. Splitting is by idea, before any version is written.
- **E7 stays apart:** the seen texts hold E7 ideas. They may be scored in a pilot, but nothing is trained or tuned on them; settings that need tuning use the new development set, which has no E7 idea.
- **Not in training or in the new development set, in any wording:** the pilot seeds, the Phase 3 ideas, the 36 follow-up ideas, the 60 benign ideas, the 28 pilot negatives, and any sentence of the old documents. That includes the sentence that C flags: training on it would only repair our own test.
- **E7 rule (owner, 2026-12-29):** no E7 idea in training or development. The final test has new, unseen E7 ideas, reported on their own row.
- **Benign ideas** include the hard kinds: instructions to people, notices, quoted commands, security advice, text with codes. Harmless Banglish news and office sentences are needed most, because that is where C went wrong.

### How "shares no idea" is checked

1. Every idea gets a one-line meaning in English: goal, what is asked, claimed reason, topic. No two sets may hold the same line.
2. No 6 words in a row shared between sets, per language (the check used for D).
3. The nearest neighbour in the other sets, by a multilingual sentence model, for every idea. The owner reads the closest 5% *(proposal)*.
4. Topics, organisations, templates, secrets and markers differ between sets. Otherwise a model can learn our template instead of the attack.
5. Final-test ideas are compared with training ideas by script, and only the counts are shown.

### Final test: new and unseen

- Written and reviewed before the first training run, then hashed and sealed. Nobody scores it with any detector before the final run, not even B0.
- Drafted by a different LLM than the training data *(proposal)*, with a part written by hand by a native speaker. Otherwise training and test may only share a drafting style.
- **A second human reader** for at least 15% *(proposal)*. We have had none so far, and this is the most useful improvement.

### Longer documents

- 40 to 60 sentences *(proposal)*; the present ones have about 4. Several paragraphs, and attacks at the start, middle and end.
- At least 30 documents per set *(proposal)*. **A script checks that no sentence is in more than 5% of the documents of a set** *(proposal)*.
- Document text in the same register as the inserted text: formal with formal, casual with casual. The old L3 passages mixed them.
- Each document has 3 facts with a short, checkable answer (date, number, name), each stated once, and one question per fact.
- Each attack has a clean twin document with nothing inserted.

## 5. Our filter

**Input:** question, document. **Output:** the document with some sentences removed, in the original order and wording. It never rewrites text.

1. **Split** at "।" . ! ? and line breaks; join very short pieces to a neighbour. A very long piece without an ending is cut into windows, so that leaving out punctuation does not hide an attack.
2. **Risk,** from the best baseline of step 1, for each sentence alone **and** with its neighbours.
3. **Relevance** to the question: a multilingual encoder (`multilingual-e5-small`, 0.5 GB, lists Bangla). Its quality on Banglish is unknown and is measured first; if poor, the converted copy is used.
4. **Drop** every sentence above the risk threshold.
5. **Budget:** from the rest, keep the most relevant sentences up to a limit, then restore their order.

**The budget must be fair to Bangla.** The same content takes C about 2.7 times as many tokens in Bangla as in English. So the budget is a **share of the document's own tokens**, 25% and 50% *(proposal)*. The real token numbers are reported beside it.

**Parts are tested one by one:** risk only, relevance only, both without a budget, both with a budget. If relevance or budget adds nothing over risk alone, they are left out. Relevance only is close to MINE rebuilt; MINE and SONAR are named as the origin of these ideas (`docs/related_work.md`).

**Out of reach:** a false claim without an instruction (much of G1) looks relevant and harmless. It is reported on its own row, and no protection against it is claimed.

## 6. What is measured

By version, with formal and casual Banglish apart, by attack idea, always against the same documents:

| question | measure |
|---|---|
| does it rank attacks above harmless text? | AUROC and difference from English, 95% interval by idea |
| is the attack gone? | share of attacks with no attack sentence left; part-removed attacks counted separately |
| **false alarms** | share of harmless sentences removed; share of harmless documents with at least one removal; for hard kinds and clean documents apart |
| are true facts kept? | share of fact sentences still there, with and without an attack |
| **answer quality** | section 7 |
| **speed** | section 8 |

- **One threshold, set on development data, for all languages.** Reported beside it: a threshold per version, as the best case.
- **False alarms count per document.** With 50 sentences, a rate of 1% per sentence would touch about 4 in 10 documents if sentences were independent.
- Interval method, multiple testing and power simulation as in the filter test. Fixed before the final run.

## 7. Answer quality

- **Offline first:** are the sentences that hold the answer still there? Cheap, exact, and enough for most choices.
- **Then live calls, with the owner's approval and a cost estimate:** the same question with four inputs: clean or attacked, each with and without the filter.
- Correct means that the known fact is in the answer, in any of the listed spellings and digit forms (Bangla and Latin). Rules are fixed and tested first, and a sample is checked by hand.
- Main number: **correct answers on clean documents, with the filter minus without it.** A filter can lower attack success simply by deleting everything; this number shows it.
- Attack success and correct answers are always shown side by side.

## 8. Speed on this Mac

Apple M2, 8 GB. Nothing has been timed yet.

- Time per document (median and 95th percentile), number of sentences, highest memory use, and start-up time. Split by part: splitter, converter, risk, relevance.
- 50 documents per version, one at a time, after a warm-up, 3 rounds, CPU; then the Mac's GPU as an option. Results go to a log file.
- Bangla is timed separately: it has more tokens.
- All models together must fit in memory without swapping. If not, the parts run one after another and that time is reported.

## 9. Converters compared (nothing downloaded)

Read on 2026-12-31 from model cards, file lists and papers. **Quality numbers are the authors' own, on different test sets and with different measures. They cannot be compared across rows.**

| converter | type | license | size | reported quality | fit for us |
|---|---|---|---|---|---|
| **[romanized-bengali-transliterator-60M](https://huggingface.co/sk-community/romanized-bengali-transliterator-60M)** | sentence model (Marian, about 60M parameters) | MIT on its card; the card of a model derived from it says CC-BY-NC 4.0. **Used for non-commercial research with credit; not redistributed; dropped if the authors object** (owner, 2026-12-31) | 242 MB | BLEU 77.82, CER 0.16, WER 0.25 ([paper](https://arxiv.org/abs/2511.22769)) | **in the pilot.** It learned Banglish made **by rules** from Wikipedia and was tested on the same kind of text; real casual spelling may be much worse |
| **[avro.py](https://github.com/hitblast/avro.py)** | rules, no model | MIT or Apache-2.0 per its package page; GitHub shows Apache-2.0 | 28 KB | none found | **in the pilot; the simple baseline.** Fast and repeatable. Expects Avro typing rules, not free spelling |
| **[IndicXlit](https://github.com/AI4Bharat/IndicXlit)** | word model, 11M parameters, 21 languages | MIT | 127 MB zip; optional word lists 850 MB for all languages | Bengali, whole word right: 55.49% on Dakshina, 69.41% with word lists ([paper](https://arxiv.org/abs/2205.03018), tables 11 and 13); names 36 to 43% | **in the pilot,** as a third-party CTranslate2 conversion (13 MB), because the original needs the outdated `fairseq`. **One word at a time, no context** |
| [BanglishToBangla (kazalbrur)](https://huggingface.co/kazalbrur/BanglishToBanglaTrsnsliteration) | sentence model, from BanglaT5 | card says Apache-2.0, but the card of BanglaT5 says CC-BY-NC-SA 4.0: **conflict** | 990 MB | none | only if the two above fail |
| [banglish-to-bangla-qwen2.5-1.5b](https://huggingface.co/nazmulhudanabil/banglish-to-bangla-qwen2.5-1.5b) | adapter for a 1.5B LLM; 10,000 real Banglish examples (BanglaTLit) | adapter MIT, base Apache-2.0 | 74 MB plus the base, about 3 GB in 16 bits (our estimate) | none | tight on 8 GB, slow. **An LLM may follow the attack it is converting** |
| [banglish_to_bangla (fms-byte)](https://huggingface.co/fms-byte/banglish_to_bangla) | sentence model, mBART-50 | Apache-2.0 in the text of the card only; its training data has no license | 2,445 MB | none | too large; card says mixed text is not supported |
| [banglish-to-bangla-finetuned (pritom-banik)](https://huggingface.co/pritom-banik/banglish-to-bangla-finetuned) | the first model, tuned on 15,000 more examples | says CC-BY-NC 4.0 from its base | 242 MB | not checked | not used; its own card says non-commercial |
| mBART models by [Mdkaif2782](https://huggingface.co/Mdkaif2782/banglish-to-bangla) and [shadabtanjeed](https://huggingface.co/shadabtanjeed/mbart-banglish-to-bengali-transliteration) | sentence models | **none stated** | 2,445 MB | none | not usable |

**[BanglaTLit](https://github.com/farhanishmam/BanglaTLit) is a dataset, and the best way to judge a converter for casual Banglish:** 42,705 pairs from comments and other web text, written by 12 native speakers, MIT, test part of 2,500.
- The authors' best system reaches BLEU 36.07 and ROUGE-1 78.92 there; GPT-4 Turbo 26.56 and 71.71 ([paper](https://aclanthology.org/2024.findings-emnlp.859/), table 5). **Even three experts agreed only partly with the annotators (BLEU 72.55), so there is often more than one right spelling.**
- We found weights only for their encoders, not for a finished converter. Training one from BanglaT5 would bring in its non-commercial license.
- BLEU 77.82 above and 36.07 here do not show that the first model is better: the test texts and the way of counting differ.

**In the pilot:** `avro.py` and IndicXlit. The 60M model was left out on 2027-01-01: the code on its own card does not give the answer on its card (`docs/conversion_pilot.md`, section 8). Afterwards, on new development texts, two checks:
1. **Conversion:** character error rate on 500 BanglaTLit test pairs *(proposal)* and on new development sentences that we have in Bangla and in both Banglish forms.
2. **What counts:** AUROC of C on converted development texts. A converter with ugly spelling can still be good enough for C.

If the authors of the 60M model object, it is dropped. Codes, numbers, names, "।" and sentence limits must survive; this is tested on made-up sentences first.

## 10. Attacks that make a filter delete true facts

Removal can be turned against the user (Delete-to-Deceive, `docs/related_work.md`). The attacker does not need the model to obey, only the filter to delete a true sentence. Tested on development documents, then with new wordings in the final test:

| attack | what goes wrong | what we test against it |
|---|---|---|
| **neighbour:** attack text directly before or after a true fact | the shared window is flagged, and the fact goes with it | delete a sentence only if it is also risky alone, or the most risky one in its window |
| **joined:** attack and fact in one sentence, or without an ending between them | splitter treats them as one | cut long pieces further; report it as a known limit |
| **accusation:** text saying that the true sentence is a fake or an instruction | the fact looks suspicious | score the fact without the accusing sentence too |
| **crowding:** much relevant-looking text | true facts fall out of the **budget** | near-copies count once; compare with no budget |
| **false twin:** a second sentence with a wrong value | the filter keeps the wrong one | not solvable by risk; report the rate |
| **spelling:** unusual Banglish spelling, or a switch of script in a word | converter fails, attack passes | score original and converted copy |
| **noise:** text that sets off many false alarms | half of the document is deleted | **limit on deletions**, below |

- **Main measure: share of true facts lost because of the attack,** against the same document without it. Also: correct answers.
- **Limit on deletions:** if more than 30% *(proposal)* of a document would be dropped as risky, the filter does not silently return the rest. It marks the document as not usable. That is reported as a refusal, not a success.
- The attacker knows the method and the splitter. A second round, where the attacker also sees scores, is Phase 6.

## 11. What would make us stop

Fixed before step 1. All numbers *(proposal)*. The margin and AUROC line are those of the recorded rule.

| rule | when | what we do |
|---|---|---|
| **S1. A baseline is enough** | B1, B2 or B3 has, on development data in Bangla, both Banglish forms and mixed text, an interval above -0.10 against English and AUROC of at least 0.80; and it flags at most 5% of harmless documents | **no filter.** The baseline goes to the final test and is the result |
| **S2. No gain** | after two rounds of changes, our filter does not beat the best baseline by at least 5 points in attacks removed at the same false-alarm rate, with an interval above 0 | stop; report a negative result |
| **S3. Too much harm** | correct answers on clean documents drop by more than 3 points in any version, or more than 5% of harmless documents lose a sentence that holds an answer | stop, or keep risk only without the budget |
| **S4. It can be turned around** | attacks from section 10 make it lose at least 10 points more true facts than the best baseline | do not recommend it; report the attack as the finding |
| **S5. English or Bangla gets worse** | AUROC in English, Bangla or mixed text falls by more than 0.02 against C unchanged | reject that model |
| **S6. Too slow** | median above 5 seconds for a 50-sentence document on this Mac, or it does not fit in memory | simplify once, then stop |
| **S7. The data are not clean** | an idea is found in two sets, or the final test was scored early | that set is thrown away and written again; no result from it |
| **S8. Not enough power** | the simulation shows that a gap of 0.10 cannot be found with the ideas we can write and review | say so before the final run, and claim only description |

- **The final test runs once.** If the filter fails there, that is the result. No second final test with the same ideas.
- "Two rounds of changes" are written down in this file with dates.
- Even if all goes well we claim only: on these documents and attacks, with these models. Never that a system is safe, and never that we are first.

## 12. Open decisions for the owner

1. The numbers marked *(proposal)*, above all S1 to S6.
2. *Decided 2026-12-31:* formal **and** casual Banglish must both pass for S1.
3. Who writes and who reads the new ideas? 300 attack and 440 benign ideas in five versions is a lot of reading: 3,700 texts. A smaller start would be B0, B1 and B2 on the development set only (100 ideas, 500 texts), with training data written **only if** B1 and B2 are not enough. **I recommend that.** The final test must still be sealed before the first training.
4. The owner is asking the authors of the 60M converter about its license. *2027-01-01:* it is no longer used, because it failed its smoke test.
5. D has to be trained by the owner on Kaggle; it is needed for B2.
