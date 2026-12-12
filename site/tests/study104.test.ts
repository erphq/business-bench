import { expect, test } from "bun:test";
import catalog from "../../bench/desk_models.json";
import plan from "../../studies/text104/plan.json";
import { deskTasks, readRepoFile, SITE } from "../src/lib/data";
import { aggregate104, studyDate, studyRows, taskCount, type StudyAttempt } from "../src/lib/study104";
import { GET as csv } from "../src/pages/study-104.csv";
import { GET as json } from "../src/pages/study-104.json";

const records: StudyAttempt[] = JSON.parse(readRepoFile("site/src/data/study104.json"));
const planned = Object.entries(plan.tasks);
const required = new Map(deskTasks().map(t => [t.id, t.checks.filter(c => c.required).length]));
const date = new Intl.DateTimeFormat("sv-SE", { timeZone:"America/Los_Angeles" });
const provider = new Map([
  ["astra","OpenAI"], ["fable","Anthropic"], ["sonnet","Anthropic"], ["neon","Google AI Studio"],
  ["deepseek-flash","Alibaba"], ["kimi","Moonshot AI"], ["qwen-35b","Alibaba"],
]);

test("release includes all seven complete 104-task runs", () => {
  expect(plan.cells).toHaveLength(7);
  expect(studyDate).toBe("11 Dec 2026");
  expect(taskCount).toBe(104);
  expect(studyRows.map(r => r.id).sort()).toEqual([...plan.cells].sort());
  expect(records).toHaveLength(7 * 104);
});

test("every model has the same prompts, frozen checks, study date and pinned route", () => {
  expect(new Set(planned.map(([,t]) => t.prompt_sha256)).size).toBe(taskCount);
  for (const row of studyRows) {
    const pinned = catalog.find(c => c.cell === row.id)!;
    expect(row.open).toBe(pinned.open_weight);
    expect(row.attempts).toHaveLength(taskCount);
    for (const [i, a] of row.attempts.entries()) {
      const [task, spec] = planned[i];
      expect(a).toMatchObject({cell:row.id, model:pinned.model, provider:provider.get(row.id),
        task, prompt_sha256:spec.prompt_sha256, category:spec.category, required:required.get(task)});
      expect(a.returned_model).toBe(pinned.model);
      expect(a.response_sha256).toMatch(/^[a-f0-9]{64}$/);
      expect(date.format(new Date(a.started))).toBe("2026-12-11");
      expect(a.usage.requests).toBe(1);
      expect(a.usage.output).toBeGreaterThan(0);
      expect(a.usage.output).toBeLessThanOrEqual(32768);
      expect(a.usage.reasoning ?? 0).toBeLessThanOrEqual(a.usage.output);
      expect(a.passed).toBe(a.met === a.required);
      expect(a.status === "cutoff").toBe(a.finish === "length");
      expect(a.met === null).toBe(a.status === "cutoff" || a.status === "format");
    }
    expect(row.attempts.reduce((n,a) => n + a.required, 0)).toBe(597);
  }
});

test("publication date follows Pacific midnight, independently of host timezone", () => {
  const [a,...rest] = records;
  for (const started of ["2026-12-11T08:00:00+00:00","2026-12-12T07:59:59Z"]) {
    expect(aggregate104([{...a,started},...rest])).toHaveLength(7);
  }
  for (const started of ["2026-12-11T07:59:59Z","2026-12-12T08:00:00+00:00",
    "2026-12-11","2026-12-11T18:00:00","2026-12-11T24:00:00Z"]) {
    expect(() => aggregate104([{...a,started},...rest])).toThrow();
  }
});

test("reject omitting or substituting a whole model and duplicate tasks at full size", () => {
  expect(() => aggregate104(records.filter(a=>a.cell!=="neon"))).toThrow();
  expect(() => aggregate104(records.map(a=>a.cell==="neon"?{...a,cell:"other"}:a))).toThrow();
  expect(() => aggregate104([records[1], ...records.slice(1)])).toThrow();
});

test("ranks count complete files and costs and medians include all attempts", () => {
  expect(aggregate104([...records].reverse())).toEqual(studyRows);
  const passes = studyRows.map(r => r.attempts.filter(a => a.passed).length).sort((a,b) => b-a);
  expect(studyRows.map(r => r.passed)).toEqual(passes);
  for (const row of studyRows) {
    const attempts = records.filter(a => a.cell === row.id);
    const times = attempts.map(a => a.seconds).sort((a,b) => a-b);
    const total = attempts.reduce((sum,a) => sum + a.reported_usd, 0);
    expect(row.median).toBe((times[51] + times[52]) / 2);
    expect(row.totalUsd).toBeCloseTo(total, 10);
    if (row.passed) expect(row.costPerPass!).toBeCloseTo(total / row.passed, 10);
    else expect(row.costPerPass).toBeNull();
    expect(row.rate).toBe(row.passed / taskCount);
    expect(row.rank).toBe(passes.indexOf(row.passed) + 1);
  }
});

test("tied models share rank regardless of timing or spend, and zero passes have no unit cost", () => {
  const modified = studyRows.flatMap((r,i) => r.attempts.map(a => ({
    ...a, finish:"stop" as const, seconds:i+1, reported_usd:1/(i+1),
    passed:i<2, status:i<2 ? "pass" as const : "fail" as const, met:i<2 ? a.required : 0,
  })));
  const result = aggregate104(modified.reverse());
  expect(result.slice(0, 2).map(r => r.rank)).toEqual([1,1]);
  expect(result.slice(2).every(r => r.rank === 3 && r.costPerPass === null)).toBeTrue();
});

test("downloads retain individual charges, outcomes and hashes without answer text", async () => {
  const ledger = json(), download = csv();
  expect(ledger.headers.get("content-type")).toContain("application/json");
  expect(download.headers.get("content-type")).toContain("text/csv");
  expect(await ledger.json()).toEqual({date:"2026-12-11", timezone:"America/Los_Angeles", client:"OpenRouter",
    protocol:plan.protocol, limit:32768, reasoning:"medium", scorer_manifest_sha256:plan.scorer_manifest_sha256, rows:studyRows});
  const [header,...lines] = (await download.text()).trimEnd().split("\r\n");
  expect(header).toBe("model,model_id,provider,rank,tasks,passed_tasks,rate,total_usd,cost_per_pass_usd,median_seconds,requested_limit," +
    "task,category,process,passed,status,checks_passed,checks_required,seconds,reported_usd,input_tokens,cached_tokens,output_tokens," +
    "reasoning_tokens,started_utc,prompt_sha256,response_sha256,task_url");
  expect(lines).toHaveLength(records.length);
  let i = 0;
  for (const r of studyRows) for (const a of r.attempts) {
    expect(Object.keys(a).sort().join(" ")).toBe("category cell finish met model passed process prompt_sha256 provider reported_usd required response_sha256 returned_model seconds started status task usage");
    expect(Object.keys(a.usage).sort().join(" ")).toBe("cached_input input output reasoning requests");
    const values = lines[i++].split(",").map(v => v.replace(/^"|"$/g, ""));
    expect(values).toEqual([r.name,r.model,r.provider,r.rank,taskCount,r.passed,r.rate,Number(r.totalUsd.toFixed(12)),
      r.costPerPass ?? "",r.median,32768,a.task,a.category,a.process,a.passed,a.status,a.met ?? "",a.required,a.seconds,
      a.reported_usd,a.usage.input,a.usage.cached_input,a.usage.output,a.usage.reasoning ?? "",a.started,a.prompt_sha256,
      a.response_sha256,SITE+"/tasks/"+a.task].map(String));
  }
});

test("reject incomplete, duplicate, misrouted, inconsistent or unredacted receipts", () => {
  const [a,...rest] = records;
  expect(() => aggregate104([])).toThrow();
  expect(() => aggregate104(rest)).toThrow();
  expect(() => aggregate104([a,...records])).toThrow();
  for (const patch of [
    {model:"other"}, {returned_model:"other"}, {provider:"other"}, {started:"invalid"}, {prompt_sha256:"0".repeat(64)}, {response_sha256:""},
    {category:"unknown"}, {process:"unknown"}, {seconds:Infinity}, {seconds:1201}, {reported_usd:NaN}, {reported_usd:-1},
    {required:a.required+1}, {passed:!a.passed}, {met:a.required+1}, {finish:"length",status:"pass"},
    {status:"cutoff",finish:"length",met:0,passed:false}, {usage:{...a.usage,requests:2}},
    {usage:{...a.usage,cached_input:a.usage.input+1}}, {answer:"private"}, {usage:{...a.usage,raw:"private"}},
  ] as const) expect(() => aggregate104([{...a,...patch},...rest])).toThrow();
});
