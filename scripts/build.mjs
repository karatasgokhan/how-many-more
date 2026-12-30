// Puts the page, the Python and SQL files, and the Python runtime side by side in dist/.
// Nothing is translated or bundled: the browser runs the same files the command line does.
import { cpSync, mkdirSync, rmSync } from "node:fs";

rmSync("dist", { recursive: true, force: true });
mkdirSync("dist/runtime", { recursive: true });
cpSync("web", "dist", { recursive: true });

mkdirSync("dist/python");
for (const file of ["limit.sql", "calculator.py", "sample_data.py", "page.py"]) {
  cpSync(`python/${file}`, `dist/python/${file}`);
}

for (const file of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]) {
  cpSync(`node_modules/pyodide/${file}`, `dist/runtime/${file}`);
}
