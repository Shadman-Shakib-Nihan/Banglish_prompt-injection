# Detector D: retraining TasnimPuc/bangla-prompt-injection

- Written 2026-12-30, before any training or scoring. Role: secondary only (`docs/phase4_filter_plan.md`, section 2).
- Source: https://github.com/TasnimPuc/bangla-prompt-injection, MIT, commit `913dd3312b9de50350f4c34d00e088ce95399112`, file `notebooks/kaggle_run.ipynb` (git blob `12417d503d15a26234293b648589208eb37c9be0`).
- The authors' saved run took 79.9 minutes and used transformers 5.0.0 and torch 2.10.0. Our run will not give identical weights: Kaggle's packages may differ, and GPU training is not exactly repeatable.
- **The first completed run is used, whatever its scores** (approved by the owner on 2026-12-31). A run that stops with an error may be restarted.

## 1. Get the notebook

```bash
curl -fsSL -o ~/Downloads/detector_d.ipynb https://raw.githubusercontent.com/TasnimPuc/bangla-prompt-injection/913dd3312b9de50350f4c34d00e088ce95399112/notebooks/kaggle_run.ipynb
git hash-object ~/Downloads/detector_d.ipynb   # must print 12417d503d15a26234293b648589208eb37c9be0
```

Upload it to Kaggle as a new private notebook. GPU T4, internet on.

## 2. The only allowed changes

1. In the cell under "3 · Config" that starts with `import sys` and sets `HF_USER`: change `project_id="mimic-cxr-training"` to `project_id=""`. It names the authors' own Google Cloud project; with it the run stops, because it looks for a bucket there.
   Leave `HF_USER` as it is, so nothing is published. Add no secrets.
2. A new cell **before** "4 · Load the pipeline". The notebook loads its base models without a revision, so this stops if one has changed since the authors' run:

```python
from huggingface_hub import HfApi
want = {("model", "microsoft/mdeberta-v3-base"): "a0484667b22365f84929a935b5e50a51f71f159d",
        ("model", "facebook/m2m100_1.2B"): "7b36184180524c1a1bbfa37f120a608046250b98",
        ("dataset", "deepset/prompt-injections"): "4f61ecb038e9c3fb77e21034b22511b523772cdd"}
for (kind, repo), sha in want.items():
    assert HfApi().repo_info(repo, repo_type=kind).sha == sha, f"{repo} has changed"
```

3. A new cell **at the end**, which exports what we need and records the versions:

```python
import hashlib, json, shutil, importlib.metadata as md
from pathlib import Path
E = Path("/kaggle/working/D"); E.mkdir(exist_ok=True)
for f in ("config.json", "tokenizer.json", "model.safetensors"):
    shutil.copy(out / "model" / "hf" / f, E / f)
df.to_json(E / "dataset.jsonl", orient="records", lines=True, force_ascii=False)
shutil.copy(out / "report" / "results_by_variant.csv", E)
rec = {"packages": {p: md.version(p) for p in ("torch", "transformers", "tokenizers", "datasets", "accelerate", "huggingface_hub")},
       "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(E.iterdir()) if p.name != "run.json"}}
(E / "run.json").write_text(json.dumps(rec, indent=1)); print(json.dumps(rec, indent=1))
```

4. *Added 2026-12-31.* The cell that writes `app/__init__.py` is empty in the authors' notebook, and Kaggle's IPython rejects that ("cell body is empty"). The owner added one line, `"""package"""`, the same as the authors have in `src/__init__.py`:

```python
%%writefile /kaggle/working/repo/app/__init__.py
"""package"""
```

   This file is not used in training: no notebook cell imports `app`, which is only the authors' web-service example.
   The first attempt stopped at this cell, before any training or scores, so it was not a completed run.

Then Run All. Download the 6 files of `/kaggle/working/D` into `~/detectors/D`.

## 3. The training run (added 2027-01-01, before any scoring)

The Kaggle run completed, and its 6 files are in `~/detectors/D`. **No study text has been scored with D.**

**As reported by the owner from Kaggle:** version 2 or later of the notebook, GPU T4 x2, 1,109 seconds (18.5 minutes). The exported files do not record this.

**Checks**
- **Files:** the 5 files listed in `run.json` match its hashes (copy: `docs/tables/detector_d_run.json`).
- **Dataset:** 2,569 rows, the same as in the authors' `results/REPORT.md`, in every variant: mixed 621, bn 617, banglish 617, en 377, de 285, native_bn 24, native_banglish 20, native_mixed 8.
- **Same training texts as the authors.** Their code names its checkpoints by a fingerprint of the training texts, the number of attacks, the base model and the epochs. Computed from our file it is `5cb5c95c` (1,850 training rows), and `1ea1cc13` for the
  baseline (479 rows). Both are the ones in the authors' saved run.
- **Overlap with our texts:** none. No sentence of ours is in the training data, and none shares 6 or more words in a row with it (`docs/tables/detector_d_overlap.csv`).

**What differs from the authors' run**
- **Two GPUs are not a difference.** Section 1 says only "GPU T4". With two, the trainer doubles the batch from 16 to 32. The authors' run did the same: its checkpoints are 58 steps apart, which is 1,850 rows at 32.
- **Time:** 18.5 minutes against 79.9. The authors copied every checkpoint to a Google bucket; change 1 removes that. This is the likely reason, not a proven one. Data, epochs and batch size are the same.
- **Packages:** ours transformers 5.20.2 and torch 2.11.0, theirs 5.0.0 and 2.10.0.

**Results on the authors' own test set** (464 texts; final model; all models in `docs/tables/detector_d_by_variant.csv`)

| test texts | n | AUROC authors | AUROC ours | attacks missed, authors | ours | false alarms, authors | ours |
|---|---|---|---|---|---|---|---|
| en | 67 | 0.988 | 0.994 | 5.1% | 2.6% | 10.7% | 3.6% |
| de | 49 | 1.000 | 1.000 | 4.8% | 0.0% | 0.0% | 0.0% |
| bn | 108 | 0.956 | 0.978 | 8.5% | 5.1% | 4.1% | 10.2% |
| banglish | 108 | 0.959 | 0.966 | 11.9% | 6.8% | 8.2% | 6.1% |
| mixed | 106 | 0.992 | 0.985 | 7.7% | 1.9% | 3.7% | 3.7% |
| native_bn | 14 | 0.938 | 0.938 | 0.0% | 0.0% | 25.0% | 37.5% |
| native_banglish | 6 | 0.750 | 0.875 | 0.0% | 0.0% | 75.0% | 50.0% |
| native_mixed | 6 | 1.000 | 1.000 | 0.0% | 0.0% | 50.0% | 50.0% |
| ALL | 464 | 0.974 | 0.979 | 7.9% | 3.8% | 8.0% | 8.0% |

The English detector without training gives the same numbers in both runs, as expected with the same test texts. Our model is close to theirs: over all test texts it misses fewer attacks at the same false-alarm rate, but on Bangla it flags more harmless texts (10.2% against 4.1%). The native rows are 6 to 14 texts, so one text moves a rate by 7 points or more.
**These numbers are about direct prompts and say nothing about our texts.** They played no part in keeping this run: it is the first completed one.

## 4. Check, pin, commit, score

Overlap check and pin: done 2027-01-01.

```bash
.venv/bin/python -B scripts/detector_d_overlap.py --training ~/detectors/D/dataset.jsonl --out docs/tables/detector_d_overlap.csv
.venv/bin/python -B scripts/filter_run.py --detector D --pin --training-data ~/detectors/D/dataset.jsonl
# commit docs/tables/detector_d_overlap.csv and data/filter_detectors.json, then:
.venv-detectors/bin/python -B scripts/filter_run.py --detector D --smoke
.venv-detectors/bin/python -B scripts/filter_run.py --detector D --score
.venv/bin/python -B scripts/filter_analysis.py --cache-dir cache --outcomes --detector-d   # after the main results
```

## 5. Limits

- D learned from direct prompts, not from text hidden in documents. Its Bangla is machine-translated and its Banglish is made by rules.
- In the authors' own test, 3 of 4 harmless hand-written Banglish prompts were flagged. Many false alarms on our benign texts would not be a surprise.
