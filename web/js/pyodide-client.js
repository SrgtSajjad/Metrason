/**
 * Promise-based client communicating with the Pyodide Web Worker.
 */
export class PyodideClient {
  constructor() {
    this.worker = new Worker("js/pyodide-worker.js");
    this.nextId = 1;
    this.pending = new Map();
    this.onProgress = null;

    this.worker.onmessage = (event) => {
      const data = event.data;
      if (data.type === "progress") {
        if (this.onProgress) this.onProgress(data.message);
        return;
      }
      const entry = this.pending.get(data.id);
      if (!entry) return;
      this.pending.delete(data.id);
      if (data.ok) {
        entry.resolve(data.result);
      } else {
        entry.reject(new Error(data.error));
      }
    };

    this.worker.onerror = (err) => {
      for (const entry of this.pending.values()) {
        entry.reject(new Error(err.message || "Worker error"));
      }
      this.pending.clear();
    };
  }

  _call(type, payload = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ id, type, payload });
    });
  }

  init(onProgress) {
    this.onProgress = onProgress;
    return this._call("init");
  }

  newGame(config, seed) {
    return this._call("new_game", { config, seed });
  }

  applyAction(action) {
    return this._call("apply_action", { action });
  }

  aiMove({ agentSpec, depth, timeLimitMs, seed }) {
    return this._call("ai_move", {
      agent_spec: agentSpec,
      depth,
      time_limit_ms: timeLimitMs,
      seed,
    });
  }
}
