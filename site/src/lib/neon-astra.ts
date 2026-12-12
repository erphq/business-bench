import { SITE } from "./data";
import { studyRows, taskCount, type StudyRow, type StudyAttempt } from "./study104";

export const slug = "gemini-4-neon-vs-gpt-6-3-astra";
export const neonAstraPath = "/vs/" + slug;
export const assets = "/matchups/" + slug;
export const neon = studyRows.find(r => r.id === "neon")!;
export const astra = studyRows.find(r => r.id === "astra")!;
export const matchup = neon.name + " vs " + astra.name;
export const question = "What did four extra successful tasks cost?";
export const usd = (value: number, places = 2) => "$" + value.toFixed(places);
export const cents = (value: number) => (value * 100).toFixed(2) + "¢";

// Both sets of receipts are exact to the microdollar. Add them before rounding.
const micros = (a: StudyAttempt) => {
  const n = Math.round(1e6 * a.reported_usd);
  if (!Number.isSafeInteger(n) || n / 1e6 !== a.reported_usd) throw Error("Unexpected charge precision");
  return n;
};
export function compareRuns(left:StudyRow, right:StudyRow) {
  const rhs = new Map(right.attempts.map(a => [a.task, a]));
  const pairs = left.attempts.map(a => {
    const b = rhs.get(a.task);
    if (!b || a.prompt_sha256 !== b.prompt_sha256 || a.required !== b.required)
      throw Error("Unmatched tasks in comparison");
    rhs.delete(a.task);
    const group = a.passed ? (b.passed ? "both" : "neon") : (b.passed ? "astra" : "neither");
    return { task:a.task, a, b, group, delta:micros(a)-micros(b) };
  });
  if (rhs.size || pairs.length !== taskCount || right.attempts.length !== taskCount)
    throw Error("Incomplete comparison");
  const sum = (rows: typeof pairs) => rows.reduce((s,p) => s+p.delta,0);
  const total = sum(pairs);
  const counts = {both:"Both passed",neon:"Only Neon",astra:"Only Astra",neither:"Neither passed"};
  const groups = (Object.keys(counts) as (keyof typeof counts)[]).map(id => {
    const rows = pairs.filter(r => r.group===id);
    return { id, label:counts[id], rows, count:rows.length,
      left:rows.reduce((v,r)=>v+micros(r.a),0)/1e6, right:rows.reduce((v,r)=>v+micros(r.b),0)/1e6,
      difference:sum(rows)/1e6, fraction:sum(rows)/total };
  });
  const [both,neonOnly,astraOnly,neither] = groups;
  const extra = neonOnly.count - astraOnly.count;
  if (extra !== 4 || extra !== left.passed-right.passed || total <= 0)
    throw Error("Study changed. Revisit the published headline and cost analysis.");
  return {pairs, groups, both, neonOnly, astraOnly, neither, extra,
    premium:total/1e6, perExtra:total/(1e6*extra),
    faster:pairs.filter(r=>r.b.seconds<r.a.seconds).length,
    cheaper:pairs.filter(r=>r.delta>0).length};
}
export const result=compareRuns(neon,astra);
export const description = `Gemini 4 Neon passed ${neon.passed} of ${taskCount} business tasks. GPT-6.3 Astra passed ${astra.passed}. See where the extra ${usd(result.premium)} went and which tasks each model missed.`;
export const colour = {neon:"#155bce",astra:"#643bbb",both:"#52667f",neither:"#adb9ca"};
export function pairedCsv() {
  const fields = ["model","status","checks_met","required","seconds","reported_usd","response_sha256"];
  const cols = ["task","category","process","outcome","prompt_sha256", ...["neon","astra"].flatMap(id=>fields.map(f=>id+"_"+f)), "neon_minus_astra_usd","evidence"];
  const values = (a:StudyAttempt) => [a.model,a.status,a.met??"",a.required,a.seconds,a.reported_usd.toFixed(6),a.response_sha256];
  return [cols,...result.pairs.map(({task,a,b,group,delta})=>[
    task,a.category,a.process,group,a.prompt_sha256,...values(a),...values(b),(delta/1e6).toFixed(6),SITE+"/tasks/"+task+"#study-104"
  ])].map(r=>r.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
}
