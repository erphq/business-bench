import { expect, test } from "bun:test";
import { astra, rates, priceCsv } from "../src/lib/pricing";
import { basket, processes, processCsv, processCost, processRates, workloads } from "../src/lib/process-costs";
import { GET as chart } from "../src/pages/process-costs.png";
import { GET as preview } from "../src/pages/process-preview.png";
import sharp from "sharp";

test("dated rates cover the full current panel with separate weekend and promotional quotes", () => {
  expect(astra.model).toBe("openai/gpt-6.3-astra");
  expect([astra.input,astra.cached,astra.output]).toEqual([8,0.4,40]);
  expect(rates).toHaveLength(23);
  expect(new Set(rates.map(r=>r.model)).size).toBe(rates.length);
  for (const r of rates) {
    expect(r.source).toBe("https://openrouter.ai/api/v1/models/"+r.model+"/endpoints");
    expect(r.input > 0 && r.output > 0 && r.cached>=0 && !!r.provider && !!r.route).toBeTrue();
    expect(r.offPeak).toBe(r.model.startsWith("deepseek/"));
  }
  expect(priceCsv().trim().split("\r\n")).toHaveLength(rates.length+1);
  expect(processCsv().trim().split("\r\n")).toHaveLength(rates.length*workloads.length+1);
});
test("same 1,188 attempts in all seven processes and per-model fixed token cost", () => {
  expect(basket).toMatchObject({tasks:132,n:1188,input:39256923,cached:357200512,output:11794428});
  for (const key of ["n","input","cached","output"] as const)
    expect(processes.reduce((total,g)=>total+g[key],0)).toBe(basket[key]);
  expect(processRates[0]).toEqual(astra);
  expect(workloads.map(g=>processCost(astra,g).toFixed(2))).toEqual(["78.17","78.71","70.53","73.42","85.10","80.76","65.85","98.13"]);
  expect(processCost({...astra,cached:astra.input},basket).toFixed(2)).toBe("306.69");
  expect(processCost(rates.find(r=>r.name==="Claude Fable 5.2")!,basket).toFixed(2)).toBe("72.16");
  expect(processCost(rates.find(r=>r.name==="Gemini 4 Neon")!,basket).toFixed(2)).toBe("29.32");
});
test("publishable full chart and social card render as PNGs", async () => {
  for(const [get,width] of [[chart,3400],[preview,1200]] as const) {
    const info = await sharp(await (await get()).arrayBuffer()).metadata();
    expect(info.format).toBe("png");
    expect(info.width).toBe(width);
  }
});
