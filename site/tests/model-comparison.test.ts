import { expect, test } from "bun:test";
import { comparison, comparisonCsv, focusSummary, result, chartOptions, groups } from "../src/lib/model-comparison";
import { frontier, modelGraphic } from "../src/lib/model-graphic";
import { campaignArm, SITE, CATEGORIES, deskTasks, processCampaign, PROCESS_PILOT } from "../src/lib/archive-data";

test("complete campaign scores and costs remain distinct", () => {
  const {rows} = comparison("all");
  expect(rows.map(r => [r.passed, r.attempts, r.cost?.toFixed(4) ?? null])).toEqual([
    [507, 561, "0.0393"], [502, 561, null], [495, 561, null], [487, 561, null], [473, 561, "0.3906"],
  ]);
  expect(rows.map(r => r.seconds?.toFixed(1))).toEqual(["124.9","78.3","114.8","89.1","135.2"]);
  expect(frontier(rows)).toEqual([rows[0]]);
});

test("use cases partition the scored file tasks for each agent and test date", () => {
  const byGroup = CATEGORIES.map(g => comparison(g.id));
  expect(byGroup.reduce((n,g) => n + g.tasks, 0)).toBe(deskTasks().length);
  for (const r of comparison("all").rows) {
    const parts = byGroup.flatMap(g => g.rows.filter(a => a.agent === r.agent && a.model === r.model && a.date === r.date));
    expect(parts.reduce((n,a) => n + a.passed, 0)).toBe(r.passed);
    expect(parts.reduce((n,a) => n + a.attempts, 0)).toBe(r.attempts);
  }
});

test("pilot has its own denominator and costs", () => {
  const {rows, tasks} = comparison("erp");
  const pilot = processCampaign(PROCESS_PILOT);
  expect(tasks).toBe(pilot.tasks.length);
  for (const r of rows) {
    const id = Object.keys(pilot.cells).find(k => pilot.cells[k].system === r.agent + " / " + r.model)!;
    expect(r.attempts).toBe(tasks * pilot.repetitions);
    expect(r.passed).toBe(pilot.summary[id].passed);
    expect(r.cost! * r.attempts).toBeCloseTo(pilot.summary[id].estimated_cost_usd, 3);
  }
});

test("missing observations are never zero-filled or partially averaged", () => {
  const a = { task:"a", passed:true, cost_usd:1, wall_s:10 };
  const r = result("Test / Model", [a, {...a, cost_usd:null, wall_s:null}], "2026-09-28", "/");
  expect(r.cost).toBeNull();
  expect(r.seconds).toBeNull();
});

test("every model has a unique chart and only non-dominated points are connected", () => {
  const paths = new Set<string>();
  for (const group of groups) {
    const {rows, tasks, label} = comparison(group.id);
    for (const o of chartOptions(rows, group.id)) {
      expect(paths.has(o.slug)).toBeFalse();
      paths.add(o.slug);
      const svg = modelGraphic(rows, tasks, o.model, label);
      expect(svg).not.toMatch(/NaN|Infinity|undefined/);
      expect(svg.includes("polyline")).toBe(frontier(rows).length > 1);
      for (const row of rows) expect(svg).toContain(row.model);
    }
  }
});

test("each group exports the displayed rows and leaves unavailable values blank", () => {
  const pages = new Set<string>();
  for (const {id} of groups) {
    const {rows} = comparison(id);
    const [header, ...csv] = comparisonCsv(id).trim().split("\r\n");
    expect(header).toContain('"mean_estimated_usd"');
    expect(csv).toHaveLength(rows.length);
    csv.forEach((line, i) => {
      const values = line.split(",").map(cell => cell.replace(/^"|"$/g, ""));
      expect(values.slice(2)).toEqual([rows[i].model, rows[i].agent, rows[i].date,
        String(rows[i].passed), String(rows[i].attempts), String(rows[i].rate),
        String(rows[i].seconds ?? ""), String(rows[i].cost ?? ""), SITE + rows[i].href]);
    });
    for (const option of chartOptions(rows, id)) {
      expect(pages.has(option.path)).toBeFalse();
      pages.add(option.path);
      if (option.model) expect(focusSummary(rows, option.model)).toContain(option.model);
    }
  }
});

test("focused comparisons keep price and rank tied to the actual setup", () => {
  const {rows} = comparison("all");
  const deepseek = focusSummary(rows, "DeepSeek V4.1 Flash");
  expect(deepseek).toMatch(/16 Sept? 2026/);
  expect(deepseek).toContain("124.9 s");
  expect(deepseek).toContain("$0.0393");
  expect(focusSummary(rows, "GPT-6 sol")).not.toContain("$");
  expect(focusSummary(comparison("manufacturing").rows, "GPT-6 sol")).toContain("tied for #1");
});

test("published router campaigns use verified model IDs even for a reused cell name", () => {
  const declared = { adapter: "harnesses/proto-router.sh", model: "example/model", provider: "example" };
  expect(campaignArm("reference-router-example", { ...declared, adapter:"harnesses/reference-router.sh" }).system).toBe("Reference / example/model");
  expect(campaignArm("proto-glm", declared).system).toBe("Proto / example/model");
  expect(() => campaignArm("proto-router-example", {...declared, model: ""})).toThrow();
});
