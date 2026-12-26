/* CityCrossers on the road: what only the browser can do. Promises come back to Python by themselves (never .then there).
     ccw.photo(file)            a picture redrawn as a JPEG of at most 1600 px: place, camera and date are gone
     ccw.rec.start(onTick) / stop() -> {blob, seconds} / cancel()     the host's voice note, 90 seconds at most
     ccw.play(id, url, onState) / stopPlay()   one player for every voice note ('play', 'end', 'error')
     ccw.share(onPos, onErr) / shareStop()     the host's position while they chose to share (one look every 25 s at most)
     ccw.arrive(json, onArrive, onErr) / arriveStop()   plays notes by itself on arrival; the position stays on this phone
     ccw.gpx(file)              {name, km, cells}: read here; the first and last 300 m are left out, only squares come back
     ccw.squares(map, json)     draws the city map's squares on a Leaflet map
     ccw.card(json) -> {url, blob}   draws the friend card, recap or city poster as a picture;  ccw.save / ccw.send */
window.ccw = (function () {
  'use strict';
  var ZOOM = 17, MAX_S = 90;
  function fail(m) { return new Error(m); }

  function photo(file) {
    if (!file) return Promise.reject(fail('Choose a picture first.'));
    if (!/^image\//.test(file.type || 'image/')) return Promise.reject(fail("That file isn't a picture."));
    return new Promise(function (ok, no) {
      var u = URL.createObjectURL(file), im = new Image();
      im.onload = function () {
        URL.revokeObjectURL(u);
        var k = Math.min(1, 1600 / Math.max(im.naturalWidth, im.naturalHeight)), c = document.createElement('canvas');
        c.width = Math.max(1, Math.round(im.naturalWidth * k)); c.height = Math.max(1, Math.round(im.naturalHeight * k));
        var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
        c.toBlob(function (b) { b ? ok(b) : no(fail("This browser couldn't prepare that picture.")); }, 'image/jpeg', .82);
      };
      im.onerror = function () { URL.revokeObjectURL(u); no(fail("This browser can't open that picture. Try a JPEG or PNG.")); };
      im.src = u;
    });
  }

  // ---- recording
  var R = null;
  var rec = {
    supported: function () { return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder); },
    start: function (tick) {
      if (!rec.supported()) return Promise.reject(fail("This browser can't record sound. You can write the note instead."));
      rec.cancel();
      return navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then(function (st) {
        var types = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm', 'audio/ogg;codecs=opus'], type = types.find(function (t) { return MediaRecorder.isTypeSupported(t); });
        var m = new MediaRecorder(st, type ? { mimeType: type, audioBitsPerSecond: 64000 } : {}), parts = [];
        m.ondataavailable = function (e) { if (e.data && e.data.size) parts.push(e.data); };
        R = { m: m, st: st, parts: parts, t0: performance.now(), done: null, timer: setInterval(function () { if (!R) return; var s = (performance.now() - R.t0) / 1000; if (tick) tick(s); if (s >= MAX_S && R.m.state === 'recording') R.m.stop(); }, 250) };
        m.start(500); return true;
      }, function (e) { throw fail(e && e.name === 'NotAllowedError' ? 'The microphone is blocked. Allow it in the browser, or write the note instead.' : "No microphone found. You can write the note instead."); });
    },
    stop: function () {
      if (!R) return Promise.resolve(null);
      var r = R; R = null; clearInterval(r.timer);
      var secs = Math.min(MAX_S, (performance.now() - r.t0) / 1000);
      return new Promise(function (ok) {
        function end() { r.st.getTracks().forEach(function (t) { t.stop(); }); ok({ blob: new Blob(r.parts, { type: (r.m.mimeType || 'audio/webm').split(';')[0] }), seconds: Math.round(secs * 10) / 10 }); }
        if (r.m.state === 'inactive') end(); else { r.m.onstop = end; r.m.stop(); }
      });
    },
    cancel: function () { if (!R) return; var r = R; R = null; clearInterval(r.timer); try { r.m.stop(); } catch (e) {} r.st.getTracks().forEach(function (t) { t.stop(); }); }
  };

  // ---- playing
  var A = null, playing = null;
  function audio() { if (!A) { A = new Audio(); A.preload = 'none'; } return A; }
  function play(id, url, on) {
    var a = audio();
    if (playing && playing.id === id && !a.paused) { stopPlay(); return Promise.resolve(false); }
    stopPlay(); var me = playing = { id: id, on: on }; a.src = url;
    a.onended = function () { if (playing === me) { playing = null; if (on) on('end'); } };
    a.onerror = function () { if (playing === me) { playing = null; if (on) on('error'); } };
    return a.play().then(function () { if (on) on('play'); return true; }, function () { if (playing === me) { playing = null; if (on) on('error'); } return false; });
  }
  function stopPlay() { if (A) { A.onended = A.onerror = null; A.pause(); } if (playing) { var p = playing; playing = null; if (p.on) p.on('end'); } }
  function unlock() {   // phones only let a page play sound later if a tap started one first
    var a = audio(); a.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='; var p = a.play(); if (p && p.catch) p.catch(function () {});
  }

  // ---- position
  var S = null, V = null;
  function watch(ok, no) {
    if (!navigator.geolocation) { no("This browser can't give a position."); return null; }
    return navigator.geolocation.watchPosition(ok, function (e) { if (e.code === 3) return; no(e.code === 1 ? 'Location is blocked for this page. Allow it in the browser to use this.' : "Your phone can't find its position right now."); }, { enableHighAccuracy: true, maximumAge: 15000, timeout: 30000 });
  }
  function share(on, err) {
    shareStop(); var last = 0;
    var id = watch(function (p) { var n = Date.now(); if (!S || n - last < 25000) return; last = n; on(p.coords.latitude, p.coords.longitude); }, function (m) { shareStop(); err(m); });
    if (id === null) return false; S = { id: id }; return true;
  }
  function shareStop() { if (S) navigator.geolocation.clearWatch(S.id); S = null; }
  function metres(a, b, c, d) { var r = Math.PI / 180, x = Math.sin((c - a) * r / 2), y = Math.sin((d - b) * r / 2); return 12742000 * Math.asin(Math.sqrt(x * x + Math.cos(a * r) * Math.cos(c * r) * y * y)); }
  function arrive(json, on, err) {
    arriveStop(); unlock(); var L = JSON.parse(json), done = {};
    var id = watch(function (p) {
      if (!V) return;
      for (var i = 0; i < L.length; i++) if (!done[L[i].id] && metres(p.coords.latitude, p.coords.longitude, L[i].lat, L[i].lng) < 60 + Math.min(40, p.coords.accuracy || 0)) { done[L[i].id] = 1; on(L[i].id); break; }
    }, function (m) { arriveStop(); err(m); });
    if (id === null) return false; V = { id: id }; return true;
  }
  function arriveStop() { if (V) navigator.geolocation.clearWatch(V.id); V = null; }

  // ---- nearest first: one look at the position, used in this page only and never sent
  function here() {
    return new Promise(function (ok, no) {
      if (!navigator.geolocation) return no(fail("This browser can't give a position."));
      navigator.geolocation.getCurrentPosition(function (p) { ok([p.coords.latitude, p.coords.longitude]); },
        function (e) { no(fail(e.code === 1 ? 'Location is blocked for this page. Allow it in the browser to use this.' : "Your position can't be found right now.")); }, { maximumAge: 300000, timeout: 15000 });
    });
  }

  // ---- squares
  function cell(la, lo) { var n = Math.pow(2, ZOOM), r = la * Math.PI / 180; return Math.floor((lo + 180) / 360 * n) + ':' + Math.floor((1 - Math.asinh(Math.tan(r)) / Math.PI) / 2 * n); }
  function corner(x, y) { var n = Math.pow(2, ZOOM); return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, x / n * 360 - 180]; }
  function gpx(file) {
    if (!file) return Promise.reject(fail('Choose a GPX file first.'));
    if (file.size > 25e6) return Promise.reject(fail('That file is over 25 MB.'));
    return file.text().then(function (txt) {
      var x = new DOMParser().parseFromString(txt, 'application/xml');
      if (x.querySelector('parsererror') || !x.getElementsByTagName('gpx').length) throw fail("That isn't a GPX file.");
      var tag = x.getElementsByTagName('trkpt').length ? 'trkpt' : 'rtept', segs = [], cur = null, par = null;
      Array.prototype.forEach.call(x.getElementsByTagName(tag), function (e) {
        var la = parseFloat(e.getAttribute('lat')), lo = parseFloat(e.getAttribute('lon')); if (!(Math.abs(la) <= 85) || !(Math.abs(lo) <= 180)) return;
        if (e.parentNode !== par) { par = e.parentNode; cur = []; segs.push(cur); } cur.push([la, lo]);
      });
      var all = [].concat.apply([], segs); if (all.length < 2) throw fail('There is no track in that file.');
      var a = all[0], b = all[all.length - 1], km = 0, set = {};
      segs.forEach(function (g) {
        for (var i = 1; i < g.length; i++) {
          var d = metres(g[i - 1][0], g[i - 1][1], g[i][0], g[i][1]); km += d / 1000; if (d > 2000) continue;   // a gap in the signal isn't a walk
          for (var n = Math.max(1, Math.ceil(d / 30)), k = 0; k <= n; k++) {
            var la = g[i - 1][0] + (g[i][0] - g[i - 1][0]) * k / n, lo = g[i - 1][1] + (g[i][1] - g[i - 1][1]) * k / n;
            if (metres(la, lo, a[0], a[1]) > 300 && metres(la, lo, b[0], b[1]) > 300) set[cell(la, lo)] = 1;
          }
        }
      });
      // squares that hold the first or last 300 m go too, however often the track comes back through them
      [a, b].forEach(function (p) { for (var i = 0; i < 24; i++) for (var r = 0; r <= 300; r += 60) { var t = i * Math.PI / 12, la = p[0] + r * Math.cos(t) / 111320; delete set[cell(la, p[1] + r * Math.sin(t) / (111320 * Math.cos(p[0] * Math.PI / 180)))]; } });
      return { name: String(file.name || 'GPX file').replace(/\.gpx$/i, ''), km: Math.round(km * 10) / 10, cells: Object.keys(set) };
    });
  }
  var SKINS = { leaf: ['#17a673', '#ff7a3d'], berry: ['#e84a7f', '#7b61ff'], sea: ['#2f8fd0', '#ffb703'], night: ['#ffc83d', '#8fd3ff'] };
  function squares(map, json) {
    var d = JSON.parse(json), L = window.L, c = SKINS[d.skin] || SKINS.leaf;
    if (map.__ccw) map.removeLayer(map.__ccw);
    var g = map.__ccw = L.layerGroup().addTo(map), rnd = map.__ccr = map.__ccr || L.canvas({ padding: .3 }), mine = {}, box = null;
    function put(k, col, op) { var p = k.split(':'), a = corner(+p[0], +p[1]), b = corner(+p[0] + 1, +p[1] + 1); L.rectangle([a, b], { renderer: rnd, stroke: true, color: '#fff', weight: 1, opacity: .7, fillColor: col, fillOpacity: op, interactive: false }).addTo(g); box = box ? box.extend(a).extend(b) : L.latLngBounds(a, b); }
    (d.mine || []).forEach(function (k) { mine[k] = 1; });
    (d.club || []).forEach(function (k) { if (!mine[k]) put(k, c[1], .34); });
    (d.mine || []).forEach(function (k) { put(k, c[0], .58); });
    if (box && d.fit) map.fitBounds(box, { padding: [24, 24], maxZoom: 14 });
    return true;
  }

  // ---- pictures to keep and send
  var LOOKS = {
    cream: { bg: '#fffbf2', ink: '#1d2b27', soft: '#55655f', road: '#17a673', card: '#fff2da', pin: '#ff7a3d' },
    leaf: { bg: '#0e6b49', ink: '#ffffff', soft: '#d4f1e2', road: '#ffc83d', card: '#0b5a3d', pin: '#ff9c6b' },
    tangerine: { bg: '#ff8a50', ink: '#2a1408', soft: '#4a2411', road: '#ffffff', card: '#ff9c69', pin: '#0e6b49' },
    night: { bg: '#1f2a4d', ink: '#ffffff', soft: '#cfd8f5', road: '#ffc83d', card: '#2a3763', pin: '#ff7a9e' },
    ticket: { bg: '#fff', ink: '#1d2b27', soft: '#5a6a64', road: '#1d2b27', card: '#ffe08a', pin: '#e84a7f' }
  };
  function wrap(g, t, w, max) {
    var out = [], line = ''; String(t || '').split(/\s+/).forEach(function (x) { var n = line ? line + ' ' + x : x; if (g.measureText(n).width > w && line) { out.push(line); line = x; } else line = n; }); if (line) out.push(line);
    if (out.length > max) { out = out.slice(0, max); out[max - 1] = out[max - 1].replace(/\s*\S*$/, '') + '…'; } return out;
  }
  function card(json) {
    var o = JSON.parse(json), k = LOOKS[o.look] || LOOKS.cream;
    var fonts = document.fonts ? Promise.all([document.fonts.load("800 60px 'Bricolage Grotesque'"), document.fonts.load("500 30px 'DM Sans'")]).catch(function () {}) : Promise.resolve();
    return fonts.then(function () {
      var W = 1080, H = 1350, c = document.createElement('canvas'), g = c.getContext('2d'); c.width = W; c.height = H;
      var h = "'Bricolage Grotesque', 'DM Sans', sans-serif", b = "'DM Sans', sans-serif";
      g.fillStyle = k.bg; g.fillRect(0, 0, W, H); g.textBaseline = 'alphabetic';
      g.fillStyle = k.ink; g.font = '800 34px ' + h; g.fillText('CityCrossers', 72, 104); g.textAlign = 'right'; g.font = '700 28px ' + b; g.fillStyle = k.soft; g.fillText(o.tag || '', W - 72, 104); g.textAlign = 'left';
      g.fillStyle = k.ink; g.font = '800 84px ' + h; var y = 214; wrap(g, o.title, W - 144, 2).forEach(function (l) { g.fillText(l, 72, y); y += 88; });
      g.font = '700 36px ' + b; g.fillStyle = k.soft; if (o.when) { g.fillText(o.when, 72, y - 18); y += 34; }
      var top = Math.max(y, 330), bh = H - 330 - top; g.fillStyle = k.card; g.beginPath(); g.roundRect(72, top, W - 144, bh, 44); g.fill();
      if (o.cells) mosaic(g, o.cells, 72, top, W - 144, bh, k); else squiggle(g, o.stops || [], 72, top, W - 144, bh, k, b);
      var x = 72, facts = o.facts || [], fw = (W - 144) / Math.max(1, facts.length);
      facts.forEach(function (f) { g.fillStyle = k.ink; g.font = '800 58px ' + h; g.fillText(f[0], x, H - 236); g.fillStyle = k.soft; g.font = '500 28px ' + b; wrap(g, f[1], fw - 16, 1).forEach(function (l) { g.fillText(l, x, H - 194); }); x += fw; });
      g.fillStyle = k.ink; g.font = '500 32px ' + b; var ly = H - 128; wrap(g, o.line, W - 144, 2).forEach(function (l) { g.fillText(l, 72, ly); ly += 42; });
      if (o.foot) { g.fillStyle = k.soft; g.font = '500 26px ' + b; g.fillText(o.foot, 72, H - 36); }
      return new Promise(function (ok, no) { c.toBlob(function (bl) { bl ? ok({ blob: bl, url: URL.createObjectURL(bl) }) : no(fail("The picture couldn't be made.")); }, 'image/png'); });
    });
  }
  function squiggle(g, stops, x, y, w, h, k, font) {
    if (stops.length < 2) return;
    var la = stops.map(function (s) { return s.lat; }), lo = stops.map(function (s) { return s.lng; }), a = Math.min.apply(0, la), b = Math.max.apply(0, la), c = Math.min.apply(0, lo), d = Math.max.apply(0, lo), q = Math.cos((a + b) / 2 * Math.PI / 180);
    var f = Math.min((w - 180) / ((d - c) * q || 1e-6), (h - 180) / ((b - a) || 1e-6)), P = stops.map(function (s) { return [x + w / 2 + (s.lng - (c + d) / 2) * q * f, y + h / 2 - (s.lat - (a + b) / 2) * f]; });
    g.save(); g.lineCap = g.lineJoin = 'round'; g.strokeStyle = k.road; g.lineWidth = 13; g.setLineDash([1, 27]); g.beginPath(); g.moveTo(P[0][0], P[0][1]);
    for (var i = 1; i < P.length; i++) { var m = [(P[i - 1][0] + P[i][0]) / 2, (P[i - 1][1] + P[i][1]) / 2]; g.quadraticCurveTo(P[i - 1][0], P[i - 1][1], m[0], m[1]); } g.lineTo(P[P.length - 1][0], P[P.length - 1][1]); g.stroke(); g.restore();
    P.forEach(function (p, i) { var end = i === 0 || i === P.length - 1; g.fillStyle = end ? k.road : k.pin; g.beginPath(); g.arc(p[0], p[1], 34, 0, 7); g.fill(); g.fillStyle = '#fff'; g.beginPath(); g.arc(p[0], p[1], 26, 0, 7); g.fill(); g.font = '30px ' + font; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#1d2b27'; g.fillText(stops[i].emoji || '', p[0], p[1] + 2); });
    g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  }
  function mosaic(g, cells, x, y, w, h, k) {
    var C = cells.map(function (s) { return s.split(':').map(Number); }); if (!C.length) return;
    // the busiest part: one far-off holiday walk mustn't shrink the city to dust
    var X = C.map(function (p) { return p[0]; }).sort(function (a, b) { return a - b; }), Y = C.map(function (p) { return p[1]; }).sort(function (a, b) { return a - b; }), mx = X[X.length >> 1], my = Y[Y.length >> 1];
    var N = C.filter(function (p) { return Math.abs(p[0] - mx) < 160 && Math.abs(p[1] - my) < 160; }), ax = Math.min.apply(0, N.map(function (p) { return p[0]; })), bx = Math.max.apply(0, N.map(function (p) { return p[0]; })), ay = Math.min.apply(0, N.map(function (p) { return p[1]; })), by = Math.max.apply(0, N.map(function (p) { return p[1]; }));
    var s = Math.min((w - 100) / (bx - ax + 1), (h - 100) / (by - ay + 1), 54), ox = x + w / 2 - (bx - ax + 1) * s / 2, oy = y + h / 2 - (by - ay + 1) * s / 2;
    N.forEach(function (p, i) { g.fillStyle = i % 9 === 4 ? k.pin : k.road; g.beginPath(); g.roundRect(ox + (p[0] - ax) * s + s * .06, oy + (p[1] - ay) * s + s * .06, s * .88, s * .88, s * .2); g.fill(); });
  }
  function save(url, name) { var a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); return true; }
  function send(blob, name, text, url) {
    try {
      var f = new File([blob], name, { type: 'image/png' }), d = { files: [f], text: text }; if (url) d.url = url;
      if (navigator.canShare && navigator.canShare(d)) return navigator.share(d).then(function () { return 'sent'; }, function (e) { return e.name === 'AbortError' ? 'closed' : 'no'; });
    } catch (e) {}
    return Promise.resolve('no');
  }
  function tap(id) { var b = document.querySelector('[data-note="' + id + '"]'); if (b) b.click(); }
  function url(blob) { return URL.createObjectURL(blob); }
  function leave() { shareStop(); arriveStop(); stopPlay(); rec.cancel(); }
  window.addEventListener('pagehide', leave);
  return { photo: photo, rec: rec, play: play, stopPlay: stopPlay, share: share, shareStop: shareStop, arrive: arrive, arriveStop: arriveStop, gpx: gpx, squares: squares, here: here, card: card, save: save, tap: tap, url: url, send: send, leave: leave };
})();
