import { DESK_CAMPAIGN, deskCampaign, SITE } from "./archive-data";
import { processGroups } from "./process-rankings";
import { rates, checked, type Rate } from "./pricing";

const campaign = deskCampaign(DESK_CAMPAIGN);
const ids = new Set(processGroups.flatMap(g => g.taskIds));
// A price index holds the historical usage constant. Never assign these estimates to a ledger.
function usage(id:string, label:string, tasks:string[]) {
  const samples = tasks.flatMap(t => campaign.arms.flatMap(a => {
    const observations = campaign.matrix[t][a.id];
    if (observations.length !== campaign.repetitions) throw Error("Incomplete task " + t);
    return observations;
  }));
  let input = 0, cached = 0, output = 0;
  for (const row of samples) {
    const u = row.usage;
    if (![u.input, u.cached_input, u.output].every(n => Number.isSafeInteger(n) && n >= 0) || u.cached_input > u.input)
      throw Error("Missing or invalid token counts in " + row.task);
    input += u.input - u.cached_input;
    cached += u.cached_input;
    output += u.output;
  }
  return {id,label,tasks:tasks.length,n:samples.length,input,cached,output};
}
export const basket = usage("all","All processes",[...ids]);
export const processes = processGroups.map(g => usage(g.id,g.label,g.taskIds));
export const workloads = [basket, ...processes];

export function processCost(r: Rate, g: typeof basket, count=100) {
  return count * (r.input*g.input + r.cached*g.cached + r.output*g.output) / (g.n * 1e6);
}
export const processRates = [...rates].sort((a,b) => processCost(b,basket)-processCost(a,basket));
export const processAlt = "Estimated token cost per 100 attempts on seven Business Bench processes, holding usage fixed across models";
export const processCsv = () => [
  ["model","route","business_process","tasks","historical_attempts","uncached_input_tokens","cache_read_tokens","output_tokens","uncached_input_usd_per_million","cache_read_usd_per_million","output_usd_per_million","estimated_token_usd_per_100_attempts","estimated_no_cache_usd_per_100_attempts","off_peak","included_discount_fraction","rate_date","rate_source","usage_source"],
  ...processRates.flatMap(r => workloads.map(g => [r.name,r.route,g.label,g.tasks,g.n,g.input,g.cached,g.output,r.input,r.cached,r.output,processCost(r,g),processCost({...r,cached:r.input},g),r.offPeak,r.discount,checked,r.source,SITE+"/results/"+DESK_CAMPAIGN])),
].map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
