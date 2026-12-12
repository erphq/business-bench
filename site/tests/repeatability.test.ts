import { test, expect } from "bun:test";
import { archive, checkRepeats, repetitions } from "../src/lib/repeatability";
import { GET } from "../src/offline/repeatability.csv";

test("September 28 has a complete three-run matrix and two distinct denominators",()=>{
  expect(archive.attempts.length).toBe(1683);
  const totals=repetitions.map(r=>[r.arm.id, r.bins, r.passed, r.attempts]);
  expect(totals).toEqual([
    ["proto-sol6-sub",[12,8,14,153],495,561],
    ["proto-deepseek-direct",[5,9,26,147],502,561],
    ["codex-sol6",[10,11,22,144],487,561],
  ]);
  for(const r of repetitions){
    expect(r.bins.reduce((a,b)=>a+b,0)).toBe(187);
    expect(r.all).toBe(r.bins[3]/187);
    expect(r.rate).toBe(r.passed/561);
  }
  const [a,,b]=repetitions;
  expect(100*(a.rate-b.rate)).toBeCloseTo(1.426,3);
  expect(100*(a.all-b.all)).toBeCloseTo(4.813,3);
  expect(archive.attempts.filter(a=>a.timed_out)).toHaveLength(2);
  expect(archive.attempts.filter(a=>a.timed_out&&a.passed)).toHaveLength(1);
  expect(archive.attempts.filter(a=>a.raw_passed!==a.passed)).toHaveLength(161);
});

test("a missing repetition, duplicated receipt or mismatched verdict blocks publication",()=>{
  const copy=structuredClone(archive);
  const a=copy.attempts[0], row=copy.matrix[a.task][a.harness];
  row[0].run=2;
  expect(()=>checkRepeats(copy)).toThrow(/repeated attempt/);
  row[0].run=1;
  row[0].passed=!row[0].passed;
  expect(()=>checkRepeats(copy)).toThrow(/frozen verdict/);
  a.receipt_sha256=copy.attempts[1].receipt_sha256;
  expect(()=>checkRepeats(copy)).toThrow(/duplicate/);
});

test("the repeatability download carries every distinct September receipt",async()=>{
  const [header,...lines]=(await GET().text()).trim().split("\r\n");
  expect(header).toContain("passed_frozen_v7");
  expect(lines).toHaveLength(1683);
  expect(lines.map(line=>line.split(",").at(-1)!.replaceAll('"',"")).sort()).toEqual(
    archive.attempts.map(a=>a.receipt_sha256!).sort());
});
