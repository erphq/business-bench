// Run with Bun after the build and integrity check. Read-only, no Cloudflare credentials.
import { createHash } from "node:crypto";
import { readdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import worker from "../worker.js";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const origin = "https://businessbench.org";
const files = await readdir(dist, { recursive: true, withFileTypes: true });
const routes = new Map();
for (const file of files) {
  if (!file.isFile()) continue;
  const path = join(file.parentPath, file.name);
  const relative = path.slice(dist.length);
  if (["_headers", "_redirects"].includes(relative)) continue;
  const route = "/" + (relative === "index.html" ? "" : relative.replace(/\.html$/, ""))
    .split("/").map(encodeURIComponent).join("/");
  if (routes.has(route)) throw Error("Duplicate output for " + route);
  routes.set(route, path);
}
for (const route of ["/", "/research", "/leaderboard", "/compare", "/sitemap-0.xml"]) {
  if (!routes.has(route)) throw Error("Missing required page " + route);
}
for (const route of ["/updates", "/rss.xml"]) {
  if (routes.has(route)) throw Error("Static file shadows Worker route " + route);
  routes.set(route, null);
}

if (routes.size < 678) throw Error("Incomplete production route set: " + routes.size);
const output = process.argv[2] === "--manifest" && process.argv[3];
if (process.argv.length > 2 && !output) throw Error("Expected --manifest <file>");
const manifest = new Map();

async function compare([route, path]) {
  const url = new URL(route, origin);
  const local = await worker.fetch(new Request(url), {
    ASSETS: {
      async fetch() {
        if (!path) throw Error("Unexpected static lookup");
        const headers = path.endsWith(".html") ? { "content-type": "text/html" } : {};
        return new Response(await readFile(path), { headers });
      },
    },
  });
  const expected = Buffer.from(await local.arrayBuffer());
  if (output) {
    if (local.status !== (route === "/404" ? 404 : 200)) throw Error("Unexpected build status " + local.status);
    manifest.set(route, { status: local.status, sha256: createHash("sha256").update(expected).digest("hex") });
    return;
  }
  for (let attempt = 1; ; attempt++) {
    try {
      const live = await fetch(url, { redirect: "manual", signal: AbortSignal.timeout(30000) });
      const actual = Buffer.from(await live.arrayBuffer());
      if (live.status !== local.status) throw Error("HTTP " + live.status + ", expected " + local.status);
      if (!actual.equals(expected)) throw Error("response differs from build");
      return;
    } catch (error) {
      if (attempt === 3 || !/timeout|socket|HTTP 5|connection/i.test(error.message)) throw error;
      await Bun.sleep(500 * attempt);
    }
  }
}

const queue = routes.entries();
let failures = 0;
await Promise.all(Array.from({ length: 6 }, async () => {
  for (const entry of queue) {
    try {
      await compare(entry);
    } catch (error) {
      console.error(entry[0], error.message);
      failures++;
    }
  }
}));
if (failures) process.exitCode = 1;
if (output) {
  if (!failures) {
    await writeFile(output, JSON.stringify(Object.fromEntries([...manifest].sort())) + "\n");
    console.log(`Recorded ${manifest.size} route expectations.`);
  }
} else {
  console.log(`${routes.size - failures}/${routes.size} routes match production by status and body bytes.`);
}
