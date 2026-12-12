import fs from "node:fs";
import path from "node:path";
import { ROOT, SITE } from "./data";
import { pilotTasks, singlePilot } from "./direct-pilot";
import { dateLabel } from "./model-comparison";
import { rates } from "./pricing";
import catalog from "../../../bench/desk_models.json";
import example from "../data/frontier/astra.json";

type Observation = Omit<typeof example.attempts[number], "met"|"finish"|"usage"> & {usage:Omit<typeof example.attempts[number]["usage"], "reasoning">&{reasoning:number|null}; met:number|null; finish:"stop"|"length"};
export type Receipt = Omit<typeof example, "attempts"|"prompts"> & { max_tokens?:number; attempts:Observation[]; prompts: Record<string,string> };

const pinned = catalog.filter(r=>r.cell!=="sol");
function readLedgers(group:"frontier"|"extended"):Receipt[]{
  const dir = path.join(ROOT,"site/src/data",group);
  if(group==="extended" && !fs.existsSync(dir)) return [];
  return fs.readdirSync(dir).filter(n=>n.endsWith(".json")).sort().map(file=>{
    const ledger = JSON.parse(fs.readFileSync(path.join(dir,file),"utf8"));
    if (file!==ledger.cells[0]+".json") throw Error("Receipt filename mismatch");
    return ledger;
  });
}
export const money = (value:number|null) => value===null ? "—" : !value ? "$0" : value<0.00001 ? "<$0.00001" : "$"+value.toFixed(value<0.01 ? 5 : value<1 ? 4 : 2);

export const frontierLedgers = readLedgers("frontier");
export const extendedLedgers = readLedgers("extended");

export function summarizeFrontier(ledgers:Receipt[],limit=8192) {
  const seen = new Set<string>();
  const rows = ledgers.map(ledger=>{
    const cell = ledger.cells[0];
    const route = pinned.find(m=>m.cell===cell);
    const rate = rates.find(r=>r.model===route?.model);
    if ((ledger.max_tokens??8192)!==limit || !route || !rate || seen.has(cell) || ledger.schema!=="direct-routes-v1" || ledger.client!=="OpenRouter" ||
        ledger.cells.length!==1 || ledger.scorer_manifest_sha256!==singlePilot.scorer_manifest_sha256 ||
        ledger.attempts.length!==pilotTasks.length || Object.keys(ledger.prompts).length!==pilotTasks.length)
      throw Error("Invalid frontier run "+cell);
    seen.add(cell);
    const cells = pilotTasks.map(({id})=>{
      const matches=ledger.attempts.filter(x=>x.task===id);
      const row=matches[0];
      const control=singlePilot.attempts.find(r=>r.task===id)!;
      if (matches.length!==1 || ledger.prompts[id]!==control.prompt_sha256 ||
          row.model!==route.model || !row.provider || row.provider!==ledger.attempts[0].provider ||
          !Number.isFinite(row.reported_usd) || row.reported_usd<0 || !Number.isFinite(row.seconds) || row.seconds<=0 ||
          row.required!==control.required || row.usage.requests!==1 ||
          !(row.finish==="length" ? row.passed===false && row.met===null :
            row.finish==="stop" && row.met!==null && Number.isSafeInteger(row.met) && row.met>=0 && row.met<=row.required && row.passed===(row.met===row.required)))
        throw Error("Invalid task result "+cell+" / "+id);
      return row;
    });
    const passed=cells.filter(r=>r.passed).length;
    const seconds=cells.map(c=>c.seconds).sort((a,b)=>a-b);
    const totalUsd=cells.reduce((n,c)=>n+c.reported_usd,0);
    return {model:route.model, name:rate.name, cell, cells, provider:cells[0].provider, open:route.open_weight,
      passed, rate:passed/cells.length, median:(seconds[3]+seconds[4])/2, totalUsd,
      costPerPass:passed ? totalUsd/passed : null, cutoff:cells.filter(c=>c.finish==="length").length};
  }).sort((a,b)=>b.passed-a.passed || pinned.findIndex(c=>c.cell===a.cell)-pinned.findIndex(c=>c.cell===b.cell));
  return rows.map(row=>({...row,rank:1+rows.filter(r=>r.passed>row.passed).length}));
}
export const frontierRows = summarizeFrontier(frontierLedgers);
export const frontierAttempts = frontierRows.flatMap(r=>r.cells);
export const frontierDate = dateLabel(frontierAttempts.map(r=>r.started).sort()[0].slice(0,10));
export const awaiting = pinned.filter(r=>!frontierRows.some(v=>v.cell===r.cell)).map(m=>rates.find(r=>r.model===m.model)!.name);
export const extendedRows = summarizeFrontier(extendedLedgers,32768);
function csv(rows:typeof frontierRows,limit:number) { return [
  ["model","model_id","provider","max_tokens_requested","rank","completed","attempts","total_usd","cost_per_pass_usd","median_seconds","business_process","task","passed","finish","checks_passed","checks_required","seconds","reported_usd","input_tokens","cached_tokens","output_tokens","reasoning_tokens","started_utc","task_source"],
  ...rows.flatMap(r=>r.cells.map(c=>[r.name,r.model,r.provider,limit,r.rank,r.passed,r.cells.length,r.totalUsd.toFixed(10),r.costPerPass?.toFixed(10)??"",r.median.toFixed(4),pilotTasks.find(t=>t.id===c.task)!.label,c.task,c.passed,c.finish,c.met??"",c.required,c.seconds,c.reported_usd,c.usage.input,c.usage.cached_input,c.usage.output,c.usage.reasoning??"",c.started,SITE+"/tasks/"+c.task])),
].map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
}
export const frontierCsv=csv(frontierRows,8192);
export const extendedCsv=csv(extendedRows,32768);

const scopes = [["all","All tasks"], ...Array.from(new Map(pilotTasks.map(t=>[t.group,t.label])).entries())];
function viewsFor(models:typeof frontierRows) {
  return scopes.map(([id,label])=>{
    const rows=models.map(row=>{
      const cells=row.cells.filter((_,i)=>id==="all"||pilotTasks[i].group===id);
      const passed=cells.filter(c=>c.passed).length;
      const times=cells.map(c=>c.seconds).sort((a,b)=>a-b);
      const median=(times[Math.floor((times.length-1)/2)]+times[Math.floor(times.length/2)])/2;
      const totalUsd=cells.reduce((n,c)=>n+c.reported_usd,0);
      return {...row, cells, totalUsd, median, passed, costPerPass:passed ? totalUsd/passed:null,
        rate:passed/cells.length, cutoff:cells.filter(c=>c.finish==="length").length};
    }).sort((a,b)=>b.passed-a.passed || pinned.findIndex(c=>c.cell===a.cell)-pinned.findIndex(c=>c.cell===b.cell));
    return {id,label, rows:rows.map(r=>({...r,rank:1+rows.filter(other=>other.passed>r.passed).length}))};
  });
}
export const processViews = viewsFor(frontierRows);
export const extendedViews = viewsFor(extendedRows);

export const originalStudy = {
  rows:frontierRows, views:processViews, limit:8192, asset:"frontier",
  path:"/completion/8192", prefix:"api-", filterPrefix:"",
};
export const latestStudy = {
  rows:extendedRows, views:extendedViews, limit:32768, asset:"extended",
  path:"/completion", prefix:"extended-", filterPrefix:"extended-",
};
function prepareStudies({views,limit,filterPrefix}:typeof originalStudy) {
  return views.flatMap(({id,label,rows})=>
    (id==="all"?[true]:[false,true]).map(open=>({
      key:filterPrefix+id+(open?"-open":""), limit, label:label+(open?" · Open weights":""),
      rows:rows.filter(r=>!open||r.open),
    })));
}
export const filteredStudies = prepareStudies(originalStudy);
export const extendedStudies = prepareStudies(latestStudy);
export const allStudies = [...filteredStudies,...extendedStudies];
export const processCsv = (rows:typeof frontierRows,limit=8192)=>csv(rows,limit);
