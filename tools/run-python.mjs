// Runs the repository's virtual-environment Python with the given arguments, on Windows and Linux.
// Arguments are passed as an array (no shell), so nothing is interpolated into shell code.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const candidates = [join(root, ".venv", "Scripts", "python.exe"), join(root, ".venv", "bin", "python")];
const python = candidates.find((path) => existsSync(path));

if (!python) {
  console.error("No .venv found. Create it: python -m venv .venv, then install backend/requirements-dev.lock.txt");
  process.exit(2);
}

const child = spawn(python, process.argv.slice(2), { cwd: root, stdio: "inherit" });
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => child.kill(signal));
}
child.on("exit", (code, signal) => process.exit(code ?? (signal ? 1 : 0)));
