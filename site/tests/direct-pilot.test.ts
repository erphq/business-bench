import { expect, test } from "bun:test";
import { pilotRows, pilotTasks, singlePilot, summarize, directCsv } from "../src/lib/direct-pilot";
import { GET as chart } from "../src/offline/completion.png";
import sharp from "sharp";

test("direct completion uses all eight matched tasks once per requested model and honors ties",()=>{
  expect(pilotTasks.length).toBe(8);
  expect(pilotRows.map(r=>[r.name,r.rank,r.passed,r.median.toFixed(1)])).toEqual([
    ["GPT-6.3 Astra",1,8,"15.8"],["GPT-6.2 Sol",1,8,"20.6"],["GPT-6 Luna",3,1,"17.6"]]);
  expect(summarize([...singlePilot.attempts].reverse())).toEqual(pilotRows);
  expect(directCsv.trim().split("\r\n")).toHaveLength(25);
  expect(pilotRows[2].cells.find(c=>c.task==="chargeback-tracker")).toMatchObject({met:6,required:7,passed:false});
});
test("direct pilot fails closed on missing, repeated, partial or invalid observations",()=>{
  const rows = singlePilot.attempts;
  expect(()=>summarize(rows.slice(1))).toThrow();
  expect(()=>summarize([rows[1],...rows.slice(1)])).toThrow();
  expect(()=>summarize([{...rows[0],met:0},...rows.slice(1)])).toThrow();
  expect(()=>summarize([{...rows[0],seconds:NaN},...rows.slice(1)])).toThrow();
});
test("no unmeasured route is silently ranked or attributed subscription charges",async()=>{
  expect(pilotRows).toHaveLength(3);
  for(const row of directCsv.trim().split("\r\n").slice(1)){
    expect(row.split('","')[13]).toBe("");
  }
  expect((await sharp(await (await chart()).arrayBuffer()).metadata()).width).toBe(1200);
});
