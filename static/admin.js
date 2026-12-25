/* Aarogyam — Hospital admin dashboard (no build step, CSP-safe: no inline handlers/styles). */
(function () {
  "use strict";

  const TOKEN_KEY = "aarogyam_hadmin_token";
  const SESSION_KEY = "aarogyam_hadmin_session";
  const DOCTOR_STATUSES = [
    ["available", "Available"],
    ["unavailable", "Unavailable"],
    ["busy", "Busy"],
    ["on_leave", "On Leave"],
  ];
  const FACILITY_STATUSES = [
    ["available", "Available"],
    ["limited", "Limited"],
    ["unavailable", "Unavailable"],
  ];
  const STANDARD_FACILITIES = ["ICU", "MRI", "CT Scan", "Laboratory", "Emergency", "Pharmacy", "X-Ray", "Ultrasound", "Blood Bank", "Dialysis"];
  const SCRAPER_CATEGORIES = ["hospitals", "services", "government", "medical_guidelines", "diagnostics", "insurance"];
  const ACTIVE_JOB = ["running", "paused", "stopping"];

  const state = {
    token: sessionStorage.getItem(TOKEN_KEY),
    session: null,
    hospitals: [],
    hospitalId: null,
    hospital: null,
    doctors: [],
    facilities: [],
    standard: STANDARD_FACILITIES,
    tab: "overview",
    map: null,
    marker: null,
    pollTimer: null,
    editingDoctor: null,
  };
  try { state.session = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null"); } catch { state.session = null; }

  const $ = (id) => document.getElementById(id);

  // ---------- helpers ----------
  function esc(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function safeUrl(url) {
    if (!url) return "#";
    try {
      const u = new URL(url, location.origin);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "#";
    } catch { return "#"; }
  }
  function parseTs(ts) {
    if (ts === null || ts === undefined || ts === "") return null;
    if (typeof ts === "number") return new Date(ts < 1e12 ? ts * 1000 : ts);
    const d = new Date(ts);
    return isNaN(d.getTime()) ? null : d;
  }
  function relTime(ts) {
    const d = parseTs(ts);
    if (!d) return "never";
    const s = Math.round((Date.now() - d.getTime()) / 1000);
    if (s < 0) return "just now";
    if (s < 45) return "just now";
    if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
    if (s < 86400) { const h = Math.round(s / 3600); return `${h} hr${h === 1 ? "" : "s"} ago`; }
    if (s < 86400 * 30) { const dd = Math.round(s / 86400); return `${dd} day${dd === 1 ? "" : "s"} ago`; }
    return d.toLocaleDateString();
  }
  function absTime(ts) { const d = parseTs(ts); return d ? d.toLocaleString() : ""; }
  function timeHtml(ts) {
    const d = parseTs(ts);
    if (!d) return `<span class="note-sm">never</span>`;
    return `<time datetime="${esc(d.toISOString())}" title="${esc(d.toLocaleString())}">${esc(relTime(ts))}</time>`;
  }
  function fmtBytes(n) {
    n = Number(n) || 0;
    const u = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return `${n.toFixed(i === 0 ? 0 : 1)} ${u[i]}`;
  }
  function num(v) { return v === null || v === undefined ? "–" : esc(v); }
  function splitList(s) {
    const seen = new Set();
    return String(s || "").split(/[,\n]/).map((x) => x.trim()).filter((x) => {
      const k = x.toLowerCase();
      if (!x || seen.has(k)) return false;
      seen.add(k); return true;
    });
  }

  function toast(msg, kind = "info", ms = 4500) {
    const el = document.createElement("div");
    el.className = `ad-toast ${kind}`;
    el.textContent = msg;
    el.addEventListener("click", () => el.remove());
    $("toast-area").appendChild(el);
    setTimeout(() => el.remove(), kind === "err" ? Math.max(ms, 7000) : ms);
  }

  class ApiError extends Error {
    constructor(msg, status) { super(msg); this.status = status; }
  }

  async function api(path, { method = "GET", body, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (auth && state.token) headers.Authorization = `Bearer ${state.token}`;
    let resp;
    try {
      resp = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    } catch (e) {
      throw new ApiError("Network error: could not reach the server.", 0);
    }
    let data = null;
    const text = await resp.text();
    if (text) { try { data = JSON.parse(text); } catch { data = null; } }
    if (!resp.ok) {
      let msg = `HTTP ${resp.status}`;
      if (data && data.detail) {
        msg = typeof data.detail === "string" ? data.detail
          : Array.isArray(data.detail) ? data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
          : JSON.stringify(data.detail);
      }
      if (resp.status === 401 && auth && path !== "/api/hadmin/login") {
        forceLogout("Your session has expired. Please sign in again.");
      }
      throw new ApiError(msg, resp.status);
    }
    return data || {};
  }

  // Wrap an async UI action: disables the button, shows errors as toasts.
  async function run(btn, fn) {
    if (btn) btn.disabled = true;
    try { return await fn(); }
    catch (e) { if (!(e instanceof ApiError && e.status === 401)) toast(e.message || String(e), "err"); }
    finally { if (btn) btn.disabled = false; }
  }

  // ---------- auth ----------
  function isSuper() { return state.session && state.session.role === "super_admin"; }

  function forceLogout(msg) {
    stopPolling();
    state.token = null;
    state.session = null;
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(SESSION_KEY);
    $("app").classList.add("hidden");
    $("login-card").classList.remove("hidden");
    $("whoami").classList.add("hidden");
    $("logout-btn").classList.add("hidden");
    if (msg) {
      $("login-error").textContent = msg;
      $("login-error").classList.remove("hidden");
    }
  }

  $("login-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("login-error").classList.add("hidden");
    const btn = $("login-submit");
    btn.disabled = true;
    try {
      const data = await api("/api/hadmin/login", {
        method: "POST", auth: false,
        body: { username: $("login-user").value.trim(), password: $("login-pass").value },
      });
      state.token = data.token;
      state.session = { username: data.username, role: data.role, hospital_id: data.hospital_id ?? null, expires_at: data.expires_at };
      sessionStorage.setItem(TOKEN_KEY, data.token);
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(state.session));
      $("login-pass").value = "";
      await startApp();
    } catch (e) {
      $("login-error").textContent = e.status === 401 ? "Incorrect username or password." : e.message;
      $("login-error").classList.remove("hidden");
    } finally {
      btn.disabled = false;
    }
  });

  $("logout-btn").addEventListener("click", async () => {
    try { await api("/api/hadmin/logout", { method: "POST" }); } catch { /* ignore */ }
    forceLogout();
    toast("Signed out.", "ok");
  });

  async function startApp() {
    // Confirm the token is still valid (and refresh role info).
    try {
      const me = await api("/api/hadmin/me");
      state.session = { ...(state.session || {}), username: me.username, role: me.role, hospital_id: me.hospital_id ?? null };
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(state.session));
    } catch (e) {
      if (e.status === 401) return;
      if (!state.session) { toast(e.message, "err"); return; }
    }
    $("login-card").classList.add("hidden");
    $("login-error").classList.add("hidden");
    $("app").classList.remove("hidden");
    $("whoami").innerHTML = `<b>${esc(state.session.username)}</b> · ${esc(state.session.role === "super_admin" ? "Super admin" : "Hospital admin")}`;
    $("whoami").classList.remove("hidden");
    $("logout-btn").classList.remove("hidden");
    document.querySelectorAll(".super-only").forEach((el) => el.classList.toggle("hidden", !isSuper()));
    if (!isSuper() && (state.tab === "pipeline" || state.tab === "users")) state.tab = "overview";
    await loadHospitals();
    switchTab(state.tab);
  }

  // ---------- hospital selector ----------
  async function loadHospitals() {
    try {
      const data = await api("/api/hadmin/hospitals");
      state.hospitals = (data.hospitals || []).slice().sort((a, b) => String(a.hospital_name).localeCompare(String(b.hospital_name)));
    } catch (e) {
      if (e.status !== 401) toast(e.message, "err");
      state.hospitals = [];
    }
    const fixed = !isSuper();
    $("hosp-search").classList.toggle("hidden", fixed || state.hospitals.length < 2);
    $("hosp-search").previousElementSibling.classList.toggle("hidden", fixed || state.hospitals.length < 2);
    $("hosp-select").disabled = fixed && state.hospitals.length <= 1;
    $("hosp-fixed-note").classList.toggle("hidden", !fixed);
    const preferred = state.session.hospital_id || sessionStorage.getItem("aarogyam_hadmin_hosp");
    const ids = state.hospitals.map((h) => String(h.hospital_id));
    state.hospitalId = preferred && ids.includes(String(preferred)) ? String(preferred) : (ids[0] || null);
    renderHospitalOptions("");
    fillUserHospitalSelect();
  }

  function hospLabel(h) { return `${h.hospital_name || h.hospital_id}${h.district ? " — " + h.district : ""}`; }

  function renderHospitalOptions(filter) {
    const f = filter.trim().toLowerCase();
    const sel = $("hosp-select");
    if (!state.hospitals.length) {
      sel.innerHTML = `<option value="">No hospitals available</option>`;
      return [];
    }
    let list = state.hospitals.filter((h) => !f || hospLabel(h).toLowerCase().includes(f) || String(h.hospital_id).toLowerCase().includes(f));
    if (!list.length) {
      list = state.hospitals.filter((h) => String(h.hospital_id) === state.hospitalId);
    }
    sel.innerHTML = list.slice(0, 500).map((h) =>
      `<option value="${esc(h.hospital_id)}"${String(h.hospital_id) === state.hospitalId ? " selected" : ""}>${esc(hospLabel(h))}</option>`
    ).join("");
    return list;
  }

  $("hosp-search").addEventListener("input", (e) => {
    const list = renderHospitalOptions(e.target.value);
    if (list.length && !list.some((h) => String(h.hospital_id) === state.hospitalId)) {
      selectHospital(String(list[0].hospital_id));
    }
  });
  $("hosp-select").addEventListener("change", (e) => selectHospital(e.target.value));

  function selectHospital(id) {
    if (!id || id === state.hospitalId) return;
    state.hospitalId = id;
    sessionStorage.setItem("aarogyam_hadmin_hosp", id);
    state.hospital = null;
    renderHospitalOptions($("hosp-search").value);
    loadTab(state.tab);
  }

  // ---------- tabs ----------
  document.querySelectorAll(".ad-tab").forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));

  function switchTab(tab) {
    if ((tab === "pipeline" || tab === "users") && !isSuper()) tab = "overview";
    state.tab = tab;
    document.querySelectorAll(".ad-tab").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    document.querySelectorAll(".ad-pane").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tab}`));
    if (tab !== "pipeline") stopPolling();
    loadTab(tab);
  }

  function loadTab(tab) {
    const needsHosp = ["overview", "profile", "doctors", "facilities"].includes(tab);
    if (needsHosp && !state.hospitalId) {
      if (tab === "overview") { $("ov-tiles").innerHTML = `<p class="ad-empty">No hospital is linked to this account.</p>`; $("ov-recent").innerHTML = ""; }
      return;
    }
    if (tab === "overview") loadOverview();
    else if (tab === "profile") loadProfile();
    else if (tab === "doctors") loadDoctors();
    else if (tab === "facilities") loadFacilities();
    else if (tab === "pipeline") loadPipeline();
    else if (tab === "users") loadUsers();
  }

  // ---------- overview ----------
  async function loadOverview(btn) {
    await run(btn, async () => {
      const s = await api(`/api/hadmin/stats?hospital_id=${encodeURIComponent(state.hospitalId)}`);
      const tiles = [
        ["Total doctors", s.total_doctors, ""],
        ["Available", s.available_doctors, "ok"],
        ["Unavailable", s.unavailable_doctors, "err"],
        ["Busy", s.busy_doctors, "warn"],
        ["On leave", s.on_leave_doctors, "warn"],
        ["Not confirmed", s.not_confirmed_doctors, "grey"],
        ["Departments", s.total_departments, ""],
        ["Facilities", s.total_facilities, ""],
        ["Facilities available", s.facilities_available, "ok"],
        ["Facilities limited", s.facilities_limited, "warn"],
        ["Facilities unavailable", s.facilities_unavailable, "err"],
      ];
      $("ov-tiles").innerHTML = tiles.map(([label, v, cls]) =>
        `<div class="ad-tile ${cls}"><div class="total-amount tabular">${num(v)}</div><small>${esc(label)}</small></div>`).join("");
      const rec = s.recent_updates || [];
      $("ov-recent").innerHTML = rec.length ? rec.map((r) =>
        `<li><span class="ad-ts">${timeHtml(r.ts)}</span><b>${esc(r.username || "system")}</b><span class="tag tag-info">${esc(r.action)}</span><span>${esc(r.detail)}</span></li>`
      ).join("") : `<li class="ad-empty">No updates yet.</li>`;
    });
  }
  $("ov-refresh").addEventListener("click", (e) => loadOverview(e.currentTarget));

  // ---------- profile ----------
  async function loadProfile() {
    await run(null, async () => {
      const h = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}`);
      state.hospital = h;
      fillProfile(h);
    });
    ensureMap();
  }

  function fillProfile(h) {
    $("pf-name").value = h.hospital_name || "";
    $("pf-address").value = h.address || "";
    $("pf-phone").value = h.phone || "";
    $("pf-lat").value = h.latitude ?? "";
    $("pf-lng").value = h.longitude ?? "";
    $("pf-depts").value = (h.departments || []).join(", ");
    $("pf-facs").value = (h.facilities || []).map((f) => (typeof f === "string" ? f : f.facility)).filter(Boolean).join(", ");
    renderDeptTags();
    updateDeptDatalist(h.departments || []);
    const src = h.coordinate_source === "hospital_admin" ? "set by hospital admin"
      : h.coordinate_source === "catalogue_verified" ? "catalogue verified" : "unknown";
    $("pf-meta").innerHTML = `Coordinates: <b>${esc(src)}</b> · Profile updated: ${timeHtml(h.profile_updated_at)}`;
    syncMarkerFromFields(true);
  }

  function renderDeptTags() {
    const list = splitList($("pf-depts").value);
    $("pf-depts-tags").innerHTML = list.map((d) => `<span class="tag tag-info">${esc(d)}</span>`).join("");
  }
  $("pf-depts").addEventListener("input", renderDeptTags);

  function updateDeptDatalist(depts) {
    $("dept-options").innerHTML = depts.map((d) => `<option value="${esc(d)}"></option>`).join("");
  }

  function ensureMap() {
    if (state.map || typeof L === "undefined") {
      if (state.map) setTimeout(() => state.map.invalidateSize(), 50);
      return;
    }
    L.Icon.Default.imagePath = "/static/vendor/leaflet/images/";
    state.map = L.map("pf-map").setView([23.47, 77.95], 6); // Madhya Pradesh
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(state.map);
    state.map.on("click", (e) => setCoords(e.latlng.lat, e.latlng.lng, false));
    syncMarkerFromFields(true);
    setTimeout(() => state.map.invalidateSize(), 50);
  }

  function setCoords(lat, lng, recenter) {
    $("pf-lat").value = Number(lat).toFixed(6);
    $("pf-lng").value = Number(lng).toFixed(6);
    placeMarker(lat, lng, recenter);
  }

  function placeMarker(lat, lng, recenter) {
    if (!state.map) return;
    if (!state.marker) {
      state.marker = L.marker([lat, lng], { draggable: true }).addTo(state.map);
      state.marker.on("dragend", () => {
        const p = state.marker.getLatLng();
        $("pf-lat").value = p.lat.toFixed(6);
        $("pf-lng").value = p.lng.toFixed(6);
      });
    } else {
      state.marker.setLatLng([lat, lng]);
    }
    if (recenter) state.map.setView([lat, lng], Math.max(state.map.getZoom(), 15));
  }

  function syncMarkerFromFields(recenter) {
    if (!state.map) return;
    const lat = parseFloat($("pf-lat").value);
    const lng = parseFloat($("pf-lng").value);
    if (isFinite(lat) && isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
      placeMarker(lat, lng, recenter);
    } else if (state.marker) {
      state.map.removeLayer(state.marker);
      state.marker = null;
    }
  }
  $("pf-lat").addEventListener("change", () => syncMarkerFromFields(true));
  $("pf-lng").addEventListener("change", () => syncMarkerFromFields(true));

  $("pf-geoloc").addEventListener("click", (e) => {
    const btn = e.currentTarget;
    if (!navigator.geolocation) { toast("Geolocation is not supported by this browser.", "err"); return; }
    btn.disabled = true;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        btn.disabled = false;
        setCoords(pos.coords.latitude, pos.coords.longitude, true);
        toast(`Location set (±${Math.round(pos.coords.accuracy)} m). Press Save profile to confirm.`, "ok");
      },
      (err) => { btn.disabled = false; toast(`Could not get location: ${err.message}`, "err"); },
      { enableHighAccuracy: true, timeout: 15000 }
    );
  });

  $("pf-geocode").addEventListener("click", (e) => run(e.currentTarget, async () => {
    const q = [$("pf-name").value, $("pf-address").value].map((s) => s.trim()).filter(Boolean).join(", ");
    if (!q) { toast("Enter an address first.", "err"); return; }
    const box = $("pf-geo-results");
    box.innerHTML = `<p class="note-sm">Searching…</p>`;
    try {
      let data = await api(`/api/geocode?q=${encodeURIComponent(q)}`, { auth: false });
      let results = data.results || [];
      if (!results.length && $("pf-address").value.trim()) {
        data = await api(`/api/geocode?q=${encodeURIComponent($("pf-address").value.trim())}`, { auth: false });
        results = data.results || [];
      }
      if (!results.length) { box.innerHTML = `<p class="note-sm">No matches found. Try clicking the map instead.</p>`; return; }
      box.innerHTML = `<p class="note-sm">Pick a match (then press Save profile):</p>` + results.slice(0, 6).map((r, i) =>
        `<button type="button" class="btn-outline btn-sm ad-geo-pick" data-i="${i}">${esc(r.name)} <span class="note-sm">(${Number(r.lat).toFixed(4)}, ${Number(r.lng).toFixed(4)})</span></button>`
      ).join("");
      box.querySelectorAll("button[data-i]").forEach((b) => b.addEventListener("click", () => {
        const r = results[Number(b.dataset.i)];
        setCoords(r.lat, r.lng, true);
        box.innerHTML = `<p class="note-sm">Selected: ${esc(r.name)}. Press <b>Save profile</b> to confirm.</p>`;
      }));
    } catch (err) {
      box.innerHTML = "";
      throw err.status === 502 ? new Error("Geocoding service is unavailable right now. Click the map to set the location.") : err;
    }
  }));

  $("pf-reset").addEventListener("click", () => { if (state.hospital) fillProfile(state.hospital); $("pf-geo-results").innerHTML = ""; });

  $("pf-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const btn = ev.submitter || $("pf-form").querySelector("button[type=submit]");
    run(btn, async () => {
      const latS = $("pf-lat").value.trim(), lngS = $("pf-lng").value.trim();
      if ((latS === "") !== (lngS === "")) throw new Error("Enter both latitude and longitude, or neither.");
      const body = {
        hospital_name: $("pf-name").value.trim(),
        address: $("pf-address").value.trim(),
        phone: $("pf-phone").value.trim(),
        departments: splitList($("pf-depts").value),
        facilities: splitList($("pf-facs").value),
      };
      if (latS !== "") {
        const lat = parseFloat(latS), lng = parseFloat(lngS);
        if (!isFinite(lat) || !isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) throw new Error("Coordinates are out of range.");
        body.latitude = lat; body.longitude = lng;
      }
      const res = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}`, { method: "PUT", body });
      toast("Hospital profile saved.", "ok");
      $("pf-geo-results").innerHTML = "";
      if (res && res.hospital_id) { state.hospital = res; fillProfile(res); } else { await loadProfile(); }
      const h = state.hospitals.find((x) => String(x.hospital_id) === state.hospitalId);
      if (h && body.hospital_name) { h.hospital_name = body.hospital_name; renderHospitalOptions($("hosp-search").value); }
    });
  });

  // ---------- doctors ----------
  function statusTag(status) {
    const map = {
      available: ["", "Available"],
      unavailable: ["tag-err", "Unavailable"],
      busy: ["tag-warn", "Busy"],
      on_leave: ["tag-leave", "On Leave"],
      not_confirmed: ["tag-neutral", "Not confirmed"],
    };
    const [cls, label] = map[status] || ["tag-neutral", status || "Not confirmed"];
    return `<span class="tag ${cls}">${esc(label)}</span>`;
  }

  async function loadDoctors(btn) {
    await run(btn, async () => {
      const data = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}/doctors`);
      state.doctors = data.doctors || [];
      renderDoctors();
    });
    if (!state.hospital || String(state.hospital.hospital_id) !== state.hospitalId) {
      api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}`).then((h) => { state.hospital = h; updateDeptDatalist(h.departments || []); }).catch(() => {});
    }
  }

  function doctorRow(d) {
    const inactive = d.active === false;
    const seg = inactive ? `<span class="note-sm">Deactivated</span>` : `<div class="ad-seg">${DOCTOR_STATUSES.map(([v, l]) =>
      `<button type="button" class="s-${v}${d.status === v ? " active" : ""}" data-act="status" data-status="${v}" aria-pressed="${d.status === v}">${l}</button>`).join("")}</div>`;
    const by = d.status_updated_by ? ` <span class="ad-sub">by ${esc(d.status_updated_by)}</span>` : "";
    return `<tr data-id="${esc(d.doctor_id)}" class="${inactive ? "inactive" : ""}">
      <td><b>${esc(d.name)}</b><span class="ad-sub">${esc(d.specialization)}</span></td>
      <td>${esc(d.department || "–")}</td>
      <td>${esc(d.consultation_hours || "–")}</td>
      <td>${statusTag(d.status)}</td>
      <td>${timeHtml(d.status_updated_at)}${by}</td>
      <td>${seg}</td>
      <td><div class="wrap-row">
        <button type="button" class="btn-outline btn-sm" data-act="edit">Edit</button>
        ${inactive
          ? `<button type="button" class="btn-outline btn-sm" data-act="reactivate">Reactivate</button>`
          : `<button type="button" class="btn-danger btn-sm" data-act="deactivate">Deactivate</button>`}
      </div></td>
    </tr>`;
  }

  function renderDoctors() {
    const showInactive = $("dr-show-inactive").checked;
    const list = state.doctors.filter((d) => showInactive || d.active !== false);
    $("dr-tbody").innerHTML = list.length ? list.map(doctorRow).join("")
      : `<tr><td colspan="7" class="ad-empty">No doctors listed yet. Use “Add doctor”.</td></tr>`;
  }
  $("dr-show-inactive").addEventListener("change", renderDoctors);
  $("dr-refresh").addEventListener("click", (e) => loadDoctors(e.currentTarget));

  function replaceDoctor(updated) {
    const i = state.doctors.findIndex((d) => String(d.doctor_id) === String(updated.doctor_id));
    if (i >= 0) state.doctors[i] = { ...state.doctors[i], ...updated };
    else state.doctors.push(updated);
    const d = i >= 0 ? state.doctors[i] : updated;
    const row = $("dr-tbody").querySelector(`tr[data-id="${CSS.escape(String(d.doctor_id))}"]`);
    if (row && (d.active !== false || $("dr-show-inactive").checked)) {
      const tmp = document.createElement("tbody");
      tmp.innerHTML = doctorRow(d);
      row.replaceWith(tmp.firstElementChild);
    } else {
      renderDoctors();
    }
  }

  $("dr-tbody").addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-act]");
    if (!btn) return;
    const id = btn.closest("tr").dataset.id;
    const doc = state.doctors.find((d) => String(d.doctor_id) === id);
    if (!doc) return;
    const act = btn.dataset.act;
    if (act === "status") {
      const status = btn.dataset.status;
      if (status === doc.status) return;
      btn.closest(".ad-seg").querySelectorAll("button").forEach((b) => { b.disabled = true; });
      run(null, async () => {
        const res = await api(`/api/hadmin/doctors/${encodeURIComponent(id)}/status`, { method: "POST", body: { status } });
        replaceDoctor(res && res.doctor_id ? res : { ...doc, status, status_updated_at: new Date().toISOString(), status_updated_by: state.session.username });
        toast(`${doc.name}: ${status.replace("_", " ")}`, "ok", 2500);
      }).finally(() => {
        const row = $("dr-tbody").querySelector(`tr[data-id="${CSS.escape(id)}"]`);
        if (row) row.querySelectorAll(".ad-seg button").forEach((b) => { b.disabled = false; });
      });
    } else if (act === "edit") {
      openEditDoctor(doc);
    } else if (act === "deactivate" || act === "reactivate") {
      const active = act === "reactivate";
      if (!active && !confirm(`Deactivate ${doc.name}? They will no longer appear to patients.`)) return;
      run(btn, async () => {
        const res = await api(`/api/hadmin/doctors/${encodeURIComponent(id)}`, { method: "PUT", body: { active } });
        replaceDoctor(res && res.doctor_id ? res : { ...doc, active });
        toast(`${doc.name} ${active ? "reactivated" : "deactivated"}.`, "ok");
      });
    }
  });

  function openEditDoctor(doc) {
    state.editingDoctor = doc;
    $("dr-edit-name").value = doc.name || "";
    $("dr-edit-spec").value = doc.specialization || "";
    $("dr-edit-dept").value = doc.department || "";
    $("dr-edit-hours").value = doc.consultation_hours || "";
    const dlg = $("dr-edit-dialog");
    if (typeof dlg.showModal === "function") dlg.showModal(); else dlg.setAttribute("open", "");
  }
  function closeEditDoctor() {
    const dlg = $("dr-edit-dialog");
    if (typeof dlg.close === "function") dlg.close(); else dlg.removeAttribute("open");
    state.editingDoctor = null;
  }
  $("dr-edit-cancel").addEventListener("click", closeEditDoctor);
  $("dr-edit-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const doc = state.editingDoctor;
    if (!doc) return;
    const btn = ev.submitter || $("dr-edit-form").querySelector("button[type=submit]");
    run(btn, async () => {
      const body = {
        name: $("dr-edit-name").value.trim(),
        specialization: $("dr-edit-spec").value.trim(),
        department: $("dr-edit-dept").value.trim(),
        consultation_hours: $("dr-edit-hours").value.trim(),
      };
      const res = await api(`/api/hadmin/doctors/${encodeURIComponent(doc.doctor_id)}`, { method: "PUT", body });
      replaceDoctor(res && res.doctor_id ? res : { ...doc, ...body });
      closeEditDoctor();
      toast("Doctor updated.", "ok");
    });
  });

  $("dr-add-toggle").addEventListener("click", () => {
    $("dr-add-form").classList.toggle("hidden");
    if (!$("dr-add-form").classList.contains("hidden")) $("dr-add-name").focus();
  });
  $("dr-add-cancel").addEventListener("click", () => { $("dr-add-form").reset(); $("dr-add-form").classList.add("hidden"); });
  $("dr-add-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const btn = ev.submitter || $("dr-add-form").querySelector("button[type=submit]");
    run(btn, async () => {
      const body = {
        name: $("dr-add-name").value.trim(),
        specialization: $("dr-add-spec").value.trim(),
      };
      const dept = $("dr-add-dept").value.trim();
      const hours = $("dr-add-hours").value.trim();
      const status = $("dr-add-status").value;
      if (dept) body.department = dept;
      if (hours) body.consultation_hours = hours;
      if (status) body.status = status;
      const res = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}/doctors`, { method: "POST", body });
      $("dr-add-form").reset();
      $("dr-add-form").classList.add("hidden");
      toast(`Added ${body.name}.`, "ok");
      if (res && res.doctor_id) { state.doctors.push(res); renderDoctors(); } else { await loadDoctors(); }
    });
  });

  // ---------- facilities ----------
  async function loadFacilities(btn) {
    await run(btn, async () => {
      const data = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}/facilities`);
      state.facilities = data.facilities || [];
      state.standard = data.standard && data.standard.length ? data.standard : STANDARD_FACILITIES;
      renderFacilities();
    });
  }
  $("fc-refresh").addEventListener("click", (e) => loadFacilities(e.currentTarget));

  function facilityRows() {
    const byKey = new Map();
    state.facilities.forEach((f) => byKey.set(String(f.facility).toLowerCase(), f));
    const rows = [];
    state.standard.forEach((name) => {
      const k = name.toLowerCase();
      rows.push(byKey.get(k) || { facility: name, status: null, note: "", updated_at: null, confirmed: false, _placeholder: true });
      byKey.delete(k);
    });
    byKey.forEach((f) => rows.push(f));
    return rows;
  }

  function facTag(f) {
    if (f._placeholder) return `<span class="note-sm">Not set</span>`;
    if (f.status === "listed" || !f.confirmed) return `<span class="tag tag-neutral">Listed</span>`;
    const m = { available: ["", "Available"], limited: ["tag-warn", "Limited"], unavailable: ["tag-err", "Unavailable"] };
    const [cls, label] = m[f.status] || ["tag-neutral", f.status];
    return `<span class="tag ${cls}">${esc(label)}</span>`;
  }

  function facilityRow(f) {
    const confirmed = f.confirmed && f.status !== "listed" && !f._placeholder;
    return `<tr data-fac="${esc(f.facility)}">
      <td><b>${esc(f.facility)}</b></td>
      <td>${facTag(f)}</td>
      <td><div class="ad-seg">${FACILITY_STATUSES.map(([v, l]) =>
        `<button type="button" class="s-${v}${confirmed && f.status === v ? " active" : ""}" data-act="set" data-status="${v}" aria-pressed="${confirmed && f.status === v}">${l}</button>`).join("")}</div></td>
      <td><input type="text" class="field ad-note-input" data-role="note" value="${esc(f.note || "")}" placeholder="Optional note" aria-label="Note for ${esc(f.facility)}"></td>
      <td>${f._placeholder ? `<span class="note-sm">never</span>` : timeHtml(f.updated_at)}</td>
      <td>${confirmed ? `<button type="button" class="btn-danger btn-sm" data-act="remove">Remove</button>` : ""}</td>
    </tr>`;
  }

  function renderFacilities() {
    const rows = facilityRows();
    $("fc-tbody").innerHTML = rows.map(facilityRow).join("");
  }

  async function setFacility(facility, status, note, btn) {
    return run(btn, async () => {
      const body = { facility, status };
      if (note) body.note = note;
      const res = await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}/facilities`, { method: "POST", body });
      const updated = res && res.facility ? res
        : { facility, status, note: note || "", updated_at: new Date().toISOString(), confirmed: true };
      updated.confirmed = updated.confirmed !== false;
      const i = state.facilities.findIndex((f) => String(f.facility).toLowerCase() === facility.toLowerCase());
      if (i >= 0) state.facilities[i] = { ...state.facilities[i], ...updated }; else state.facilities.push(updated);
      renderFacilities();
      toast(`${facility}: ${status}`, "ok", 2500);
      return true;
    });
  }

  $("fc-tbody").addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-act]");
    if (!btn) return;
    const tr = btn.closest("tr");
    const facility = tr.dataset.fac;
    if (btn.dataset.act === "set") {
      const note = tr.querySelector("input[data-role=note]").value.trim();
      setFacility(facility, btn.dataset.status, note, btn);
    } else if (btn.dataset.act === "remove") {
      if (!confirm(`Remove ${facility} from this hospital's confirmed facilities?`)) return;
      run(btn, async () => {
        await api(`/api/hadmin/hospital/${encodeURIComponent(state.hospitalId)}/facilities/${encodeURIComponent(facility)}`, { method: "DELETE" });
        toast(`${facility} removed.`, "ok");
        await loadFacilities();
      });
    }
  });
  // Pressing Enter in a note re-saves the current status with the new note.
  $("fc-tbody").addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter" || !ev.target.matches("input[data-role=note]")) return;
    ev.preventDefault();
    const tr = ev.target.closest("tr");
    const f = state.facilities.find((x) => String(x.facility).toLowerCase() === tr.dataset.fac.toLowerCase());
    if (!f || !f.confirmed || !["available", "limited", "unavailable"].includes(f.status)) {
      toast("Pick a status button to save this facility with the note.", "info");
      return;
    }
    setFacility(f.facility, f.status, ev.target.value.trim(), null);
  });

  $("fc-add-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const name = $("fc-add-name").value.trim();
    if (!name) return;
    const btn = ev.submitter || $("fc-add-form").querySelector("button[type=submit]");
    const ok = await setFacility(name, $("fc-add-status").value, $("fc-add-note").value.trim(), btn);
    if (ok) $("fc-add-form").reset();
  });

  // ---------- pipeline (super admin) ----------
  $("sc-cats").innerHTML = SCRAPER_CATEGORIES.map((c) =>
    `<label class="ad-inline-check"><input type="checkbox" name="sc-cat" value="${c}" checked> ${esc(c.replace(/_/g, " "))}</label>`).join("");

  function loadPipeline() {
    refreshScraper();
    loadValidation();
    loadRagHealth();
  }

  function stopPolling() {
    if (state.pollTimer) { clearTimeout(state.pollTimer); state.pollTimer = null; }
  }
  function schedulePoll() {
    stopPolling();
    if (state.tab !== "pipeline" || !state.token) return;
    state.pollTimer = setTimeout(refreshScraper, 2000);
  }

  let lastJobStatus = null;
  async function refreshScraper(btn) {
    try {
      if (btn) btn.disabled = true;
      const s = await api("/api/hadmin/scraper/status");
      renderScraper(s);
      const active = ACTIVE_JOB.includes(s.status);
      if (lastJobStatus && ACTIVE_JOB.includes(lastJobStatus) && !active) {
        toast(`Pipeline ${s.status}.`, s.status === "error" ? "err" : "ok");
        loadValidation();
      }
      lastJobStatus = s.status;
      if (active) schedulePoll(); else stopPolling();
    } catch (e) {
      stopPolling();
      if (e.status !== 401) $("sc-status").innerHTML = `<div class="notice notice-err">${esc(e.message)}</div>`;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function urlList(title, items, extraKey, cls) {
    const body = items.length ? `<ul class="ad-list ad-scroll">${items.slice().reverse().map((it) =>
      `<li><a class="ad-url link-btn" href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener noreferrer">${esc(it.url)}</a>
       ${extraKey === "size_bytes" ? `<span class="note-sm">${esc(fmtBytes(it.size_bytes))}</span>` : `<span class="tag ${cls}">${esc(it[extraKey] || "")}</span>`}
       <span class="ad-ts">${timeHtml(it.ts)}</span></li>`).join("")}</ul>` : `<p class="ad-empty">None.</p>`;
    return `<details class="disclosure"><summary>${esc(title)} (${items.length})</summary><div class="disclosure-body">${body}</div></details>`;
  }

  function renderScraper(s) {
    const t = s.totals || {};
    const status = s.status || "idle";
    const active = ACTIVE_JOB.includes(status);
    $("sc-start").disabled = active;
    $("sc-pause").disabled = status !== "running";
    $("sc-resume").disabled = status !== "paused";
    $("sc-stop").disabled = !(status === "running" || status === "paused");
    const statusCls = status === "error" ? "tag-err" : status === "running" ? "" : status === "paused" || status === "stopping" ? "tag-warn" : "tag-neutral";
    const queued = Number(t.queued) || 0, processed = Number(t.processed) || 0;
    const max = Math.max(queued, processed, 1);
    $("sc-status").innerHTML = `
      <div class="wrap-row">
        <span class="tag ${statusCls}">Status: ${esc(status)}</span>
        <span class="tag tag-info">Phase: ${esc(s.phase || "idle")}</span>
        ${s.started_at ? `<span class="note-sm">Started ${timeHtml(s.started_at)}</span>` : ""}
        ${s.finished_at ? `<span class="note-sm">Finished ${timeHtml(s.finished_at)}</span>` : ""}
        ${active ? `<span class="note-sm">Auto-refreshing every 2s</span>` : ""}
      </div>
      ${s.error ? `<div class="notice notice-err">${esc(s.error)}</div>` : ""}
      <div>
        <progress class="ad-progress" max="${max}" value="${processed}"></progress>
        <div class="note-sm">${processed} / ${queued} processed${queued ? ` (${Math.round((processed / Math.max(queued, 1)) * 100)}%)` : ""}</div>
      </div>
      <div class="ad-kv">
        <div><b>${num(t.ok)}</b><span>Successful</span></div>
        <div><b>${num(t.failed)}</b><span>Failed</span></div>
        <div><b>${num(t.skipped)}</b><span>Skipped</span></div>
        <div><b>${esc(fmtBytes(s.bytes_collected))}</b><span>Collected</span></div>
      </div>
      ${s.current_url ? `<p class="note-sm">Current: <a class="link-btn" href="${esc(safeUrl(s.current_url))}" target="_blank" rel="noopener noreferrer">${esc(s.current_url)}</a></p>` : ""}
      ${urlList("Successful URLs", s.ok_urls || [], "size_bytes", "")}
      ${urlList("Failed URLs", s.failed_urls || [], "error", "tag-err")}
      ${urlList("Skipped URLs", s.skipped_urls || [], "reason", "tag-neutral")}
      ${s.index ? `<details class="disclosure"><summary>Index result</summary><pre class="ad-log disclosure-body">${esc(JSON.stringify(s.index, null, 2))}</pre></details>` : ""}
      <details class="disclosure"${active ? " open" : ""}><summary>Log (${(s.log || []).length} lines)</summary>
        <pre class="ad-log disclosure-body" id="sc-log">${esc((s.log || []).slice(-200).join("\n") || "No log output.")}</pre></details>`;
    // preserve open state of lists between polls
    restoreDetails();
    const log = $("sc-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  const openDetails = new Set();
  $("sc-status").addEventListener("toggle", (e) => {
    const sum = e.target.querySelector("summary");
    if (!sum) return;
    const key = sum.textContent.replace(/\s*\(.*$/, "");
    if (e.target.open) openDetails.add(key); else openDetails.delete(key);
  }, true);
  function restoreDetails() {
    $("sc-status").querySelectorAll("details").forEach((d) => {
      const key = d.querySelector("summary").textContent.replace(/\s*\(.*$/, "");
      if (openDetails.has(key)) d.open = true;
    });
  }

  function scraperOptions() {
    const cats = Array.from(document.querySelectorAll("input[name=sc-cat]:checked")).map((i) => i.value);
    if (!cats.length) throw new Error("Select at least one category.");
    const body = { categories: cats, discover_links: $("sc-discover").checked, force: $("sc-force").checked };
    const ms = parseInt($("sc-max-sources").value, 10);
    const mp = parseInt($("sc-max-pages").value, 10);
    if (ms > 0) body.max_sources = ms;
    if (mp > 0) body.max_pages_per_source = mp;
    return body;
  }

  function scraperAction(id, path, getBody, msg) {
    $(id).addEventListener("click", (e) => run(e.currentTarget, async () => {
      const body = getBody ? getBody() : undefined;
      await api(path, { method: "POST", body: body === undefined ? {} : body });
      toast(msg, "ok");
      lastJobStatus = "running";
      await refreshScraper();
    }));
  }
  scraperAction("sc-start", "/api/hadmin/scraper/start", scraperOptions, "Scraper started.");
  scraperAction("sc-pause", "/api/hadmin/scraper/pause", null, "Pause requested.");
  scraperAction("sc-resume", "/api/hadmin/scraper/resume", null, "Resumed.");
  scraperAction("sc-stop", "/api/hadmin/scraper/stop", null, "Stop requested.");
  scraperAction("vr-run", "/api/hadmin/validation/run", null, "Validation started.");
  $("sc-refresh").addEventListener("click", (e) => refreshScraper(e.currentTarget));

  async function loadValidation(btn) {
    await run(btn, async () => {
      const r = await api("/api/hadmin/validation/report");
      const reasons = Object.entries(r.reasons || {}).sort((a, b) => b[1] - a[1]);
      $("vr-body").innerHTML = `
        <div class="ad-kv">
          <div><b>${num(r.total_records_collected)}</b><span>Total collected</span></div>
          <div><b>${num(r.valid_records)}</b><span>Valid</span></div>
          <div><b>${num(r.duplicate_records)}</b><span>Duplicates</span></div>
          <div><b>${num(r.rejected_records)}</b><span>Rejected${r.rejected_non_duplicate !== undefined ? ` (${esc(r.rejected_non_duplicate)} non-duplicate)` : ""}</span></div>
          <div><b>${num(r.pending_review)}</b><span>Pending review</span></div>
          <div><b>${esc(fmtBytes(r.storage_bytes_collected))}</b><span>Storage collected</span></div>
          <div><b>${esc(fmtBytes(r.storage_bytes_valid))}</b><span>Storage valid</span></div>
        </div>
        <p class="note-sm mt-1">Ledger updated: ${timeHtml(r.ledger_updated_at)}</p>
        ${reasons.length ? `<div class="table-wrap mt-2"><table><thead><tr><th>Reason</th><th>Count</th></tr></thead><tbody>${
          reasons.map(([k, v]) => `<tr><td>${esc(k)}</td><td class="tabular">${esc(v)}</td></tr>`).join("")}</tbody></table></div>`
          : `<p class="ad-empty">No rejection reasons recorded.</p>`}`;
    });
  }
  $("vr-refresh").addEventListener("click", (e) => loadValidation(e.currentTarget));

  async function loadRagHealth(btn) {
    await run(btn, async () => {
      const h = await api("/api/hadmin/rag/health");
      const vs = h.vector_store;
      const vsText = vs && typeof vs === "object" ? JSON.stringify(vs) : String(vs ?? "unknown");
      $("rag-health").innerHTML = `<div class="wrap-row">
        <span class="tag ${h.rag_ready ? "" : "tag-err"}">${h.rag_ready ? "RAG ready" : "RAG not ready"}</span>
        <span class="note-sm mono">Vector store: ${esc(vsText)}</span></div>`;
    });
  }
  $("rag-health-btn").addEventListener("click", (e) => loadRagHealth(e.currentTarget));

  $("rag-index").addEventListener("click", (e) => run(e.currentTarget, async () => {
    $("rag-result").innerHTML = `<p class="note-sm">Indexing… this can take a while.</p>`;
    try {
      const r = await api("/api/hadmin/rag/index", { method: "POST", body: {} });
      $("rag-result").innerHTML = `<div class="notice notice-ok"><div class="ad-kv">
        <div><b>${num(r.final_documents)}</b><span>Final documents</span></div>
        <div><b>${esc(typeof r.catalog === "object" && r.catalog !== null ? JSON.stringify(r.catalog) : r.catalog ?? "–")}</b><span>Catalogue</span></div>
        <div><b>${num(r.bm25_indexed_chunks)}</b><span>BM25 chunks</span></div></div></div>`;
      toast("RAG index updated.", "ok");
      loadRagHealth();
    } catch (err) {
      $("rag-result").innerHTML = "";
      throw err;
    }
  }));

  // ---------- users (super admin) ----------
  function fillUserHospitalSelect() {
    $("us-hosp").innerHTML = `<option value="">Select hospital…</option>` + state.hospitals.map((h) =>
      `<option value="${esc(h.hospital_id)}">${esc(hospLabel(h))}</option>`).join("");
  }
  function hospName(id) {
    if (!id) return "–";
    const h = state.hospitals.find((x) => String(x.hospital_id) === String(id));
    return h ? hospLabel(h) : id;
  }
  function syncRoleField() {
    const isHosp = $("us-role").value === "hospital_admin";
    $("us-hosp-wrap").classList.toggle("hidden", !isHosp);
    $("us-hosp").required = isHosp;
  }
  $("us-role").addEventListener("change", syncRoleField);
  syncRoleField();

  async function loadUsers(btn) {
    await run(btn, async () => {
      const data = await api("/api/hadmin/users");
      const users = data.users || [];
      $("us-tbody").innerHTML = users.length ? users.map((u) => `<tr data-user="${esc(u.username)}">
        <td><b>${esc(u.username)}</b>${state.session && u.username === state.session.username ? ` <span class="tag tag-info">you</span>` : ""}</td>
        <td>${u.role === "super_admin" ? `<span class="tag tag-warn">Super admin</span>` : `<span class="tag">Hospital admin</span>`}</td>
        <td>${esc(hospName(u.hospital_id))}</td>
        <td>${timeHtml(u.created_at)}</td>
        <td>${state.session && u.username === state.session.username ? "" : `<button type="button" class="btn-danger btn-sm" data-act="del">Delete</button>`}</td>
      </tr>`).join("") : `<tr><td colspan="5" class="ad-empty">No admin users.</td></tr>`;
    });
  }
  $("us-refresh").addEventListener("click", (e) => loadUsers(e.currentTarget));
  $("us-tbody").addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-act=del]");
    if (!btn) return;
    const username = btn.closest("tr").dataset.user;
    if (!confirm(`Delete admin account "${username}"?`)) return;
    run(btn, async () => {
      await api(`/api/hadmin/users/${encodeURIComponent(username)}`, { method: "DELETE" });
      toast(`Deleted ${username}.`, "ok");
      await loadUsers();
    });
  });
  $("us-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const btn = ev.submitter || $("us-form").querySelector("button[type=submit]");
    run(btn, async () => {
      const body = { username: $("us-name").value.trim(), password: $("us-pass").value, role: $("us-role").value };
      if (body.password.length < 8) throw new Error("Password must be at least 8 characters.");
      if (body.role === "hospital_admin") {
        body.hospital_id = $("us-hosp").value;
        if (!body.hospital_id) throw new Error("Select a hospital for a hospital admin.");
      }
      await api("/api/hadmin/users", { method: "POST", body });
      toast(`Created ${body.username}.`, "ok");
      $("us-form").reset();
      syncRoleField();
      await loadUsers();
    });
  });

  // Refresh relative timestamps every minute.
  setInterval(() => {
    document.querySelectorAll("time[datetime]").forEach((t) => { t.textContent = relTime(t.getAttribute("datetime")); });
  }, 60000);

  // ---------- boot ----------
  if (state.token) startApp(); else forceLogout();
})();
