import { expect, test } from "bun:test";
import { cases, templates, coverage, domains, samples, type CaseRow } from "../src/lib/case-library";
import catalogue from "../src/data/case-catalogue.json";

test("the case library preserves evaluation IDs and workflow assignments after filtering", () => {
  const resolve = ([id, i, files, checks]: CaseRow) => [id, catalogue.templates[i].id, files, checks];
  const source = (catalogue.cases as CaseRow[]).filter(row => catalogue.templates[row[1]].split === "evaluation");
  expect(cases.map(([id,i,files,checks]) => [id,templates[i].id,files,checks])).toEqual(source.map(resolve));
  expect(new Set(cases.map(row => row[0])).size).toBe(7978);
  expect(templates).toHaveLength(122);
  expect(templates.every(t => t.split === "evaluation")).toBe(true);
});

test("coverage reconciles with the index and practice cases never enter it", () => {
  const ids = new Set(cases.map(row => row[0]));
  expect(domains).toHaveLength(7);
  expect(coverage.reduce((n, g) => n + g.count, 0)).toBe(ids.size);
  expect(samples.map(s => s.domain).sort()).toEqual(domains);
  for (const sample of samples) expect(ids.has(sample.id)).toBe(false);
  for (const {domain, count} of coverage) {
    expect(cases.filter(row => templates[row[1]].domain === domain)).toHaveLength(count);
  }
});
