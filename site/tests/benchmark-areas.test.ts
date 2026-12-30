import { expect, test } from "bun:test";
import { areas, areaResults, names, rankedAreas } from "../src/lib/benchmark-areas";
import { studyRows } from "../src/lib/study104";

test("every published area has a page and only comparable areas get summary ranks", () => {
  expect(areas.map(g => g.id).sort()).toEqual(Object.keys(names).sort());
  expect(areas).toHaveLength(14);
  expect(areas.filter(g => areaResults(g.id).n < 2).map(g => g.id).sort())
    .toEqual(["extraction", "finance", "manufacturing", "reports"]);
  expect(rankedAreas).toHaveLength(10);
});

test("the overview breaks accuracy ties by cost and filters value and speed at 80%", () => {
  for (const area of rankedAreas) {
    const { n, rows, leader, best, fastest } = areaResults(area.id);
    expect(rows).toHaveLength(studyRows.length);
    expect(rows.every(row => row.attempts.length === n)).toBe(true);
    const top = Math.max(...rows.map(row => row.passed));
    expect(leader.passed).toBe(top);
    expect(leader.costPerPass).toBe(Math.min(...rows.filter(r => r.passed === top).map(r => r.costPerPass!)));
    const qualified = rows.filter(row => row.passed >= Math.ceil(n * 0.8));
    expect(best.costPerPass).toBe(Math.min(...qualified.map(r => r.costPerPass!)));
    expect(fastest.median).toBe(Math.min(...qualified.map(r => r.median)));
  }
});
