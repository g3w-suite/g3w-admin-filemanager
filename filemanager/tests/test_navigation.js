const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

const source = fs.readFileSync("filemanager/static/filemanager/js/filemanager.js", "utf8")
  .replace("  function initAll() {", "  globalThis.FileManager = G3WFileManager;\n  function initAll() {");
let cancelled;
const context = {
  document: { readyState: "loading", addEventListener() {} },
  clearTimeout: (timer) => { cancelled = timer; },
};
vm.runInNewContext(source, context);

const browser = Object.create(context.FileManager.prototype);
browser.state = {
  currentPath: "", history: [], sortBy: "name", sortOrder: "asc",
  query: "spatial", selected: new Set(),
};
browser.el = { searchInput: { value: "spatial" } };
browser.config = { endpoints: { list: "/list" } };
browser.searchTimer = 42;
let request;
browser._apiGet = async (url, params) => {
  request = params;
  return { path: params.path, parent: "", breadcrumbs: [], entries: [], counts: {} };
};
for (const method of ["_renderBreadcrumbs", "_renderEntries", "_syncNavButtons", "_syncSelectionUI", "_highlightActiveTreeNode"]) {
  browser[method] = () => {};
}
browser.toast = (message) => { throw new Error(message); };

(async () => {
  await browser.loadDirectory("", { pushHistory: false });
  assert.strictEqual(request.q, "spatial");
  await browser.loadDirectory("spatialite");
  assert.strictEqual(request.q, "");
  assert.strictEqual(browser.el.searchInput.value, "");
  assert.strictEqual(cancelled, 42);
  console.log("file manager navigation: ok");
})().catch((error) => { console.error(error); process.exitCode = 1; });
