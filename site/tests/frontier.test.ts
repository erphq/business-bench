import { expect, test } from "bun:test";
import sharp from "sharp";
import { SITE } from "../src/lib/data";
import { pilotTasks, singlePilot } from "../src/lib/direct-pilot";
import {
  awaiting, frontierAttempts, frontierDate, frontierLedgers, frontierRows, money,
  summarizeFrontier, type Receipt, processCsv, extendedRows, extendedLedgers,
  originalStudy, latestStudy, allStudies, filteredStudies, extendedStudies,
} from "../src/lib/frontier";
import { rates } from "../src/lib/pricing";
import { routeChart } from "../src/lib/route-chart";
import { GET as csv } from "../src/offline/frontier.csv";
import { GET as json } from "../src/offline/frontier.json";
import { GET as full } from "../src/offline/frontier.png";
import { GET as preview } from "../src/offline/frontier-preview.png";
import { GET as highlight, getStaticPaths } from "../src/offline/frontier/[cell].png";

test("each OpenRouter receipt supplies exactly one measured row on the same eight tasks", () => {
  expect(pilotTasks).toHaveLength(8);
  expect(frontierLedgers.length).toBeGreaterThan(0);
  expect(frontierRows).toHaveLength(frontierLedgers.length);
  expect(frontierAttempts).toHaveLength(8 * frontierRows.length);
  expect(new Set(frontierRows.map(r => r.model)).size).toBe(frontierRows.length);
  expect(awaiting.slice().sort()).toEqual(rates.filter(r => !frontierRows.some(m => m.model === r.model))
    .map(r => r.name).sort());
  for (const ledger of frontierLedgers) {
    expect(ledger.client).toBe("OpenRouter");
    const row = frontierRows.find(r => r.cell === ledger.cells[0])!;
    expect(row.cells.map(c => c.task)).toEqual(pilotTasks.map(t => t.id));
    for (const cell of row.cells) {
      const control = singlePilot.attempts.find(r => r.task === cell.task)!;
      expect(ledger.prompts[cell.task]).toBe(control.prompt_sha256);
      expect(cell.required).toBe(control.required);
      expect(cell.model).toBe(row.model);
      expect(cell.provider).toBe(row.provider);
      expect(cell.usage.requests).toBe(1);
      expect(cell.usage.cached_input).toBeLessThanOrEqual(cell.usage.input);
      if (cell.usage.reasoning!==null) expect(cell.usage.reasoning).toBeLessThanOrEqual(cell.usage.output);
      expect(cell.response_sha256).toMatch(/^[a-f0-9]{64}$/);
      expect(Number.isFinite(Date.parse(cell.started))).toBeTrue();
      expect(ledger.attempts).toContainEqual(cell);
      expect(cell.passed).toBe(cell.finish === "stop" && cell.met === cell.required);
      if (cell.finish === "length") expect(cell.met).toBeNull();
    }
  }
  const reversed = structuredClone(frontierLedgers).reverse();
  for (const ledger of reversed) ledger.attempts.reverse();
  expect(summarizeFrontier(reversed)).toEqual(frontierRows);
});

test("equal completions share rank and time and cost include every failure and cutoff", () => {
  const totals = frontierLedgers.map(l => l.attempts.filter(a => a.passed).length).sort((a,b) => b-a);
  expect(frontierRows.map(r => r.passed)).toEqual(totals);
  for (const row of frontierRows) {
    const attempts = frontierLedgers.find(l => l.cells[0] === row.cell)!.attempts;
    const passed = attempts.filter(a => a.passed);
    const failed = attempts.filter(a => !a.passed);
    const sum = (xs: typeof attempts) => xs.reduce((n,a) => n+a.reported_usd, 0);
    const total = sum(passed) + sum(failed);
    const times = attempts.map(a => a.seconds).sort((a,b) => a-b);
    expect(row.rank).toBe(totals.indexOf(passed.length) + 1);
    expect(row.rate).toBe(passed.length / attempts.length);
    expect(row.cutoff).toBe(failed.filter(a => a.finish === "length").length);
    expect(row.median).toBe((times[3] + times[4]) / 2);
    expect(row.totalUsd).toBeCloseTo(total, 10);
    if (passed.length) expect(row.costPerPass!).toBeCloseTo(total / passed.length, 10);
    else expect(row.costPerPass).toBeNull();
  }
  expect(money(null)).toBe("—");
  expect(money(0)).toBe("$0");
});

test("reject mismatched clients, duplicate routes and invalid observations before ranking", () => {
  const original = frontierLedgers[0];
  expect(() => summarizeFrontier([original,original])).toThrow();
  function reject(change: (ledger: Receipt) => void) {
    const copy = structuredClone(original);
    change(copy);
    expect(() => summarizeFrontier([copy])).toThrow();
  }
  reject(l => l.client = singlePilot.client);
  reject(l => l.scorer_manifest_sha256 = "");
  reject(l => l.prompts[l.attempts[0].task] = "");
  reject(l => l.attempts.pop());
  reject(l => l.attempts[0] = l.attempts[1]);
  reject(l => l.attempts[0].model = singlePilot.attempts[0].model);
  reject(l => l.attempts[0].provider = "");
  reject(l => l.attempts[0].usage.requests++);
  reject(l => l.attempts[0].reported_usd = -1);
  reject(l => l.attempts[0].reported_usd = NaN);
  reject(l => l.attempts[0].seconds = Infinity);
  reject(l => l.attempts[0].required++);
  reject(l => l.attempts[0].passed = !l.attempts[0].passed);
  reject(l => l.attempts[0].met = l.attempts[0].required + 1);
  reject(l => { l.attempts[0].finish = "length"; l.attempts[0].passed = true; });
  reject(l => { l.attempts[0].finish = "stop"; l.attempts[0].met = null; });
});

test("JSON contains only API receipts, and CSV preserves task grades, timestamps and spending", async () => {
  const ledger = json();
  expect(ledger.headers.get("Content-Type")).toContain("application/json");
  expect(await ledger.json()).toEqual(frontierLedgers);
  const download = csv();
  expect(download.headers.get("Content-Type")).toContain("text/csv");
  const [header,...records] = (await download.text()).trimEnd().split("\r\n")
    .map(line => line.slice(1,-1).split('","').map(field => field.replaceAll('""','"')));
  expect(records).toHaveLength(frontierAttempts.length);
  let index = 0;
  for (const row of frontierRows) for (const [i, cell] of row.cells.entries()) {
    const record = records[index++];
    expect(record).toHaveLength(header.length);
    const fields = Object.fromEntries(header.map((key,j) => [key,record[j]]));
    expect(fields).toMatchObject({
      model:row.name, model_id:row.model, provider:cell.provider, rank:String(row.rank),
      completed:String(row.passed), attempts:String(row.cells.length),
      business_process:pilotTasks[i].label, task:cell.task, passed:String(cell.passed),
      finish:cell.finish, checks_passed:String(cell.met ?? ""), checks_required:String(cell.required),
      input_tokens:String(cell.usage.input), cached_tokens:String(cell.usage.cached_input),
      output_tokens:String(cell.usage.output), reasoning_tokens:String(cell.usage.reasoning??""),
      started_utc:cell.started, task_source:SITE+"/tasks/"+cell.task,
    });
    expect(Number(fields.total_usd)).toBeCloseTo(row.totalUsd, 9);
    expect(Number(fields.median_seconds)).toBeCloseTo(row.median, 3);
    if (row.costPerPass === null) expect(fields.cost_per_pass_usd).toBe("");
    else expect(Number(fields.cost_per_pass_usd)).toBeCloseTo(row.costPerPass, 9);
    expect(Number(fields.seconds)).toBe(cell.seconds);
    expect(Number(fields.reported_usd)).toBe(cell.reported_usd);
  }
});

test("comparison charts cover all measured models and preserve a model-specific highlight", async () => {
  const paths = getStaticPaths();
  expect(paths).toEqual(frontierRows.map(r => ({params:{cell:r.cell}, props:{model:r.model}})));
  const [poster, card, selected] = await Promise.all([full(), preview(), highlight(paths.at(-1)!)]);
  for (const image of [poster,card,selected]) expect(image.headers.get("Content-Type")).toBe("image/png");
  const main = Buffer.from(await poster.arrayBuffer());
  const focus = Buffer.from(await selected.arrayBuffer());
  const dimensions = await sharp(main).metadata();
  expect(dimensions.width).toBe(2400);
  expect(await sharp(focus).metadata()).toMatchObject({width:dimensions.width, height:dimensions.height});
  expect(main.equals(focus)).toBeFalse();
  expect(await sharp(await card.arrayBuffer()).metadata()).toMatchObject({width:1200,height:630});
  await expect(routeChart(frontierRows, frontierDate, {highlight:singlePilot.attempts[0].model})).rejects.toThrow();
});

import { GET as latestCard } from "../src/offline/extended-preview.png";
import { GET as latestHighlight, getStaticPaths as latestPaths } from "../src/offline/extended/[cell].png";
import { GET as studyCsv } from "../src/offline/studies/[key].csv";
import { limitChart } from "../src/lib/limit-chart";

test("study filters keep ranks, charges and task IDs from the selected run",async()=>{
  expect(new Set(allStudies.map(s=>s.key)).size).toBe(18);
  for(const [study,filtered] of [[originalStudy,filteredStudies],[latestStudy,extendedStudies]] as const){
    expect(study.views.map(g=>g.rows[0].cells.length)).toEqual([8,4,2,1,1]);
    expect(filtered.length).toBe(9);
    for(const s of filtered){
      const key = s.key.slice(study.filterPrefix.length);
      const view = study.views.find(v=>v.id===key.replace(/-open$/,""))!;
      expect(s.rows).toEqual(view.rows.filter(r=>!key.endsWith("-open") || r.open));
      const output = await studyCsv({props:{study:s}}).text();
      expect(output).toEqual(processCsv(s.rows,study.limit));
      const lines=output.trim().split("\r\n").slice(1);
      expect(lines).toHaveLength(s.rows.length*s.rows[0].cells.length);
      expect(lines.every(line=>line.split('","')[3]===String(study.limit))).toBeTrue();
      if(!key.startsWith("all")) expect(lines.every(l=>l.includes('"'+s.label.split(" · ")[0]+'"'))).toBeTrue();
      for(const r of s.rows){
        expect(r.rank).toBe(1+view.rows.filter(m=>m.passed>r.passed).length);
        const source = study.rows.find(model=>model.cell===r.cell)!;
        expect(source.cells).toEqual(expect.arrayContaining(r.cells));
        expect(r.totalUsd).toBeCloseTo(r.cells.reduce((sum,c)=>sum+c.reported_usd,0),10);
      }
    }
  }
});

test("the higher-limit leaderboard and highlights cover the seven fresh runs", async()=>{
  const paths = latestPaths();
  expect(paths).toEqual(extendedRows.map(r=>({params:{cell:r.cell},props:{model:r.model}})));
  expect(extendedRows.map(r=>r.passed)).toEqual([8,8,8,7,7,7,5]);
  expect(extendedRows.map(r=>r.rank)).toEqual([1,1,1,4,4,4,7]);
  const image = await latestHighlight(paths.find(p=>p.params.cell==="neon")!);
  expect(await sharp(await image.arrayBuffer()).metadata()).toMatchObject({width:2400,height:1540});
  expect(await sharp(await (await latestCard()).arrayBuffer()).metadata()).toMatchObject({width:1200,height:630});
});

test("a second pass at the same prompts stays separate from the original ranking",async()=>{
  expect(extendedRows.length).toBe(7);
  expect(()=>summarizeFrontier(extendedLedgers)).toThrow();
  for(const row of extendedRows){
    const primary=frontierRows.find(r=>r.model===row.model)!;
    expect(row.cells.map(c=>c.task)).toEqual(primary.cells.map(c=>c.task));
    expect(row.provider).toBe(primary.provider);
    expect(row.cells.every((c,i)=>c.started!==primary.cells[i].started)).toBeTrue();
  }
  expect(await sharp(await (await limitChart(true)).arrayBuffer()).metadata()).toMatchObject({width:1200,height:630});
});
