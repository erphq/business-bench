import { expect, test } from "bun:test";
import { studyRows } from "../src/lib/study104";
import { studyScopes } from "../src/lib/study104-views";
import { sortStudyRows, studyOrders } from "../src/lib/study-order";
import { layout, matches, type View } from "../src/lib/frontier-export";

const scopes = studyScopes(studyRows);

test("the process count excludes only unassigned tasks and the single finance case", () => {
  const ids = scopes.filter(g => g.kind === "process").flatMap(g => g.taskIds);
  expect(new Set(ids).size).toBe(66);
  expect(ids).toHaveLength(66);
  const rest = studyRows[0].attempts.filter(t => !ids.includes(t.task));
  expect(rest.filter(t => t.process === "")).toHaveLength(37);
  expect(rest.filter(t => t.process === "Finance")).toHaveLength(1);
  expect(scopes.filter(g => g.kind === "category").flatMap(g => g.taskIds).sort())
    .toEqual([...scopes[0].taskIds].sort());
});

test("every displayed check count, spend and denominator comes from the selected attempts", () => {
  expect(scopes).toHaveLength(12);
  for (const group of scopes) {
    expect(group.taskIds).toHaveLength(group.n);
    for (const row of group.scores) {
      const attempts = studyRows.find(m => m.id === row.id)!.attempts.filter(a => group.taskIds.includes(a.task));
      expect(attempts.map(a => a.task)).toEqual(group.taskIds);
      expect(row.passed).toBe(attempts.filter(a => a.passed).length);
      expect(row.met).toBe(attempts.reduce((n, a) => n + (a.met ?? 0), 0));
      expect(row.ungraded).toBe(attempts.filter(a => a.met === null).reduce((n,a) => n + a.required,0));
      expect(row.required).toBe(attempts.reduce((n, a) => n + a.required, 0));
      expect(row.spend).toBeCloseTo(attempts.reduce((n,a) => n + a.reported_usd,0), 8);
      expect(row.cost).toBe(row.passed ? row.spend / row.passed : null);
    }
  }
});

test("missing unit costs sort last in either direction and sorting keeps the completion rank", () => {
  const rows = scopes.find(v => v.id === "reports")!.scores;
  const initial = rows.map(r => [r.id, r.rank]);
  for (const order of studyOrders) {
    const sorted = sortStudyRows(rows,order);
    if (order.endsWith("cost")) expect(sorted.slice(-2).every(row => row.cost === null)).toBe(true);
    expect(sorted.map(r => [r.id,r.rank]).sort()).toEqual([...initial].sort());
    expect(rows.map(r => [r.id,r.rank])).toEqual(initial);
  }
});

test("chart limits apply together, including exact boundaries, with zero passes excluded", () => {
  const view: View = {
    price: true, pin: null, limits: {minCompletion: 90, maxCost: 15, maxTime: 12},
    points: scopes[0].scores.map(m => ({...m,n:m.passed,tasks:scopes[0].n,time:m.median})),
  };
  expect(matches(view).map(p => p.id)).toEqual(["astra"]);
  const best = matches(view)[0];
  view.limits = {minCompletion:best.n*100/best.tasks,maxCost:best.cost!*100,maxTime:best.time};
  expect(matches(view)).toEqual([best]);
  view.limits.maxTime = 0;
  expect(matches(view)).toHaveLength(0);
  view.limits = {minCompletion:0,maxTime:1000,maxCost:1000};
  view.points = [{...best,n:0,cost:null}];
  expect(matches(view)).toHaveLength(0);
});

test("both chart axes stay in bounds for every group, including ties and zero-pass models", () => {
  for (const scope of scopes) for (const open of [false,true]) for (const price of [false,true]) {
    const points = scope.scores.filter(m => !open || m.open).map(m => ({...m,n:m.passed,tasks:scope.n,time:m.median}));
    const plot = layout({price, points, pin:null, limits:{minCompletion:80,maxCost:10,maxTime:30}},
      358,385,()=>({w:80,h:28}));
    const eligible = points.filter(p => !price || p.cost !== null);
    expect(plot.labels).toHaveLength(eligible.length);
    for (const {x,y,box} of plot.labels) {
      expect(x).toBeGreaterThanOrEqual(plot.left);
      expect(x).toBeLessThanOrEqual(plot.right);
      expect(y).toBeGreaterThanOrEqual(plot.top);
      expect(y).toBeLessThanOrEqual(plot.bottom);
      expect(box.x + box.w).toBeLessThanOrEqual(358);
    }
  }
});
