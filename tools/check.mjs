// Runs every quality gate in order and prints a PASS/FAIL table. It does not stop at the first failure.
// Arguments are passed as arrays (no shell interpolation of user input).
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";
const gates = [
  ["web lint", ["run", "lint"]],
  ["web types", ["run", "typecheck"]],
  ["web tests + coverage", ["run", "test:coverage"]],
  ["web build", ["run", "build"]],
  ["python lint", ["run", "lint:py"]],
  ["python types", ["run", "types:py"]],
  ["python tests + coverage", ["run", "test:py"]],
  ["docs links + wording", ["run", "docs:check"]],
  ["browser tests", ["run", "test:browser"]],
];
const skipBrowser = process.argv.includes("--no-browser");

const results = gates.map(([name, args]) => {
  if (skipBrowser && name === "browser tests") return [name, "SKIP"];
  console.log(`\n=== ${name}`);
  const run = spawnSync(npm, args, { cwd: root, stdio: "inherit", shell: process.platform === "win32" });
  return [name, run.status === 0 ? "PASS" : "FAIL"];
});

console.log("\nSummary");
for (const [name, status] of results) console.log(`${status.padEnd(5)} ${name}`);
console.log("Run model-backed browser journeys, evaluation replays and the container smoke test separately.");
process.exit(results.every(([, status]) => status !== "FAIL") ? 0 : 1);
