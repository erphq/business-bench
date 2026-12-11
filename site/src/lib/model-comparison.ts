import { processGroup, processGroups } from "./process-rankings";
import { SITE, ARMS, CATEGORIES, PROCESS_PILOT, RELEASE, attempts, deskCampaign, deskCampaignLabels, deskTasks, processCampaign, provenance, type Attempt } from "./data";

export const groups = [
  { id: "all", label: "All file tasks" },
  ...processGroups,
  ...CATEGORIES,
  { id: "erp", label: "ERP pilot" },
];
export const groupHref = (id: string) => id === "all" ? "/" : "/compare/" + id;

type Observation = Pick<Attempt, "passed" | "wall_s" | "cost_usd" | "task">;

export function result(system: string, entries: Observation[], date: string, href: string) {
  const [agent, model = system] = system.split(" / ");
  const times = entries.map(a => a.wall_s).filter((t): t is number => t !== null && Number.isFinite(t) && t >= 0).sort((a,b) => a-b);
  const n = entries.length, passed = entries.filter(a => a.passed).length;
  if (!n) throw new Error("Empty comparison for " + system);
  const seconds = times.length === n ? (times[Math.floor((n-1)/2)] + times[Math.floor(n/2)]) / 2 : null;
  const cost = entries.every(a => a.cost_usd !== null && Number.isFinite(a.cost_usd) && a.cost_usd >= 0)
    ? entries.reduce((sum, a) => sum + a.cost_usd!, 0) / n : null;
  return { agent, model, date, href, passed, attempts: n, rate: passed / n, seconds, cost };
}
export type Row = ReturnType<typeof result>;

export function fileTasks(group: string) {
  const process = processGroup(group);
  return deskTasks().filter(t => process ? process.taskIds.includes(t.id) : group === "all" || t.category === group);
}

// The ERP pilot uses state checks and a separate task set. Never pool it with files.
export function comparison(group: string) {
  if (group === "erp") {
    const c = processCampaign(PROCESS_PILOT);
    const rows = Object.entries(c.cells).map(([id, cell]) =>
      result(cell.system, c.attempts.filter(a => a.harness === id), c.label.slice(-10), "/process#campaign"));
    rows.sort((a, b) => b.rate - a.rate);
    return { rows, tasks: c.tasks.length, label: "ERP pilot (provisional)", href: "/process#campaign" };
  }
  const tasks = fileTasks(group);
  const ids = new Set(tasks.map(t => t.id));
  const subset = (ledger: Attempt[], id: string) => ledger.filter(a => a.harness === id && ids.has(a.task));
  const rows = ARMS.map(a => result(a.system, subset(attempts(), a.id), RELEASE.date, "/results"));
  const release = provenance();
  for (const label of deskCampaignLabels()) {
    const c = deskCampaign(label);
    if (c.provenance.scorer_manifest_sha256 !== release.scorer_manifest_sha256 ||
        !deskTasks().every(t => c.arms.every(a => c.matrix[t.id]?.[a.id]?.length === c.repetitions))) continue;
    for (const a of c.arms)
      rows.push(result(a.system, subset(c.attempts, a.id), c.window[0].slice(0, 10), "/results/" + label));
  }
  rows.sort((a, b) => b.rate - a.rate);
  return { rows, tasks: tasks.length, label: groups.find(g => g.id === group)!.label,
    href: group === "all" ? "/tasks#desk" : "#included-tasks" };
}

export const percent = (rate: number) => (rate * 100).toFixed(1) + "%";
export const dateLabel = (date: string) => new Date(date).toLocaleDateString("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});
export const modelSlug = (model: string) => model.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export function comparisonPath(group: string, model: string) {
  return model ? `/compare/${group}/${modelSlug(model)}` : groupHref(group);
}

export function chartOptions(rows: Row[], group: string) {
  return ["", ...new Set(rows.map(r => r.model))].map(model => ({
    name: model || "All models", model,
    path: comparisonPath(group, model),
    slug: (group === "all" ? "" : group + "-") + (model ? modelSlug(model) : "all"),
  }));
}

export function focusSummary(rows: Row[], model: string) {
  const matches = rows.filter(r => r.model === model);
  if (!matches.length) return "";
  const best = matches[0];
  const leaders = rows.filter(r => r.rate === best.rate).length;
  const rank = 1 + rows.filter(r => r.rate > best.rate).length;
  const place = (leaders > 1 ? "tied for #" : "ranked #") + rank;
  const price = best.cost === null ? "No cost estimate was published for this setup." : `Mean cost was $${best.cost.toFixed(4)} per attempt.`;
  return `${best.model} with ${best.agent} ${place} by pass rate (${percent(best.rate)}, ${dateLabel(best.date)}).` +
    (best.seconds === null ? "" : ` Median time was ${best.seconds.toFixed(1)} s.`) + " " + price;
}

// Keep each model's color stable as the order changes between charts and processes.
export function modelColor(name: string) {
  if (name.startsWith("DeepSeek")) return "#3166e5";
  if (name === "GPT-6 sol") return "#087f73";
  if (name === "GPT-5.6 sol") return "#8853c6";
  const palette = ["#b44d29", "#435068", "#a6366d", "#006e9e"];
  return palette[Array.from(name).reduce((sum, c) => sum + c.charCodeAt(0), 0) % palette.length];
}

export function comparisonCsv(group: string) {
  const { rows, tasks, label } = comparison(group);
  const header = ["group", "tasks", "model", "agent", "campaign_date", "passed", "attempts", "pass_rate", "median_seconds", "mean_estimated_usd", "source"];
  const data = rows.map(r => [label, tasks, r.model, r.agent, r.date, r.passed, r.attempts, r.rate, r.seconds, r.cost, SITE + r.href]);
  return [header, ...data].map(row => row.map(x => x === null ? "" : '"' + String(x).replaceAll('"', '""') + '"').join(",")).join("\r\n") + "\r\n";
}
