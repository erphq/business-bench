import ledger from "../data/direct-pilot.json";
import { deskTasks, SITE } from "./data";
import { processGroups } from "./process-rankings";
import { dateLabel } from "./model-comparison";

const names:Record<string,string> = {
  "gpt-6.3-astra":"GPT-6.3 Astra",
  "gpt-6.2-sol":"GPT-6.2 Sol",
  "gpt-6-luna":"GPT-6 Luna",
};
export const pilotDate = dateLabel(ledger.attempts.map(r=>r.started).sort()[0].slice(0,10));
export const pilotTasks = [...new Set(ledger.attempts.map(r=>r.task))].map(id=>{
  const task = deskTasks().find(t=>t.id===id)!;
  const process = processGroups.find(g=>g.taskIds.includes(id))!;
  return {id, title:task.title, group:process.id, label:process.label};
}).sort((a,b)=>a.label.localeCompare(b.label)||a.title.localeCompare(b.title));
export const singlePilot = ledger;

type Attempt = typeof ledger.attempts[number];
export function summarize(attempts:Attempt[]) {
  const models = Object.keys(names);
  if (!pilotTasks.length || attempts.length!==models.length*pilotTasks.length) throw Error("Incomplete pilot");
  const rows = models.map(model=>{
    const cells = pilotTasks.map(t=>{
      const matches = attempts.filter(r=>r.task===t.id && r.model===model);
      const row = matches[0];
      if(matches.length!==1 || !Number.isFinite(row.seconds) || row.seconds<=0 ||
         !Number.isSafeInteger(row.met) || !Number.isSafeInteger(row.required) ||
         row.required<1 || row.met<0 || row.met>row.required || row.passed!==(row.met===row.required))
        throw Error("Invalid pilot observation: "+model+" / "+t.id);
      return row;
    });
    const times = cells.map(r=>r.seconds).sort((a,b)=>a-b);
    const median = (times[Math.floor((times.length-1)/2)] + times[Math.floor(times.length/2)])/2;
    const passed = cells.filter(r=>r.passed).length;
    return {name:names[model],model,passed,rate:passed/cells.length,median,cells};
  }).sort((a,b)=>b.passed-a.passed);
  return rows.map(r=>({...r,rank:1+rows.filter(o=>o.passed>r.passed).length}));
}
export const pilotRows = summarize(ledger.attempts);
export const directCsv = [
  ["requested_model","rank","tasks_completed","tasks_attempted","business_process","task","passed","mandatory_checks_passed","mandatory_checks","elapsed_seconds","input_tokens","cached_input_tokens","output_tokens","cost_usd","started_utc","task_source"],
  ...pilotRows.flatMap(r=>r.cells.map((cell,i)=>[r.model,r.rank,r.passed,r.cells.length,pilotTasks[i].label,cell.task,cell.passed,cell.met,cell.required,cell.seconds,cell.usage.input_tokens,cell.usage.cached_input_tokens,cell.usage.output_tokens,"",cell.started,SITE+"/tasks/"+cell.task])),
].map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
