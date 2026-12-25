/* Aarogyam Care Finder — patient-facing discovery page. CSP-safe: no inline handlers/styles. */
(function () {
  'use strict';

  var DEFAULT_DISCLAIMER = 'This assistant helps you discover hospitals, doctors and facilities only. It is not a replacement for a medical assessment by a qualified doctor.';
  var MP_CENTER = [23.47, 77.95];

  var state = {
    lat: null, lng: null, district: '', locLabel: '',
    prevSpecialty: null, prevFacility: null,
    hospitals: [], markers: {}, userMarker: null, selectedId: null,
    chatBusy: false
  };

  // ---------- helpers ----------
  function $(id) { return document.getElementById(id); }
  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function safeUrl(u) {
    if (!u || typeof u !== 'string') return '';
    try {
      var p = new URL(u, window.location.href);
      return (p.protocol === 'http:' || p.protocol === 'https:') ? p.href : '';
    } catch (e) { return ''; }
  }
  function telHref(phone) {
    var first = String(phone || '').split(/[,/;]/)[0];
    var digits = first.replace(/[^\d+]/g, '');
    return digits.length >= 6 ? 'tel:' + digits : '';
  }
  function renderBold(text) {
    // Escape first, then convert **bold** — safe because markers survive escaping.
    return esc(text).replace(/\*\*([^*]+?)\*\*/g, '<strong>$1</strong>');
  }
  function relTime(iso) {
    if (!iso) return '';
    var t = new Date(iso).getTime();
    if (isNaN(t)) return '';
    var s = Math.round((Date.now() - t) / 1000);
    if (s < 0) s = 0;
    if (s < 60) return 'just now';
    var m = Math.round(s / 60); if (m < 60) return m + ' min ago';
    var h = Math.round(m / 60); if (h < 24) return h + ' h ago';
    var d = Math.round(h / 24); if (d < 30) return d + ' day' + (d === 1 ? '' : 's') + ' ago';
    var mo = Math.round(d / 30); if (mo < 12) return mo + ' month' + (mo === 1 ? '' : 's') + ' ago';
    var y = Math.round(mo / 12); return y + ' year' + (y === 1 ? '' : 's') + ' ago';
  }
  function hasCoords(h) {
    return h && typeof h.latitude === 'number' && typeof h.longitude === 'number' &&
      isFinite(h.latitude) && isFinite(h.longitude) && !(h.latitude === 0 && h.longitude === 0);
  }
  function fetchJSON(url, opts) {
    return fetch(url, opts).then(function (r) {
      return r.text().then(function (txt) {
        var data = null;
        try { data = txt ? JSON.parse(txt) : null; } catch (e) { data = null; }
        if (!r.ok) {
          var err = new Error((data && (data.detail || data.error)) ? String(data.detail || data.error) : ('Request failed (' + r.status + ')'));
          err.status = r.status;
          throw err;
        }
        return data || {};
      });
    });
  }
  function show(el) { el.classList.remove('hidden'); }
  function hide(el) { el.classList.add('hidden'); }

  // ---------- map ----------
  var map = null;
  function initMap() {
    if (typeof L === 'undefined') {
      $('cf-map').textContent = 'Map could not be loaded.';
      return;
    }
    L.Icon.Default.imagePath = '/static/vendor/leaflet/images/';
    map = L.map('cf-map', { scrollWheelZoom: false }).setView(MP_CENTER, 7);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);
  }
  function popupHtml(h) {
    var tel = telHref(h.phone);
    var dir = safeUrl(h.directions_url);
    var html = '<div class="cf-popup"><strong>' + esc(h.hospital_name) + '</strong>';
    if (h.address) html += '<br>' + esc(h.address);
    if (h.phone) html += '<br>' + (tel ? '<a href="' + esc(tel) + '">' + esc(h.phone) + '</a>' : esc(h.phone));
    html += '<br>';
    if (dir) html += '<a href="' + esc(dir) + '" target="_blank" rel="noopener noreferrer">Directions</a>';
    return html + '</div>';
  }
  function renderMap() {
    if (!map) return;
    Object.keys(state.markers).forEach(function (k) { map.removeLayer(state.markers[k]); });
    state.markers = {};
    var pts = [];
    state.hospitals.forEach(function (h) {
      if (!hasCoords(h)) return; // never map hospitals without coordinates
      var m = L.marker([h.latitude, h.longitude], { title: String(h.hospital_name || '') })
        .bindPopup(popupHtml(h)).addTo(map);
      m.on('click', function () { selectHospital(h.hospital_id, false); });
      state.markers[h.hospital_id] = m;
      pts.push([h.latitude, h.longitude]);
    });
    if (state.lat != null) pts.push([state.lat, state.lng]);
    if (pts.length > 1) map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 14 });
    else if (pts.length === 1) map.setView(pts[0], 12);
  }
  function renderUserMarker() {
    if (!map) return;
    if (state.userMarker) { map.removeLayer(state.userMarker); state.userMarker = null; }
    if (state.lat == null) return;
    state.userMarker = L.circleMarker([state.lat, state.lng], {
      radius: 9, color: '#ffffff', weight: 3, fillColor: '#ee9139', fillOpacity: 1
    }).bindPopup('Your location').addTo(map);
  }

  // ---------- location ----------
  function updateLocStatus() {
    var el = $('cf-loc-status');
    if (state.lat != null) el.textContent = 'Using: ' + (state.locLabel || (state.lat.toFixed(4) + ', ' + state.lng.toFixed(4)));
    else if (state.district) el.textContent = 'Using district: ' + state.district;
    else el.textContent = 'Location not set';
  }
  function geoMsg(text, isErr) {
    var el = $('cf-geo-msg');
    el.textContent = text;
    el.classList.toggle('cf-msg-err', !!isErr);
    if (text) show(el); else hide(el);
  }
  function setCoords(lat, lng, label) {
    state.lat = lat; state.lng = lng; state.locLabel = label || '';
    state.district = '';
    $('cf-district').value = '';
    clearNeedsLocation();
    updateLocStatus();
    renderUserMarker();
    if (map) map.setView([lat, lng], Math.max(map.getZoom(), 11));
  }
  function setDistrict(d) {
    state.district = d; state.lat = null; state.lng = null; state.locLabel = '';
    clearNeedsLocation();
    updateLocStatus();
    renderUserMarker();
  }
  function useGps() {
    if (!navigator.geolocation) {
      geoMsg('Location is not available in this browser. Type your town or choose a district.', true);
      $('cf-geo-q').focus();
      return;
    }
    geoMsg('Getting your location…', false);
    $('cf-gps').disabled = true;
    navigator.geolocation.getCurrentPosition(function (pos) {
      $('cf-gps').disabled = false;
      geoMsg('', false);
      setCoords(pos.coords.latitude, pos.coords.longitude, 'your GPS location');
    }, function (err) {
      $('cf-gps').disabled = false;
      var msg = err && err.code === 1
        ? 'Location permission was denied. Type your town or area below, or choose a district.'
        : 'Your location could not be determined. Type your town or area below, or choose a district.';
      geoMsg(msg, true);
      $('cf-geo-q').focus();
    }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
  }
  function geocode(q) {
    var list = $('cf-geo-results');
    list.innerHTML = ''; hide(list);
    if (!q) { geoMsg('Type a town, area or address first.', true); $('cf-geo-q').focus(); return; }
    geoMsg('Searching…', false);
    $('cf-geo-search').disabled = true;
    fetchJSON('/api/geocode?q=' + encodeURIComponent(q)).then(function (data) {
      var results = (data && data.results) || [];
      if (!results.length) {
        geoMsg('No matching places found. Try another name, or choose your district from the list.', true);
        $('cf-district').focus();
        return;
      }
      geoMsg('Choose your location:', false);
      results.forEach(function (r) {
        if (typeof r.lat !== 'number' || typeof r.lng !== 'number') return;
        var li = document.createElement('li');
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = r.name || (r.lat + ', ' + r.lng);
        b.addEventListener('click', function () {
          setCoords(r.lat, r.lng, r.name);
          list.innerHTML = ''; hide(list); geoMsg('', false);
        });
        li.appendChild(b); list.appendChild(li);
      });
      show(list);
    }).catch(function (e) {
      var msg = e.status === 502
        ? 'The location search service is unavailable right now. Please choose your district from the list instead.'
        : 'Location search failed (' + e.message + '). Please choose your district from the list instead.';
      geoMsg(msg, true);
      $('cf-district').focus();
    }).then(function () { $('cf-geo-search').disabled = false; });
  }
  function flagNeedsLocation() {
    $('cf-location').classList.add('cf-highlight');
    show($('cf-loc-prompt'));
    $('cf-location').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  function clearNeedsLocation() {
    $('cf-location').classList.remove('cf-highlight');
    hide($('cf-loc-prompt'));
  }
  function locParams() {
    var p = {};
    if (state.lat != null) { p.lat = state.lat; p.lng = state.lng; }
    else if (state.district) p.district = state.district;
    return p;
  }

  // ---------- options ----------
  function fillSelect(sel, items) {
    (items || []).forEach(function (v) {
      var o = document.createElement('option');
      o.value = v; o.textContent = v;
      sel.appendChild(o);
    });
  }
  function loadOptions() {
    fetchJSON('/api/finder/options').then(function (d) {
      fillSelect($('cf-specialty'), d.specialties);
      fillSelect($('cf-facility'), d.facilities);
      fillSelect($('cf-district'), d.districts);
    }).catch(function () {
      $('cf-results-status').textContent = 'Could not load filter options. Browsing may be limited.';
    });
  }

  // ---------- chat ----------
  function addMessage(role, html, extraClass) {
    var wrap = document.createElement('div');
    wrap.className = 'cf-msg cf-msg-' + role + (extraClass ? ' ' + extraClass : '');
    var b = document.createElement('div');
    b.className = 'cf-bubble';
    b.innerHTML = html;
    wrap.appendChild(b);
    $('cf-messages').appendChild(wrap);
    $('cf-messages').scrollTop = $('cf-messages').scrollHeight;
    return wrap;
  }
  function sourcesHtml(sources) {
    var items = (sources || []).filter(function (s) { return s && (s.title || s.organization); }).slice(0, 5);
    if (!items.length) return '';
    var out = '<div class="note-sm mt-1">Sources:</div><ul class="cf-sources">';
    items.forEach(function (s) {
      var label = esc(s.title || 'Source') + (s.organization ? ' — ' + esc(s.organization) : '');
      var u = safeUrl(s.url);
      out += '<li>' + (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener noreferrer">' + label + '</a>' : label) + '</li>';
    });
    return out + '</ul>';
  }
  function sendChat(text) {
    text = (text || '').trim();
    if (!text || state.chatBusy) return;
    state.chatBusy = true;
    $('cf-chat-send').disabled = true;
    addMessage('user', esc(text));
    $('cf-chat-input').value = '';
    var loading = addMessage('assistant', 'Searching…', 'cf-loading');
    var body = { message: text };
    var lp = locParams();
    Object.keys(lp).forEach(function (k) { body[k] = lp[k]; });
    if (state.prevSpecialty) body.previous_specialty = state.prevSpecialty;
    if (state.prevFacility) body.previous_facility = state.prevFacility;
    setResultsStatus('Searching…');
    fetchJSON('/api/assistant/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) {
      loading.remove();
      var emergency = r.emergency === true || r.intent === 'emergency';
      $('cf-emergency').classList.toggle('hidden', !emergency);
      if (emergency) $('cf-emergency').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      addMessage('assistant', renderBold(r.reply || '') + sourcesHtml(r.sources), emergency ? 'cf-msg-emergency' : '');
      $('cf-disclaimer').textContent = r.disclaimer || DEFAULT_DISCLAIMER;
      if (r.specialty) state.prevSpecialty = r.specialty;
      if (r.facility) state.prevFacility = r.facility;
      if (r.needs_location) flagNeedsLocation();
      if (Array.isArray(r.hospitals) && r.hospitals.length) {
        setHospitals(r.hospitals);
      } else {
        setResultsStatus(state.hospitals.length ? '' : 'No hospitals to show yet.');
      }
    }).catch(function (e) {
      loading.remove();
      addMessage('assistant', esc('Sorry, the assistant could not be reached (' + e.message + '). Please try again. In an emergency call 112.'), 'cf-msg-emergency');
      setResultsStatus('');
    }).then(function () {
      state.chatBusy = false;
      $('cf-chat-send').disabled = false;
    });
  }

  // ---------- browse ----------
  function browse() {
    var params = new URLSearchParams();
    var sp = $('cf-specialty').value, fa = $('cf-facility').value;
    if (sp) params.set('specialty', sp);
    if (fa) params.set('facility', fa);
    var lp = locParams();
    Object.keys(lp).forEach(function (k) { params.set(k, lp[k]); });
    params.set('limit', '20');
    setResultsStatus('Loading hospitals…');
    $('cf-browse-search').disabled = true;
    fetchJSON('/api/finder/hospitals?' + params.toString()).then(function (d) {
      setHospitals((d && d.hospitals) || []);
    }).catch(function (e) {
      setResultsStatus('Could not load hospitals: ' + e.message);
    }).then(function () { $('cf-browse-search').disabled = false; });
  }

  // ---------- cards ----------
  function setResultsStatus(t) { $('cf-results-status').textContent = t || ''; }
  function setHospitals(list) {
    state.hospitals = list || [];
    state.selectedId = null;
    renderCards();
    renderMap();
    var mapped = state.hospitals.filter(hasCoords).length;
    setResultsStatus(state.hospitals.length
      ? state.hospitals.length + ' hospital' + (state.hospitals.length === 1 ? '' : 's') + ' found' +
        (mapped < state.hospitals.length ? ' (' + (state.hospitals.length - mapped) + ' not mapped)' : '') + '.'
      : 'No hospitals matched. Try a different specialty, facility or location.');
  }
  var FAC = {
    available: ['cf-ok', 'available'], limited: ['cf-warn', 'limited'],
    unavailable: ['cf-err', 'unavailable'], listed: ['cf-grey', 'listed · not confirmed']
  };
  var DOC = {
    available: ['cf-ok', 'Available'], busy: ['cf-warn', 'Busy'], unavailable: ['cf-err', 'Unavailable'],
    on_leave: ['cf-grey', 'On leave'], not_confirmed: ['cf-grey', 'Not confirmed']
  };
  function facilityHtml(f) {
    var s = FAC[f.status] || FAC.listed;
    var upd = f.updated_at ? '<small>updated ' + esc(relTime(f.updated_at)) + '</small>' : '';
    return '<span class="cf-fac"><span class="cf-badge ' + s[0] + '" title="' + esc(f.note || '') + '">' +
      esc(f.facility) + ' · ' + esc(s[1]) + '</span>' + upd + '</span>';
  }
  function doctorRow(d) {
    var s = DOC[d.status] || DOC.not_confirmed;
    var upd = d.status_updated_at ? '<small>updated ' + esc(relTime(d.status_updated_at)) + '</small>' : '';
    return '<tr><td>' + esc(d.name) + '</td><td>' + esc(d.specialization || d.department || '') + '</td><td>' +
      esc(d.consultation_hours || '—') + '</td><td><span class="cf-badge ' + s[0] + '">' + esc(s[1]) + '</span>' + upd + '</td></tr>';
  }
  function orderedDoctors(h) {
    var matched = Array.isArray(h.matched_doctors) ? h.matched_doctors : [];
    var seen = {};
    var out = [];
    matched.concat(Array.isArray(h.doctors) ? h.doctors : []).forEach(function (d) {
      if (!d) return;
      var key = d.doctor_id != null ? 'id:' + d.doctor_id : 'n:' + d.name + '|' + d.specialization;
      if (seen[key]) return;
      seen[key] = true; out.push(d);
    });
    return out;
  }
  function cardHtml(h, idx) {
    var coords = hasCoords(h);
    var dist = (typeof h.distance_km === 'number' && coords)
      ? '~' + (h.distance_km < 10 ? h.distance_km.toFixed(1) : Math.round(h.distance_km)) + ' km straight line'
      : 'distance unknown';
    if (coords && h.coordinate_source === 'osm_geocoded_approx') dist += ' (approx. location, OpenStreetMap)';
    var tel = telHref(h.phone);
    var html = '<h3>' + esc(h.hospital_name) + '</h3><div class="cf-card-meta">';
    if (h.district) html += '<span>' + esc(h.district) + '</span>';
    if (h.category) html += '<span class="tag tag-info">' + esc(h.category) + '</span>';
    html += '<span>' + esc(dist) + '</span>';
    if (!coords) html += '<span class="tag tag-warn">Location not mapped — distance unknown</span>';
    html += '</div>';
    if (h.address) html += '<p class="note-sm mt-1">' + esc(h.address) + '</p>';
    if (h.phone) html += '<p class="note-sm">Phone: ' + (tel ? '<a href="' + esc(tel) + '">' + esc(h.phone) + '</a>' : esc(h.phone)) + '</p>';
    if (Array.isArray(h.match_reasons) && h.match_reasons.length) {
      html += '<div class="tag-list">' + h.match_reasons.map(function (r) { return '<span class="tag cf-reason">' + esc(r) + '</span>'; }).join('') + '</div>';
    }
    var deps = Array.isArray(h.departments) ? h.departments : [];
    if (deps.length) {
      html += '<div class="cf-card-section"><h4>Departments</h4><div class="tag-list">' +
        deps.slice(0, 8).map(function (d) { return '<span class="tag tag-neutral">' + esc(d) + '</span>'; }).join('') +
        (deps.length > 8 ? '<span class="tag tag-neutral">+' + (deps.length - 8) + '</span>' : '') + '</div></div>';
    }
    var facs = Array.isArray(h.facilities) ? h.facilities : [];
    if (facs.length) {
      html += '<div class="cf-card-section"><h4>Facilities</h4><div class="cf-fac-list">' + facs.map(facilityHtml).join('') + '</div></div>';
    }
    var docs = orderedDoctors(h);
    if (docs.length) {
      html += '<div class="cf-card-section"><h4>Doctors</h4><div class="cf-table-wrap"><table class="cf-doctors"><thead><tr>' +
        '<th scope="col">Name</th><th scope="col">Specialization</th><th scope="col">Consultation hours</th><th scope="col">Status</th></tr></thead><tbody>' +
        docs.slice(0, 6).map(doctorRow).join('') + '</tbody></table></div>';
      if (docs.length > 6) html += '<button type="button" class="cf-toggle" data-act="toggle-docs" data-idx="' + idx + '" aria-expanded="false">Show all ' + docs.length + ' doctors</button>';
      html += '</div>';
    }
    var opd = h.published_opd_hours;
    if (opd && Array.isArray(opd.rows) && opd.rows.length) {
      html += '<div class="cf-card-section"><h4>Published OPD hours <span class="tag tag-warn">unverified</span></h4>' +
        '<div class="cf-table-wrap"><table class="cf-doctors"><thead><tr><th scope="col">Department</th><th scope="col">Hours</th></tr></thead><tbody>' +
        opd.rows.map(function (r) { return '<tr><td>' + esc(r.department) + '</td><td>' + esc(r.hours) + '</td></tr>'; }).join('') +
        '</tbody></table></div><p class="note-sm">' + esc(opd.note || '') + '</p></div>';
    }
    var dir = safeUrl(h.directions_url), osm = safeUrl(h.osm_directions_url);
    var site = safeUrl(h.website) || safeUrl(h.source_url);
    html += '<div class="cf-card-actions">' +
      '<button type="button" class="btn-outline btn-sm" data-act="map" data-idx="' + idx + '"' + (coords ? '' : ' disabled title="Location not mapped"') + '>Show on map</button>';
    if (dir) html += '<a class="btn-primary btn-sm" href="' + esc(dir) + '" target="_blank" rel="noopener noreferrer">Directions</a>';
    if (osm) html += '<a class="btn-outline btn-sm" href="' + esc(osm) + '" target="_blank" rel="noopener noreferrer">OpenStreetMap</a>';
    if (site) html += '<a class="btn-outline btn-sm" href="' + esc(site) + '" target="_blank" rel="noopener noreferrer">' + (safeUrl(h.website) ? 'Website' : 'Source') + '</a>';
    html += '</div>';
    return html;
  }
  function renderCards() {
    var box = $('cf-cards');
    box.innerHTML = '';
    state.hospitals.forEach(function (h, i) {
      var art = document.createElement('article');
      art.className = 'panel cf-card';
      art.dataset.id = String(h.hospital_id);
      art.tabIndex = 0;
      art.innerHTML = cardHtml(h, i);
      box.appendChild(art);
    });
  }
  function toggleDoctors(btn) {
    var h = state.hospitals[Number(btn.dataset.idx)];
    if (!h) return;
    var docs = orderedDoctors(h);
    var expanded = btn.getAttribute('aria-expanded') === 'true';
    var tbody = btn.parentNode.querySelector('tbody');
    tbody.innerHTML = (expanded ? docs.slice(0, 6) : docs).map(doctorRow).join('');
    btn.setAttribute('aria-expanded', expanded ? 'false' : 'true');
    btn.textContent = expanded ? 'Show all ' + docs.length + ' doctors' : 'Show fewer';
  }
  function selectHospital(id, panMap) {
    state.selectedId = id;
    var cards = $('cf-cards').querySelectorAll('.cf-card');
    var target = null;
    Array.prototype.forEach.call(cards, function (c) {
      var on = c.dataset.id === String(id);
      c.classList.toggle('cf-selected', on);
      if (on) target = c;
    });
    var m = state.markers[id];
    if (m && map) {
      if (panMap) map.setView(m.getLatLng(), Math.max(map.getZoom(), 14));
      m.openPopup();
    }
    if (!panMap && target) target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  // ---------- wiring ----------
  function wire() {
    $('cf-chat-form').addEventListener('submit', function (e) { e.preventDefault(); sendChat($('cf-chat-input').value); });
    Array.prototype.forEach.call(document.querySelectorAll('.cf-chip'), function (c) {
      c.addEventListener('click', function () { sendChat(c.textContent); });
    });
    $('cf-gps').addEventListener('click', useGps);
    $('cf-loc-prompt-gps').addEventListener('click', useGps);
    $('cf-geo-form').addEventListener('submit', function (e) { e.preventDefault(); geocode($('cf-geo-q').value.trim()); });
    $('cf-district').addEventListener('change', function () {
      var v = $('cf-district').value;
      if (v) { setDistrict(v); geoMsg('', false); hide($('cf-geo-results')); }
    });
    $('cf-browse-form').addEventListener('submit', function (e) { e.preventDefault(); browse(); });
    $('cf-cards').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-act]');
      if (btn) {
        e.stopPropagation();
        if (btn.dataset.act === 'toggle-docs') { toggleDoctors(btn); return; }
        if (btn.dataset.act === 'map') {
          var h = state.hospitals[Number(btn.dataset.idx)];
          if (h && hasCoords(h)) {
            selectHospital(h.hospital_id, true);
            $('cf-map').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          }
          return;
        }
      }
      if (e.target.closest('a')) return;
      var card = e.target.closest('.cf-card');
      if (card) selectHospital(card.dataset.id, true);
    });
    $('cf-cards').addEventListener('keydown', function (e) {
      if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('cf-card')) {
        e.preventDefault();
        selectHospital(e.target.dataset.id, true);
      }
    });
  }

  function init() {
    initMap();
    wire();
    loadOptions();
    updateLocStatus();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
