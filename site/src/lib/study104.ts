import fs from "node:fs";
import path from "node:path";
import { ROOT, SITE } from "./data";
import { extendedRows } from "./frontier";
import { processGroups } from "./process-rankings";
import plan from "../../../studies/text104/plan.json";
import names from "../../../studies/text104/names.json";

export type StudyAttempt = {
  cell: string; task: string; process: string; category: string;
  model: string; provider: string; returned_model: string;
  started: string; seconds: number; reported_usd: number;
  finish: "length" | "stop"; prompt_sha256: string; response_sha256: string;
  status: "pass" | "fail" | "format" | "cutoff"; passed: boolean;
  met: number | null; required: number;
  usage: {requests: number; input: number; output: number; cached_input: number; reasoning: number | null};
};
export type StudyRow = {
  id: string; name: string; model: string; provider: string; open: boolean;
  attempts: StudyAttempt[]; rank: number; passed: number; median: number;
  totalUsd: number; costPerPass: number | null; rate: number;
};
export const studyDate="11 Dec 2026";
export const taskCount=Object.keys(plan.tasks).length;
export const processes = new Map<string,string>(processGroups.flatMap(g=>g.taskIds.map(id=>[id,g.label] as const)));
const fields="category cell finish met model passed process prompt_sha256 provider reported_usd required response_sha256 returned_model seconds started status task usage";
const usageFields="cached_input input output reasoning requests";
const natural=(n:number)=>Number.isSafeInteger(n)&&n>=0;
const hash=/^[a-f0-9]{64}$/;
const text=(v:string)=>v.replaceAll('"','""');
const csv=(v:string|number|boolean|null)=>typeof v==="string"?'"'+text(v)+'"':String(v??"");
export function aggregate104(records:StudyAttempt[]):StudyRow[]{
  const counts=new Map<string,number>();
  const byCell=new Map<string,Map<string,StudyAttempt>>();
  if(!records.length || taskCount!==104) throw Error("Empty or unexpected study plan");
  for(const a of records){
    if(!byCell.has(a.cell))byCell.set(a.cell,new Map());
    const cell=byCell.get(a.cell)!;
    if(cell.has(a.task))throw Error("Duplicate receipt "+a.cell+" / "+a.task);
    cell.set(a.task,a);
  }
  const rows=Array.from(byCell,([id,cell])=>{
    const pinned=extendedRows.find(row=>row.cell===id);
    const name=names[id as keyof typeof names];
    if(!pinned || !name || cell.size!==taskCount)throw Error("Unknown or incomplete run "+id);
    const attempts=Object.entries(plan.tasks).map(([task,spec])=>{
      const a=cell.get(task);
      if(!a || a.task!==task || a.model!==pinned.model || a.returned_model!==a.model || a.provider!==pinned.provider ||
        a.prompt_sha256!==spec.prompt_sha256 || !hash.test(a.response_sha256) ||
        a.process!==(processes.get(task)??"") || a.category!==spec.category ||
        !Number.isFinite(a.seconds) || a.seconds<=0 || !Number.isFinite(a.reported_usd) || a.reported_usd<=0 ||
        !Number.isFinite(Date.parse(a.started)) || !natural(a.required) || !a.required ||
        a.required!==(counts.get(task)??a.required) ||
        Object.keys(a).sort().join(" ")!==fields || Object.keys(a.usage).sort().join(" ")!==usageFields ||
        a.usage.requests!==1 || !a.usage.output || a.usage.output>plan.max_completion_tokens || !natural(a.usage.input) || !natural(a.usage.output) ||
        !natural(a.usage.cached_input) || a.usage.cached_input>a.usage.input ||
        (a.usage.reasoning!==null && (!natural(a.usage.reasoning) || a.usage.reasoning>a.usage.output)) ||
        !["pass","fail","cutoff","format"].includes(a.status) || a.passed!==(a.status==="pass") ||
        a.finish!==(a.status==="cutoff"?"length":"stop") ||
        (a.met===null ? (a.status!=="cutoff"&&a.status!=="format") :
          (!natural(a.met) || a.met>a.required || a.passed!==(a.met===a.required) || !["pass","fail"].includes(a.status))))
        throw Error("Inconsistent study record "+id+" / "+task);
      counts.set(task,a.required);
      return a;
    });
    if(attempts.reduce((sum,a)=>sum+a.required,0)!==597)throw Error("Incorrect check count for "+id);
    const passed=attempts.filter(a=>a.passed).length;
    const times=attempts.map(a=>a.seconds).sort((a,b)=>a-b);
    const median=(times[51]+times[52])/2;
    const totalUsd=attempts.reduce((s,a)=>s+a.reported_usd,0);
    return {id,name,open:pinned.open,model:pinned.model,provider:pinned.provider,attempts,passed,median,
      totalUsd,costPerPass:passed?totalUsd/passed:null,rate:passed/taskCount};
  }).sort((a,b)=>b.passed-a.passed || a.median-b.median);
  return rows.map(r=>({...r,rank:1+rows.filter(s=>s.passed>r.passed).length}));
}

const raw=fs.readFileSync(path.join(ROOT,"site/src/data/study104.json"),"utf8");
export const studyRows=aggregate104(JSON.parse(raw));
export const studyData=JSON.stringify({date:"2026-12-11",timezone:"America/Los_Angeles",client:"OpenRouter",
  protocol:plan.protocol,limit:plan.max_completion_tokens,reasoning:plan.reasoning,
  scorer_manifest_sha256:plan.scorer_manifest_sha256,rows:studyRows});
export const studyCsvFor=(rows:StudyRow[])=>[
  "model,model_id,provider,rank,tasks,passed_tasks,rate,total_usd,cost_per_pass_usd,median_seconds,requested_limit,task,category,process,passed,status,checks_passed,checks_required,seconds,reported_usd,input_tokens,cached_tokens,output_tokens,reasoning_tokens,started_utc,prompt_sha256,response_sha256,task_url",
  ...rows.flatMap(r=>r.attempts.map(a=>[
    r.name,r.model,r.provider,r.rank,r.attempts.length,r.passed,r.rate,Number(r.totalUsd.toFixed(12)),
    r.costPerPass,r.median,plan.max_completion_tokens,a.task,a.category,a.process,a.passed,a.status,a.met,a.required,
    a.seconds,a.reported_usd,a.usage.input,a.usage.cached_input,a.usage.output,a.usage.reasoning,a.started,
    a.prompt_sha256,a.response_sha256,SITE+"/tasks/"+a.task,
  ].map(csv).join(","))),
].join("\r\n")+"\r\n";
export const studyCsv=studyCsvFor(studyRows);
