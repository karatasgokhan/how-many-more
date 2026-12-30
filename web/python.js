// Starts Python in the browser and loads the calculator's own files into it.

const FILES = ["limit.sql", "calculator.py", "sample_data.py", "page.py"];

/**
 * @param loadPyodide the runtime's own start function
 * @param options     passed to it as they are
 * @param read        returns the text of one of FILES
 */
export async function startCalculator(loadPyodide, options, read) {
  const [python, ...texts] = await Promise.all([loadPyodide(options), ...FILES.map(read)]);
  python.FS.mkdir("/calculator");
  FILES.forEach((name, i) => python.FS.writeFile(`/calculator/${name}`, texts[i]));
  python.runPython("import sys; sys.path.insert(0, '/calculator')");
  const page = python.pyimport("page");
  return {
    ...JSON.parse(page.start()),
    run: (week, plan) => JSON.parse(page.run(JSON.stringify({ week, plan }))),
  };
}
