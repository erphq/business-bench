import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { ROOT, SITE, deskTasks } from "./data";
import { processGroups } from "./process-rankings";
import plan from "../../../studies/text104/plan.json";
import names from "../../../studies/text104/names.json";
import hashes from "../../../studies/text104/study-104-hashes.json";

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
// Publication pins for studies/text104/README.md. DeepSeek used Alibaba.
// Keep these independent from the available providers and the records being validated.
const routes = {
  astra: {model:"openai/gpt-6.3-astra", provider:"OpenAI", open:false},
  fable: {model:"anthropic/claude-fable-5.2", provider:"Anthropic", open:false},
  sonnet: {model:"anthropic/claude-sonnet-5.5", provider:"Anthropic", open:false},
  neon: {model:"google/gemini-4-neon", provider:"Google AI Studio", open:false},
  "deepseek-flash": {model:"deepseek/deepseek-v4.1-flash-1017", provider:"Alibaba", open:true},
  kimi: {model:"moonshotai/kimi-k3.1-pro", provider:"Moonshot AI", open:true},
  "qwen-35b": {model:"qwen/qwen4-35b-a3b", provider:"Alibaba", open:true},
} satisfies Record<keyof typeof names, {model:string; provider:string; open:boolean}>;
const date="2026-12-11", timezone="America/Los_Angeles";
const localDay = new Intl.DateTimeFormat("sv-SE", {timeZone:timezone, year:"numeric", month:"2-digit", day:"2-digit"});
export const studyDate = new Intl.DateTimeFormat("en-GB", {
  timeZone:timezone, day:"numeric", month:"short", year:"numeric",
}).format(new Date(date+"T12:00:00Z"));
function onStudyDay(started:string) {
  // The ledger timestamps are UTC and fall on Dec 12 for the Dec 11 Pacific study.
  if(typeof started!=="string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|\+00:00)$/.test(started)) return false;
  const time = new Date(started);
  return Number.isFinite(time.getTime()) && time.toISOString().slice(0,19)===started.slice(0,19)
    && localDay.format(time)===date;
}
export const taskCount=Object.keys(plan.tasks).length;
export const processes = new Map<string,string>(processGroups.flatMap(g=>g.taskIds.map(id=>[id,g.label] as const)));
const requiredChecks = new Map(deskTasks().map(t => [t.id,t.checks.filter(c=>c.required).length]));
const fields="category cell finish met model passed process prompt_sha256 provider reported_usd required response_sha256 returned_model seconds started status task usage";
const usageFields="cached_input input output reasoning requests";
const natural=(n:number)=>Number.isSafeInteger(n)&&n>=0;
const hash=/^[a-f0-9]{64}$/;
const text=(v:string)=>v.replaceAll('"','""');
const csv=(v:string|number|boolean|null)=>typeof v==="string"?'"'+text(v)+'"':String(v??"");
export function aggregate104(records:StudyAttempt[]):StudyRow[]{
  const byCell=new Map<string,Map<string,StudyAttempt>>();
  if(taskCount!==104 || plan.cells.length!==7 || new Set(plan.cells).size!==7 ||
    plan.cells.some(id=>!Object.hasOwn(routes,id)) || plan.attempts!==taskCount*plan.cells.length ||
    records.length!==plan.attempts || plan.max_completion_tokens!==32768 || plan.reasoning!=="medium")
    throw Error("Expected the complete seven-model study");
  for(const a of records){
    if(!plan.cells.includes(a.cell))throw Error("Unexpected model "+a.cell);
    if(!byCell.has(a.cell))byCell.set(a.cell,new Map());
    const cell=byCell.get(a.cell)!;
    if(cell.has(a.task))throw Error("Duplicate receipt "+a.cell+" / "+a.task);
    cell.set(a.task,a);
  }
  const rows=plan.cells.map(id=>{
    const cell=byCell.get(id);
    const pinned=routes[id as keyof typeof routes];
    const name=names[id as keyof typeof names];
    if(!cell || !name || cell.size!==taskCount)throw Error("Unknown or incomplete run "+id);
    const attempts=Object.entries(plan.tasks).map(([task,spec])=>{
      const a=cell.get(task);
      if(!a || a.task!==task || a.model!==pinned.model || a.returned_model!==a.model || a.provider!==pinned.provider ||
        a.prompt_sha256!==spec.prompt_sha256 || !hash.test(a.response_sha256) ||
        a.process!==(processes.get(task)??"") || a.category!==spec.category ||
        !Number.isFinite(a.seconds) || a.seconds<=0 || a.seconds>1200 || !Number.isFinite(a.reported_usd) || a.reported_usd<=0 ||
        !onStudyDay(a.started) || a.required!==requiredChecks.get(task) || !a.required ||
        Object.keys(a).sort().join(" ")!==fields || Object.keys(a.usage).sort().join(" ")!==usageFields ||
        a.usage.requests!==1 || !a.usage.output || a.usage.output>plan.max_completion_tokens || !natural(a.usage.input) || !natural(a.usage.output) ||
        !natural(a.usage.cached_input) || a.usage.cached_input>a.usage.input ||
        (a.usage.reasoning!==null && (!natural(a.usage.reasoning) || a.usage.reasoning>a.usage.output)) ||
        !["pass","fail","cutoff","format"].includes(a.status) || a.passed!==(a.status==="pass") ||
        a.finish!==(a.status==="cutoff"?"length":"stop") ||
        (a.met===null ? (a.status!=="cutoff"&&a.status!=="format") :
          (!natural(a.met) || a.met>a.required || a.passed!==(a.met===a.required) || !["pass","fail"].includes(a.status))))
        throw Error("Inconsistent study record "+id+" / "+task);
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
if(createHash("sha256").update(raw).digest("hex")!==hashes["study104.json"])
  throw Error("Published study receipts differ from the pinned SHA-256 manifest");
export const studyRows=aggregate104(JSON.parse(raw));
export const studyData=JSON.stringify({date,timezone,client:"OpenRouter",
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
