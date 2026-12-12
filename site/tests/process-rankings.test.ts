import { expect, test } from "bun:test";
import { ARMS, DESK_CAMPAIGN, RELEASE, REPS, deskCampaign, deskTasks, matrix } from "../src/lib/archive-data";
import { comparison, groups } from "../src/lib/model-comparison";
import { processGroup, processGroups } from "../src/lib/process-rankings";

test("business functions use explicit, disjoint subsets of released file tasks", () => {
  const ids = new Set(deskTasks().map(t => t.id));
  const assigned = processGroups.flatMap(g => g.taskIds);
  expect(new Set(assigned).size).toBe(assigned.length);
  expect(assigned.every(id => ids.has(id))).toBeTrue();
  expect(assigned.length).toBeLessThan(ids.size);
  expect(processGroups.map(g => g.id)).toEqual([
    "accounting", "procurement", "inventory", "manufacturing", "sales", "hr", "finance",
  ]);
  expect(processGroup("sales")!.taskIds).toContain("purchase-orders-pdf");
  expect(processGroup("procurement")!.taskIds).toContain("packing-slips-vs-po");
  expect(processGroup("accounting")!.taskIds).toContain("supplier-invoices-to-csv");
  expect(processGroup("manufacturing")!.taskIds).toEqual(["bom-cost-rollup", "production-yield"]);
  expect(processGroup("erp")).toBeUndefined();
});

test("every function counts the same published tasks per setup, preserving dates and missing costs", () => {
  const c = deskCampaign(DESK_CAMPAIGN);
  const sources = [
    { arms: ARMS, records: matrix(), repetitions: REPS, date: RELEASE.date, href: "/results" },
    { arms: c.arms, records: c.matrix, repetitions: c.repetitions, date: c.window[0].slice(0, 10), href: "/results/" + c.label },
  ];
  for (const group of processGroups) {
    expect(groups.filter(g => g.id === group.id)).toHaveLength(1);
    const { rows, tasks } = comparison(group.id);
    expect(tasks).toBe(group.taskIds.length);
    expect(rows.map(r => r.rate)).toEqual(rows.map(r => r.rate).sort((a, b) => b - a));
    for (const source of sources) for (const arm of source.arms) {
      const entries = group.taskIds.flatMap(id => source.records[id][arm.id]);
      const row = rows.find(r => r.href === source.href && r.agent + " / " + r.model === arm.system)!;
      expect(row.date).toBe(source.date);
      expect(row.attempts).toBe(tasks * source.repetitions);
      expect(row.passed).toBe(entries.filter(a => a.passed).length);
      expect(row.rate).toBe(row.passed / entries.length);
      const times = entries.map(a => a.wall_s!).sort((a, b) => a - b);
      const mid = Math.floor(times.length / 2);
      expect(row.seconds).toBe(times.length % 2 ? times[mid] : (times[mid - 1] + times[mid]) / 2);
      if (entries.some(a => a.cost_usd == null)) expect(row.cost).toBeNull();
      else expect(row.cost! * entries.length).toBeCloseTo(entries.reduce((sum, a) => sum + a.cost_usd!, 0), 8);
    }
  }
});
