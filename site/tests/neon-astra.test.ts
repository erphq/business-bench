import { expect, test } from "bun:test";
import { astra, compareRuns, neon, result, usd } from "../src/lib/neon-astra";
import { GET as csv } from "../src/pages/matchups/gemini-4-neon-vs-gpt-6-3-astra.csv";

test("compare matched prompts irrespective of response order", () => {
  expect(compareRuns(neon, {...astra, attempts: [...astra.attempts].reverse()})).toEqual(result);
  expect(result.groups.map(g => g.count)).toEqual([93, 6, 2, 3]);
  expect([neon.passed, astra.passed, result.extra]).toEqual([99, 95, 4]);
  expect([result.faster, result.cheaper]).toEqual([104, 99]);
  for (const {a, b} of result.astraOnly.rows) {
    expect(a.status).toBe("cutoff");
    expect(a.usage.reasoning).toBe(32768);
    expect(b.passed).toBe(true);
  }
  const shopify = result.neonOnly.rows.find(r => r.task === "shopify-product-import")!;
  expect([shopify.a.met, shopify.b.met, shopify.a.required]).toEqual([10, 8, 10]);
  const mileage = result.astraOnly.rows.find(r => r.task === "mileage-reimbursement")!;
  expect([mileage.b.met, Math.round(mileage.b.seconds), Math.round(mileage.a.seconds)]).toEqual([5, 16, 167]);
});

test("use unrounded receipts including failures for the incremental cost", () => {
  expect(result.premium).toBe(10.954587);
  expect(usd(result.premium)).toBe("$10.95");
  expect(result.perExtra).toBe(2.73864675);
  expect(usd(result.perExtra)).toBe("$2.74");
  expect(result.both.difference).toBe(10.115923);
  expect((100 * result.both.fraction).toFixed(1)).toBe("92.3");
  for (const [field, model] of [["left", neon], ["right", astra]] as const) {
    expect(result.groups.reduce((s, g) => s + g[field], 0)).toBeCloseTo(model.totalUsd, 10);
  }
});

test("reject incomplete, duplicate or unpaired records and charges with excess precision", () => {
  const [first, ...rest] = astra.attempts;
  for (const attempts of [rest, [...rest, rest[0]], [...rest, first, first],
    [{...first, prompt_sha256: "wrong"}, ...rest], [{...first, required: 0}, ...rest],
    [{...first, reported_usd: 0.1234567}, ...rest]]) {
    expect(() => compareRuns(neon, {...astra, attempts})).toThrow();
  }
});

test("download contains each pair's exact cost, outcomes and public evidence", async () => {
  const file = csv();
  expect(file.headers.get("Content-Type")).toContain("text/csv");
  const [, ...records] = (await file.text()).trimEnd().split("\r\n");
  expect(records).toHaveLength(104);
  for (const [i, {a, b, task, group, delta}] of result.pairs.entries()) {
    const line = records[i];
    expect(line).toStartWith('"'+task+'",');
    expect(line).toContain('"'+group+'","'+a.prompt_sha256+'"');
    for (const x of [a,b]) {
      expect(line).toContain('"'+x.reported_usd.toFixed(6)+'","'+x.response_sha256+'"');
    }
    expect(line).toEndWith('"'+(delta/1e6).toFixed(6)+'","https://businessbench.org/tasks/'+task+'#study-104"');
  }
});
