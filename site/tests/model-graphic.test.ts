import { expect, test } from "bun:test";
import { comparison, groups, modelColor } from "../src/lib/model-comparison";
import { modelGraphic } from "../src/lib/model-graphic";

test("every share preview includes its group, per-setup median times and sample context", () => {
  for (const { id } of groups) {
    const { rows, tasks, label } = comparison(id);
    const svg = modelGraphic(rows, tasks, "", label);
    const [preview] = svg.split('<path d="M40 557 ');
    expect(preview).toContain(label);
    expect(preview).not.toContain("Pass rate vs. estimated cost");
    expect(preview.includes("Small sample")).toBe(tasks < 10);
    for (const row of rows) {
      expect(preview).toContain('fill="' + modelColor(row.model) + '"');
      expect(preview).toContain(row.seconds === null ? "Time unavailable" : row.seconds.toFixed(1) + " s median");
    }
  }
});

test("the manufacturing preview preserves the four-way tie and labels the short bar above it", () => {
  const { rows, tasks, label } = comparison("manufacturing");
  const svg = modelGraphic(rows, tasks, "GPT-5.6 sol", label);
  expect(svg).toContain("4 setups tied for first");
  const y = (value: string) => Number(svg.match(new RegExp('y="([0-9.]+)"[^>]+>' + value + '</text>'))?.[1]);
  expect(y("16.7%")).toBeLessThan(y("1 / 6"));
  expect(y("1 / 6")).toBeLessThan(430 - 234 / 6);
});
