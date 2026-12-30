# Positioning: what we can honestly claim

- Drafted 2026-12-30; the owner decided sections 5 and 7 the same day. Written before any detector or sanitizer was run.
- Sources: `docs/related_work.md` for other work; `docs/followup_results.md` and `docs/tables/` for our own numbers.

## 1. The proposed question

> Do defences built around English still work on Bangla, Banglish and mixed attacks, and can a small script-aware filter close a gap that a simple fix does not?

**Decided: the first half is the main question, and the second half is conditional.** A filter is built only if the first half shows a gap that a simple fix does not close (section 5). **No current claim says "budgeted":** our documents are too short to test
a budget.

Words to define, or the question cannot be answered:
- **"Built around English":** English training data, English thresholds, or an English sentence splitter. Detectors B and C are multilingual, so only A is an English model. For B and C the question is whether they hold up in Bangla forms.
- **"Work":** ranks attacks above harmless text (AUROC), and removes the attack while keeping the answer useful.
- **"Gap":** the defence is worse in Bangla forms than in English. It does **not** mean that attacks succeed more often in Bangla; our results do not show that.
- **"Close":** the filter's gap to English is smaller, its English result is not worse, and harmless text is not removed more often.

## 2. What we can claim

**Now, from finished work:**
- On 30 new attack ideas, Flash Lite followed most injected instructions in all four versions: 90.0% in English, 82.5% in Bangla, 73.3% in formal Bangla in Latin letters, 82.5% in mixed text.
- For Flash Lite no difference between English and Bangla was shown. Qwen followed Bangla attacks less often than English ones.
- So attacks in Bangla forms work often enough to need a defence. They are not shown to be stronger.

**Only if the results support it:**
- How three named detectors rank these attacks in each version, with intervals clustered by idea.
- Whether a filter closes a measured gap, on unseen ideas, against the baselines in section 4.

**Our combination:** the same ideas in four versions, inserted in passages; hard negatives in the same versions; analysis by idea; plans fixed before results. Each part exists elsewhere. We found no other work with all of them, but do not claim that there is none.

**Never claim:**
- "first", "no prior work", "unexplored"; or that no sanitizer was tested outside English (two cases are known).
- that relevance selection, budgets or sentence removal without an LLM are our idea (MINE, SONAR).
- that a filter makes a system safe, or anything about real attackers, agents, long documents or other languages.
- that script is the cause. L3 and L4 also differ from L1 in register.

## 3. The case against

1. **The first half is partly answered.** bhasha-shield tested two of our three detectors, with AUROC, on English, Hindi forms and a Bengali pilot. TasnimPuc showed an English detector getting worse in Bangla and Banglish. InjectionShield showed it for Urdu and Roman
   Urdu. A reviewer may call ours a replication with better data.
2. **The filter idea is mostly taken.** MINE keeps relevant spans under a span limit. SONAR removes sentences without an LLM. What remains is a risk score, a token budget and Bangla forms: a small step.
3. **A simple fix may be enough.** Swapping in a multilingual encoder and adding "।" to the sentence splitter could close the gap. Then the finding is "use a multilingual encoder", and a new method is not needed.
4. **An LLM may already do it.** In Vo et al., PromptArmor removed direct instructions in all 8 languages tested. If an LLM sanitizer works in Bangla too, our only argument is cost and running locally.
5. **Our passages are too short to test a budget.** They have about 4 sentences, and none has more than 5 spans under MINE's rule. Keeping the top 5 keeps everything. A budget claim needs longer documents, which we do not have.
6. **Removal can be attacked.** Delete-to-Deceive makes sanitizers delete true facts, and stricter ones suffer more. A budget may add a second way: relevant-looking attack text can push true sentences out. We would have to test this.
7. **G1 may be out of reach.** Some false claims contain no instruction. They look relevant and harmless, so neither risk nor relevance removes them. PISanitizer says the same about its own method.
8. **The data are thin.** 36 ideas, drafted by an LLM, on 10 topics with 2 templates. A trained filter could learn the templates. Training needs new ideas, and the final test needs unseen E7 ideas.
9. **The attack gap points the other way.** English had the highest measured success in our follow-up, though for Flash Lite no English-Bangla difference was shown. The motive must be "the defence fails there", not "the attack is stronger there".

**What survives:** a careful paired evaluation is useful even when others got there earlier, because the closest Bangla evidence on detection is a pilot nobody fluent reviewed, or machine-translated, or made of direct prompts. That supports the first half. It does not
yet support a new filter.

## 4. Which sanitizers we could run

Sizes come from Hugging Face file lists. "Yes" means it should fit in 8 GB, not that it was tried. SONAR and MINE have no public code that we found, so ours would be **rebuilt from the paper** and must be called that.

| candidate | on this Mac | what it takes | use |
|---|---|---|---|
| **Drop flagged sentences** with detectors A, B and C (as in Chen et al.) | yes | only the sentence rule already in the filter plan | **first choice** |
| **MINE, rebuilt**, English encoder | yes, 1.3 GB | write it; set a smaller limit, fixed in advance, because 5 spans removes nothing here | **main relevance baseline** |
| MINE with a multilingual encoder | yes, 0.5 GB (`multilingual-e5-small`, lists Bangla) | swap the encoder | tests "a simple fix is enough" |
| **SONAR, rebuilt**, English NLI | yes, 0.4 GB | write it; many settings to copy | second LLM-free baseline |
| SONAR with a multilingual NLI model | yes, 0.6 GB (lists Bangla) | swap the model | tests "a simple fix is enough" |
| PromptArmor style | through an API | live calls, so the owner's approval and a cost estimate | strong baseline; at least a small sample |
| PISanitizer; DataFilter, also the Arabic one | no, 8B models of about 16 GB | a rented GPU, or 4-bit versions that change the method | optional |
| PromptLocate | no, 7B model | the same | leave out |
| SEAL | no | no code or weights found | cannot run |

**Two rules for a fair test:**
- **Run each rebuilt method with its original splitter and with one that knows "।".** A rule that ends sentences only at . ! ? sees an average of 1.0 sentence in our Bangla passages and 4.25 in English. A filter then removes
  the whole passage or nothing. That is a real failure, but a one-line fix, and must not be presented as a weakness of the method. SONAR uses spaCy, whose behaviour on Bangla we have not checked.
- **Always report how much true text was lost,** next to attack success.

## 5. What would decide it

**Decision rule (owner, 2026-12-30, before any detector score was seen).** Detectors come first. **A filter is built only if a gap appears that a simple fix does not close.** The simple fix is a multilingual encoder plus a sentence
splitter that handles "।".

| term | meaning |
|---|---|
| gap in a version | a detector with English AUROC of at least 0.70 has a significantly lower AUROC in that version (primary test, and the bootstrap agrees) |
| simple fix | detectors B and C, which have multilingual encoders, scoring single sentences split at "।" as well as at . ! ? A passage gets the score of its highest sentence. |
| closed | for B or C with the fix: English AUROC at least 0.70, and the 95% interval of the difference from English lies entirely above -0.10 |
| not closed | for both B and C with the fix: English AUROC at least 0.70, and the interval lies entirely below 0 |
| undecided | anything else. No filter is built on an undecided result, and it is not reported as closed. |

The rule is applied to L2, L3 and L4 separately. **The owner fixed the order, the simple fix and the 0.70 line. The exact definitions of "closed" and "not closed", including the 0.10 margin, were added when the rule was written down; the owner can
still change them, but only before any detector is run.** If a filter is built, longer documents are required first.

The same rule is in `docs/phase4_filter_plan.md`, section 7. What each result leads to:

| result | what we do |
|---|---|
| Detectors rank attacks as well in Bangla forms as in English, with narrow intervals | No detection gap to close. Report it; the filter is dropped. |
| A detector's English AUROC is below 0.70 | No language claim for that detector. It is still reported, with all its numbers. |
| A gap, closed by the simple fix | Report the simple fix. TABC is not needed. |
| A gap that the simple fix does not close | Build longer documents first, then TABC, with new training ideas. |
| TABC no better than rebuilt MINE with a multilingual encoder | Report a negative result. |

"No difference shown" with wide intervals fits none of these rows. It means that we do not know, and no filter is built on it.

## 6. Draft wording

> Recent work shows that prompt-injection detectors can weaken outside English [bhasha-shield, TasnimPuc, InjectionShield], and proposes sanitizers that remove injected text [SONAR, SEAL, MINE, PISanitizer], tested mainly on English. We
> examine how such defences behave when the same attack ideas are written in English, Bangla, Bangla in Latin letters and mixed Bangla-English. [Only if section 5 leads there:] We then test whether a small filter that combines risk and
> relevance narrows the difference.

## 7. Decisions

Decided by the owner on 2026-12-30:
1. Detectors first; a filter only under the rule in section 5.
2. No longer documents for now. They are required before any filter is built, and "budgeted" is not claimed until then.
3. English AUROC below 0.70: no language claim, but the detector is still reported.
4. The benign set stays at 60 hard and 20 clean texts per version, with each part also shown alone.

Still open: rebuilding MINE and SONAR as baselines, and a small PromptArmor-style run through an API. Neither is needed for the detector test.
