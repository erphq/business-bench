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
    const publication = path === "/updates" || path === "/rss.xml";
    if (publication) {
      url.pathname = path;
    } else if (retiredPages.has(path)) {
      url.pathname = retiredPages.get(path);
    } else if (path !== url.pathname) {
      asset = await env.ASSETS.fetch(request);
      if (asset.status === 307) url.pathname = path;
    }
    if (url.href !== original) return Response.redirect(url.href, 308);

    const read = request.method === "GET" || request.method === "HEAD";
    if (publication) {
      if (!read) return new Response(null, {status:405, headers:{Allow:"GET, HEAD"}});
      const rss = path === "/rss.xml";
      return new Response(request.method === "HEAD" ? null : (rss ? feed() : archive()), {
        headers: {
          "Content-Type": (rss ? "application/rss+xml" : "text/html") + "; charset=utf-8",
          "Cache-Control": "public, max-age=300",
          "X-Content-Type-Options": "nosniff",
        },
      });
    }

    // A conditional asset request could return a 304 for the old HTML even
    // when the research has changed. Get a complete document for rewriting.
    if (read && (path === "/" || path === "/research")) {
      const input = new Request(request);
      for (const key of ["if-none-match","if-modified-since","range","if-range"]) input.headers.delete(key);
      const page = await env.ASSETS.fetch(input);
      if (page.status !== 200 || !page.headers.get("Content-Type")?.includes("text/html")) return page;
      if (request.method === "HEAD") {
        const headers = new Headers(page.headers);
        for (const key of ["etag","last-modified","content-length","accept-ranges"]) headers.delete(key);
        return new Response(null, {headers});
      }
      return addResearch(page, path);
    }

    asset ??= await env.ASSETS.fetch(request);
    // Direct visits to the error template would otherwise return 200.
    if (url.pathname === "/404" && asset.status === 200) {
      return new Response(asset.body, { status: 404, headers: asset.headers });
    }
    return asset;
  },
};

// Research notes are independent of the ranked study. Use a stable fragment
// for each entry so links in feed readers keep working as new notes arrive.
const origin = "https://businessbench.org";
const repository = "https://github.com/erphq/business-bench";
const study = repository + "/blob/88907bc5a0dc2070d30383136715ed54b1147b1e/studies/text104/README.md";
const forecast = repository + "/blob/a4a30be1b7402b195db7cb2b6a59b1174b7addeb/studies/failure_prediction/REHEARSAL.md";
const notes = [
  {
    date: "2026-12-30", id: "one-check", topic: "Study analysis",
    title: "70 of 114 graded failures missed just one check",
    summary: "Seven models made 728 attempts on 104 tasks. Of the 135 unsuccessful replies, 18 hit the output limit and three had formatting errors. That left 114 replies with a failing grade. Exactly 70 fell one check short, across 39 tasks.",
    detail: "Five models passed four of five checks on the refund letter. For one of those replies, from DeepSeek V4.1 Flash 1017, changing a curly apostrophe to a straight one changed the grade. The checker then recognised that the writer had ruled out a credit. The published score stays at 85 of 104. The number of missed checks alone tells us little about the cost of a mistake.",
    links: [["Refund letter", "/tasks/refund-apology-letter#study-104"], ["Scoring experiment", study+"#sensitivity-to-apostrophes"], ["Attempt data", "/study-104.csv"]]
  },
  {
    date: "2026-12-29", id: "blank-counts", topic: "Inventory",
    title: "Two blank stock counts added $2,196.09 to the loss",
    summary: "A pet shop’s cabinet was locked during stocktake. Entering zero for the two uncounted items would write off 29 tank kits at $65.81 and four filters at $71.90. Net shrinkage would rise from $488.50 to $2,684.59.",
    detail: "Dropping those items from every report creates a second error. Three cracked filters still need a $215.70 write-off. Send both items for a recount and check the damage log separately.",
    task: "inventory-shrinkage"
  },
  {
    date: "2026-12-28", id: "commission-cutoff", topic: "Payroll",
    title: "A date filter missed a $587.08 commission adjustment",
    summary: "An April refund was missing from the June commission statement. Filtering by the last payroll date skipped it again. Matching refund IDs against the four adjustments already booked raised the amount to recover from $2,339.08 to $2,926.16.",
    detail: "A closing date tells a reviewer when the last run ended. The list of processed refunds tells them what it actually covered.",
    task: "commission-clawbacks"
  },
  {
    date: "2026-12-28", id: "forecast", topic: "Study design",
    title: "Can past failures tell us which work to review?",
    summary: "Business Bench recorded predictions before a planned test on 396 cases. Claude Code and Codex will work on 192 file cases. Two local Qwen models will take 204 text cases. With two tries per system, that makes 1,584 planned attempts.",
    detail: "Each track will compare two ways to predict failure. Does knowing the workflow’s history improve on the system’s average failure rate? The published record commits to the forecasts. It contains no results for these cases.",
    links: [["Forecast record", forecast]]
  },
  {
    date: "2026-12-28", id: "purchase-ledger", topic: "External research",
    title: "The order went out. The budget entry never appeared.",
    summary: "In a PolicyClosureBench simulation, a purchasing agent obtained approval and issued order P-9001. Two graders accepted it. An independent check found that the finance ledger lacked a required entry for the cost centre.",
    detail: "The researchers deliberately introduced hidden requirements in this test. They found silent misses in four of five eligible runs with planted requirements and none of twelve eligible runs in the natural setting. These small samples cannot tell us how often this happens in companies.",
    links: [["Read the procurement case", "https://arxiv.org/html/2612.44307v1#S2"]]
  },
  {
    date: "2026-12-27", id: "bill-terms", topic: "Payables",
    title: "A $2,960 bill appeared 22 days overdue with eight days left to pay",
    summary: "The invoice specified 60 days. The supplier record said 30. Both aging reports reconciled to the same $97,861.01 balance, but the default terms overstated overdue bills by $2,960. Check invoice overrides before sending reminders.",
    task: "ap-aging"
  },
  {
    date: "2026-12-26", id: "freight", topic: "Freight",
    title: "One more inch would add $44.72 to a shipment",
    summary: "At 48 inches the box cost $46.21 to ship. At 49 inches the carrier would apply a $28 surcharge and raise the billable weight from 19 to 30 pounds. The extra $16.72 in transport brings the total to $90.93.",
    task: "shipping-rate-lookup"
  },
  {
    date: "2026-12-25", id: "open-orders", topic: "Purchasing",
    title: "Why the supplier still owes 240 glasses",
    summary: "One purchase order was 240 glasses short. A second order for the same item had 24 extra. Grouping by supplier and item reduced the shortage to 216 and hid the overdelivery. Match receipts to order lines before asking for a replacement.",
    task: "open-purchase-orders"
  },
  {
    date: "2026-12-24", id: "refunds", topic: "Reconciliation",
    title: "Switching columns reversed a hotel’s refund discrepancy",
    summary: "A processor refunded guests $55 more than the hotel recorded. Using the net debit made it look $21.87 short. Three returned fees explain the $76.87 swing. Use gross transactions to check what guests received and net debits to reconcile cash.",
    task: "refund-reconciliation"
  },
  {
    date: "2026-12-23", id: "stock-codes", topic: "Inventory",
    title: "Three wrong prices left the exception list unchanged",
    summary: "Matching just the digits in stock codes caused $7,128.84 in absolute pricing errors. Offsetting mistakes left the total only $1,084.96 low. All five missing prices were flagged correctly. To catch the errors, inspect the successful matches too.",
    task: "inventory-valuation"
  },
  {
    date: "2026-12-22", id: "duplicates", topic: "Payables",
    title: "Exact matches missed $17,357.05 in overpayments",
    summary: "Matching vendor, invoice text and amount found one of four outstanding overpayments. A deposit followed by a full payment can involve different amounts. Group the invoice lines and subtract refunds before deciding what to recover.",
    task: "duplicate-payments"
  },
  {
    date: "2026-12-22", id: "agentic-co", topic: "External research",
    title: "How much partial credit makes a finished task?",
    summary: "Scale’s Agentic Co. study used 55 tasks based on records from one startup. Gemini 4 Neon earned 74.2% of rubric points on average and fully passed 23.6% of attempts. Agents had access to ten applications, so these scores measure a different kind of work from our single-reply file study.",
    links: [["Read Scale’s study", "https://labs.scale.com/blog/agentic-co"]]
  },
  {
    date: "2026-12-21", id: "nested-parts", topic: "Manufacturing",
    title: "The tool station lists no bolts. It uses 48.",
    summary: "A top-level bill of materials search missed 114 of 182 bolts across five products. The tool station’s frame and other subassemblies accounted for 48. Raise the price per hundred by $1 and check that every finished product gets more expensive.",
    task: "bom-cost-rollup"
  },
  {
    date: "2026-12-20", id: "quotes", topic: "Purchasing",
    title: "Swapping two quotes inflated savings by 10.4%",
    summary: "Two order lines had the same supplier, item, date and unit. Applying each line’s quote to the other added $554.04 to reported savings. The brewery paid exactly the same amount. Check the line references before using the savings report.",
    task: "procurement-savings"
  },
  {
    date: "2026-12-19", id: "allocation", topic: "Accounting",
    title: "One extra hire exposed six allocation errors",
    summary: "Changing a department’s headcount from 8.5 to 9.5 full-time equivalents left all 13 account totals in balance. Six department amounts were wrong. Change an input and recalculate before trusting the workbook next month.",
    task: "shared-cost-allocation"
  },
  {
    date: "2026-12-18", id: "receipts", topic: "Inventory",
    title: "Counting a receipt twice erased a 48-bottle order",
    summary: "The bike shop had nine bottles on hand. It ordered 24 and had already received 12, so only 12 were due. That put its inventory position at 21, below the reorder point of 23. Using the full purchase order made the line disappear.",
    task: "reorder-list"
  },
  {
    date: "2026-12-17", id: "payouts", topic: "Payroll",
    title: "The till balanced with two incorrect payouts",
    summary: "Swapping two employees’ tips of $101.66 and $101.65 kept all 13 shifts in balance. The weekly total stayed at $10,092.56. A check against the individual payouts caught both errors.",
    task: "tip-pooling"
  },
  {
    date: "2026-12-16", id: "bank-fees", topic: "Study analysis",
    title: "Seven models passed the first reconciliation. Four passed the second.",
    summary: "The expanded task added separate rules for fees, short payments and unapplied credits. Under the seller’s fee policy, a $4,052.29 deposit cleared a $4,173.62 invoice in full. Three replies missed one required check each. The public records do not identify which one.",
    links: [["Original task", "/tasks/payments-match#study-104"], ["Expanded task", "/tasks/payments-match-v2#study-104"]]
  },
  {
    date: "2026-12-15", id: "routing", topic: "Model watch",
    title: "Which invoice should go to a reviewer?",
    summary: "NVIDIA’s Nemotron 3.5 Decision 8B scores choices such as routing an invoice to a review queue. That is a useful step in a workflow. The file study requires the complete output, so a routing score cannot enter its rankings.",
    links: [["NVIDIA release", "https://developer.nvidia.com/blog/nvidia-nemotron-3-5-decision-brings-fast-accurate-decisions-to-ai-agents/"]]
  },
  {
    date: "2026-12-14", id: "deepseek-version", topic: "Model watch",
    title: "Which DeepSeek Flash earned 85 passes?",
    summary: "Version 1017 passed 85 of 104 tasks, including 26 of 30 in accounting. DeepSeek released Flash 1214 under the same API calling convention. A fresh request to a moving alias may reach a different model, so we keep the score attached to 1017.",
    links: [["Measured version", "/models/study/deepseek-flash"], ["DeepSeek release", "https://api-docs.deepseek.com/news/news261214/"]]
  }
];

const latest = notes[0];
const escape = value => value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const when = day => `<time datetime="${day}">${Number(day.slice(8))} Dec 2026</time>`;
const feedLink = '<link rel="alternate" type="application/rss+xml" title="Business Bench research" href="/rss.xml">';
const noteLink = note => `/updates#${note.id}`;
const dateUTC = day => new Date(day+"T08:00:00Z").toUTCString();

function feed() {
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>Business Bench research</title><link>${origin}/updates</link>
<atom:link href="${origin}/rss.xml" rel="self" type="application/rss+xml"/>
<description>AI benchmark analysis, worked business cases and research notes.</description>
<language>en</language>
${notes.map(note => {
    const url = origin + noteLink(note);
    return `<item><title>${escape(note.title)}</title><link>${url}</link><guid>${url}</guid>
<category>${escape(note.topic)}</category><pubDate>${dateUTC(note.date)}</pubDate>
<description>${escape((note.task ? "Synthetic case. " : note.topic+". ") + note.summary)}</description></item>`;
  }).join("\n")}
</channel></rss>`;
}

const styles = `
.bb-news{--purple:#5432af;--rule:#dedee9;--muted:#565768;--type:var(--serif,Georgia,serif);color:#1e1c2b;font:400 16px/1.58 var(--sans,Arial,sans-serif);font-variant-numeric:tabular-nums}
.bb-news a{color:var(--purple);text-underline-offset:3px}
.bb-news a:focus-visible{outline:2px solid var(--purple);outline-offset:3px}
.bb-news a:hover{text-decoration:underline}
.bb-news time{white-space:nowrap}
.bb-news.bb-alert{display:flex;align-items:baseline;flex-wrap:wrap;gap:2px 14px;margin-top:13px;font-size:14px;line-height:1.45}
.bb-alert time{font-weight:600;color:var(--muted)}
.bb-alert a{font-weight:550}
.bb-news.bb-section{margin:36px auto 24px;scroll-margin-top:90px}
.bb-news .bb-head,.bb-news .bb-links{display:flex;align-items:baseline;gap:8px 18px;flex-wrap:wrap}
.bb-news .bb-links{font-size:14px;font-weight:550}
.bb-news .bb-head{justify-content:space-between;border-bottom:1px solid var(--rule);padding:0 0 14px;margin-bottom:20px}
.bb-news h2,.bb-news h3{font:500 clamp(27px,3vw,36px)/1.15 var(--type);padding:0;margin:0;letter-spacing:-.035em;border:0}
.bb-news h3,.bb-archive .bb-news h2{font-size:clamp(23px,2.35vw,30px);margin:6px 0 10px}
.bb-news .bb-split{display:grid;grid-template-columns:1.37fr 1fr;gap:4%;align-items:start}
.bb-news .bb-tag{font-size:13px;color:var(--muted);line-height:1.5;font-weight:550}
.bb-news p{margin:8px 0 14px;font-size:16px;line-height:1.58;color:#393948;max-width:70ch}
.bb-news .bb-recent{border-left:1px solid var(--rule);padding-left:7%}
.bb-news .bb-recent div+div{margin-top:15px;border-top:1px solid var(--rule);padding-top:14px}
.bb-news .bb-recent a{display:block;font-weight:600;letter-spacing:-.02em;font-size:17px;line-height:1.35;margin:4px 0}
.bb-news .bb-recent p{font-size:14px;line-height:1.5;margin:6px 0 0}
.bb-news .bb-bars{margin:17px 0;font-size:14px;line-height:1.4}
.bb-bars div{display:grid;grid-template-columns:9.4em 1fr 2em;gap:10px;align-items:center;margin:7px 0}
.bb-bars i{height:11px;background:#eeecf6}
.bb-bars i b{display:block;height:100%;background:#6545bc}
.bb-bars strong{text-align:right}
.bb-bars small{color:var(--muted);font-size:13px}
@media(max-width:740px){
 .bb-news .bb-split{grid-template-columns:1fr;gap:20px}
 .bb-news .bb-recent{padding:16px 0 0;border:0;border-top:1px solid var(--rule)}
 .bb-news.bb-section{margin:25px 0 18px}
 .bb-news.bb-alert,.bb-news .bb-links{font-size:13px}
 .bb-news p{font-size:15px}
 .bb-news .bb-bars{font-size:13px}
}`;
function bars() {
  return `<div class="bb-bars" role="group" aria-label="Required checks missed in 114 graded failures">
    ${[{label:"One check",count:70},{label:"Two checks",count:27},{label:"Three or more",count:17}].map(({label,count}) =>
    `<div><span>${label}</span><i aria-hidden="true"><b style="width:${count/114*100}%"></b></i><strong>${count}</strong></div>`).join("")}
    <small>Checks missed per graded failure, 11 December study</small>
  </div>`;
}
function tag(n) {
  return `<div class="bb-tag">${when(n.date)} · ${n.task ? "Synthetic case · " : ""}${escape(n.topic)}</div>`;
}
function section() {
  return `<section class="bb-news bb-section" id="research-updates" aria-label="Latest research">
  <div class="bb-head"><h2>Latest research</h2><div class="bb-links"><a href="/updates">All ${notes.length} notes</a><a href="/rss.xml">RSS</a></div></div>
  <div class="bb-split">
    <div>${tag(latest)}<h3>${escape(latest.title)}</h3>
      <p>${escape(latest.summary)}</p>${bars()}
      <div class="bb-links"><a href="${noteLink(latest)}">How one apostrophe changed a grade</a><a href="/study-104.csv">Check the data (CSV)</a></div>
    </div>
    <div class="bb-recent">${notes.slice(1,4).map(n => `<div>${tag(n)}<a href="${noteLink(n)}">${escape(n.title)}</a><p>${escape(n.summary.split(". ")[0])}.</p></div>`).join("")}</div>
  </div>
</section>`;
}
function archive() {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Research updates | Business Bench</title><meta name="description" content="Read the evidence behind Business Bench results, replay synthetic business cases and follow new research on AI in business workflows.">
<link rel="canonical" href="${origin}/updates">${feedLink}
<style>${styles}
body{margin:0;background:white}*{box-sizing:border-box}
.bb-archive{max-width:860px;margin:auto;padding:0 clamp(18px,4vw,44px) 60px}
.bb-archive .bb-head{padding:22px 0;margin-bottom:40px}
.bb-archive a{text-decoration:none}
.bb-archive .bb-brand{font:600 24px Georgia,serif;color:#1e1c2b;letter-spacing:-.04em}
.bb-archive h1{font:500 clamp(36px,6vw,54px)/1.1 Georgia,serif;letter-spacing:-.045em;margin:0 0 16px}
.bb-archive article{padding:28px 0;border-top:1px solid var(--rule);scroll-margin-top:12px}
.bb-archive article:target{border-color:var(--purple)}
.bb-archive article h2 a{color:inherit}
.bb-archive .bb-index{margin:18px 0 30px}
.bb-archive article .bb-links a{text-decoration:underline}
</style></head><body class="bb-archive" id="top">
<header class="bb-news"><div class="bb-head"><a class="bb-brand" href="/">Business Bench</a>
<nav class="bb-links"><a href="/">Leaderboard</a><a href="/research">Research</a><a href="/methods">Methods</a><a href="/rss.xml">RSS</a></nav></div></header>
<main class="bb-news">
<h1>Research updates</h1>
<p>The <a href="/completion/104">11 December study</a> covers seven models and 104 tasks. The synthetic cases below explore how business rules affect the answer. They add no model scores. External studies use their own tests.</p>
<nav aria-label="Jump to a topic" class="bb-links bb-index"><a href="#one-check">Grading</a><a href="#blank-counts">Inventory</a><a href="#forecast">Next study</a><a href="#purchase-ledger">Procurement</a><a href="#nested-parts">Manufacturing</a><a href="#routing">Model watch</a></nav>
${notes.map(n => {
    const links = n.task ? [["Open the task", "/tasks/"+n.task], ["Inputs and reference files", repository+"/tree/88907bc5a0dc2070d30383136715ed54b1147b1e/tasks/desk/"+n.task]] : n.links;
    return `<article id="${n.id}">${tag(n)}<h2><a href="#${n.id}">${escape(n.title)}</a></h2>
<p>${escape(n.summary)}</p>${n.id==="one-check" ? bars() : ""}${n.detail ? `<p>${escape(n.detail)}</p>` : ""}
<div class="bb-links">${links.map(([text,href])=>`<a href="${escape(href)}">${escape(text)}</a>`).join("")}</div></article>`;
  }).join("\n")}
<a href="#top">Back to top</a></main></body></html>`;
}

// These two pages and the feed share a single set of notes. Keep the static
// study and its JavaScript intact, including the scope of interactive filters.
function addResearch(asset, path) {
  const home = path === "/";
  const rewrite = new HTMLRewriter()
    .on("head", {element(e) { e.append(`${feedLink}<style>${styles}</style>`, {html:true}); }})
    .on(home ? "main .comparison-panels" : "main article .graphic", {
      element(e) { if (home) e.after(section(), {html:true}); else e.before(section(), {html:true}); }
    });
  if (home) rewrite.on("main header.introduction", {
    element(e) {
      e.after(`<div class="bb-news bb-alert">${when(latest.date)}<a href="#research-updates">${escape(latest.title)}</a></div>`, {html:true});
    }
  });
  const result = new Response(rewrite.transform(asset).body, {headers:asset.headers});
  for (const key of ["etag", "last-modified", "content-length", "accept-ranges"]) result.headers.delete(key);
  result.headers.set("Cache-Control","public, max-age=0, must-revalidate");
  return result;
}
