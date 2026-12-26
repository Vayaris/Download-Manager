// ============================================================
//  Download Manager — Shared API helpers
//  Loaded before app.js / settings.js / account.js
// ============================================================

// ---- HTML escaping ----

function escHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// ---- Formatters ----

function formatSize(bytes) {
  if (!bytes || bytes === 0) return "\u2014";
  const k = 1024;
  const french = typeof getLang === "function" && getLang() === "fr";
  const sizes = french
    ? ["o", "Ko", "Mo", "Go", "To", "Po"]
    : ["B", "KB", "MB", "GB", "TB", "PB"];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1);
  return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
}

function formatSpeed(bps) {
  if (!bps || bps === 0) return "\u2014";
  const french = typeof getLang === "function" && getLang() === "fr";
  const units = french ? ['o/s', 'Kio/s', 'Mio/s', 'Gio/s'] : ['B/s', 'KiB/s', 'MiB/s', 'GiB/s'];
  const index = Math.min(3, Math.max(0, Math.floor(Math.log(bps) / Math.log(1024))));
  return (bps / Math.pow(1024, index)).toFixed(1) + ' ' + units[index];
}

// ---- Auth token helper ----

function getAuthToken() {
  return "";
}

// ---- API fetch helper ----

function userFacingError(value) {
  if (typeof value !== "string") return value;
  const fr = typeof getLang === "function" && getLang() === "fr";
  const messages = {
    DM_PAUSE_PENDING: ["Pause not confirmed. Check the transfer.", "Pause non confirmée. Vérifiez le transfert."],
    DM_STOP_PENDING: ["Stop not confirmed. Check the transfer before retrying.", "Arrêt non confirmé. Vérifiez le transfert avant de réessayer."],
    DM_CLEANUP_FAILED: ["Stopped. Check folder permissions before retrying cleanup.", "Transfert arrêté. Vérifiez les droits du dossier avant de réessayer le nettoyage."],
    DM_RESUME_PENDING: ["Resume not confirmed. Check the engine.", "Reprise non confirmée. Vérifiez le moteur."]
  };
  if (Object.hasOwn(messages, value)) return messages[value][fr ? 1 : 0];
  const ref = /^DM_SERVICE:[a-z_0-9]+:([a-f0-9]{8})$/.exec(value);
  if (!ref) return value;
  return (fr ? "Opération impossible. Voir les diagnostics, réf. " : "Operation failed. See diagnostics, reference ") + ref[1];
}

const apiFetch = {
  token: "",

  _headers() {
    const h = { "Content-Type": "application/json" };
    if (this.token) h["Authorization"] = `Bearer ${this.token}`;
    return h;
  },

  _handleUnauth() {
    // Pages can override this
  },

  async _request(url, opts) {
    const r = await fetch(url, { credentials: "same-origin", ...opts });
    if (r.status === 401) {
      this._handleUnauth();
      throw new Error("Unauthorized");
    }
    if (!r.ok) {
      const text = await r.text();
      let msg = text;
      try {
        const json = JSON.parse(text);
        if (typeof json.detail === "string") {
          msg = json.detail;
        } else if (Array.isArray(json.detail)) {
          // Pydantic validation errors
          msg = json.detail.map(e => e.msg || e.message || JSON.stringify(e)).join(", ");
        }
      } catch {}
      // Truncate very long messages (e.g. magnet URIs echoed back)
      if (msg.length > 200) msg = msg.slice(0, 197) + "…";
      throw new Error(userFacingError(msg));
    }
    const result = await r.json();
    if (result && typeof result === "object") {
      for (const key of ["error", "message", "detail"]) {
        if (typeof result[key] === "string") result[key] = userFacingError(result[key]);
      }
    }
    return result;
  },

  async get(url) {
    return this._request(url, { headers: this._headers() });
  },

  async post(url, body) {
    return this._request(url, { method: "POST", headers: this._headers(), body: JSON.stringify(body) });
  },

  async put(url, body) {
    return this._request(url, { method: "PUT", headers: this._headers(), body: JSON.stringify(body) });
  },

  async del(url, body) {
    const opts = { method: "DELETE", headers: this._headers() };
    if (body !== undefined) opts.body = JSON.stringify(body);
    return this._request(url, opts);
  },
};
