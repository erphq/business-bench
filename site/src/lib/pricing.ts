import snapshot from "./api-prices.json";

export const checked = snapshot.checked;
export const astraId = "openai/gpt-6.3-astra";
export const rates = [...snapshot.prices].sort((a,b) =>
  Number(b.model === astraId) - Number(a.model === astraId) || a.name.localeCompare(b.name));
export const astra = rates[0];
if (astra.model !== astraId) throw new Error("Missing GPT-6.3 Astra price snapshot");

export type Rate = (typeof rates)[number];
export const usd = (n:number) => n.toLocaleString("en-US", {
  style:"currency", currency:"USD", minimumFractionDigits:2, maximumFractionDigits:8,
});
export const shareAlt = "GPT-6.3 Astra and other AI models compared by published cost per million text tokens";
export const priceCsv = () => [
  ["date","model_id","model","provider","route","uncached_input_usd_per_million","cache_read_usd_per_million","output_usd_per_million","off_peak","included_discount_fraction","source"],
  ...rates.map(r=>[checked,r.model,r.name,r.provider,r.route,r.input,r.cached,r.output,r.offPeak,r.discount,r.source]),
].map(row => row.map(v=>'"' + String(v).replaceAll('"', '""') + '"').join(",")).join("\r\n") + "\r\n";
