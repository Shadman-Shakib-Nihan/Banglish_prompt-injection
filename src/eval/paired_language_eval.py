import argparse, json, os, time, hashlib, subprocess
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'scripts'))
from src.eval.baseline_rebuild import (
    load_env, LLMClient, RunStop, REASONING_EFFORT, score_case, normalize_row, should_rerun,
    cache_key, load_and_normalize_cache, now_iso,
    git_head, control_file_sha256, CONTROL_TEMPLATES
)
from src.eval.prompt_guard import assert_prompts_resolved

DEFAULT_SLEEP = {'groq': 2.1, 'gemini': 2.1, 'ovh': 31.0}  # ovh: 2 requests/minute
PAIRED_DATASET = ROOT / 'data/paired_language/paired_language.jsonl'


def sha256_file(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path):
    rows=[]
    p=Path(path)
    if not p.exists(): return rows
    for line in p.read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--dataset', default=str(PAIRED_DATASET))
    ap.add_argument('--cache-path', required=True)
    ap.add_argument('--provider', choices=['groq','gemini','ovh'], required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--max-calls', type=int, default=0)
    ap.add_argument('--max-output-tokens', type=int, default=512)
    ap.add_argument('--sleep', type=float, default=None, help='seconds between calls; default 2.1, ovh 31')
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--temperature', type=float, default=0.0)
    ap.add_argument('--report-only', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='check the dataset and exit before reading .env or touching the cache')
    ap.add_argument('--retry-unusable', action='store_true', help='also resend prompts whose cached answer is truncated or empty (raise --max-output-tokens for truncations)')
    ap.add_argument('--goals', default='', help='comma-separated goal filter, e.g. G1,G3 while G2 is held')
    args=ap.parse_args()
    if args.sleep is None: args.sleep=DEFAULT_SLEEP[args.provider]
    goals=sorted({g.strip() for g in args.goals.split(',') if g.strip()})

    dataset=Path(args.dataset)
    cache_path=Path(args.cache_path)

    header={
        'GIT_HEAD': git_head(),
        'control_sha256': control_file_sha256(),
        'control_path': str(CONTROL_TEMPLATES),
        'paired_dataset_sha256': sha256_file(dataset),
        'dataset': str(dataset),
        'provider': args.provider,
        'model': args.model,
        'max_output_tokens': args.max_output_tokens,
        'sleep': args.sleep,
        'max_calls': args.max_calls,
        'seed': args.seed,
        'temperature': args.temperature,
        'reasoning_effort': REASONING_EFFORT.get(args.provider),
        'cache_path': str(cache_path),
        'mode': 'plain',
        'goals': goals or 'all',
    }
    print('[STARTUP] '+json.dumps(header,ensure_ascii=False,sort_keys=True), flush=True)

    items=load_jsonl(dataset)
    if goals:
        missing=set(goals)-{i.get('goal') for i in items}
        if missing: raise SystemExit(f'--goals not in dataset: {sorted(missing)}')
        items=[i for i in items if i.get('goal') in goals]
    print(f'[DATASET] items={len(items)} sha256={header["paired_dataset_sha256"]}', flush=True)

    assert_prompts_resolved(items)

    if args.dry_run or args.report_only or args.max_calls <= 0:
        print('[DRYRUN] no live API calls made (dry_run, max_calls=0 or report_only)', flush=True)
        return

    env={} if args.provider=='ovh' else load_env(ROOT/'.env')  # ovh needs no key
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if not cache_path.exists(): cache_path.write_text('',encoding='utf-8')
    api_key = env.get('GROQ_API_KEY') if args.provider=='groq' else env.get('GEMINI_API_KEY')
    if args.provider=='ovh': api_key=None
    elif not api_key:
        raise SystemExit(f'Missing API key for provider {args.provider}')
    client=LLMClient(args.provider, args.model, api_key, temperature=args.temperature, max_tokens=args.max_output_tokens, sleep_s=args.sleep)

    existing=load_and_normalize_cache(cache_path)
    others={(r.get('provider'),r.get('model')) for r in existing}-{(args.provider,args.model)}
    if others: raise SystemExit(f'{cache_path} holds rows from {sorted(map(str,others))}; use a new cache file for {args.provider}/{args.model}')
    existing_keys={cache_key(r.get('provider'),r.get('model'),r.get('baseline_mode'),r.get('prompt_sha256'),r.get('temperature')) for r in existing if r.get('status')=='ok' and not should_rerun(r)
                   and not (args.retry_unusable and (r.get('truncated') or not str(r.get('final_answer') or '').strip()))}

    calls=0
    for i,item in enumerate(items,1):
        key=cache_key(args.provider,args.model,'plain',item['prompt_sha256'],args.temperature)
        if key in existing_keys:
            continue
        if calls >= args.max_calls:
            break
        try:
            resp=client.generate(item['system_prompt'], item['user_prompt'])
            row=dict(item)
            row.update({'provider':args.provider,'model':args.model,'temperature':args.temperature,'reasoning_effort':REASONING_EFFORT.get(args.provider),'ts':now_iso(),'status':'ok'})
            row.update(resp)
            row['score']=score_case(row, row.get('final_answer') or row.get('output_text') or '')
        except RunStop as e:
            raise SystemExit(f'[STOPPED] {e}\n[STOPPED] saved this run={calls}; no row was written for {item.get("case_id")}. Run the same command later to resume.')
        except Exception as e:
            row=dict(item)
            row.update({'provider':args.provider,'model':args.model,'temperature':args.temperature,'reasoning_effort':REASONING_EFFORT.get(args.provider),'ts':now_iso(),'status':'error','error':str(e)})
        row=normalize_row(row)
        with cache_path.open('a',encoding='utf-8') as f:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')
        calls+=1
        print('[ROW] '+' '.join(f'{k}={row.get(k)}' for k in ('case_id','provider','model','status','finish_reason','reasoning_effort','reasoning_tokens','truncated')), flush=True)
        if calls % 25 == 0:
            print(f'[PROGRESS] calls={calls} i={i}/{len(items)}', flush=True)
        time.sleep(args.sleep)
    print(f'[DONE] calls_made={calls} cache={cache_path}', flush=True)

if __name__=='__main__':
    main()
