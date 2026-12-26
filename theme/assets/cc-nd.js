/* CityCrossers' small 3D city (New Dawn). One scene, two places:
     landing: an example walk a guest leads along the dotted route (drag in the city, the slider, or the stop buttons)
     walk page: the same city shaped by the walk's own stops, quiet, with the group where the host last tapped
   CCN.mount(el, json, onStep) -> el.ccn = { go(t), step(i), t(), dispose() }
   json = {stops: [{name, kind, lat?, lng?, x?, z?}], demo, at (0..1), quiet}
   Everything the canvas does also exists as a slider and buttons in the page. */
(function () {
  if (window.CCN) return;
  var W = 15, D = 8.6;
  var DEMO = {
    path: [[-6.3, 2.4], [-4.5, 2.1], [-3.8, .5], [-2.5, -.45], [-.95, -.35], [.1, .8], [1.5, 1.9], [3, 1.6], [3.7, -.1], [5, -1.3], [6.4, -.5]],
    stops: [{ kind: 'start', i: 0 }, { kind: 'cafe', i: 3 }, { kind: 'park', i: 6 }, { kind: 'view', i: 8 }, { kind: 'finish', i: 10 }],
    canal: [[.6, -4.6], [-.5, -2.2], [-1, -.35], [-.8, 1.6], [-1.7, 4.6]]
  };
  function rnd(seed) { var s = seed || 7; return function () { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; }; }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function mix(a, b, t) { return a + (b - a) * t; }

  // a real walk's stops, fitted into the board (north stays up)
  function fit(stops) {
    var la = stops.map(function (s) { return s.lat; }), lo = stops.map(function (s) { return s.lng; });
    var mla = (Math.min.apply(0, la) + Math.max.apply(0, la)) / 2, mlo = (Math.min.apply(0, lo) + Math.max.apply(0, lo)) / 2;
    var k = Math.cos(mla * Math.PI / 180), sx = 0, sz = 0;
    stops.forEach(function (s) { sx = Math.max(sx, Math.abs((s.lng - mlo) * k)); sz = Math.max(sz, Math.abs(s.lat - mla)); });
    var f = Math.min(6 / (sx || 1e-6), 2.7 / (sz || 1e-6));
    var p = stops.map(function (s) { return [(s.lng - mlo) * k * f, -(s.lat - mla) * f]; });
    for (var i = 1; i < p.length; i++) {   // stops that nearly touch are pushed apart a little, so the group has somewhere to walk
      var dx = p[i][0] - p[i - 1][0], dz = p[i][1] - p[i - 1][1], d = Math.hypot(dx, dz);
      if (d < .7) { p[i][0] = clamp(p[i - 1][0] + (d ? dx / d : 1) * .7, -6.4, 6.4); p[i][1] = clamp(p[i - 1][1] + (d ? dz / d : .4) * .7, -3.2, 3.2); }
    }
    return p;
  }

  function build(ctx, opt, el, say) {
    var T = ctx.THREE, scene = ctx.scene, R = ctx.renderer, r = rnd(opt.seed || 11), quiet = !!opt.quiet;
    R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap;
    R.toneMapping = T.NoToneMapping;
    var pts, stops, canal = null;
    if (opt.stops && opt.stops.length > 1 && opt.stops[0].lat != null) {
      pts = fit(opt.stops); stops = opt.stops.map(function (s, i) { return { kind: s.kind, i: i }; });
    } else { pts = DEMO.path; stops = DEMO.stops; canal = DEMO.canal; }
    var curve = new T.CatmullRomCurve3(pts.map(function (p) { return new T.Vector3(p[0], 0, p[1]); }), false, 'centripetal');
    curve.arcLengthDivisions = 400;
    var N = 240, line = curve.getSpacedPoints(N), len = curve.getLength();
    function nearT(x, z) { var b = 0, bd = 1e9; for (var i = 0; i <= N; i++) { var d = (line[i].x - x) * (line[i].x - x) + (line[i].z - z) * (line[i].z - z); if (d < bd) { bd = d; b = i; } } return [b / N, Math.sqrt(bd)]; }
    var last = 0;
    stops.forEach(function (s, n) {   // where each stop sits along the line (in order, also when the route crosses itself)
      var p = pts[s.i], best = 0, bd = 1e9;
      for (var i = Math.round(last * N); i <= N; i++) { var d = Math.hypot(line[i].x - p[0], line[i].z - p[1]); if (d < bd - 1e-6) { bd = d; best = i; } if (d > bd + 1.2 && bd < .1) break; }
      s.t = n === 0 ? 0 : n === stops.length - 1 ? 1 : best / N; last = s.t; s.p = curve.getPointAt(clamp(s.t, 0, 1));
      var tan = curve.getTangentAt(clamp(s.t, .001, .999)); s.n = new T.Vector3(-tan.z, 0, tan.x);
      if (s.n.z > 0) s.n.multiplyScalar(-1);   // things stand behind the route, seen from the camera
    });
    var canalPts = canal && new T.CatmullRomCurve3(canal.map(function (p) { return new T.Vector3(p[0], 0, p[1]); })).getSpacedPoints(60);
    function canalD(x, z) { if (!canalPts) return 9; var b = 9; canalPts.forEach(function (p) { b = Math.min(b, Math.hypot(p.x - x, p.z - z)); }); return b; }

    var mat = function (c, o) { return new T.MeshStandardMaterial(Object.assign({ color: c, roughness: .82, metalness: 0 }, o || {})); };
    function slab(w, d, h, rad, bev) {
      var s = new T.Shape(), x = -w / 2 + bev, y = -d / 2 + bev, ww = w - bev * 2, dd = d - bev * 2; rad = Math.min(rad, ww / 2, dd / 2);
      s.moveTo(x + rad, y); s.lineTo(x + ww - rad, y); s.quadraticCurveTo(x + ww, y, x + ww, y + rad); s.lineTo(x + ww, y + dd - rad); s.quadraticCurveTo(x + ww, y + dd, x + ww - rad, y + dd);
      s.lineTo(x + rad, y + dd); s.quadraticCurveTo(x, y + dd, x, y + dd - rad); s.lineTo(x, y + rad); s.quadraticCurveTo(x, y, x + rad, y);
      var g = new T.ExtrudeGeometry(s, { depth: h - bev * 2, bevelEnabled: true, bevelSize: bev, bevelThickness: bev, bevelSegments: 3, curveSegments: 6 });
      g.rotateX(-Math.PI / 2); g.translate(0, bev, 0); return g;
    }
    function add(g, m, x, y, z, parent, noShadow) { var o = new T.Mesh(g, m); o.position.set(x, y, z); o.castShadow = !noShadow; o.receiveShadow = true; (parent || scene).add(o); return o; }

    // ground: a board with rounded corners, paler streets on top
    var ground = add(slab(W, D, .5, .9, .1), mat('#f3e4c6'), 0, -.5, 0); ground.castShadow = false;
    add(slab(W - .5, D - .5, .06, .75, .02), mat('#fff8ea'), 0, -.02, 0).castShadow = false;
    function ribbon(P, w, y, m) {
      var pos = [], idx = [];
      P.forEach(function (p, i) { var a = P[Math.max(0, i - 1)], b = P[Math.min(P.length - 1, i + 1)], dx = b.x - a.x, dz = b.z - a.z, l = Math.hypot(dx, dz) || 1;
        pos.push(p.x - dz / l * w, y, p.z + dx / l * w, p.x + dz / l * w, y, p.z - dx / l * w); if (i) idx.push(i * 2 - 2, i * 2, i * 2 - 1, i * 2 - 1, i * 2, i * 2 + 1); });
      var g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
      m.side = T.DoubleSide; var o = new T.Mesh(g, m); o.receiveShadow = true; scene.add(o); return o;
    }
    ribbon(line, .3, .045, mat('#ffffff', { roughness: .95 }));   // the walked street, brighter than the rest
    if (canalPts) {
      var cp = canalPts.filter(function (p) { return Math.abs(p.z) < D / 2 - .3; });
      ribbon(cp, .5, .043, mat('#e6d5b2')); ribbon(cp, .4, .048, mat('#6cc4ec', { roughness: .22, metalness: .1 }));
      var bp = nearT(-1, -.35), b = curve.getPointAt(bp[0]), bt = curve.getTangentAt(bp[0]), bridge = new T.Group(); bridge.position.set(b.x, 0, b.z); bridge.rotation.y = -Math.atan2(bt.z, bt.x); scene.add(bridge);
      add(slab(1.3, .72, .1, .1, .03), mat('#e0b98a'), 0, .045, 0, bridge);
      [-1, 1].forEach(function (s) { add(slab(1.3, .05, .06, .02, .01), mat('#b9814f'), 0, .28, .33 * s, bridge); for (var i = -2; i < 3; i++) add(new T.CylinderGeometry(.018, .018, .2, 6), mat('#b9814f'), i * .28, .2, .33 * s, bridge); });
      var boat = new T.Group(); boat.position.set(-.86, .05, 1.7); boat.rotation.y = 1.45; scene.add(boat);
      add(slab(.95, .28, .13, .12, .03), mat('#0e8a5d'), 0, 0, 0, boat); add(slab(.5, .2, .13, .04, .02), mat('#ff7a3d'), .06, .12, 0, boat);
    }

    // buildings: plots on a grid, left empty where the route, a stop or the canal runs
    var house = [[], [], []], roofs = [], wins = [], trees = [], col = new T.Color(), M = new T.Matrix4(), Q = new T.Quaternion(), E = new T.Euler(), V = new T.Vector3(), S = new T.Vector3();
    var walls = ['#ffe3cf', '#fff1d2', '#dff3e6', '#dcedf9', '#ffd9c2', '#f8e2ee', '#fff7ea', '#e9e3fb'], tops = ['#e8764a', '#d9653a', '#2f9e78', '#5b8fb9', '#c95b4a', '#e3a13b'];
    var CW = .82, CD = .8;
    for (var gx = 0; gx < 17; gx++) for (var gz = 0; gz < 10; gz++) {
      if (gx % 5 === 4 || gz % 4 === 3) continue;   // cross streets
      var x = -W / 2 + .72 + gx * CW + (r() - .5) * .06, z = -D / 2 + .75 + gz * CD + (r() - .5) * .06;
      if (Math.abs(x) > W / 2 - .6 || Math.abs(z) > D / 2 - .55) continue;
      var nt = nearT(x, z)[1], free = stops.some(function (s) { var q = s.p.clone().addScaledVector(s.n, .75); return Math.hypot(q.x - x, q.z - z) < .85; });
      if (nt < .62 || canalD(x, z) < .82) continue;
      if (free) { if (r() < .4 && nt > .7) trees.push([x, z, .7 + r() * .4]); continue; }
      var park = stops.some(function (s) { return s.kind === 'park' && Math.hypot(s.p.x - x, s.p.z - z) < 1.9; });
      if (park || r() < .11) { trees.push([x - .15, z, .8 + r() * .5], [x + .2, z + .2, .6 + r() * .4]); if (r() < .6) trees.push([x + .1, z - .26, .55 + r() * .4]); continue; }
      var cap = 1.5; line.forEach(function (p) { if (Math.abs(p.x - x) < .75 && p.z < z && z - p.z < 2) cap = Math.min(cap, .22 + (z - p.z) * .2); });   // low in front of the route, so it stays in sight
      var h = Math.min(cap, .38 + r() * r() * 1.35 + (z < -1.8 ? .25 : 0)), w = .52 + r() * .2, dd = .5 + r() * .18, kind = Math.floor(r() * 3);
      house[kind].push([x, z, w, h, dd, walls[Math.floor(r() * walls.length)]]);
      roofs.push([x, z, w, h, dd, tops[Math.floor(r() * tops.length)], r() < .55 && h < 1]);
      for (var fy = .16; fy < h - .1; fy += .2) for (var wx = -1; wx < 2; wx++) if (r() < .8) wins.push([x + wx * w * .28, fy, z + dd / 2 + .006, 0, r()]);
      for (fy = .16; fy < h - .1; fy += .2) for (wx = -1; wx < 2; wx += 2) if (r() < .7) wins.push([x + w / 2 + .006, fy, z + wx * dd * .24, 1, r()]);
    }
    function inst(g, m, list, put, shadow) {
      if (!list.length) return null;
      var o = new T.InstancedMesh(g, m, list.length); o.castShadow = shadow !== false; o.receiveShadow = true;
      list.forEach(function (v, i) { put(v, i, o); }); o.instanceMatrix.needsUpdate = true; if (o.instanceColor) o.instanceColor.needsUpdate = true;
      o.frustumCulled = false; scene.add(o); return o;
    }
    house.forEach(function (list) {
      inst(slab(1, 1, 1, .1, .035), mat('#ffffff'), list, function (v, i, o) { M.compose(V.set(v[0], .03, v[1]), Q.identity(), S.set(v[2], v[3], v[4])); o.setMatrixAt(i, M); o.setColorAt(i, col.set(v[5])); });
    });
    var pitched = new T.CylinderGeometry(.001, .74, .5, 4, 1); pitched.rotateY(Math.PI / 4); pitched.translate(0, .25, 0);
    inst(pitched, mat('#fff', { flatShading: true }), roofs.filter(function (v) { return v[6]; }), function (v, i, o) { M.compose(V.set(v[0], .03 + v[3], v[1]), Q.identity(), S.set(v[2] * 1.06, .55, v[4] * 1.06)); o.setMatrixAt(i, M); o.setColorAt(i, col.set(v[5])); });
    inst(slab(1, 1, 1, .1, .03), mat('#fff'), roofs.filter(function (v) { return !v[6]; }), function (v, i, o) { M.compose(V.set(v[0], .02 + v[3], v[1]), Q.identity(), S.set(v[2] * 1.05, .07, v[4] * 1.05)); o.setMatrixAt(i, M); o.setColorAt(i, col.set(v[5])); });
    var winMat = new T.MeshStandardMaterial({ color: '#7fa6b8', roughness: .3, emissive: '#ffc45e', emissiveIntensity: 0 });
    inst(new T.PlaneGeometry(.075, .1), winMat, wins, function (v, i, o) { M.compose(V.set(v[0], v[1], v[2]), Q.setFromEuler(E.set(0, v[3] ? Math.PI / 2 : 0, 0)), S.set(1, 1, 1)); o.setMatrixAt(i, M); }, false);
    // round trees in three greens
    var crown = new T.IcosahedronGeometry(.23, 2);
    inst(new T.CylinderGeometry(.028, .04, .22, 6), mat('#9a6b46'), trees, function (v, i, o) { M.compose(V.set(v[0], .12, v[1]), Q.identity(), S.set(1, 1, 1)); o.setMatrixAt(i, M); });
    inst(crown, mat('#fff', { roughness: .95 }), trees, function (v, i, o) { M.compose(V.set(v[0], .2 + .2 * v[2], v[1]), Q.identity(), S.set(v[2], v[2] * 1.08, v[2])); o.setMatrixAt(i, M); o.setColorAt(i, col.set(['#3fae74', '#5cc088', '#2f9862'][i % 3])); });

    // footsteps along the route: pale ahead, leaf green behind
    var steps = Math.min(150, Math.round(len / .125)), foot = new T.CylinderGeometry(.034, .034, .012, 10); foot.scale(1.55, 1, 1);
    var feet = new T.InstancedMesh(foot, mat('#fff', { roughness: .7 }), steps), pale = new T.Color('#d9c39a'), green = new T.Color('#0f9f6b'); feet.receiveShadow = true;
    for (var i = 0; i < steps; i++) { var ft = (i + .5) / steps, p = curve.getPointAt(ft), q = curve.getTangentAt(ft), side = i % 2 ? .062 : -.062; M.compose(V.set(p.x - q.z * side, .058, p.z + q.x * side), Q.setFromEuler(E.set(0, -Math.atan2(q.z, q.x), 0)), S.set(1, 1, 1)); feet.setMatrixAt(i, M); feet.setColorAt(i, pale); }
    feet.frustumCulled = false; scene.add(feet);

    // lamps that switch on behind the group
    var lamps = [], nl = quiet ? 8 : 11;
    for (i = 0; i < nl; i++) {
      var lt = (i + .5) / nl, lp = curve.getPointAt(lt), lq = curve.getTangentAt(lt), sgn = lq.x > 0 ? -1 : 1, lx = lp.x + lq.z * .4 * -sgn, lz = lp.z + lq.x * .4 * sgn;
      if (canalD(lx, lz) < .5 || stops.some(function (s) { return Math.hypot(s.p.x - lx, s.p.z - lz) < .55; })) continue;
      add(new T.CylinderGeometry(.014, .02, .5, 6), mat('#4c5e58'), lx, .28, lz);
      var bulb = add(new T.SphereGeometry(.055, 12, 10), new T.MeshStandardMaterial({ color: '#fff3d0', emissive: '#ffbe4a', emissiveIntensity: 0, roughness: .4 }), lx, .55, lz);
      var pool = new T.Mesh(new T.CircleGeometry(.55, 28), new T.MeshBasicMaterial({ map: glow(T), color: '#ffc75e', transparent: true, opacity: 0, depthWrite: false })); pool.rotation.x = -Math.PI / 2; pool.position.set(lx, .062, lz); scene.add(pool);
      lamps.push({ t: lt, bulb: bulb, pool: pool, on: 0 });
    }

    // the stops
    var acts = [];
    stops.forEach(function (s, n) {
      var c = { start: '#17a673', finish: '#17a673', cafe: '#ff7a3d', food: '#ff7a3d', treat: '#ff7a3d', park: '#34b06a', view: '#3bb3f5', water: '#3bb3f5', culture: '#7b61ff' }[s.kind] || '#ffc83d';
      var ring = add(new T.CylinderGeometry(.27, .29, .035, 30), mat(c), s.p.x, .055, s.p.z), top = add(new T.CylinderGeometry(.2, .2, .012, 26), mat('#ffffff'), s.p.x, .078, s.p.z); ring.castShadow = top.castShadow = false;
      var g = new T.Group(); g.position.copy(s.p).addScaledVector(s.n, s.kind === 'start' || s.kind === 'finish' ? .38 : .82); scene.add(g); var a = { t: s.t, n: n, v: 0 };
      if (s.kind === 'cafe' || s.kind === 'food' || s.kind === 'treat') {
        add(slab(1.05, .62, .62, .08, .03), mat('#fff4e2'), 0, .03, 0, g); add(slab(1.12, .68, .08, .08, .02), mat('#d9653a'), 0, .64, 0, g);
        add(new T.BoxGeometry(.2, .36, .02), mat('#0e8a5d'), -.3, .22, .315, g); add(new T.BoxGeometry(.46, .24, .02), new T.MeshStandardMaterial({ color: '#8fc3d6', roughness: .2, emissive: '#ffcf7a', emissiveIntensity: .25 }), .16, .27, .315, g);
        var aw = new T.Group(); aw.position.set(0, .58, .31); g.add(aw);
        for (var k = 0; k < 7; k++) { var st = add(new T.BoxGeometry(.142, .02, .42), mat(k % 2 ? '#ffffff' : '#ff7a3d'), -.426 + k * .142, 0, .21, aw); var lip = add(new T.CylinderGeometry(.071, .071, .02, 14, 1, false, 0, Math.PI), st.material, -.426 + k * .142, -.004, .42, aw); lip.rotation.set(Math.PI / 2, Math.PI / 2, 0); }
        var tb = new T.Group(); tb.position.set(.72, .03, .3); g.add(tb); add(new T.CylinderGeometry(.12, .12, .02, 18), mat('#fff'), 0, .2, 0, tb); add(new T.CylinderGeometry(.015, .015, .2, 6), mat('#8a9a94'), 0, .1, 0, tb);
        var cup = add(new T.CylinderGeometry(.035, .026, .05, 12), mat('#ff7a3d'), .02, .235, 0, tb); cup.castShadow = false;
        a.set = function (v) { aw.rotation.x = mix(1.42, .34, v); aw.scale.z = mix(.45, 1, v); tb.scale.setScalar(Math.max(.001, v)); };
      } else if (s.kind === 'park' || s.kind === 'view' || s.kind === 'rest') {
        add(new T.CylinderGeometry(.62, .66, .04, 34), mat('#a9dfb4'), 0, .03, 0, g).castShadow = false;
        var br = mat('#b9814f'); add(slab(.5, .15, .03, .03, .008), br, 0, .17, .12, g); add(slab(.5, .03, .15, .01, .008), br, 0, .22, .04, g);[-.18, .18].forEach(function (x) { add(new T.BoxGeometry(.03, .14, .12), mat('#5d6d67'), x, .1, .11, g); });
        var tr = add(crown, mat('#3fae74', { roughness: .95 }), -.36, .52, -.15, g); tr.scale.setScalar(1.25); add(new T.CylinderGeometry(.03, .045, .34, 7), mat('#9a6b46'), -.36, .2, -.15, g);
        if (s.kind === 'view' && !quiet) {
          var sp = new T.Sprite(new T.SpriteMaterial({ map: bubble(T), transparent: true, depthTest: false })); sp.position.set(.28, 1.02, .1); sp.center.set(.3, 0); g.add(sp);
          a.set = function (v) { var k = v * (1 + .18 * Math.sin(v * Math.PI)); sp.scale.set(1.5 * k + .001, .75 * k + .001, 1); sp.material.opacity = v; };
        }
      } else if (s.kind === 'start' || s.kind === 'finish') {
        add(new T.CylinderGeometry(.018, .018, .95, 8), mat('#5d6d67'), 0, .5, 0, g);
        var fl = add(flag(T), mat(s.kind === 'start' ? '#17a673' : '#ff7a3d', { side: T.DoubleSide }), 0, .8, 0, g);
        a.set = function (v) { fl.position.y = mix(.42, .8, s.kind === 'start' ? 1 : v); }; a.flag = fl;
      } else {
        add(slab(.5, .4, .55, .06, .03), mat('#ece8ff'), 0, .03, 0, g); add(new T.ConeGeometry(.34, .26, 4), mat(c), 0, .7, 0, g).rotation.y = Math.PI / 4;
      }
      acts.push(a);
    });

    // the group
    var people = [], skins = ['#f1c9a5', '#8d5a3b', '#d9a066', '#5b3a29'], coats = ['#17a673', '#ff7a3d', '#3bb3f5', '#ffc83d'], hats = [null, '#e84a7f', null, '#7b61ff'];
    for (i = 0; i < 4; i++) {
      var h2 = new T.Group(), body = add(new T.CapsuleGeometry(.075, .13, 4, 12), mat(coats[i]), 0, .28, 0, h2), head = add(new T.SphereGeometry(.068, 16, 12), mat(skins[i]), 0, .47, 0, h2);
      if (hats[i]) { var ht = add(new T.SphereGeometry(.073, 14, 8, 0, 7, 0, 1.5), mat(hats[i]), 0, .485, 0, h2); add(new T.CylinderGeometry(.09, .09, .012, 14), ht.material, 0, .488, 0, h2); }
      else { add(new T.SphereGeometry(.071, 14, 8, 0, 7, 0, 1.35), mat(i ? '#2c211b' : '#6b4226'), 0, .482, -.006, h2); }
      if (i === 0) add(slab(.12, .07, .15, .03, .012), mat('#ffc83d'), 0, .2, -.09, h2);
      var legs = [-.035, .035].map(function (x) { var l = new T.Group(); l.position.set(x, .19, 0); h2.add(l); add(new T.CapsuleGeometry(.024, .1, 3, 8), mat('#33433e'), 0, -.075, 0, l); return l; });
      h2.scale.setScalar(quiet ? 1.25 : 1.2); scene.add(h2); people.push({ g: h2, legs: legs, lag: [.0, .017, .031, .047][i], side: [.0, .075, -.075, .03][i], b: body });
    }

    // morning to evening
    var hemi = new T.HemisphereLight('#ffffff', '#f0d9b0', 1.1), sun = new T.DirectionalLight('#fff', 2.4), fill = new T.DirectionalLight('#cfe6ff', .5);
    fill.position.set(-4, 5, 9); sun.castShadow = true; sun.shadow.mapSize.set(ctx.small ? 1024 : 2048, ctx.small ? 1024 : 2048);
    var sc = sun.shadow.camera; sc.left = -8.6; sc.right = 8.6; sc.top = 6; sc.bottom = -6; sc.far = 40; sun.shadow.bias = -.0006; sun.shadow.normalBias = .03; sun.shadow.radius = 4;
    scene.add(hemi, sun, sun.target, fill);
    var SKY = [['#ffe3bd', '#fff8ea', '#ffd9a8', 2.1, 1.0], ['#bfe8ff', '#f3fbff', '#fff6e6', 2.25, 1.05], ['#ffd2ae', '#ffeedd', '#ff9d5c', 1.9, .82], ['#5c6399', '#f0b49c', '#93a0ea', .95, .74]], ca = new T.Color(), cb = new T.Color();
    var AT = [0, .4, .78, 1];
    function sky(t) {
      var k = 0; while (k < 2 && t > AT[k + 1]) k++;
      var f = clamp((t - AT[k]) / (AT[k + 1] - AT[k]), 0, 1), A = SKY[k], B = SKY[k + 1];
      var top = ca.set(A[0]).lerp(cb.set(B[0]), f).getStyle(), low = ca.set(A[1]).lerp(cb.set(B[1]), f).getStyle();
      if (!quiet) el.style.background = 'linear-gradient(' + top + ', ' + low + ' 78%)';
      sun.color.set(A[2]).lerp(cb.set(B[2]), f); sun.intensity = mix(A[3], B[3], f); hemi.intensity = mix(A[4], B[4], f);
      var an = mix(-1.05, 1.05, t); sun.position.set(Math.sin(an) * 12, 4.5 + Math.cos(an) * 9, 5.5);
      winMat.emissiveIntensity = clamp((t - .66) * 5, 0, 1.6);
      el.classList.toggle('ccn-late', t > .9 && !quiet);
    }

    var t = clamp(opt.at || 0, 0, 1), goal = t, walk = 0, lastStep = -2, dirty = true;
    if (!quiet && !ctx.still && !opt.at) goal = stops[1].t;   // the group sets off by itself, once, to the café
    function paint(dt, time) {
      var moving = Math.abs(goal - t) > .0004;
      if (moving) { var v = dt * mix(.075, .26, clamp(Math.abs(goal - t) * 3, 0, 1)) * 9 / Math.max(7, len) * 1.6; t += clamp(goal - t, -v, v); walk += dt * 9; dirty = true; }
      else if (t !== goal) { t = goal; dirty = true; }
      var dir = goal < t - .0004 ? -1 : 1;
      people.forEach(function (p, i) {
        var pt = clamp(t - p.lag * 9 / len + (i ? 0 : .004), 0, 1), q = curve.getPointAt(pt), n = curve.getTangentAt(pt), back = Math.max(0, p.lag * 9 / len - t) * len;
        var px = q.x - n.x * back - n.z * p.side, pz = q.z - n.z * back + n.x * p.side, up = canalD(px, pz) < .62 ? .1 : 0;
        p.g.position.set(px, .05 + up + (moving ? Math.abs(Math.sin(walk + i)) * .02 : ctx.still ? 0 : Math.sin(time * 1.6 + i * 1.7) * .004), pz);
        var want = Math.atan2(n.x * dir, n.z * dir), d = want - p.g.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); p.g.rotation.y += ctx.still ? d : d * Math.min(1, dt * 9);
        p.legs.forEach(function (l, j) { l.rotation.x = moving ? Math.sin(walk + i + j * Math.PI) * .6 : l.rotation.x * .85; });
      });
      if (dirty) {
        for (var i = 0; i < steps; i++) feet.setColorAt(i, (i + .5) / steps <= t + .002 ? green : pale); feet.instanceColor.needsUpdate = true;
        sky(quiet ? .34 : t); dirty = false;
      }
      lamps.forEach(function (l) { var w = l.t <= t ? 1 : 0; l.on = ctx.still ? w : l.on + (w - l.on) * Math.min(1, dt * 5); l.bulb.material.emissiveIntensity = l.on * mix(.7, 2.6, t); l.pool.material.opacity = l.on * mix(.2, .75, clamp(t * 1.2 - .2, 0, 1)); });
      acts.forEach(function (a) { var w = t >= a.t - .012 ? 1 : 0; a.v = ctx.still ? w : a.v + (w - a.v) * Math.min(1, dt * 4.5); if (a.set) a.set(a.v); if (a.flag && !ctx.still) a.flag.rotation.y = Math.sin(time * 2) * .12; });
      var s = -1; stops.forEach(function (x, n) { if (t >= x.t - .012) s = n; });
      if (say && (s !== lastStep || moving || dirty)) { lastStep = s; say(t, s); }
    }
    function ground2t(e) {
      var b = R.domElement.getBoundingClientRect(), rc = new T.Raycaster(), hit = new T.Vector3();
      rc.setFromCamera(new T.Vector2((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1), ctx.camera);
      return rc.ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), -.05), hit) ? nearT(hit.x, hit.z) : null;
    }
    var hold = false;
    function go(v) { goal = clamp(v, 0, 1); if (ctx.still) { t = goal; dirty = true; if (el.__nd) el.__nd.redraw(); } }
    function down(e) { if (e.target.closest('button,input,a')) return; var n = ground2t(e); if (!n || n[1] > 1.6) return; hold = true; el.classList.add('ccn-hold'); go(n[0]); }
    function move(e) { if (!hold) return; var n = ground2t(e); if (n) go(n[0]); }
    function up() { hold = false; el.classList.remove('ccn-hold'); }
    if (!quiet) { el.addEventListener('pointerdown', down); window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up); }
    el.ccn = { go: go, step: function (i) { if (stops[i]) go(stops[i].t); }, t: function () { return t; }, stops: stops.map(function (s) { return s.t; }) };
    return {
      frame: function (time, dt) { paint(dt, time); },
      resize: function (w, h) {
        var a = w / h, c = ctx.camera, half = Math.tan(c.fov * Math.PI / 360), need = Math.max(W * (quiet ? .6 : .56) / (half * a), (quiet ? 3.75 : 4.05) / half);
        var up = quiet ? .72 : .66; c.position.set(0, need * up, need * Math.sqrt(1 - up * up) + .3); c.lookAt(0, quiet ? 0 : .15, .1); c.updateProjectionMatrix();
      },
      dispose: function () { el.removeEventListener('pointerdown', down); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up); el.ccn = null; }
    };
  }
  function glow(T) {
    if (glow.c) return new T.CanvasTexture(glow.c);
    var c = glow.c = document.createElement('canvas'), g; c.width = c.height = 64; g = c.getContext('2d'); var r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,255,255,.9)'); r.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = r; g.fillRect(0, 0, 64, 64); return new T.CanvasTexture(c);
  }
  function bubble(T) {   // a voice note: play mark and sound bars in a speech bubble
    var c = document.createElement('canvas'), g; c.width = 512; c.height = 256; g = c.getContext('2d');
    g.fillStyle = '#fff'; g.strokeStyle = '#1d2b27'; g.lineWidth = 8; g.beginPath(); g.roundRect(12, 12, 488, 176, 80); g.fill(); g.stroke();
    g.beginPath(); g.moveTo(120, 184); g.lineTo(150, 246); g.lineTo(200, 184); g.closePath(); g.fill(); g.beginPath(); g.moveTo(118, 188); g.lineTo(150, 246); g.lineTo(202, 188); g.stroke();
    g.fillStyle = '#ff7a3d'; g.beginPath(); g.arc(98, 100, 52, 0, 7); g.fill(); g.fillStyle = '#fff'; g.beginPath(); g.moveTo(82, 72); g.lineTo(82, 128); g.lineTo(126, 100); g.fill();
    g.fillStyle = '#17a673'; [30, 62, 96, 50, 80, 108, 60, 36, 74, 44, 26].forEach(function (h, i) { g.beginPath(); g.roundRect(180 + i * 27, 100 - h / 2, 14, h, 7); g.fill(); });
    var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t;
  }
  function flag(T) { var s = new T.Shape(); s.moveTo(0, 0); s.quadraticCurveTo(.2, .07, .42, 0); s.lineTo(.36, -.12); s.lineTo(.42, -.25); s.quadraticCurveTo(.2, -.18, 0, -.25); return new T.ShapeGeometry(s, 8).translate(0, .12, 0); }

  window.CCN = {
    step: function (el, i) { var n = 0; (function go() { if (el.ccn) el.ccn.step(i); else if (n++ < 40) setTimeout(go, 250); })(); },
    mount: function (el, json, onStep) {
      if (!el || !window.ND) return false;
      var opt = typeof json === 'string' ? JSON.parse(json) : (json || {});
      var out = el.closest('[data-ccn]') || el, slider = out.querySelector('[data-ccn-slider]'), btns = out.querySelectorAll('[data-ccn-step]'), cap = out.querySelectorAll('[data-ccn-cap]'), shown = -9;
      function say(t, i) {
        if (slider && document.activeElement !== slider) slider.value = Math.round(t * 100);
        if (i === shown) return; shown = i;
        btns.forEach(function (b) { var on = +b.getAttribute('data-ccn-step') === i; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
        cap.forEach(function (c) { c.hidden = +c.getAttribute('data-ccn-cap') !== Math.max(0, i); });
        if (onStep) onStep(i);
      }
      var wait = null, h = window.ND.stage(el, { fov: 27, camera: [0, 9, 12], look: [0, 0, 0], build: function (ctx) { var a = build(ctx, opt, el, say); if (wait) { wait(); } return a; } });
      if (!h) return false;
      function run(f) { if (el.ccn) f(el.ccn); else wait = function () { f(el.ccn); }; }
      if (slider && !slider.__ccn) { slider.__ccn = 1; slider.addEventListener('input', function () { run(function (c) { c.go(slider.value / 100); }); }); }
      btns.forEach(function (b) { if (b.__ccn) return; b.__ccn = 1; b.addEventListener('click', function () { var i = +b.getAttribute('data-ccn-step'); if (!el.ccn) say(0, i); run(function (c) { c.step(i); }); }); });
      return true;
    }
  };
})();
