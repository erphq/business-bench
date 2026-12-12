"""Start or resume the frozen 104-task study. Never print or persist the key."""
from decimal import Decimal
from pathlib import Path
import argparse,os
from prepare import prepared,REPO,CELLS
from study_calls import run_study, _plan, _funds, _pricing, _hold
ROOT=REPO/'results'/'text-104-december'
def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--max-usd',type=Decimal,required=True)
    parser.add_argument('--execute',type=int)
    parser.add_argument('--workers',type=int,default=12)
    args=parser.parse_args()
    assert args.max_usd.is_finite() and Decimal(0)<args.max_usd<=Decimal(150)
    prompts,plan=prepared()
    assert len(prompts)==104 and plan['cells']==CELLS
    assert all(len(v.encode())<=110000 for v in prompts.values())
    assert all(k in plan['tasks'] for k in prompts)
    env=REPO/'.env'
    for line in (env.read_text().splitlines() if env.is_file() and not os.environ.get('OPENROUTER_API_KEY') else []):
        if line.startswith('OPENROUTER_API_KEY='):
            os.environ['OPENROUTER_API_KEY']=line.partition('=')[2].strip().strip('"').strip("'")
            break
    if not os.environ.get('OPENROUTER_API_KEY'): raise ValueError('Missing project key')
    study=_plan(prompts)
    assert set(study['arms'])==set(CELLS)
    if args.execute is None:
        prices=_pricing(study)
        print('Key/account budget available',_funds(args.max_usd,Decimal(0)))
        for cell in CELLS:
            holds=[_hold(prices[cell],s) for s in prompts.values()]
            print(cell,'max request reserve',round(max(holds),3))
        return
    if not __debug__ or args.execute!=plan['attempts'] or args.execute!=study['attempts']:
        raise ValueError('Attempt count mismatch')
    print('Verified',len(prompts),'unique prompts per model.',study['attempts'],'total requests planned.',flush=True)
    run_study(prompts,ROOT,args.max_usd,workers=args.workers)
    print('Collection complete.',flush=True)
if __name__=='__main__': main()
