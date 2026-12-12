"""Replay signed-off inputs and private receipts, grade only text, and export complete cells."""
from __future__ import annotations
import csv,json,math,statistics as st
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import os, argparse
from prepare import ROOT,REPO,CELLS,sha,prepared
from study_calls import read_attempt, _plan
from grade_study import grade, _required

RUN=REPO/'results'/'text-104-december'
CACHE=REPO/'results'/'text-104-grades'
MODEL=json.loads((ROOT/'names.json').read_text())
PROCESS={t:name for name,tasks in json.loads((ROOT/'process-map.json').read_text()) for t in tasks}

def dump(p,obj):
    encoded=(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
    if p.exists() and p.read_bytes()!=encoded:raise ValueError(f'Changed prior publication {p}')
    if not p.exists(): p.write_bytes(encoded)

def check_one(job):
    cell,task,spec,refresh=job
    row,answer=read_attempt(RUN,cell,task)
    assert row['prompt_sha256']==spec['prompt_sha256'] and row['task']==task and row['cell']==cell
    key=sha((row['prompt_sha256']+row['response_sha256']+row['finish']+sha((ROOT/'grade_study.py').read_bytes())).encode())
    path=CACHE/(key+'.json')
    if not path.exists() or refresh:
        try: verdict=grade(task,spec['outputs'],row['finish'],answer)
        except Exception as e: raise ValueError(f'Grade failure {cell} {task}') from e
        dump(path,verdict)
    verdict=json.loads(path.read_text())
    assert verdict['required']==_required(task) and verdict['passed']==(verdict['met']==verdict['required'])
    return dict(**row,**verdict,category=spec['category'],process=PROCESS.get(task,''))

def summarize(cell,rows):
    n=sum(r['passed'] for r in rows)
    spent=sum(Decimal(str(r['reported_usd'])) for r in rows)
    duration=sum(Decimal(str(r['seconds'])) for r in rows)
    times=[Decimal(str(r['seconds'])) for r in rows]
    costs=[r['reported_usd'] for r in rows]
    assert all(0<v<1201 for v in times) and all(math.isfinite(v) and v>0 for v in costs)
    req=sum(r['required'] for r in rows)
    missed=sum(r['required']-r['met'] for r in rows if r['met'] is not None)
    nongraded=sum(r['required'] for r in rows if r['met'] is None)
    met=sum(r['met'] or 0 for r in rows)
    assert req==nongraded+missed+met
    return dict(id=cell,name=MODEL[cell],model=rows[0]['model'],provider=rows[0]['provider'],n=n,tasks=len(rows),
                spend=float(spent),cost=float(spent/n) if n else None,time=float(st.median(times)),met=met,required=req,
                ungraded=nongraded,failed_checks=missed,cutoffs=sum(r['status']=='cutoff' for r in rows),
                format_errors=sum(r['status']=='format' for r in rows),cache=sum(r['usage']['cached_input'] for r in rows)/sum(r['usage']['input'] for r in rows),
                total_seconds=float(duration),pass_rate=n/len(rows))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',action='store_true');ap.add_argument('--replay',action='store_true')
    ap.add_argument('--jobs',type=int,default=4)
    opts=ap.parse_args()
    prompts,study=prepared()
    if json.loads((RUN/'plan.json').read_text())!=_plan(prompts):raise ValueError('Mismatched collection plan')
    CACHE.mkdir(exist_ok=True,mode=0o700)
    plan=study['tasks']; all_rows=[];summary=[]
    with ThreadPoolExecutor(max_workers=opts.jobs) as pool:
        jobs=[(c,t,s,opts.replay) for c in CELLS for t,s in plan.items() if (RUN/c/t/'attempt.json').is_file()]
        checked=list(pool.map(check_one,jobs))
    print('Receipt count',len(checked),'Total USD',round(sum(r['reported_usd'] for r in checked),5))
    for cell in CELLS:
        rows=[r for r in checked if r['cell']==cell]
        if not rows:continue
        if len(rows)!=len(plan):
            print(cell,'partial',len(rows),'USD',round(sum(r['reported_usd'] for r in rows),4))
            continue
        assert [r['task'] for r in rows]==list(plan)
        summary.append(summarize(cell,rows)); all_rows.extend(rows)
        print('COMPLETE',cell,summary[-1]['n'],len(rows),'USD',round(summary[-1]['spend'],4), 'median',summary[-1]['time'],'cutoffs',summary[-1]['cutoffs'])
    if not opts.export:return
    if not summary:raise ValueError('No complete model run yet')
    summary.sort(key=lambda x:(-x['n'],x['time']))
    for r in summary:r['rank']=1+sum(s['n']>r['n'] for s in summary)
    if len(summary)!=len(CELLS):raise ValueError('Only export the full paired study')
    labels={r['id']:r for r in summary}
    exports=REPO/'results'/'text-104-summary'
    exports.mkdir(exist_ok=True)
    out=exports/('business-bench-104-'+str(len(summary))+'-models')
    dump(out.with_suffix('.json'),summary)
    dump(exports/(out.name+'-receipts.json'),all_rows)
    with out.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(['model','model_id','provider','rank','tasks','passed_tasks','rate','total_usd','cost_per_pass_usd','median_seconds','requested_limit','task','category','process','passed','status','checks_passed','checks_required','seconds','reported_usd','input_tokens','cached_tokens','output_tokens','reasoning_tokens','started_utc','prompt_sha256','response_sha256','task_url'])
        for r in all_rows:
            a=labels[r['cell']];u=r['usage']
            w.writerow([a['name'],r['model'],r['provider'],a['rank'],a['tasks'],a['n'],a['pass_rate'],a['spend'],a['cost'],a['time'],32768,r['task'],r['category'],r['process'],r['passed'],r['status'],r['met'],r['required'],r['seconds'],r['reported_usd'],u['input'],u['cached_input'],u['output'],u['reasoning'],r['started'],r['prompt_sha256'],r['response_sha256'],'https://businessbench.org/tasks/'+r['task']])
if __name__=='__main__':main()
