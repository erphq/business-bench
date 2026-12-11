import { CATEGORIES, SITE } from "./data";
import { comparison, dateLabel, modelSlug, percent, type Row } from "./model-comparison";
import { processGroups } from "./process-rankings";

// Explicit display order keeps URLs stable when a new leader is published.
const published = [...new Set(comparison("all").rows.map(row => row.model))];
const original = ["GPT-6 sol", "GPT-5.6 sol", "DeepSeek V4.1 Flash"];
const models = [...original.filter(m=>published.includes(m)), ...published.filter(m=>!original.includes(m)).sort()];
export const matchups = models.flatMap((left, index) => models.slice(index + 1).map(right => ({
  left, right, slug: modelSlug(left) + "-vs-" + modelSlug(right),
})));
export type Matchup = typeof matchups[number];

export function matchupData(pair: Matchup) {
  // Keep the same columns across subsets. Comparing the highest row in each
  // group would silently switch agents or campaign dates as the scores change.
  const snapshot = (id: string) => {
    const { rows, tasks, label } = comparison(id);
    const sides = [pair.left, pair.right].map(model => rows.filter(r => r.model === model)
      .sort((a, b) => a.agent.localeCompare(b.agent) || a.date.localeCompare(b.date)));
    if (sides.some(side => !side.length)) throw new Error("Missing model in " + pair.slug + " / " + id);
    return { id, label, tasks, sides };
  };
  const overall = snapshot("all");
  const sections = [
    { heading: "Business function", entries: processGroups.map(g => snapshot(g.id)) },
    { heading: "Task type", entries: CATEGORIES.map(g => snapshot(g.id)) },
  ];

  // Choose the closest comparable pair independently of any score. Prefer a
  // common agent, then a common date. The full setup table is always visible.
  const [left, right] = overall.sides;
  const similarity = ([a,b]: Row[]) => 2 * Number(a.agent === b.agent) + Number(a.date === b.date);
  const [a, b] = left.flatMap(l => right.map(r => [l, r])).sort((x, y) => similarity(y) - similarity(x))[0];
  const context = a.agent !== b.agent
    ? `with different agents on ${dateLabel(a.date)}`
    : a.date === b.date ? `with ${a.agent} on ${dateLabel(a.date)}` : `in separate ${a.agent} campaigns`;
  const summary = `${a.model} passed ${percent(a.rate)} of attempts and ${b.model} passed ${percent(b.rate)} ${context}.`;
  // Task types partition the workload, so the largest difference in counts
  // identifies the category contributing most to the observed overall gap.
  const differences = sections[1].entries.map(group => {
    const l = group.sides[0][left.indexOf(a)], r = group.sides[1][right.indexOf(b)];
    return { label: group.label, l, r, gap: Math.abs(l.passed - r.passed) };
  });
  const { label, l, r, gap } = differences.sort((x,y) => y.gap - x.gap)[0];
  const insight = gap && l.attempts === r.attempts
    ? `${summary} The largest gap in pass counts was in ${label.toLowerCase()}, with ${l.passed} vs ${r.passed} passes out of ${l.attempts} attempts each.`
    : summary;
  const caveat = a.agent !== b.agent ? `The two ${dateLabel(a.date)} setups used different agents.`
    : a.date !== b.date ? `The two ${a.agent} runs used different versions on different dates.`
    : `The ${dateLabel(a.date)} runs with ${a.agent} used different provider routes.`;
  return { overall, sections, insight, caveat };
}

export function matchupCsv(pair: Matchup) {
  const { overall, sections } = matchupData(pair);
  const header = ["group","tasks","model","agent","campaign_date","passed","attempts","pass_rate","median_seconds","mean_estimated_usd","source"];
  const rows = [overall, ...sections.flatMap(s => s.entries)].flatMap(group => group.sides.flat().map(r => [
    group.label, group.tasks, r.model, r.agent, r.date, r.passed, r.attempts, r.rate, r.seconds, r.cost, SITE + r.href,
  ]));
  return [header, ...rows].map(row => row.map(v => v === null ? "" : '"' + String(v).replaceAll('"', '""') + '"').join(",")).join("\r\n") + "\r\n";
}
