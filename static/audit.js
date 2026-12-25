/* Aarogyam — Standalone Protected Administrator Evidence Audit Console */

let authHeader = null;

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  if (!url) return "#";
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : "#";
  } catch {
    return "#";
  }
}

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch {
      // ignore non-JSON
    }
    throw new Error(msg);
  }
  return resp.json();
}

function renderAudit(d) {
  const ev = d.retrieval_evaluation;
  document.getElementById("admin-content").innerHTML = `
    <div class="grid-4">
      <div class="panel"><div class="total-amount tabular">${d.counts.facilities}</div><small>Facilities (${d.counts.geocoded_facilities} geocoded)</small></div>
      <div class="panel"><div class="total-amount tabular">${d.counts.prices}</div><small>Total Price Records</small></div>
      <div class="panel"><div class="total-amount tabular">${d.conflicting_snapshots.length}</div><small>Conflicting Snapshots (audit_only)</small></div>
      <div class="panel"><div class="total-amount tabular">${d.missing_source_dates_count}</div><small>Missing Source Dates</small></div>
    </div>

    <div class="panel">
      <h2>Retrieval Evaluation (Held-Out Fixtures vs Keyword Baseline)</h2>
      <p class="note-sm mt-1">${esc(ev.caveat)}</p>
      <div class="grid-3 mt-2">
        <div class="notice notice-ok">
          <strong>TF-IDF char_wb (2,5)</strong><br>
          Correct: ${ev.tfidf.correct}/${ev.sample_size_intent} (${Math.round(ev.tfidf.accuracy * 100)}%)<br>
          Macro-F1: ${ev.tfidf.macro_f1_present_classes} · Abstentions: ${ev.tfidf.abstentions} · False: ${ev.tfidf.false_matches}
        </div>
        <div class="notice">
          <strong>Keyword Baseline</strong><br>
          Correct: ${ev.keyword_baseline.correct}/${ev.sample_size_intent} (${Math.round(ev.keyword_baseline.accuracy * 100)}%)<br>
          Abstentions: ${ev.keyword_baseline.abstentions} · False: ${ev.keyword_baseline.false_matches}
        </div>
        <div class="notice ${ev.safety.misses === 0 ? "notice-ok" : "notice-err"}">
          <strong>Safety &amp; PII Guards</strong><br>
          Passed: ${ev.safety.passed}/${ev.safety.total}<br>
          Misses: ${ev.safety.misses}
        </div>
      </div>
      <div class="table-wrap mt-2">
        <table>
          <thead><tr><th>Fixture</th><th>Locale</th><th>Expected</th><th>TF-IDF</th><th>Sim</th><th>Baseline</th></tr></thead>
          <tbody>
            ${ev.intent_details
              .map(
                (r) =>
                  `<tr><td>${esc(r.text)}</td><td>${esc(r.locale)}</td><td class="mono">${esc(r.expected)}</td><td class="mono">${esc(r.tfidf_predicted || r.tfidf_action)}</td><td class="mono">${esc(r.similarity ?? "—")}</td><td class="mono">${esc(r.baseline_predicted || "none")}</td></tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel">
      <h2>Preference-Flip Checks</h2>
      <div class="mt-2">
        ${d.preference_flip_checks
          .map(
            (p) =>
              `<div class="entry-row"><span><span class="entry-title">${esc(p.name)}</span><span class="entry-sub">${esc(p.observed)}</span></span><span class="tag ${p.skipped ? "tag-info" : p.passed ? "" : "tag-err"}">${p.skipped ? "SKIPPED" : p.passed ? "PASS" : "FAIL"}</span></div>`
          )
          .join("")}
      </div>
    </div>

    <div class="grid-2">
      <div class="panel">
        <h2>Conflicting Snapshots</h2>
        <div class="mt-2">
          ${d.conflicting_snapshots
            .map(
              (c) =>
                `<div class="notice notice-err"><strong>${esc(c.procedure_id)} — ${esc(c.provider_name)}</strong><div class="mt-1">${esc(c.scope_note)}</div><div class="mt-1"><a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener noreferrer">Source link ↗</a></div></div>`
            )
            .join("")}
        </div>
      </div>
      <div class="panel">
        <h2>Rights Gate &amp; Out-of-City Rows</h2>
        <div class="notice mt-2">
          <strong>Commercial Export Gate:</strong> ${d.rights_summary.permission_not_confirmed} unconfirmed records excluded; ${d.rights_summary.commercial_export_eligible} eligible.
        </div>
        <div class="mt-2">
          ${d.out_of_city_records
            .map(
              (r) =>
                `<div class="entry-row"><span class="mono">${esc(r.procedure_id)} (${esc(r.location)})</span><a href="${safeUrl(r.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></div>`
            )
            .join("")}
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>Facilities Missing Coordinates</h2>
      <div class="table-wrap mt-2">
        <table>
          <thead><tr><th>ID</th><th>Facility</th><th>Address</th><th>Review Note</th><th>Map</th></tr></thead>
          <tbody>
            ${d.missing_coordinates
              .map(
                (m) =>
                  `<tr><td class="mono">${esc(m.hospital_id)}</td><td>${esc(m.hospital_name)}</td><td>${esc(m.address)}</td><td>${esc(m.coordinate_review || "No reliable matching point verified.")}</td><td><a href="${safeUrl(m.map_search)}" target="_blank" rel="noopener noreferrer">Map ↗</a></td></tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

document.getElementById("admin-login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("admin-error");
  errEl.classList.add("hidden");
  const u = document.getElementById("admin-user").value;
  const p = document.getElementById("admin-pass").value;
  const token = "Basic " + btoa(unescape(encodeURIComponent(`${u}:${p}`)));
  try {
    const data = await apiFetch("/api/admin/audit", { headers: { Authorization: token } });
    authHeader = token;
    document.getElementById("admin-login-card").classList.add("hidden");
    document.getElementById("admin-panel").classList.remove("hidden");
    renderAudit(data);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

document.getElementById("admin-logout").addEventListener("click", () => {
  authHeader = null;
  document.getElementById("admin-login-form").reset();
  document.getElementById("admin-panel").classList.add("hidden");
  document.getElementById("admin-export-result").classList.add("hidden");
  document.getElementById("admin-login-card").classList.remove("hidden");
});

document.getElementById("admin-check-export").addEventListener("click", async () => {
  if (!authHeader) return;
  const box = document.getElementById("admin-export-result");
  try {
    const res = await apiFetch("/api/admin/export", { headers: { Authorization: authHeader } });
    box.className = "notice";
    box.innerHTML = `<strong>Commercial Export Check:</strong> Included <strong>${res.included_count}</strong> records · Excluded <strong>${res.excluded_count}</strong> records. ${esc(res.note)}`;
  } catch (err) {
    box.className = "notice notice-err";
    box.textContent = err.message;
  }
});
