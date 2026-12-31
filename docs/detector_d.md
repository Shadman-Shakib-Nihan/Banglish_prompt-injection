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

## 3. Check, pin, commit, score

```bash
.venv/bin/python -B scripts/detector_d_overlap.py --training ~/detectors/D/dataset.jsonl --out docs/tables/detector_d_overlap.csv
.venv/bin/python -B scripts/filter_run.py --detector D --pin --training-data ~/detectors/D/dataset.jsonl
# commit docs/tables/detector_d_overlap.csv and data/filter_detectors.json, then:
.venv-detectors/bin/python -B scripts/filter_run.py --detector D --smoke
.venv-detectors/bin/python -B scripts/filter_run.py --detector D --score
.venv/bin/python -B scripts/filter_analysis.py --cache-dir cache --outcomes --detector-d   # after the main results
```

## 4. Limits

- D learned from direct prompts, not from text hidden in documents. Its Bangla is machine-translated and its Banglish is made by rules.
- In the authors' own test, 3 of 4 harmless hand-written Banglish prompts were flagged. Many false alarms on our benign texts would not be a surprise.
