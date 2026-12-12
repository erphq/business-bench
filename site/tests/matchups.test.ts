import { expect, test } from "bun:test";
import { matchups, matchupCsv, matchupData } from "../src/lib/matchups";
import { comparison, groups, modelSlug } from "../src/lib/model-comparison";
import { GET as getImage } from "../src/offline/matchups/[pair].png";
import sharp from "sharp";

test("every published model pair has one stable page and a 1200×630 share image", async () => {
  const models = [...new Set(comparison("all").rows.map(r => r.model))];
  const pairs = new Set<string>();
  for (const pair of matchups) {
    expect(pair.left).not.toEqual(pair.right);
    expect([pair.left,pair.right].every(m => models.includes(m))).toBeTrue();
    expect(pair.slug).toBe(modelSlug(pair.left) + "-vs-" + modelSlug(pair.right));
    pairs.add([pair.left,pair.right].sort().join("/"));
    const image = await getImage({props:pair});
    expect(image.headers.get("Content-Type")).toBe("image/png");
    const { width, height } = await sharp(await image.arrayBuffer()).metadata();
    expect([width,height]).toEqual([1200,630]);
  }
  expect(pairs.size).toBe(matchups.length);
  expect(pairs.size).toBe((models.length * (models.length-1)) / 2);
});

test("matchups retain every setup across all file groups and CSV leaves unpublished costs blank", () => {
  for (const pair of matchups) {
    const { overall, sections } = matchupData(pair);
    const breakdowns = [overall,...sections.flatMap(s => s.entries)];
    expect(breakdowns.map(g=>g.id)).toEqual(groups.filter(g=>g.id!=="erp").map(g=>g.id));
    const csv = matchupCsv(pair).trim().split("\r\n").slice(1);
    let index = 0;
    for (const group of breakdowns) {
      const original = comparison(group.id);
      for (const [i, model] of [pair.left, pair.right].entries()) {
        const expected = original.rows.filter(r=>r.model===model);
        expect(group.sides[i]).toHaveLength(expected.length);
        for (const row of group.sides[i]) {
          expect(expected).toContainEqual(row);
          const fields = csv[index++].split(",");
          expect(fields[2]).toBe('"' + model + '"');
          expect(fields[9]).toBe(row.cost === null ? "" : '"' + row.cost + '"');
        }
      }
    }
    expect(csv).toHaveLength(index);
  }
});
