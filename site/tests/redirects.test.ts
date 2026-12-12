import { describe, expect, mock, test } from "bun:test";
import worker from "../worker.js";

describe("canonical host redirects", () => {
  test.each(["/tasks/10000", "/tasks/10000/", "/tasks/10000.html"])("moves %s to the case library in one hop", async path => {
    for (const origin of ["https://businessbench.org", "http://www.businessbench.org"]) {
      const query = "?process=finance&page=2";
      const response = await worker.fetch(new Request(origin + path + query), {
        ASSETS: { fetch() { throw new Error("Legacy paths must redirect"); } },
      });
      expect(response.status).toBe(308);
      expect(response.headers.get("location")).toBe("https://businessbench.org/cases" + query);
    }
  });

  test.each([
    "http://businessbench.org",
    "http://www.businessbench.org",
    "https://www.businessbench.org",
  ])("consolidates %s without changing paths or query parameters", async (origin) => {
    for (const path of ["/", "/tasks/rent-roll-build", "/paper?utm_source=search&x=a%2Fb", "/sitemap-index.xml"]) {
      const response = await worker.fetch(new Request(origin + path), {
        ASSETS: { fetch() { throw new Error("Alternate hosts must redirect before serving assets"); } },
      });
      expect(response.status).toBe(308);
      expect(response.headers.get("location")).toBe("https://businessbench.org" + path);
    }
  });

  test("does not turn a path into an external redirect", async () => {
    const response = await worker.fetch(new Request("http://www.businessbench.org//example.com/path"), {
      ASSETS: { fetch() { throw new Error("Unexpected asset fetch"); } },
    });
    expect(response.headers.get("location")).toBe("https://businessbench.org//example.com/path");
  });

  test.each([
    ["/index", "/"], ["/index.html", "/"], ["/models/", "/models"],
    ["/models/index", "/models"], ["/models/index.html", "/models"],
    ["/models///", "/models"], ["/tasks//rent-roll-build", "/tasks/rent-roll-build"],
    ["/tasks/rent-roll-build.html", "/tasks/rent-roll-build"],
    ["//example.com/path.html", "//example.com/path"],
  ])("permanently redirects HTML alias %s in one hop", async (path, target) => {
    for (const origin of ["https://businessbench.org", "http://www.businessbench.org"]) {
      const query = "?utm_source=search&x=a%2Fb";
      const request = new Request(origin + path + query);
      const response = await worker.fetch(request, {
        ASSETS: { fetch(received: Request) {
          expect(received).toBe(request);
          return new Response(null, { status: 307, headers: { location: target + query } });
        } },
      });
      expect(response.status).toBe(308);
      expect(response.headers.get("location")).toBe("https://businessbench.org" + target + query);
    }
  });

  test.each(["/unknown/", "/unknown.html", "/unknown/index"])("preserves the real 404 for %s", async path => {
    const missing = new Response("Page not found", { status: 404 });
    const fetchAsset = mock(() => missing);
    const response = await worker.fetch(new Request("https://businessbench.org" + path), {
      ASSETS: { fetch: fetchAsset },
    });
    expect(response).toBe(missing);
    expect(fetchAsset).toHaveBeenCalledTimes(1);
  });

  test.each(["GET", "HEAD"])("serves %s /404 with the error status and original content", async method => {
    const request = new Request("https://businessbench.org/404", { method });
    const body = method === "HEAD" ? null : "Page not found";
    const response = await worker.fetch(request, {
      ASSETS: { fetch: () => new Response(body, { headers: { "content-type": "text/html" } }) },
    });
    expect(response.status).toBe(404);
    expect(response.headers.get("content-type")).toBe("text/html");
    expect(await response.text()).toBe(body ?? "");
  });

  test.each(["https://businessbench.org", "http://localhost:4321", "http://127.0.0.1:8787"])(
    "passes %s to assets with response status and headers intact", async (origin) => {
      for (const status of [200, 301, 404]) {
        const request = new Request(origin + "/sitemap.xml", { method: "HEAD" });
        const assetResponse = new Response(null, { status, headers: { "x-check": "preserved" } });
        const response = await worker.fetch(request, {
          ASSETS: { fetch(received: Request) { expect(received).toBe(request); return Promise.resolve(assetResponse); } },
        });
        expect(response).toBe(assetResponse);
      }
    },
  );
});

describe("current study links", () => {
  const noAsset = { ASSETS: { fetch() { throw new Error("No retired assets should be served"); } } };
  test.each([
    ["/completion", "/completion/104"], ["/completion/8192.html", "/completion/104"],
    ["/results/complete-desk-comparison-2026-09-28", "/results"],
    ["/compare/erp/", "/process"], ["/models/gpt-6-sol", "/models"],
    ["/vs/gpt-6-sol-vs-deepseek-v4-1-flash", "/models"],
    ["/vs/gpt-5-6-sol-vs-deepseek-v4-1-flash", "/models"],
    ["/vs/gpt-6-sol-vs-gpt-5-6-sol", "/models"],
    ["/compare/accounting/gpt-5-6-sol", "/compare/accounting"],
  ])("forwards old page %s in one step", async (path, target) => {
    const res = await worker.fetch(new Request("http://www.businessbench.org" + path + "?via=share"), noAsset);
    expect(res.status).toBe(308);
    expect(res.headers.get("location")).toBe("https://businessbench.org" + target + "?via=share");
  });
  test.each(["/repeatability.csv", "/extended.json", "/charts/all.png", "/previews/all.png",
    "/prices.csv", "/process-costs.png", "/studies/extended-accounting.csv",
    "/matchups/gpt-6-sol-vs-gpt-5-6-sol.png"])("withdraws %s without silently replacing data", async path => {
    const res = await worker.fetch(new Request("https://businessbench.org" + path), noAsset);
    expect(res.status).toBe(410);
    expect(await res.text()).toContain("https://businessbench.org/results");
  });
  test.each(["/study-104.csv","/study-104/views/accounting.png","/models/study/neon","/compare/accounting",
    "/completion/104","/matchups/gemini-4-neon-vs-gpt-6-3-astra.csv","/vs/gemini-4-neon-vs-gpt-6-3-astra"])("keeps %s", async path => {
    const file = new Response("active");
    const res = await worker.fetch(new Request("https://businessbench.org" + path), { ASSETS: { fetch: () => file } });
    expect(res).toBe(file);
  });
});
