// Only previously published routes are aliases. Keep old result files gone so
// an automated download cannot silently import a different study's records.
const retiredPages = new Map([
  ["/tasks/10000", "/cases"],
  ["/completion", "/completion/104"],
  ["/completion/8192", "/completion/104"],
  ["/compare/erp", "/process"],
  ["/compare/erp/gpt-5-6-sol", "/process"],
  ["/results/complete-desk-comparison-2026-09-28", "/results"],
]);
// Each published matchup placed the later entry in this list first in its URL.
const models = ["deepseek-v4-1-flash", "gpt-5-6-sol", "gpt-6-sol"];
const groups = ["accounting", "finance", "hr", "inventory", "manufacturing", "procurement", "sales",
  "bookkeeping", "drafting", "extraction", "reformatting", "reports", "spreadsheet", "tooling"];
for (const [i, model] of models.entries()) {
  retiredPages.set("/models/" + model, "/models");
  retiredPages.set("/compare/all/" + model, "/completion/104");
  for (const group of groups) retiredPages.set("/compare/" + group + "/" + model, "/compare/" + group);
  for (const other of models.slice(0, i)) retiredPages.set("/vs/" + model + "-vs-" + other, "/models");
}

function retiredExport(path) {
  return /^\/(?:repeatability|completion|extended|frontier|limits|prices|process-costs|(?:extended|frontier|limits|process)-preview)\.(?:csv|json|png)$/.test(path)
    || /^\/(?:(?:charts|previews|studies|frontier|extended)\/|matchups\/gpt-(?:5-6|6)-sol-vs-)[^/]+\.(?:csv|png)$/.test(path);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const original = url.href;
    if (url.hostname === "businessbench.org" || url.hostname === "www.businessbench.org") {
      url.protocol = "https:";
      url.hostname = "businessbench.org";
      url.port = "";
    }

    // Combine host and HTML aliases in one permanent redirect. Only promote
    // aliases confirmed by Static Assets so missing pages still return 404.
    const path = url.pathname
      .replace(/([^/])\/{2,}/g, "$1/")
      .replace(/\/$/, "")
      .replace(/\.html$/, "")
      .replace(/\/index$/, "") || "/";
    let asset;
    if (retiredExport(path)) {
      return new Response(request.method === "HEAD" ? null : "This export has been withdrawn. Current results are at https://businessbench.org/results", {
        status: 410, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=3600" },
      });
    }
    if (retiredPages.has(path)) {
      url.pathname = retiredPages.get(path);
    } else if (path !== url.pathname) {
      asset = await env.ASSETS.fetch(request);
      if (asset.status === 307) url.pathname = path;
    }
    if (url.href !== original) return Response.redirect(url.href, 308);

    asset ??= await env.ASSETS.fetch(request);
    // Direct visits to the error template would otherwise return 200.
    if (url.pathname === "/404" && asset.status === 200) {
      return new Response(asset.body, { status: 404, headers: asset.headers });
    }
    return asset;
  },
};
