/* Web Worker hosting Pyodide so AI search never freezes the Canvas UI. */

const PYODIDE_INDEX = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
let pyodide = null;
let defaultModelJson = null;

async function ensureDirs(path) {
  const parts = path.split("/").slice(0, -1);
  let cur = "";
  for (const part of parts) {
    cur = cur ? `${cur}/${part}` : part;
    try {
      pyodide.FS.mkdir(cur);
    } catch (_err) {
      // Directory already exists
    }
  }
}

async function initPyodide() {
  self.postMessage({ type: "progress", message: "Downloading Pyodide runtime..." });
  importScripts(`${PYODIDE_INDEX}pyodide.js`);
  pyodide = await loadPyodide({ indexURL: PYODIDE_INDEX });

  self.postMessage({ type: "progress", message: "Loading Metrason Python engine..." });
  const manifestResp = await fetch("../py/manifest.json");
  if (!manifestResp.ok) {
    throw new Error(`Missing web/py/manifest.json (run python scripts/build_pages.py). HTTP ${manifestResp.status}`);
  }
  const manifest = await manifestResp.json();

  await Promise.all(
    manifest.python_files.map(async (rel) => {
      const resp = await fetch(`../py/${rel}`);
      if (!resp.ok) throw new Error(`Failed to fetch ../py/${rel}: HTTP ${resp.status}`);
      const code = await resp.text();
      await ensureDirs(rel);
      pyodide.FS.writeFile(rel, code);
    })
  );

  if (manifest.default_model) {
    const modelResp = await fetch(`../py/${manifest.default_model}`);
    if (modelResp.ok) {
      defaultModelJson = await modelResp.text();
    }
  }

  await pyodide.runPythonAsync(`
import sys
if "." not in sys.path:
    sys.path.insert(0, ".")
from metrason import bridge
`);

  return { modelLoaded: Boolean(defaultModelJson) };
}

self.onmessage = async (event) => {
  const { id, type, payload } = event.data;
  try {
    if (type === "init") {
      const res = await initPyodide();
      self.postMessage({ id, ok: true, result: res });
      return;
    }

    if (!pyodide) {
      throw new Error("Pyodide not initialized yet");
    }

    const reqPayload = { ...(payload || {}) };
    if (type === "ai_move" && defaultModelJson && !reqPayload.model_json) {
      reqPayload.model_json = defaultModelJson;
    }

    pyodide.globals.set("_bridge_cmd", type);
    pyodide.globals.set("_bridge_payload", JSON.stringify(reqPayload));
    const jsonOut = await pyodide.runPythonAsync("bridge.json_call(_bridge_cmd, _bridge_payload)");
    self.postMessage({ id, ok: true, result: JSON.parse(jsonOut) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: err && err.message ? err.message : String(err) });
  }
};
