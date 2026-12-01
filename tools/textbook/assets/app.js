// Depth toggles (Hear / Understand / Derive), auto-play of the examples, theme toggle, mobile menu, reading progress,
// current-section chips, and client-side math only when the build could not pre-render it.
(function () {
  var KEY = "tb-layers", THEME = "tb-theme", AUTO = "tb-autoplay";
  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  function apply(state) {
    ["hear", "understand", "derive"].forEach(function (l) {
      var on = state[l] !== false;
      document.body.classList.toggle("hide-" + l, !on);
      document.querySelectorAll('.layers button[data-layer="' + l + '"]').forEach(function (b) {
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    });
  }
  document.addEventListener("DOMContentLoaded", function () {
    var state = load();
    apply(state);
    document.querySelectorAll(".layers button").forEach(function (b) {
      b.addEventListener("click", function () {
        var l = b.getAttribute("data-layer");
        state[l] = state[l] === false;
        var anyOn = ["hear", "understand", "derive"].some(function (k) { return state[k] !== false; });
        if (!anyOn) state[l] = true;
        save(KEY, JSON.stringify(state)); apply(state);
      });
    });

    // Auto-play: when an example ends, the next one on the page that is shown (its depth layer on) scrolls into
    // view and plays. Starting any example pauses the others either way.
    var media = Array.prototype.slice.call(document.querySelectorAll("main video, main figure:not(.ab) audio"));
    var abs = [], auto = false;
    try { auto = localStorage.getItem(AUTO) === "1"; } catch (e) { /* private mode */ }
    function showAuto() {
      document.querySelectorAll(".layers .autoplay").forEach(function (b) { b.setAttribute("aria-pressed", auto ? "true" : "false"); });
    }
    showAuto();
    document.querySelectorAll(".layers .autoplay").forEach(function (b) {
      b.addEventListener("click", function () { auto = !auto; save(AUTO, auto ? "1" : "0"); showAuto(); });
    });
    media.forEach(function (el, i) {
      el.addEventListener("play", function () {
        media.forEach(function (o) { if (o !== el && !o.paused) o.pause(); });
        abs.forEach(function (stop) { stop(); });
      });
      el.addEventListener("ended", function () {
        if (!auto) return;
        for (var j = i + 1; j < media.length; j++) {
          var next = media[j];
          if (next.offsetParent === null) continue;          // inside a hidden depth layer
          next.scrollIntoView({ behavior: "smooth", block: "center" });
          var p = next.play();
          if (p && p.catch) p.catch(function () { /* the browser refused: the reader presses play */ });
          return;
        }
      });
    });

    // A/B passages: all versions run together, one audible, so switching keeps the beat.
    document.querySelectorAll("figure.ab").forEach(function (fig) {
      var data = JSON.parse(fig.getAttribute("data-ab")), els = {}, names = [], cur = "plain", drag = false, shown = "";
      fig.querySelectorAll("audio").forEach(function (a) { var v = a.getAttribute("data-version"); els[v] = a; names.push(v); a.removeAttribute("controls"); });
      var ui = document.createElement("div"); ui.className = "ab-ui";
      ui.innerHTML = '<button type="button" class="ab-play">Play</button><span class="ab-pick" role="group" aria-label="Version">' +
        names.map(function (n) { return '<button type="button" data-v="' + n + '" aria-pressed="' + (n === cur) + '">' + els[n].getAttribute("data-label") + "</button>"; }).join("") + "</span>" +
        '<input type="range" min="0" max="1000" value="0" step="1" aria-label="Position"><div class="ab-chords"></div>';
      fig.insertBefore(ui, fig.firstChild);
      var play = ui.querySelector(".ab-play"), range = ui.querySelector("input"), strip = ui.querySelector(".ab-chords");
      function others() { return names.filter(function (n) { return n !== cur; }).map(function (n) { return els[n]; }); }
      function draw() {
        var t = els[cur].currentTime, beat = t / data.beat, four = 4 * data.bar / data.beat, v = data.versions[cur], at = 0, list = [];
        v.chords.forEach(function (c) { var a = at; at += c[1]; list.push({ s: c[0], a: a, b: at }); });
        var page = Math.floor(Math.min(beat, at - .01) / four), key = cur + page + "/" + Math.floor(beat * 4);
        if (els[cur].duration && !drag) range.value = Math.round(1000 * t / els[cur].duration);
        if (key === shown) return;
        shown = key; strip.textContent = "";
        list.forEach(function (c) {
          if (c.b <= page * four + 1e-6 || c.a >= (page + 1) * four - 1e-6) return;
          var s = document.createElement("span"); s.textContent = c.s;
          if (v.golden.some(function (g) { return c.a >= g[0] - 1e-6 && c.b <= g[1] + 1e-6; })) s.className = "g";
          if (beat >= c.a && beat < c.b) s.className += " now";
          strip.appendChild(s);
        });
      }
      function pause() { names.forEach(function (n) { els[n].pause(); }); play.textContent = "Play"; }
      function frame() {
        if (els[cur].paused) { draw(); return; }
        others().forEach(function (e) { if (Math.abs(e.currentTime - els[cur].currentTime) > .08) e.currentTime = els[cur].currentTime; });
        draw(); requestAnimationFrame(frame);
      }
      function start() {
        abs.forEach(function (stop) { if (stop !== pause) stop(); });
        media.forEach(function (o) { if (!o.paused) o.pause(); });
        play.textContent = "Pause";
        els[cur].muted = false;
        others().forEach(function (e) { e.muted = true; e.currentTime = els[cur].currentTime; });
        [els[cur]].concat(others()).forEach(function (e, i) {
          var p = e.play();
          if (p && p.catch) p.catch(function () { if (!i) play.textContent = "Play"; });
        });
        requestAnimationFrame(frame);
      }
      play.addEventListener("click", function () { if (els[cur].paused) start(); else pause(); });
      ui.querySelectorAll("[data-v]").forEach(function (b) {
        b.addEventListener("click", function () {
          var was = els[cur];
          cur = b.getAttribute("data-v");
          if (was !== els[cur]) {
            if (Math.abs(els[cur].currentTime - was.currentTime) > .03) els[cur].currentTime = was.currentTime;
            els[cur].muted = false; was.muted = true;
          }
          ui.querySelectorAll("[data-v]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
          draw();
        });
      });
      range.addEventListener("input", function () {
        drag = true;
        if (els[cur].duration) names.forEach(function (n) { els[n].currentTime = range.value / 1000 * els[cur].duration; });
        draw();
      });
      range.addEventListener("change", function () { drag = false; });
      names.forEach(function (n) {
        els[n].addEventListener("ended", function () {
          if (els[n] !== els[cur]) return;
          pause(); names.forEach(function (k) { els[k].currentTime = 0; }); draw();
        });
      });
      fig.querySelector(".ab-fallback").hidden = true;
      abs.push(pause); draw();
    });

    var root = document.documentElement, tb = document.querySelector("header .theme");
    if (tb) tb.addEventListener("click", function () {
      var cur = root.getAttribute("data-theme") ||
        (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      var next = cur === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next); save(THEME, next);
    });

    var m = document.querySelector("header .menu");
    if (m) m.addEventListener("click", function () { document.body.classList.toggle("menu-open"); });
    document.querySelectorAll("aside.side a").forEach(function (a) {
      a.addEventListener("click", function () { document.body.classList.remove("menu-open"); });
    });

    var bar = document.querySelector(".progress i"), top = document.querySelector(".totop");
    var chips = {}, secs = [];
    document.querySelectorAll(".onpage a").forEach(function (a) { chips[a.getAttribute("href").slice(1)] = a; });
    document.querySelectorAll("main > section[id]").forEach(function (s) { if (chips[s.id]) secs.push(s); });
    function onScroll() {
      var h = document.documentElement, max = h.scrollHeight - h.clientHeight;
      if (bar) bar.style.setProperty("--p", (max > 0 ? 100 * h.scrollTop / max : 0) + "%");
      if (top) top.classList.toggle("on", h.scrollTop > 600);
      var cur = null;
      secs.forEach(function (s) { if (s.getBoundingClientRect().top < 140) cur = s.id; });
      Object.keys(chips).forEach(function (k) { chips[k].classList.toggle("on", k === cur); });
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    if (window.renderMathInElement) {
      renderMathInElement(document.querySelector("main"), {
        delimiters: [{ left: "$$", right: "$$", display: true }, { left: "$", right: "$", display: false }],
        throwOnError: false
      });
    }
  });
})();
