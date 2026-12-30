import { expect, test } from "bun:test";
import worker from "./worker.js";
import attempts from "./src/data/study104.json";

const origin = "https://businessbench.org";
const page = body => `<html><head></head><body><main>${body}</main></body></html>`;
const home = page('<header class="introduction"><p>Intro</p></header><div class="comparison-panels">Table</div><section id="examples">Examples</section>');
const research = page('<article><p class="lede">Study</p><nav class="article-links">links</nav><a class="graphic">Plot</a></article>');
const html = (body, status = 200) => new Response(body, { status, headers: { "content-type": "text/html; charset=utf-8" } });
const request = (path, asset, method = "GET") => worker.fetch(new Request(origin + path, { method }), {
  ASSETS: { fetch() {
    if (!asset) throw Error("Unexpected asset lookup for " + path);
    return asset;
  } },
});

test("the December headline counts graded failures separately from ungraded attempts", async () => {
  const counts = attempts.reduce((out, {status}) => ({ ...out, [status]: (out[status] ?? 0) + 1 }), {});
  expect(counts).toEqual({ pass: 593, fail: 114, cutoff: 18, format: 3 });
  const short = attempts.filter(a => a.status === "fail" && a.required - a.met === 1);
  expect(short).toHaveLength(70);
  expect(new Set(short.map(a => a.task)).size).toBe(39);
  const content = await (await request("/", html(home))).text();
  const text = content.replace(/<style[^>]*>[\s\S]*?<\/style>/gi, "").replace(/<[^>]+>/g, " ");
  expect(text).toMatch(/\b70\b/);
  expect(text).toMatch(/\b114\b/);
});

test.each([["/?process=accounting", home, "Table"], ["/research", research, "Plot"]])(
  "inserts one research section and keeps the existing content at %s", async (path, body, original) => {
    const response = await request(path, html(body));
    expect(response.status).toBe(200);
    const output = await response.text();
    expect(output.match(/id="research-updates"/g)).toHaveLength(1);
    expect(output).toMatch(/href="\/updates["#]/);
    expect(output).toContain(original);
  }
);

test.each([["/updates", "text/html"], ["/rss.xml", "xml"]])(
  "%s serves GET and HEAD without a static asset", async (path, type) => {
    for (const method of ["GET", "HEAD"]) {
      const response = await request(path, undefined, method);
      expect(response.status).toBe(200);
      expect(response.headers.get("content-type")).toContain(type);
      expect((await response.text()).length > 0).toBe(method === "GET");
    }
  }
);

test("every RSS entry has its own identifier and a working archive permalink", async () => {
  const rss = await (await request("/rss.xml")).text();
  const archive = await (await request("/updates")).text();
  const items = [...rss.matchAll(/<item>([\s\S]*?)<\/item>/g)].map(m => m[1]);
  expect(items).toHaveLength(20);
  const values = tag => items.map(item => item.match(new RegExp(`<${tag}[^>]*>([^<]+)</${tag}>`))[1]);
  expect(new Set(values("guid")).size).toBe(items.length);
  const links = values("link");
  expect(new Set(links).size).toBe(items.length);
  for (const link of links) {
    const url = new URL(link);
    expect(url.origin + url.pathname).toBe(origin + "/updates");
    expect(url.hash.length).toBeGreaterThan(1);
    expect(archive).toContain(`id="${url.hash.slice(1)}"`);
  }
  const dates = values("pubDate").map(Date.parse);
  expect(dates.every(Number.isFinite)).toBe(true);
  expect(dates).toEqual([...dates].sort((a, b) => b - a));
  const day = stamp => new Date(stamp).toISOString().slice(0, 10);
  expect(day(dates[0])).toBe("2026-12-30");
  expect(day(dates.at(-1))).toBe("2026-12-14");
});

test("existing errors and unrelated assets are untouched", async () => {
  for (const [path, status] of [["/research", 404], ["/missing", 404], ["/models", 200]]) {
    const response = await request(path, html(home, status));
    expect(response.status).toBe(status);
    expect(await response.text()).toBe(home);
  }
});
