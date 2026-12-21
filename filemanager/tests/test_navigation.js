const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

const source = fs.readFileSync("filemanager/static/filemanager/js/filemanager.js", "utf8")
  .replace("  function initAll() {", "  globalThis.FileManager = G3WFileManager;\n  function initAll() {");
let cancelled;
const context = {
  document: { readyState: "loading", addEventListener() {} },
  clearTimeout: (timer) => { cancelled = timer; },
  setTimeout() {},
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
  const pending = {};
  browser._apiGet = (url, params) => new Promise((resolve) => { pending[params.path] = resolve; });
  const first = browser.loadDirectory("first");
  const second = browser.loadDirectory("second");
  const result = (path) => ({ path, parent: "", breadcrumbs: [], entries: [], counts: {} });
  pending.second(result("second"));
  await second;
  pending.first(result("first"));
  await first;
  assert.strictEqual(browser.state.currentPath, "second");

  class Element {
    constructor(tag) {
      this.tagName = tag;
      this.children = [];
      this.handlers = {};
      this.style = {};
      this.classList = { add() {}, remove() {} };
      this.attributes = {};
    }
    set innerHTML(value) { this.children = []; }
    appendChild(child) { this.children.push(child); }
    setAttribute(name, value) { this.attributes[name] = value; }
    addEventListener(name, handler) { this.handlers[name] = handler; }
    querySelectorAll() { return this.children; }
  }
  context.document.createElement = (tag) => new Element(tag);
  browser.config = {
    endpoints: { upload: "/upload", tree: "/tree" },
    rootLabel: "Root", maxUploadSize: 1024, i18n: {},
  };
  browser.i18n = {};
  browser.state.currentPath = "original";
  browser.loadDirectory = async () => {};
  browser.toast = () => {};
  let modal;
  browser._openModal = (options) => {
    modal = { header: new Element("div"), body: new Element("div"), footer: new Element("div") };
    if (options.buildHeaderActions) options.buildHeaderActions(modal.header);
    if (options.buildBody) options.buildBody(modal.body);
    if (options.buildFooter) options.buildFooter(modal.footer);
  };
  const destinations = [];
  let finishFirst;
  browser._uploadSingleFileXhr = (file, mode, path) => {
    destinations.push(path);
    return destinations.length === 1
      ? new Promise((resolve) => { finishFirst = resolve; })
      : Promise.resolve({ status: "uploaded" });
  };
  browser.openUploadModal([{ name: "a.txt", size: 1 }, { name: "b.txt", size: 1 }]);
  const upload = modal.footer.children[2].handlers.click();
  browser.state.currentPath = "other";
  finishFirst({ status: "uploaded" });
  await upload;
  assert.deepStrictEqual(destinations, ["original", "original"]);

  browser._apiGet = async () => ({ nodes: [{ name: "Folder", path: "folder", children: [] }] });
  await browser.promptTransfer([{ path: "a.txt" }], "copy");
  const picker = modal.body.children[1];
  assert.strictEqual(picker.children[1].tagName, "button");
  picker.children[1].handlers.click();
  assert.strictEqual(picker.children[1].attributes["aria-pressed"], "true");

  context.fetch = async () => ({
    ok: false,
    json: async () => ({ ok: false, error: "cleanup failed", completed: true }),
  });
  browser._csrfToken = () => "";
  await assert.rejects(browser._apiPostJson("/transfer", {}), (error) =>
    error.message === "cleanup failed" && error.operationCompleted === true
  );
  let closed = false;
  let refreshed = false;
  browser.closeModal = () => { closed = true; };
  browser.refreshTree = async () => { refreshed = true; };
  browser._apiPostJson = async () => {
    const error = new Error("cleanup failed");
    error.operationCompleted = true;
    throw error;
  };
  await modal.footer.children[1].handlers.click();
  assert.strictEqual(closed, true);
  assert.strictEqual(refreshed, true);

  let dragRefreshed = false;
  browser.refreshAll = async ({ notify }) => { dragRefreshed = notify === false; };
  browser._readInternalDrag = () => [{ path: "source/a.txt", is_dir: false }];
  const dropTarget = new Element("div");
  browser._bindInternalDropTarget(dropTarget, "destination");
  await dropTarget.handlers.drop({ preventDefault() {}, stopPropagation() {} });
  assert.strictEqual(dragRefreshed, true);
  console.log("file manager navigation: ok");
})().catch((error) => { console.error(error); process.exitCode = 1; });
