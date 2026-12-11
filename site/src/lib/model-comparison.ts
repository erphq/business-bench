import { ARMS, CATEGORIES, PROCESS_PILOT, RELEASE, attempts, deskCampaign, deskCampaignLabels, deskTasks, processCampaign, provenance, type Attempt } from "./data";

export const groups = [
  { id: "all", label: "All file tasks" },
  ...CATEGORIES,
  { id: "erp", label: "ERP pilot" },
];
export const groupHref = (id: string) => id === "all" ? "/" : "/compare/" + id;

type Observation = Pick<Attempt, "passed" | "wall_s" | "cost_usd" | "task">;

export function result(system: string, entries: Observation[], date: string, href: string) {
  const [agent, model = system] = system.split(" / ");
  const times = entries.map(a => a.wall_s).filter((t): t is number => t !== null).sort((a,b) => a-b);
  const n = entries.length, passed = entries.filter(a => a.passed).length;
  if (!n) throw new Error("Empty comparison for " + system);
  const seconds = times.length === n ? (times[Math.floor((n-1)/2)] + times[Math.floor(n/2)]) / 2 : null;
  const cost = entries.every(a => a.cost_usd !== null && Number.isFinite(a.cost_usd) && a.cost_usd >= 0)
    ? entries.reduce((sum, a) => sum + a.cost_usd!, 0) / n : null;
  return { agent, model, date, href, passed, attempts: n, rate: passed / n, seconds, cost };
}
export type Row = ReturnType<typeof result>;

// The ERP pilot uses state checks and a separate task set. Never pool it with files.
export function comparison(group: string) {
  if (group === "erp") {
    const c = processCampaign(PROCESS_PILOT);
    const rows = Object.entries(c.cells).map(([id, cell]) =>
      result(cell.system, c.attempts.filter(a => a.harness === id), c.label.slice(-10), "/process#campaign"));
    return { rows, tasks: c.tasks.length, label: "ERP pilot (provisional)", href: "/process#campaign" };
  }
  const tasks = deskTasks().filter(t => group === "all" || t.category === group);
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
    href: "/tasks#" + (group === "all" ? "desk" : group) };
}

export const percent = (rate: number) => (rate * 100).toFixed(1) + "%";
export const dateLabel = (date: string) => new Date(date).toLocaleDateString("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});
export function chartOptions(rows: Row[], group: string) {
  return ["", ...new Set(rows.map(r => r.model))].map(model => ({
    name: model || "All models", model,
    slug: (group === "all" ? "" : group + "-") + (model ? model.toLowerCase().replace(/[^a-z0-9]+/g, "-") : "all"),
  }));
}
