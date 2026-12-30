import { CATEGORIES, CATEGORY_LABEL, buildTasks, deskTasks, processTasks, FAMILY_LABEL } from "@/lib/data";
import { processGroups } from "@/lib/process-rankings";
import study from "@/data/study104-display.json";
import { studyRows } from "@/lib/study104";
import { neonAstraPath } from "@/lib/neon-astra";

export function GET() {
  const groupHref = (id: string) => "/compare/" + id;
  const areas = new Map(processGroups.flatMap(g => g.taskIds.map(id => [id, g.label] as const)));
  const tasks = deskTasks();
  const titles = new Set<string>(), duplicates = new Set<string>();
  for (const { title } of tasks) {
    if (titles.has(title)) duplicates.add(title);
    titles.add(title);
  }
  const entries = [
    ["/", "Business Bench", "Home", "AI benchmark for business tasks"],
    ["/leaderboard", "AI Model Leaderboard", "Leaderboard", "rankings compare models performance speed time all file tasks"],
    ["/compare", "Best AI by business area", "Comparison", "rankings by process category areas cost speed completion"],
    ["/cases", "Case library", "Tasks", "7,978 7978 business cases 122 workflow templates catalogue synthetic samples evaluation accounting finance sales HR inventory manufacturing procurement"],
    ["/completion/104", study.title, "Leaderboard", "104 business tasks "+studyRows.map(r=>r.name).join(" ")+" 32768 cost per pass time completion"],
    ["/research", "Frontier model research", "Research", "Claude Fable 5.2 Gemini 4 Neon GPT-6.3 agent open weight"],
    ["/pricing", "Model costs per successful task", "Costs", studyRows.map(r=>r.name).join(" ")],
    ["/models", "Model profiles and coverage", "Models", "profiles "+studyRows.map(r=>r.name).join(" ")],
    ["/tasks", "Business task library", "Tasks", "browse"],
    ["/cost-calculator", "Cost calculator", "Tool", "pricing budget estimate"],
    ...studyRows.map(r => ["/models/study/" + r.id, r.name, "Model", "December 2026 · 104 tasks " + r.model + " " + r.provider]),
    [neonAstraPath, "Gemini 4 Neon vs GPT-6.3 Astra", "Comparison", "Gemini vs Astra Neon vs GPT 6.3 Google OpenAI versus head to head 104 tasks completion speed cost per pass"],
    ...processGroups.map(g => [groupHref(g.id), g.label, "Business process", g.id === "hr" ? "human resources" : ""]),
    ...CATEGORIES.map(c => [groupHref(c.id), c.label, "Task type", c.deliverable]),
    ["/methods", "Methodology", "Research", "scoring evaluation"],
    ["/results", "Results by model and process", "Research", "cost speed attempts"],
    ["/analysis", "Where the models disagree", "Research", "analysis agreement misses"],
    ["/audit", "Evidence and disclosures", "Research", "audit grading sensitivity"],
    ["/reproduce", "Reproduce the results", "Research", "checks validation"],
    ["/roadmap", "Research roadmap", "Research", "plans"],
    ["/paper", "Technical report on 104 business tasks", "Research", "manuscript"],
    ["/process", "ERP workflow tasks", "Research", "ERP workflows agents"],
    ["/process/spec", "ERP workflow specification", "Research", "ERP workflow design"],
    ...tasks.map(t => ["/tasks/" + t.id, duplicates.has(t.title) ? t.title + " · " + t.id : t.title,
      "File task", [CATEGORY_LABEL[t.category], areas.get(t.id)].join(" ")]),
    ...buildTasks().map(t => ["/build/" + t.id, t.title, "Application", t.category]),
    ...processTasks().map(t => ["/process/" + t.id, t.title, "ERP workflow", t.agent.title + " " + FAMILY_LABEL[t.family]]),
  ];
  return Response.json(entries);
}
