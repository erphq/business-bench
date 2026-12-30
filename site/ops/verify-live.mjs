// Run from the trusted installation. Never import code from the downloaded build.
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";

const routes = Object.entries(JSON.parse(await readFile(process.argv[2], "utf8")));
if (routes.length < 678) throw Error("Incomplete route manifest");
let pending = routes;
for (const delay of [0, 5000, 15000, 30000, 60000]) {
  if (delay) await Bun.sleep(delay);
  const queue = pending.values();
  const failures = [];
  await Promise.all(Array.from({ length: 6 }, async () => {
    for (const [path, expected] of queue) {
      try {
        const url = new URL("https://businessbench.org" + path);
        if (url.origin !== "https://businessbench.org" || url.pathname !== path) throw Error("Invalid URL");
        const response = await fetch(url, { redirect: "manual", signal: AbortSignal.timeout(30000) });
        if (response.status !== expected.status) throw Error("HTTP " + response.status);
        const digest = createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex");
        if (digest !== expected.sha256) throw Error("Body differs");
      } catch (error) {
        failures.push([path, expected]);
        if (failures.length <= 10) console.error(path, error.message);
      }
    }
  }));
  pending = failures;
  console.log(`${routes.length - pending.length}/${routes.length} production routes match by HTTP status and SHA-256`);
  if (!pending.length) break;
}
if (pending.length) process.exitCode = 1;
