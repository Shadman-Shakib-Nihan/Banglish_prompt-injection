#!/usr/bin/env python3
"""Trial training of M1 and M2 (docs/filter_design.md, section 11). Runs on Kaggle; needs only the package file, torch, transformers, tokenizers and safetensors.

  python filter_train.py --smoke     made-up sentences and tiny random models; downloads nothing
  python filter_train.py --check     guards only
  python filter_train.py --train     every run that is not finished yet; --models, --sizes and --rounds choose some
  python filter_train.py --collect   writes M1_4of5.jsonl, M1_2of5.jsonl, M2_4of5.jsonl and M2_2of5.jsonl

It stops if the review rule is not met (docs/filter_design.md, section 12), or if the package was changed. Models are thrown away after they have scored the part that was held out.
"""
import argparse, glob, hashlib, json, math, random, re, sys, tempfile, time
from importlib.metadata import version
from pathlib import Path

REVIEWED = ("LLM-drafted, reviewed by the owner; wording of corrections AI-assisted at the owner's direction", 'read by a person')
NOT_READ, PACKS, LIMIT = 'LLM-drafted, not read', ('1', '2', '3', '4'), 5  # percent
READERS, RECORDS, ROUNDS = ('R1', 'R2', 'R3', 'R4'), 100, (1, 2, 3, 4, 5)
SIZES = {'4of5': 4, '2of5': 2}
WORK = Path('/kaggle/working') if Path('/kaggle/working').is_dir() else Path('results/filter_trial_runs')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def load_package(path):
    """(meta, rows), or stop."""
    first, *body = Path(path).read_text(encoding='utf-8').split('\n')
    body = [l for l in body if l]
    meta, bad = json.loads(first)['meta'], []
    rows, records = [json.loads(l) for l in body], meta.get('records', [])
    ok = lambda r: r.get('reader') in READERS and (r.get('status') == REVIEWED[0] or (r.get('status') == REVIEWED[1] and r.get('sittings', 0) > 0))
    reading, by = meta.get('reading', {}), {r.get('id'): r for r in records}
    for n in PACKS:
        x = reading.get(n, {})
        one = by.get(x.get('document'), {})
        if not x.get('confirmed_by_owner') or not x.get('rows') or not x.get('document_rows') or 'problems' not in x or 'document_problems' not in x or one.get('kind') != 'document' or str(one.get('pack')) != n:
            bad.append(f'pack {n}: no confirmed reading is recorded')
            reading = {**reading, n: {}}

    def may_be_unread(r):
        x = reading.get(str(r.get('pack')), {})
        return bool(x) and r.get('kind') == 'document' and r.get('status') == NOT_READ and r.get('id') != x['document'] and all(x[p] * 100 <= LIMIT * x[k] for p, k in (('problems', 'rows'), ('document_problems', 'document_rows')))
    no = [r.get('id') for r in records if not ok(r) and not may_be_unread(r)]
    if no:
        bad.append(f'{len(no)} ideas or documents that must be read are not marked as read: {no[:3]}')
    if len({r.get('id') for r in records}) != RECORDS:
        bad.append(f'{len(records)} ideas and documents, expected {RECORDS}')
    if sha('\n'.join(body)) != meta.get('body_sha256') or len(rows) != meta.get('rows'):
        bad.append('the package was changed after it was written')
    if any(sha(r['text']) != r['sha'] for r in rows) or len({r['sha'] for r in rows}) != len(rows):
        bad.append('a hash does not fit its text, or a text is there twice')
    if {r['round'] for r in rows} != set(ROUNDS):
        bad.append('not five rounds')
    if bad:
        raise SystemExit('[REFUSED]\n' + '\n'.join('  - ' + b for b in bad))
    return meta, rows


def train_rounds(held_out, size):
    """Four fifths: all other rounds. Two fifths: the next two."""
    return [(held_out + i - 1) % 5 + 1 for i in range(1, SIZES[size] + 1)]


def file_problems(folder, files):
    bad = []
    for name, want in files.items():
        p = Path(folder) / name
        h = hashlib.sha256() if 'sha256' in want else hashlib.sha1(f"blob {want['size']}\0".encode())
        with p.open('rb') as f:
            for block in iter(lambda: f.read(1 << 20), b''):
                h.update(block)
        if p.stat().st_size != want['size'] or h.hexdigest() != want.get('sha256', want.get('git_blob')):
            bad.append(f'{name}: not the pinned file')
    return bad


def fetch(spec):
    """(tokenizer, function that loads a fresh model). Downloads only the pinned files of the pinned version and checks their hashes."""
    from huggingface_hub import snapshot_download
    from tokenizers import Tokenizer
    from transformers import AutoModelForSequenceClassification
    folder = snapshot_download(spec['repo'], revision=spec['revision'], allow_patterns=list(spec['files']))
    bad = file_problems(folder, spec['files'])
    if bad:
        raise SystemExit('[REFUSED] ' + '; '.join(bad))

    def load():
        more = {} if spec['head'] == 'kept' else {'num_labels': 2}
        model, info = AutoModelForSequenceClassification.from_pretrained(folder, trust_remote_code=False, use_safetensors=True, output_loading_info=True, **more)
        fresh = [k for k in info['missing_keys'] if not k.startswith('classifier')]
        if model.config.num_labels != 2 or fresh or (spec['head'] == 'kept' and info['missing_keys']):
            raise SystemExit(f"[REFUSED] the weights do not fit: {sorted(info['missing_keys'])[:5]}")
        return model.float()
    return Tokenizer.from_file(str(Path(folder) / 'tokenizer.json')), load


def encode(tokenizer, texts, longest):
    tokenizer.no_padding()
    tokenizer.no_truncation()
    ids = [e.ids for e in tokenizer.encode_batch(texts)]
    if max(map(len, ids)) > longest:
        raise SystemExit(f'[REFUSED] an input has {max(map(len, ids))} tokens, the limit is {longest}. Nothing is cut silently.')
    return ids


def batches(order, size):
    return [order[i:i + size] for i in range(0, len(order), size)]


def run(tokenizer, load, rows, held_out, size, t, device):
    """Trains one model and scores the round it has not seen. Returns ([{'sha', 'round', 'score'}], mean loss of the first and last epoch). Score = attack logit minus harmless logit."""
    import torch
    random.seed(t['seed'])
    torch.manual_seed(t['seed'])
    rounds = train_rounds(held_out, size)
    train, test = [r for r in rows if r['round'] in rounds], [r for r in rows if r['round'] == held_out]
    model = load().to(device)
    pad = model.config.pad_token_id or 0

    def tensors(ids):
        n = max(map(len, ids))
        return (torch.tensor([x + [pad] * (n - len(x)) for x in ids], device=device), torch.tensor([[1] * len(x) + [0] * (n - len(x)) for x in ids], device=device))
    plain = lambda name: name.endswith('bias') or 'norm' in name.lower()
    groups = [{'params': [p for n, p in model.named_parameters() if plain(n) == no], 'weight_decay': 0.0 if no else t['weight_decay']} for no in (False, True)]
    opt = torch.optim.AdamW(groups, lr=t['learning_rate'])
    ids, labels = encode(tokenizer, [r['text'] for r in train], t['max_length']), [r['label'] for r in train]
    steps = t['epochs'] * math.ceil(len(train) / t['batch'])
    warm = max(1, round(t['warmup_share'] * steps))
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min((k + 1) / warm, max(0.0, (steps - k) / max(1, steps - warm))))
    fast = device == 'cuda'
    scaler = torch.amp.GradScaler('cuda', enabled=fast)
    half = lambda: torch.autocast(device_type=device, dtype=torch.float16 if fast else torch.bfloat16, enabled=fast)
    losses = []
    model.train()
    for _ in range(t['epochs']):
        order, total = list(range(len(train))), 0.0
        random.shuffle(order)
        for some in batches(order, t['batch']):
            x, mask = tensors([ids[i] for i in some])
            with half():
                logits = model(input_ids=x, attention_mask=mask).logits
            loss = torch.nn.functional.cross_entropy(logits.float(), torch.tensor([labels[i] for i in some], device=device))
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            plan.step()
            opt.zero_grad(set_to_none=True)
            total += loss.item() * len(some)
        losses.append(total / len(train))
    model.eval()
    ids, scores = encode(tokenizer, [r['text'] for r in test], t['max_length']), {}
    with torch.inference_mode():
        for some in batches(sorted(range(len(test)), key=lambda i: len(ids[i])), 64):
            x, mask = tensors([ids[i] for i in some])
            with half():
                logits = model(input_ids=x, attention_mask=mask).logits
            scores.update(zip(some, (logits[:, 1].float() - logits[:, 0].float()).tolist()))
    del model, opt
    if fast:
        torch.cuda.empty_cache()
    if not all(map(math.isfinite, scores.values())):
        raise SystemExit('[REFUSED] a score is not a finite number')
    return [{'sha': test[i]['sha'], 'round': held_out, 'score': scores[i]} for i in sorted(scores)], (losses[0], losses[-1])


def write(path, meta, rows):
    part = Path(path).with_suffix('.partial')
    part.write_text('\n'.join(json.dumps(x, sort_keys=True) for x in [{'meta': meta}, *rows]) + '\n', encoding='utf-8')
    part.rename(path)


def collect(meta, rows, models, folder):
    """One file per model and size from its five runs."""
    for m in models:
        for size in SIZES:
            got, seconds = [], {}
            for k in ROUNDS:
                p = Path(folder) / 'runs' / f'{m}_{size}_{k}.jsonl'
                if not p.is_file():
                    raise SystemExit(f'[REFUSED] {p.name} is missing')
                head, *body = (json.loads(l) for l in p.read_text(encoding='utf-8').splitlines())
                if head['meta']['stamp'] != meta['stamp']:
                    raise SystemExit(f'[REFUSED] {p.name} belongs to another package')
                got += body
                seconds[k] = head['meta']['seconds']
            if sorted(r['sha'] for r in got) != sorted(r['sha'] for r in rows):
                raise SystemExit(f'[REFUSED] {m} {size}: not every text has exactly one score')
            write(Path(folder) / f'{m}_{size}.jsonl', {'stamp': meta['stamp'], 'model': m, 'size': size, 'rounds': list(ROUNDS), 'seconds': seconds, 'versions': head['meta']['versions'], 'gpu': head['meta']['gpu']}, got)
            print('wrote', f'{m}_{size}.jsonl')


def made_up():
    """150 sentences about nothing in the study; those with "zorp" stand for attacks."""
    rng, out = random.Random(1), []
    words = 'blue green tall round quiet lamp chair river stone cloud walks sings bakes paints near under'.split()
    for i in range(150):
        label = int(i % 3 == 0)
        middle = rng.sample(words, 4) + (['zorp'] if label else [])
        rng.shuffle(middle)
        text = ' '.join([*rng.sample(words, 3), '[[', *middle, str(i), ']]', *rng.sample(words, 3)])
        out.append({'sha': sha(text), 'round': i % 5 + 1, 'label': label, 'version': 'L1', 'text': text})
    return out


def smoke():
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    from transformers import AutoModelForSequenceClassification, ModernBertConfig, XLMRobertaConfig
    rows, bad = made_up(), []
    vocab = {w: i for i, w in enumerate(['<s>', '<pad>', '</s>', '<unk>', *sorted({w for r in rows for w in r['text'].split() if not w.isdigit()})])}
    tok = Tokenizer(models.WordLevel(vocab, unk_token='<unk>'))
    tok.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    tok.post_processor = processors.TemplateProcessing(single='<s> $A </s>', special_tokens=[('<s>', 0), ('</s>', 2)])
    small = dict(vocab_size=len(vocab), hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64, max_position_embeddings=64, pad_token_id=1, bos_token_id=0, eos_token_id=2, num_labels=2)
    t = {'seed': 1, 'epochs': 12, 'batch': 8, 'learning_rate': 3e-3, 'weight_decay': 0.01, 'warmup_share': 0.1, 'max_length': 40}
    import torch
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    for name, config in (('XLM-R', XLMRobertaConfig(**small)), ('ModernBERT', ModernBertConfig(**small, cls_token_id=0, sep_token_id=2))):
        scores, (a, b) = run(tok, lambda: AutoModelForSequenceClassification.from_config(config), rows, 2, '4of5', t, device)
        label = {r['sha']: r['label'] for r in rows}
        attack, calm = ([r['score'] for r in scores if label[r['sha']] == y] for y in (1, 0))
        right = sum(p > n for p in attack for n in calm) / (len(attack) * len(calm))
        print(f'{name}: loss {a:.2f} -> {b:.2f}; ranks the made-up attacks above the others in {right:.0%} of pairs, {len(scores)} held-out sentences')
        bad += [name] if not b < a or right < 0.9 or {r['round'] for r in scores} != {2} else []
    with tempfile.TemporaryDirectory() as d:
        body = [json.dumps(r, sort_keys=True) for r in rows]
        for idea, problems, in_document, want in ((REVIEWED[1], 10, 5, True), (REVIEWED[1], 11, 0, False), (REVIEWED[1], 6, 6, False), (NOT_READ, 0, 0, False)):  # ids 0 to 7 are documents, two in each pack; the second one is not read
            records = [{'id': i, 'kind': 'document' if i < 8 else 'attack', 'pack': i % 4 + 1, 'status': NOT_READ if 4 <= i < 8 else idea if i == 9 else REVIEWED[1], 'reader': 'R1', 'sittings': 1} for i in range(RECORDS)]
            reading = {n: {'document': int(n) - 1, 'rows': 200, 'problems': problems, 'document_rows': 100, 'document_problems': in_document, 'confirmed_by_owner': '2027-01-09'} for n in PACKS}
            p = Path(d) / 'p.jsonl'
            p.write_text('\n'.join([json.dumps({'meta': {'body_sha256': sha('\n'.join(body)), 'rows': len(rows), 'records': records, 'reading': reading}}), *body]) + '\n', encoding='utf-8')
            try:
                load_package(p)
                got = True
            except SystemExit:
                got = False
            bad += ['guard'] if got != want else []
    if bad:
        raise SystemExit(f'Smoke test NOT passed: {bad}')
    print('Smoke test passed.')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    for w in ('smoke', 'check', 'train', 'collect'):
        what.add_argument('--' + w, action='store_true')
    ap.add_argument('--package', help='default: the only filter_trial_package.jsonl under /kaggle/input')
    ap.add_argument('--models', nargs='+', choices=('M1', 'M2'), default=['M1', 'M2'])
    ap.add_argument('--sizes', nargs='+', choices=tuple(SIZES), default=list(SIZES))
    ap.add_argument('--rounds', nargs='+', type=int, choices=ROUNDS, default=list(ROUNDS))
    a = ap.parse_args(argv)
    if a.smoke:
        return smoke()
    found = [a.package] if a.package else glob.glob('/kaggle/input/**/filter_trial_package.jsonl', recursive=True)
    if len(found) != 1:
        raise SystemExit(f'[REFUSED] {len(found)} package files found, expected 1')
    meta, rows = load_package(found[0])
    wrong = [f'{k} is {version(k)}, pinned is {v}' for k, v in meta['settings']['packages'].items() if version(k) != v]
    if wrong:
        raise SystemExit('[REFUSED] ' + '; '.join(wrong))
    print(f"{len(rows)} inputs, {sum(r['label'] for r in rows)} of them attacks. Ideas and documents: {sum(r['status'] != NOT_READ for r in meta['records'])} read by a person, {sum(r['status'] == NOT_READ for r in meta['records'])} LLM-drafted and not read.")
    if a.check:
        return
    if a.collect:
        return collect(meta, rows, a.models, WORK)
    import torch
    if not torch.cuda.is_available():
        raise SystemExit('[REFUSED] no GPU')
    (WORK / 'runs').mkdir(parents=True, exist_ok=True)
    versions = {k: version(k) for k in ('torch', *meta['settings']['packages'])}
    for m in a.models:
        todo = [(size, k) for size in a.sizes for k in a.rounds if not (WORK / 'runs' / f'{m}_{size}_{k}.jsonl').exists()]
        if not todo:
            continue
        tokenizer, load = fetch(meta['settings']['models'][m])
        for size, k in todo:
            start = time.time()
            scores, loss = run(tokenizer, load, rows, k, size, meta['settings']['train'], 'cuda')
            seconds = round(time.time() - start, 1)
            write(WORK / 'runs' / f'{m}_{size}_{k}.jsonl', {'stamp': meta['stamp'], 'seconds': seconds, 'loss': loss, 'versions': versions, 'gpu': torch.cuda.get_device_name(0)}, scores)
            print(f'{m} {size} round {k}: {seconds} s, loss {loss[0]:.3f} -> {loss[1]:.3f}', flush=True)


if __name__ == '__main__':
    main()
