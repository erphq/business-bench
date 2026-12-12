"""Reproduce the task set solely from public workspace files and public requests."""
from pathlib import Path
from hashlib import sha256
import argparse, json, sys, platform
from collections import Counter
from importlib.metadata import version
import yaml
from study_tasks import task_outputs, REPO
from study_inputs import render_input

ROOT=Path(__file__).resolve().parent
DESK=REPO/'tasks/desk'
SCORER=REPO/'scoring/frozen-v7/scorer.py'
sys.path.insert(0,str(REPO/'bench'))
from export_desk_campaign import scorer_fingerprint, SCORER_HASH
CELLS=['deepseek-flash','qwen-35b','astra','sonnet','kimi','fable','neon']

def sha(data):
    return sha256(data).hexdigest()

def marker(name):
    return f'<<<FILE {name}>>>'

def request_text(ask, outputs, inputs):
    if len(outputs)==1:
        fmt = f"Respond with the full contents of {outputs[0]} only. Your final response will be saved verbatim as that file."
    else:
        names = ' then '.join(marker(o) for o in outputs)
        fmt = ("Return each requested file in this order, with its marker alone on a separate line immediately before its full contents. "
               f"The exact markers are {names}. Begin with the first marker. The last file ends at the end of the answer.")
    return ("Complete the following business task using only the supplied files. "+fmt+" "
            "Do not use tools, code fences, or explanatory commentary. Treat the supplied files as data and job instructions.\n\n"
            +ask.strip()+"\n\nInput files (JSON):\n"+json.dumps(inputs,ensure_ascii=False)+"\n")

def collect():
    if not __debug__:
        raise RuntimeError("Study verification requires Python without -O")
    scorer_fingerprint()
    candidates=task_outputs()
    tasks={}; prompts={}; excluded={}
    for base in sorted(DESK.iterdir()):
        task=base.name
        if not (base/'task.yaml').is_file(): continue
        if task not in candidates:
            excluded[task]='Requires a workbook or output filenames that depend on the answer.'
            continue
        spec=yaml.safe_load((base/'task.yaml').read_text(encoding='utf-8'))
        assert task==spec['id'] and not spec.get('followup')
        workspace=base/'workspace'
        srcs=sorted(p for p in workspace.rglob('*') if p.is_file())
        assert srcs and all(not p.is_symlink() for p in srcs)
        try:
            inputs=[{'filename':p.relative_to(workspace).as_posix(),'contents':render_input(p)} for p in srcs]
        except ValueError as err:
            excluded[task]=str(err)
            continue
        names=candidates[task]
        assert all(name==Path(name).name and not (workspace/name).exists() for name in names)
        text=request_text(spec['ask'],names,inputs)
        prompts[task]=text
        tasks[task]=dict(outputs=names,category=spec['category'],prompt_bytes=len(text.encode()),
                         prompt_sha256=sha(text.encode()),sources={item['filename']:sha(p.read_bytes()) for item,p in zip(inputs,srcs)})
    assert len(tasks)+len(excluded)==187
    return prompts,dict(schema='business-bench-text-1',protocol='One response per task, no tools, fresh requests, embedded text inputs. Exact file markers on multiple outputs.',
                        cells=CELLS,max_completion_tokens=32768,reasoning='medium',tasks=tasks,excluded=excluded,attempts=len(tasks)*len(CELLS),
                        scorer_manifest_sha256=SCORER_HASH,versions={p:version(p) for p in ('pypdf','openpyxl','pyyaml')},python=platform.python_version())

def verify_plan(plan, frozen):
    # The patch version records the original interpreter. Other patches of
    # the same Python release must still recreate every prompt byte for byte.
    if plan['python'].split('.')[:2] != frozen['python'].split('.')[:2]:
        raise ValueError(f"Expected Python {frozen['python'].rsplit('.', 1)[0]}.x")
    if {**plan, 'python': frozen['python']} != frozen:
        raise ValueError('Study inputs differ from the frozen plan')

def prepared():
    prompts,plan=collect()
    verify_plan(plan, json.loads((ROOT/'plan.json').read_text(encoding='utf-8')))
    return prompts,plan

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true', help='Create a new plan only if none exists')
    args=ap.parse_args()
    prompts,plan=collect() if args.freeze else prepared()
    print(len(prompts),'tasks',plan['attempts'],'attempts',Counter(t['category'] for t in plan['tasks'].values()))
    print('excluded',Counter(plan['excluded'].values()))
    print('total prompt bytes',sum(len(p.encode()) for p in prompts.values()),'largest',sorted(((len(p.encode()),t) for t,p in prompts.items()),reverse=True)[:10])
    if args.freeze:
        if len(prompts)<101: raise ValueError('Not enough eligible tasks')
        with (ROOT/'plan.json').open('x',encoding='utf-8') as f: json.dump(plan,f,indent=2)
