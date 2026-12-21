const nodes = ["spatialite", "original", "other", "first", "second", "destination"]
  .map((path) => ({ name: path, path, children: [] }));
const entries = [
  { name: "a.txt", path: "a.txt", is_dir: false, category: "text", size: 1 },
  { name: "source.txt", path: "source/a.txt", is_dir: false, category: "text", size: 1 },
];
window.testState = { requests: [], listParams: [], held: {}, holdPaths: [], uploads: [] };

function directory(path) {
  return {
    ok: true, path, parent: "", breadcrumbs: [], entries,
    counts: { folders: 0, files: entries.length },
  };
}

window.fetch = async (input, options = {}) => {
  const url = new URL(input, location.origin);
  testState.requests.push({
    path: url.pathname, query: url.searchParams.get("q") || "",
    directory: url.searchParams.get("path") || "", method: options.method || "GET",
    body: options.body ? JSON.parse(options.body) : null,
  });
  let data;
  if (url.pathname === "/list") {
    const path = url.searchParams.get("path") || "";
    if (testState.holdPaths.includes(path)) {
      data = await new Promise((resolve) => { testState.held[path] = resolve; });
    } else {
      data = directory(path);
    }
  } else if (url.pathname === "/tree") {
    data = { ok: true, nodes };
  } else if (url.pathname === "/transfer") {
    data = { ok: false, error: "cleanup failed", completed: true };
  } else {
    throw new Error(`Unexpected request: ${url.pathname}`);
  }
  return new Response(JSON.stringify(data), {
    status: data.ok ? 200 : 400,
    headers: { "Content-Type": "application/json" },
  });
};

window.finishDirectory = (path) => testState.held[path](directory(path));
