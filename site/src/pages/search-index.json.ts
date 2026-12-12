import { CATEGORIES, CATEGORY_LABEL, buildTasks, deskTasks, processTasks, FAMILY_LABEL } from "@/lib/data";
import { comparison, groupHref, modelSlug } from "@/lib/model-comparison";
import { processGroups } from "@/lib/process-rankings";
import { extendedRows, frontierRows } from "@/lib/frontier";
import { pilotRows } from "@/lib/direct-pilot";
import { rates } from "@/lib/pricing";
import study from "@/data/study104-display.json";
import { studyRows } from "@/lib/study104";
import { neonAstraPath } from "@/lib/neon-astra";
import { matchups } from "@/lib/matchups";

export function GET() {
  const models = new Set(comparison("all").rows.map(row => row.model));
  const areas = new Map(processGroups.flatMap(g => g.taskIds.map(id => [id, g.label] as const)));
  const tasks = deskTasks();
  const titles = new Set<string>(), duplicates = new Set<string>();
  for (const { title } of tasks) {
    if (titles.has(title)) duplicates.add(title);
    titles.add(title);
  }
  const entries = [
    ["/", "Business Bench", "Leaderboard", "rankings performance speed time all file tasks"],
    ["/cases", "Case library", "Tasks", "7,978 7978 business cases 122 workflow templates catalogue synthetic samples evaluation accounting finance sales HR inventory manufacturing procurement"],
    ["/completion/104", study.title, "Leaderboard", "104 business tasks "+studyRows.map(r=>r.name).join(" ")+" 32768 cost per pass time completion"],
    ["/completion", "Eight-task pilot · 32,768 tokens", "Leaderboard", extendedRows.map(r=>r.name).join(" ")+" 32768 rankings cost time"],
    ["/completion/8192", "AI task completion · 8,192 tokens", "Leaderboard", frontierRows.map(r=>r.name).join(" ")+" 8192 rankings cost time"],
    ["/research", "Frontier model research", "Research", "Claude Fable 5.2 Gemini 4 Neon GPT-6.3 agent open weight"],
    ["/pricing", "Model costs per successful task", "Costs", rates.map(r=>r.name).join(" ")],
    ["/models", "Model profiles and coverage", "Models", "directory token limits "+pilotRows.map(r=>r.name).join(" ")],
    ["/tasks", "Business task library", "Tasks", "browse"],
    ["/cost-calculator", "Cost calculator", "Tool", "pricing budget estimate"],
    ...studyRows.map(r => ["/models/study/" + r.id, r.name, "Model", "December 2026 · 104 tasks " + r.model + " " + r.provider]),
    [neonAstraPath, "Gemini 4 Neon vs GPT-6.3 Astra", "Comparison", "Gemini vs Astra Neon vs GPT 6.3 Google OpenAI versus head to head 104 tasks completion speed cost per pass"],
    ...Array.from(models, model => ["/models/" + modelSlug(model), model, "Model"]),
    ...matchups.map(({ slug, left, right }) => ["/vs/" + slug, left + " vs " + right, "Comparison"]),
    ...processGroups.map(g => [groupHref(g.id), g.label, "Business process", g.id === "hr" ? "human resources" : ""]),
    ...CATEGORIES.map(c => [groupHref(c.id), c.label, "Task type", c.deliverable]),
    [groupHref("erp"), "ERP pilot", "Leaderboard", "enterprise resource planning"],
    ["/methods", "Methodology", "Research", "scoring evaluation"],
    ["/results", "Published results", "Research", "campaign data"],
    ["/analysis", "Task completion and repeatability", "Research", "analysis agreement misses"],
    ["/audit", "Evidence and disclosures", "Research", "audit grading sensitivity"],
    ["/reproduce", "Reproduce the results", "Research", "checks validation"],
    ["/roadmap", "Research roadmap", "Research", "plans"],
    ["/paper", "September paper", "Research", "manuscript"],
    ["/process", "ERP process track", "Research", "ERP workflows agents"],
    ["/process/spec", "Process track specification", "Research", "ERP workflow design"],
    ...tasks.map(t => ["/tasks/" + t.id, duplicates.has(t.title) ? t.title + " · " + t.id : t.title,
      "File task", [CATEGORY_LABEL[t.category], areas.get(t.id)].join(" ")]),
    ...buildTasks().map(t => ["/build/" + t.id, t.title, "Application", t.category]),
    ...processTasks().map(t => ["/process/" + t.id, t.title, "ERP workflow", t.agent.title + " " + FAMILY_LABEL[t.family]]),
  ];
  return Response.json(entries);
}
