import { expect, test } from "bun:test";
import { costPerPass, dollars, estimate } from "../src/lib/volume";
import { comparison, groups, result } from "../src/lib/model-comparison";

test("workload calculator uses full precision and withholds missing prices", () => {
  for (const {id} of groups.filter(g => g.id !== "erp")) {
    const rows = comparison(id).rows;
    expect(rows.filter(r => estimate(r.cost, 1000) !== null)).toHaveLength(2);
    for (const r of rows) expect(estimate(r.cost, 1000)).toBe(r.cost === null ? null : 1000 * r.cost);
  }
  expect(dollars(estimate(comparison("all").rows[0].cost, 1000)!)).toBe("$39.32");
  for (const n of [-10, 0, 1.5, 1_000_001, NaN, Infinity]) expect(estimate(1,n)).toBeNull();
});

test("cost per pass includes the spend on failures and requires complete pricing", () => {
  const pass = { task: "a", passed: true, wall_s: 5, cost_usd: 0.05 };
  const fail = { ...pass, passed: false, cost_usd: 0.2 };
  const row = result("Agent / Model", [pass, pass, fail], "2026-09-16", "/");
  expect(costPerPass(row)).toBeCloseTo(0.15, 10);
  expect(costPerPass({ ...row, cost: 0 })).toBe(0);
  expect(costPerPass({ ...row, passed: 0 })).toBeNull();
  expect(costPerPass(result("Agent / Model", [pass, { ...fail, cost_usd: null }], "2026-09-16", "/"))).toBeNull();
  for (const {id} of groups.filter(g => g.id !== "erp")) {
    for (const r of comparison(id).rows) {
      if (r.cost === null || !r.passed) expect(costPerPass(r)).toBeNull();
      else expect(costPerPass(r)).toBeCloseTo(r.cost / r.rate, 10);
    }
  }
});
