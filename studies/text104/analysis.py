"""Independently check the chart and calculate matched-task splits from the study CSV."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from itertools import combinations
from statistics import median
import csv, json, sys
ROOT=Path(__file__).resolve().parent
def main(meta):
    if not __debug__:
        raise RuntimeError("Study verification requires Python without -O")
    src=Path(meta).resolve()
    summaries=json.loads(src.read_text(encoding='utf-8'))
    with src.with_suffix('.csv').open(encoding='utf-8',newline='') as f:
        records=list(csv.DictReader(f))
    study=json.loads((ROOT/'plan.json').read_text(encoding='utf-8'))
    plan=study['tasks']
    models=json.loads((ROOT/'names.json').read_text(encoding='utf-8'))
    processes_by_task={t:name for name,tasks in json.loads((ROOT/'process-map.json').read_text(encoding='utf-8')) for t in tasks}
    assert set(models)==set(study['cells']) and len(summaries)==len(models)
    assert {s['id']:s['name'] for s in summaries}==models
    summary_by_name={s['name']:s for s in summaries}
    assert len(summary_by_name)==len(models)
    assert len(records)==study['attempts']==len(summaries)*len(plan)
    by_model=defaultdict(dict)
    required_by_task={}
    for r in records:
        m,t=r['model'],r['task']
        assert t in plan and t not in by_model[m]
        summary=summary_by_name[m]
        assert (r['model_id'],r['provider'])==(summary['model'],summary['provider'])
        assert r['category']==plan[t]['category'] and r['process']==processes_by_task.get(t,'')
        assert int(r['rank'])==summary['rank'] and int(r['tasks'])==len(plan)
        assert int(r['passed_tasks'])==summary['n'] and float(r['rate'])==summary['pass_rate']
        assert float(r['total_usd'])==summary['spend'] and float(r['median_seconds'])==summary['time']
        assert (float(r['cost_per_pass_usd']) if r['cost_per_pass_usd'] else None)==summary['cost']
        assert plan[t]['prompt_sha256']==r['prompt_sha256']
        assert r['status'] in ('pass','fail','format','cutoff')
        assert r['passed']==str(r['status']=='pass')
        assert (r['status'] in ('format','cutoff'))==(not r['checks_passed'])
        required=int(r['checks_required'])
        assert 0<required==required_by_task.setdefault(t,required)
        assert int(r['requested_limit'])==study['max_completion_tokens']
        assert D(r['reported_usd']).is_finite() and D(r['reported_usd'])>0 and 0<D(r['seconds'])<=1200
        if r['checks_passed']:
            assert 0<=int(r['checks_passed'])<=required
            assert (int(r['checks_passed'])==required)==(r['status']=='pass')
        by_model[m][t]=r
    assert set(by_model)==set(r['name'] for r in summaries)
    def stats(a):
        passed=sum(r['status']=='pass' for r in a)
        usd=sum(D(r['reported_usd']) for r in a)
        seconds=median(D(r['seconds']) for r in a)
        met=sum(int(r['checks_passed'] or 0) for r in a)
        ungraded=sum(int(r['checks_required']) for r in a if not r['checks_passed'])
        return dict(tasks=len(a),passed=passed,completion=passed/len(a),total_usd=float(usd),cost_per_pass_usd=float(usd/passed) if passed else None,
                    median_seconds=float(seconds),checks_met=met,ungraded_checks=ungraded,checks_required=sum(int(r['checks_required']) for r in a),
                    length_cutoffs=sum(r['status']=='cutoff' for r in a),format_failures=sum(r['status']=='format' for r in a))
    def output(suffix,rows):
        with src.with_name(src.stem+'-'+suffix+'.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    processes=Counter(r['process'] for r in next(iter(by_model.values())).values())
    names=[d['name'] for d in summaries]
    for d in summaries:
        m=by_model[d['name']]
        assert set(m)==set(plan)
        s=stats(list(m.values()))
        for field,key in zip(s,['tasks','n','pass_rate','spend','cost','time','met','ungraded','required','cutoffs','format_errors'],strict=True):
            assert s[field]==d[key],(field,s[field],d[key])
        assert d['rank']==1+sum(k['n']>d['n'] for k in summaries)
        assert Counter(r['process'] for r in m.values())==processes
    groups=[]
    for process,count in processes.most_common():
        blocks={}
        for name in names:
            items=[r for r in by_model[name].values() if r['process']==process]
            assert len(items)==count
            blocks[name]=stats(items)
        for name,row in sorted(blocks.items(),key=lambda p:-p[1]['passed']):
            # Keep one-task samples and untagged cases out of process rankings.
            rank=1+sum(a['passed']>row['passed'] for a in blocks.values()) if count>=5 and process else ''
            groups.append(dict(process=process or 'Unassigned',model=name,rank=rank,**row))
    output('processes',groups)
    overlaps=[]
    for ma,mb in combinations(names,2):
        overlap=Counter((by_model[ma][t]['status']=='pass',by_model[mb][t]['status']=='pass') for t in plan)
        assert sum(overlap.values())==len(plan)
        overlaps.append(dict(model_a=ma,model_b=mb,both_pass=overlap[True,True],only_a_pass=overlap[True,False],only_b_pass=overlap[False,True],neither_pass=overlap[False,False]))
    output('pairs',overlaps)
    print('Verified',len(plan),'tasks with matched prompt digests for',len(names),'models.',len(groups),'process rows and',len(overlaps),'pairs.')
if __name__=='__main__':main(sys.argv[1])
