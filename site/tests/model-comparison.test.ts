import { expect, test } from "bun:test";
import { comparison, result, chartOptions, groups } from "../src/lib/model-comparison";
import { frontier, modelGraphic } from "../src/lib/model-graphic";
import { CATEGORIES, deskTasks, processCampaign, PROCESS_PILOT } from "../src/lib/data";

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
