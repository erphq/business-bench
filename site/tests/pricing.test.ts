import { expect, test } from "bun:test";
import { costLedger, costLink, projectCost, unitCost } from "../src/lib/measured-costs";
import { studyRows } from "../src/lib/study104";
import { study104Downloads, study104Views } from "../src/lib/study104-views";

test("each cost scope uses every charge and has matching public downloads", () => {
  const views = study104Views(studyRows);
  expect(views.find(g => g.id === "accounting")?.n).toBe(30);
  for (const view of views) {
    const costs = costLedger(view.rows);
    expect(costs).toHaveLength(7);
    if (view.id !== "all") expect(study104Downloads.find(d => d.key === view.id)?.n).toBe(view.n);
    for (const [i, row] of costs.entries()) {
      const original = view.rows.find(r => r.id === row.id)!;
      expect(original.attempts).toHaveLength(view.n);
      const sum = original.attempts.reduce((total,a)=>total + a.reported_usd,0);
      expect(row.totalUsd).toBe(sum);
      expect(row.failedUsd).toBe(original.attempts.filter(a => !a.passed).reduce((total,a)=>total + a.reported_usd,0));
      expect(row.costPerPass).toBe(row.passed ? sum / row.passed : null);
      if (i) expect(row.costPerPass ?? Infinity).toBeGreaterThanOrEqual(costs[i-1].costPerPass ?? Infinity);
    }
  }
});

test("budget uses unrounded per-pass cost, omits zero-pass cells and validates volume", () => {
  expect(projectCost(0.1393007368421,100)).toBe("$13.93");
  expect(projectCost(0.1393007368421,457)).toBe("$63.66");
  expect(projectCost(0.000825,1)).toBe("$0.00083");
  expect(unitCost(null)).toBe("—");
  expect(projectCost(null,100)).toBe("—");
  for (const bad of [0,1.5,-1,1000001,NaN]) expect(projectCost(1,bad)).toBe("—");
});

test("links keep the selected process and optional model", () => {
  expect(costLink("/pricing","all",457)).toBe("/pricing?passes=457#measured");
  expect(costLink("/cost-calculator","hr",40,"astra")).toBe("/cost-calculator?passes=40&group=hr&model=astra#measured");
});
