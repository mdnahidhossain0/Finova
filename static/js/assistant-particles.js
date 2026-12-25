/**
 * Finova assistant particle background.
 *
 * A canvas of particles behind the assistant pages. They rotate as a
 * colour-shifting sphere, re-form into the last words typed in the message
 * box, form the first words of the newest reply once when it arrives, and
 * scatter away from the mouse or touch point.
 *
 * Only text already on the page is drawn. Nothing is sent anywhere.
 */
(function () {
  "use strict";

  if (!window.HTMLCanvasElement || !window.matchMedia) return;

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var darkScheme = window.matchMedia("(prefers-color-scheme: dark)");
  var coarsePointer = window.matchMedia("(pointer: coarse)");

  var canvas = document.createElement("canvas");
  canvas.className = "pw-canvas";
  canvas.setAttribute("aria-hidden", "true");
  var ctx = canvas.getContext("2d");
  if (!ctx) return;
  document.body.insertBefore(canvas, document.body.firstChild);

  var badge = document.createElement("span");
  badge.className = "pw-badge";
  badge.setAttribute("aria-hidden", "true");
  badge.hidden = true;
  badge.innerHTML = '<span class="pw-badge-dot"></span><span class="pw-badge-label">particles active</span>';
  var header = document.querySelector(".site-header");
  var mobileBar = document.querySelector(".sidebar-top");

  // The site header is hidden on small screens, where the sidebar's top bar
  // takes its place, so the badge moves there (as a compact dot).
  function placeBadge() {
    var headerShown = header && window.getComputedStyle(header).display !== "none";
    if (headerShown) {
      if (badge.parentNode !== header) header.insertBefore(badge, header.firstChild);
    } else if (mobileBar) {
      if (badge.parentNode !== mobileBar) mobileBar.insertBefore(badge, mobileBar.lastElementChild);
    }
  }
  placeBadge();

  /* -----------------------------------------------------------------
   * Device budget
   * ----------------------------------------------------------------- */

  function isSmallScreen() {
    return window.innerWidth < 768 || coarsePointer.matches;
  }

  function particleBudget() {
    var cores = navigator.hardwareConcurrency || 4;
    var memory = navigator.deviceMemory || 8;
    var n = 10000;
    if (isSmallScreen()) n = 2400;
    else if (window.innerWidth < 1200) n = 6000;
    if (cores <= 4) n = Math.min(n, isSmallScreen() ? 1600 : 3500);
    if (memory <= 4) n = Math.min(n, 3000);
    if (memory <= 2) n = Math.min(n, 1400);
    return n;
  }

  var MAX = particleBudget();
  var MIN = Math.min(MAX, 1200);
  var n = MAX; // active particles; lowered if frames run slow

  var px = new Float32Array(MAX), py = new Float32Array(MAX), pz = new Float32Array(MAX);
  var vx = new Float32Array(MAX), vy = new Float32Array(MAX), vz = new Float32Array(MAX);
  var tx = new Float32Array(MAX), ty = new Float32Array(MAX), tz = new Float32Array(MAX);
  var sx = new Float32Array(MAX), sy = new Float32Array(MAX), ss = new Float32Array(MAX);
  var hue = new Float32Array(MAX), phase = new Float32Array(MAX);
  var bucketOf = new Uint16Array(MAX), order = new Uint32Array(MAX);

  var FOV = 550, CAMERA_Z = 600, PHI = Math.PI * (1 + Math.sqrt(5));
  var HUE_BUCKETS = 36, ALPHA_LEVELS = [0.28, 0.5, 0.75, 1];
  // One row of alpha levels per hue, plus one row for the word colour.
  var BUCKETS = (HUE_BUCKETS + 1) * ALPHA_LEVELS.length;
  var counts = new Uint32Array(BUCKETS + 1);

  var W = 0, H = 0, CX = 0, CY = 0, dpr = 1;
  var repelRadius = 110;
  var state = 0; // 0 = sphere, 1 = word
  var phrase = "";
  var pointerX = -9999, pointerY = -9999;
  var t = 0, rotY = 0;
  var revertTimer = 0;
  var rafId = 0, lastTime = 0, acc = 0;
  var slowFrames = 0, frameCount = 0;

  /* -----------------------------------------------------------------
   * Theme
   * ----------------------------------------------------------------- */

  var palette;
  var styles = [];

  function buildPalette() {
    var dark = darkScheme.matches;
    palette = dark
      ? { sphereS: 88, sphereL: 76, wordH: 168, wordS: 70, wordL: 86, alpha: 1, glow: "255,255,255" }
      : { sphereS: 78, sphereL: 44, wordH: 166, wordS: 80, wordL: 30, alpha: 0.85, glow: "18,107,85" };
    styles = [];
    for (var h = 0; h < HUE_BUCKETS; h++) {
      for (var a = 0; a < ALPHA_LEVELS.length; a++) {
        styles.push("hsla(" + (h * 360 / HUE_BUCKETS) + "," + palette.sphereS + "%," + palette.sphereL + "%," +
          (ALPHA_LEVELS[a] * palette.alpha).toFixed(3) + ")");
      }
    }
    // The last bucket row holds the word colour at each alpha level.
    for (var w = 0; w < ALPHA_LEVELS.length; w++) {
      styles.push("hsla(" + palette.wordH + "," + palette.wordS + "%," + palette.wordL + "%," +
        (ALPHA_LEVELS[w] * palette.alpha).toFixed(3) + ")");
    }
  }

  /* -----------------------------------------------------------------
   * Geometry
   * ----------------------------------------------------------------- */

  function contentBox() {
    var main = document.getElementById("main-content");
    var rect = main ? main.getBoundingClientRect() : null;
    var left = rect ? Math.max(0, rect.left) : 0;
    var right = rect ? Math.min(window.innerWidth, rect.right) : window.innerWidth;
    if (right - left < 200) { left = 0; right = window.innerWidth; }
    var top = header ? Math.max(0, header.getBoundingClientRect().bottom) : 0;
    if (top > window.innerHeight / 3) top = 0;
    return { left: left, width: right - left, top: top, height: window.innerHeight - top };
  }

  var box = { left: 0, width: 0, top: 0, height: 0 };

  function resize() {
    var cap = isSmallScreen() ? 1.25 : 1.5;
    dpr = Math.min(window.devicePixelRatio || 1, cap);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    box = contentBox();
    CX = box.left + box.width / 2;
    CY = box.top + box.height / 2;
    repelRadius = isSmallScreen() ? 80 : 110;
    if (state === 0) sphereTargets();
    else wordTargets(phrase);
  }

  function sphereTargets() {
    var base = Math.min(box.width, box.height);
    var R = base * (base > 1000 ? 0.3 : 0.38);
    // Portrait phones: let the sphere reach past the narrow column so it
    // still shows around the cards.
    if (box.width < 600 && box.height > box.width) R = Math.min(box.width * 0.55, box.height * 0.3);
    for (var i = 0; i < n; i++) {
      var polar = Math.acos(1 - 2 * (i + 0.5) / n), azim = PHI * i;
      tx[i] = Math.sin(polar) * Math.cos(azim) * R;
      ty[i] = Math.sin(polar) * Math.sin(azim) * R;
      tz[i] = Math.cos(polar) * R;
    }
  }

  function scatter() {
    for (var i = 0; i < MAX; i++) {
      px[i] = (Math.random() - 0.5) * W * 2;
      py[i] = (Math.random() - 0.5) * H * 2;
      pz[i] = (Math.random() - 0.5) * 1000;
      vx[i] = vy[i] = vz[i] = 0;
      hue[i] = (i / MAX) * 320 + 170;
      phase[i] = Math.random() * Math.PI * 2;
    }
  }

  // Rasterise the phrase on a small offscreen canvas and return the filled
  // pixel positions, centred on 0,0 in page pixels.
  function samplePhrase(text) {
    var k = Math.min(1, Math.sqrt(260000 / Math.max(1, box.width * box.height)));
    var ow = Math.max(1, Math.floor(box.width * k)), oh = Math.max(1, Math.floor(box.height * k));
    var off = document.createElement("canvas");
    off.width = ow;
    off.height = oh;
    var c2 = off.getContext("2d", { willReadFrequently: true });
    var words = text.split(" "), lines = [], cur = "";
    var max = text.length > 25 ? 12 : 20;
    words.forEach(function (word) {
      if (cur && (cur + word).length > max) { lines.push(cur.trim()); cur = word + " "; }
      else cur += word + " ";
    });
    lines.push(cur.trim());
    // Fit the widest line to the content column, within a height budget.
    var font = function (size) { return "900 " + size + "px 'Arial Black', Arial, sans-serif"; };
    var fs = Math.min(oh * 0.42 / lines.length, 170 * k);
    c2.font = font(fs);
    var widest = 0;
    lines.forEach(function (line) { widest = Math.max(widest, c2.measureText(line).width); });
    if (widest > ow * 0.86) { fs *= ow * 0.86 / widest; c2.font = font(fs); }
    c2.fillStyle = "#fff";
    c2.textAlign = "center";
    c2.textBaseline = "middle";
    var lh = fs * 1.1, startY = oh / 2 - (lines.length - 1) * lh / 2;
    lines.forEach(function (line, i) { c2.fillText(line, ow / 2, startY + i * lh); });
    var data = c2.getImageData(0, 0, ow, oh).data;
    var pts = [];
    for (var y = 0; y < oh; y++) {
      for (var x = 0; x < ow; x++) {
        if (data[(y * ow + x) * 4 + 3] > 120) {
          pts.push((x - ow / 2 + Math.random() - 0.5) / k, (y - oh / 2 + Math.random() - 0.5) / k);
        }
      }
    }
    for (var i = pts.length / 2 - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1)), ia = i * 2, ja = j * 2, tmp;
      tmp = pts[ia]; pts[ia] = pts[ja]; pts[ja] = tmp;
      tmp = pts[ia + 1]; pts[ia + 1] = pts[ja + 1]; pts[ja + 1] = tmp;
    }
    return pts;
  }

  function wordTargets(text) {
    var pts = samplePhrase(text), count = pts.length / 2;
    if (!count) return false;
    for (var i = 0; i < n; i++) {
      var idx = (i % count) * 2;
      tx[i] = pts[idx];
      ty[i] = pts[idx + 1];
      tz[i] = 0;
    }
    return true;
  }

  /* -----------------------------------------------------------------
   * Public controls
   * ----------------------------------------------------------------- */

  function clean(text) {
    return (text || "")
      .replace(/[*_#`>|~[\]{}<]/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .split(" ")
      .map(function (word) { return word.length > 18 ? word.slice(0, 17) + "…" : word; });
  }

  function toSphere() {
    clearTimeout(revertTimer);
    state = 0;
    phrase = "";
    rotY = 0;
    sphereTargets();
    badge.hidden = true;
    if (reduceMotion.matches) renderStatic();
  }

  function toWord(text, revertAfter) {
    if (reduceMotion.matches) return;
    if (!text) { toSphere(); return; }
    clearTimeout(revertTimer);
    phrase = text;
    if (!wordTargets(text)) { toSphere(); return; }
    state = 1;
    rotY = 0;
    badge.hidden = false;
    if (revertAfter) revertTimer = setTimeout(toSphere, revertAfter);
  }

  function lastWords(text, count) { return clean(text).slice(-count).join(" "); }
  function firstWords(text, count) { return clean(text).slice(0, count).join(" "); }

  /* -----------------------------------------------------------------
   * Loop
   * ----------------------------------------------------------------- */

  function step() {
    t += 0.005;
    if (state === 0) rotY += 0.006;
    var jitter = state === 0 ? 1.8 : 0;
    var cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    var sp = state === 0 ? 0.02 : 0.022;
    var r2 = repelRadius * repelRadius;
    var force = state === 0 ? 22 : 45;
    var repel = pointerX > -9000;
    for (var i = 0; i < n; i++) {
      var gx = tx[i] * cosY - tz[i] * sinY, gy = ty[i], gz = tx[i] * sinY + tz[i] * cosY;
      if (jitter) {
        var ph = phase[i];
        gx += Math.sin(t * 8 + ph) * jitter;
        gy += Math.cos(t * 9 + ph) * jitter;
        gz += Math.sin(t * 7 + ph * 2) * jitter;
      }
      vx[i] += (gx - px[i]) * sp;
      vy[i] += (gy - py[i]) * sp;
      vz[i] += (gz - pz[i]) * sp;
      if (repel) {
        var dx = sx[i] - pointerX, dy = sy[i] - pointerY, d2 = dx * dx + dy * dy;
        if (d2 < r2 && d2 > 1) {
          var d = Math.sqrt(d2), mag = force * (1 - d / repelRadius);
          vx[i] += dx / d * mag;
          vy[i] += dy / d * mag;
        }
      }
      vx[i] *= 0.82; vy[i] *= 0.82; vz[i] *= 0.82;
      px[i] += vx[i]; py[i] += vy[i]; pz[i] += vz[i];
    }
  }

  function draw(fade) {
    if (fade) {
      // Fade the previous frame towards transparent, so trails work on
      // either theme without tinting the page.
      ctx.globalCompositeOperation = "destination-out";
      ctx.fillStyle = "rgba(0,0,0,0.3)";
      ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = "source-over";
    } else {
      ctx.clearRect(0, 0, W, H);
    }

    var levels = ALPHA_LEVELS.length, wordRow = HUE_BUCKETS * levels;
    var hueShift = t * 25, i, b;
    counts.fill(0);
    for (i = 0; i < n; i++) {
      var z = pz[i] + CAMERA_Z;
      if (z < 10) { bucketOf[i] = BUCKETS; ss[i] = 0; sx[i] = sy[i] = -9999; continue; }
      var scale = FOV / z;
      sx[i] = px[i] * scale + CX;
      sy[i] = py[i] * scale + CY;
      var speed = Math.abs(vx[i]) + Math.abs(vy[i]) + Math.abs(vz[i]);
      var alpha = (0.42 + speed * 0.1) * scale * 0.9;
      ss[i] = Math.max(0.5, (0.7 + speed * 0.12) * scale) * 1.6;
      if (state === 1) alpha *= 2;
      var level = alpha >= 0.9 ? 3 : alpha >= 0.62 ? 2 : alpha >= 0.4 ? 1 : 0;
      if (state === 1) b = wordRow + level;
      else b = (Math.floor(((hue[i] + hueShift) % 360) / (360 / HUE_BUCKETS)) % HUE_BUCKETS) * levels + level;
      bucketOf[i] = b;
      counts[b + 1]++;
    }
    for (b = 1; b <= BUCKETS; b++) counts[b] += counts[b - 1];
    for (i = 0; i < n; i++) {
      if (bucketOf[i] < BUCKETS) order[counts[bucketOf[i]]++] = i;
    }
    // counts[b] now marks the end of bucket b.
    var start = 0;
    for (b = 0; b < BUCKETS; b++) {
      var end = counts[b];
      if (end > start) {
        ctx.fillStyle = styles[b];
        ctx.beginPath();
        for (var k = start; k < end; k++) {
          var p = order[k], s = ss[p];
          ctx.rect(sx[p] - s / 2, sy[p] - s / 2, s, s);
        }
        ctx.fill();
      }
      start = end;
    }

    if (pointerX > -9000 && state === 1) {
      var grd = ctx.createRadialGradient(pointerX, pointerY, 0, pointerX, pointerY, repelRadius);
      grd.addColorStop(0, "rgba(" + palette.glow + ",0.06)");
      grd.addColorStop(1, "rgba(" + palette.glow + ",0)");
      ctx.fillStyle = grd;
      ctx.fillRect(pointerX - repelRadius, pointerY - repelRadius, repelRadius * 2, repelRadius * 2);
    }
  }

  var STEP_MS = 1000 / 60;

  function frame(now) {
    rafId = window.requestAnimationFrame(frame);
    if (!lastTime) lastTime = now;
    acc += Math.max(0, Math.min(100, now - lastTime));
    lastTime = now;
    if (acc < STEP_MS - 1) return; // keep 60 steps a second on faster screens
    var began = performance.now();
    var steps = 0;
    while (acc >= STEP_MS - 1 && steps < 2) { step(); acc -= STEP_MS; steps++; }
    if (acc > STEP_MS) acc = 0;
    draw(true);
    adapt(performance.now() - began);
  }

  // Drop particles when frames take too long, so scrolling and typing
  // stay smooth on slower machines.
  function adapt(cost) {
    frameCount++;
    if (cost > 11) slowFrames++;
    if (frameCount < 90) return;
    if (slowFrames > 45 && n > MIN) {
      n = Math.max(MIN, Math.floor(n * 0.75));
      if (state === 0) sphereTargets(); else wordTargets(phrase);
    }
    frameCount = slowFrames = 0;
  }

  function start() {
    if (rafId || document.hidden || reduceMotion.matches) return;
    lastTime = 0;
    acc = 0;
    rafId = window.requestAnimationFrame(frame);
  }

  function stop() {
    if (rafId) window.cancelAnimationFrame(rafId);
    rafId = 0;
  }

  // Reduced motion: one calm, still frame of the sphere.
  function renderStatic() {
    stop();
    state = 0;
    badge.hidden = true;
    sphereTargets();
    var cosY = Math.cos(0.6), sinY = Math.sin(0.6);
    for (var i = 0; i < n; i++) {
      px[i] = tx[i] * cosY - tz[i] * sinY;
      py[i] = ty[i];
      pz[i] = tx[i] * sinY + tz[i] * cosY;
      vx[i] = vy[i] = vz[i] = 0;
    }
    draw(false);
  }

  /* -----------------------------------------------------------------
   * Events
   * ----------------------------------------------------------------- */

  function clearPointer() { pointerX = pointerY = -9999; }

  window.addEventListener("mousemove", function (e) { pointerX = e.clientX; pointerY = e.clientY; }, { passive: true });
  document.documentElement.addEventListener("mouseleave", clearPointer);
  window.addEventListener("blur", clearPointer);
  function touchPoint(e) {
    if (e.touches.length) { pointerX = e.touches[0].clientX; pointerY = e.touches[0].clientY; }
  }
  window.addEventListener("touchstart", touchPoint, { passive: true });
  window.addEventListener("touchmove", touchPoint, { passive: true });
  window.addEventListener("touchend", clearPointer, { passive: true });
  window.addEventListener("touchcancel", clearPointer, { passive: true });

  var resizeTimer = 0;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      placeBadge();
      resize();
      if (reduceMotion.matches) renderStatic();
    }, 150);
  }, { passive: true });

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) stop(); else start();
  });

  function onSchemeChange() {
    buildPalette();
    if (reduceMotion.matches) renderStatic();
  }
  function onMotionChange() {
    if (reduceMotion.matches) { clearTimeout(revertTimer); renderStatic(); }
    else { ctx.clearRect(0, 0, W, H); scatter(); toSphere(); start(); }
  }
  if (darkScheme.addEventListener) {
    darkScheme.addEventListener("change", onSchemeChange);
    reduceMotion.addEventListener("change", onMotionChange);
  }

  // Typing: form the last few words, debounced.
  var input = document.querySelector(".chat-input-bar textarea");
  var typeTimer = 0;
  if (input) {
    input.addEventListener("input", function () {
      clearTimeout(typeTimer);
      var value = input.value;
      if (!value.trim()) { toSphere(); return; }
      typeTimer = setTimeout(function () { toWord(lastWords(value, 4)); }, 220);
    });
    var form = input.closest("form");
    if (form) {
      form.addEventListener("submit", function () {
        clearTimeout(typeTimer);
        if (input.value.trim()) toWord(firstWords(input.value, 4));
      });
    }
  }

  // Reply: play once for the newest assistant message.
  function playNewestReply() {
    var replies = document.querySelectorAll(".chat-bubble-assistant [data-reply-text]");
    if (!replies.length) return;
    var reply = replies[replies.length - 1];
    var bubble = reply.closest("[data-message-id]");
    var id = bubble ? bubble.getAttribute("data-message-id") : "";
    var key = "finova.particles.reply";
    try {
      if (id && window.sessionStorage.getItem(key) === id) return;
      if (id) window.sessionStorage.setItem(key, id);
    } catch (err) { /* storage unavailable: play anyway */ }
    var words = firstWords(reply.textContent, 4);
    if (words) setTimeout(function () { if (!phrase) toWord(words, 4500); }, 350);
  }

  /* -----------------------------------------------------------------
   * Start
   * ----------------------------------------------------------------- */

  buildPalette();
  resize();
  scatter();
  sphereTargets();
  if (reduceMotion.matches) {
    renderStatic();
  } else {
    start();
    playNewestReply();
  }

  window.FinovaParticles = { toWord: toWord, toSphere: toSphere };
})();
