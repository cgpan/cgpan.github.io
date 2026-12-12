/* pytlverse guide on cpan.ai: theme toggle (shared with the rest of the site), copy buttons, code tabs,
   "On this page" highlighting, the chapter drawer on small screens, and the benchmark charts. */
(function () {
  "use strict";

  // ---------------------------------------------------------------- theme (same key and attribute as the site)
  var storageKey = "theme";
  var toggle = document.getElementById("theme-toggle");
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    if (toggle) {
      var dark = theme === "dark";
      toggle.setAttribute("aria-pressed", String(dark));
      toggle.textContent = dark ? "Light" : "Dark";
    }
    redrawCharts();
  }
  function storedTheme() {
    try { return localStorage.getItem(storageKey); } catch (e) { return null; }
  }
  if (toggle) {
    var initial = document.documentElement.getAttribute("data-theme") || "light";
    toggle.setAttribute("aria-pressed", String(initial === "dark"));
    toggle.textContent = initial === "dark" ? "Light" : "Dark";
    toggle.addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try { localStorage.setItem(storageKey, next); } catch (e) {}
      applyTheme(next);
    });
  }
  if (mq && mq.addEventListener) {
    mq.addEventListener("change", function (ev) {
      var s = storedTheme();
      if (s !== "light" && s !== "dark") applyTheme(ev.matches ? "dark" : "light");
    });
  }

  // ---------------------------------------------------------------- site menu: links that do not fit go into a
  // dropdown behind the menu button, last link first, like the greedy navigation on the rest of cpan.ai
  (function () {
    var nav = document.getElementById("site-nav");
    var btn = document.getElementById("nav-more");
    var vlinks = nav && nav.querySelector(".visible-links");
    var hlinks = document.getElementById("nav-hidden");
    if (!nav || !btn || !vlinks || !hlinks) return;
    var RESERVE = 58;   // the menu button and a gap, as in the site's script
    function room(withButton) {
      var cs = getComputedStyle(nav);
      var w = nav.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      return withButton ? w - RESERVE : w;
    }
    function setOpen(open) {
      hlinks.hidden = !open;
      btn.classList.toggle("close", open);
      btn.setAttribute("aria-expanded", String(open));
    }
    function update() {
      // start from the full bar, then move links from its end until the rest fits beside the button
      while (hlinks.firstElementChild) vlinks.appendChild(hlinks.firstElementChild);
      var moved = 0;
      if (vlinks.offsetWidth > room(false)) {
        while (vlinks.children.length > 1 && vlinks.offsetWidth > room(true)) {
          hlinks.insertBefore(vlinks.lastElementChild, hlinks.firstChild);
          moved++;
        }
      }
      btn.hidden = moved === 0;
      if (!moved) setOpen(false);
    }
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      setOpen(hlinks.hidden);
    });
    document.addEventListener("click", function (e) {
      if (!hlinks.hidden && !hlinks.contains(e.target)) setOpen(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !hlinks.hidden) { setOpen(false); btn.focus(); }
    });
    window.addEventListener("resize", update);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(update);
    update();
  })();

  // ---------------------------------------------------------------- copy buttons
  document.querySelectorAll(".code .copy").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var code = btn.closest(".code").querySelector("pre code");
      var text = code ? code.textContent : "";
      var done = function () {
        btn.textContent = "Copied";
        btn.classList.add("done");
        setTimeout(function () { btn.textContent = "Copy"; btn.classList.remove("done"); }, 1500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
      } else { fallbackCopy(text); done(); }
    });
  });
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
  }

  // ---------------------------------------------------------------- tabs (a choice applies to every tab group)
  function selectTab(name) {
    document.querySelectorAll(".tabs").forEach(function (group) {
      var btns = group.querySelectorAll('[role="tab"]');
      var hit = false;
      btns.forEach(function (b) { if (b.getAttribute("data-tab") === name) hit = true; });
      if (!hit) return;
      btns.forEach(function (b) {
        var on = b.getAttribute("data-tab") === name;
        b.setAttribute("aria-selected", String(on));
        var pane = document.getElementById(b.getAttribute("aria-controls"));
        if (pane) pane.hidden = !on;
      });
    });
  }
  document.querySelectorAll('.tabs [role="tab"]').forEach(function (b) {
    b.addEventListener("click", function () {
      var name = b.getAttribute("data-tab");
      selectTab(name);
      try { localStorage.setItem("pt-tab", name); } catch (e) {}
    });
  });
  try {
    var savedTab = localStorage.getItem("pt-tab");
    if (savedTab) selectTab(savedTab);
  } catch (e) {}

  // ---------------------------------------------------------------- wide tables scroll sideways on small screens
  document.querySelectorAll(".chapter > table").forEach(function (t) {
    var w = document.createElement("div");
    w.className = "table-wrap";
    t.parentNode.insertBefore(w, t);
    w.appendChild(t);
  });

  // ---------------------------------------------------------------- "On this page" highlighting
  var otpLinks = Array.prototype.slice.call(document.querySelectorAll(".book-otp li a"));
  if (otpLinks.length && "IntersectionObserver" in window) {
    var targets = otpLinks.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); });
    var current = null;
    var setOn = function (id) {
      if (id === current) return;
      current = id;
      otpLinks.forEach(function (a) { a.classList.toggle("on", a.getAttribute("href") === "#" + id); });
    };
    var onScroll = function () {
      var y = 90, best = null;
      targets.forEach(function (t) { if (t && t.getBoundingClientRect().top - y <= 0) best = t; });
      setOn(best ? best.id : (targets[0] && targets[0].id));
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // ---------------------------------------------------------------- chapter drawer (small screens)
  var side = document.getElementById("book-side");
  var opener = document.getElementById("side-open");
  var scrim = document.getElementById("side-scrim");
  function setDrawer(open) {
    if (!side || !opener || !scrim) return;
    side.classList.toggle("open", open);
    scrim.hidden = !open;
    opener.setAttribute("aria-expanded", String(open));
    if (open) { var a = side.querySelector("a"); if (a) a.focus(); } else { opener.focus(); }
  }
  if (opener) opener.addEventListener("click", function () { setDrawer(true); });
  if (scrim) scrim.addEventListener("click", function () { setDrawer(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && side && side.classList.contains("open")) setDrawer(false);
  });

  // ---------------------------------------------------------------- charts
  var NS = "http://www.w3.org/2000/svg";
  var SERIES = {
    r: { name: "R tlverse", short: "R", cls: "r" },
    parity: { name: "pytlverse parity", short: "parity", cls: "parity" },
    fast: { name: "pytlverse fast", short: "fast", cls: "fast" }
  };
  var dataEl = document.getElementById("pt-data");
  var DATA = {};
  try { DATA = dataEl ? JSON.parse(dataEl.textContent) : {}; } catch (e) { DATA = {}; }
  var charts = [];
  var tip = document.getElementById("pt-tip");

  function svgEl(name, attrs, parent) {
    var el = document.createElementNS(NS, name);
    for (var k in attrs) if (Object.prototype.hasOwnProperty.call(attrs, k)) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  }
  function svgText(parent, x, y, str, attrs) {
    var t = svgEl("text", Object.assign({ x: x, y: y }, attrs || {}), parent);
    t.textContent = str;
    return t;
  }
  function fmt(v, unit) {
    if (v === null || v === undefined || isNaN(v)) return "n/a";
    var s;
    if (unit === "s") {
      if (v >= 120) s = (v / 60).toFixed(1) + " min";
      else if (v >= 10) s = v.toFixed(1) + " s";
      else if (v >= 1) s = v.toFixed(2) + " s";
      else if (v >= 0.01) s = v.toFixed(3) + " s";
      else s = v.toPrecision(2) + " s";
      return s;
    }
    if (unit === "GB") return (v >= 10 ? v.toFixed(1) : v.toFixed(2)) + " GB";
    return String(v) + (unit ? " " + unit : "");
  }
  function ratioText(ref, v, word) {
    if (!ref || !v) return "";
    var r = ref / v;
    if (r < 1.05 && r > 0.95) return "about the same";
    if (r < 1) return (v / ref).toFixed(1) + "× " + (word === "faster" ? "slower" : "more");
    return (r >= 100 ? Math.round(r) : r.toFixed(1)) + "× " + (word || "faster");
  }
  function compact(t) {
    if (t >= 1000) return (t / 1000) + "k";
    if (t >= 1 || t === 0) return String(+t.toFixed(2));
    return String(+t.toPrecision(2));
  }
  function niceTicks(max, n) {
    var raw = max / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), step;
    var f = raw / mag;
    step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
    // up to the first tick at or above max, so the longest bar ends inside the axis
    var out = [];
    for (var v = 0; v < max + step - 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  function showTip(html, ev) {
    if (!tip) return;
    tip.innerHTML = html;
    tip.hidden = false;
    placeTip(ev);
  }
  function placeTip(ev) {
    if (!tip || tip.hidden) return;
    var x, y;
    if (ev && ev.clientX !== undefined && ev.type !== "focus") { x = ev.clientX; y = ev.clientY; }
    else if (ev && ev.target && ev.target.getBoundingClientRect) {
      var r = ev.target.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top;
    } else return;
    var tw = tip.offsetWidth, th = tip.offsetHeight;
    var left = Math.min(Math.max(8, x + 14), window.innerWidth - tw - 8);
    var top = y - th - 12;
    if (top < 8) top = y + 18;
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function hideTip() { if (tip) tip.hidden = true; }

  function drawBars(box, spec, metric) {
    box.innerHTML = "";
    var W = Math.max(300, box.clientWidth || 640);
    var narrow = W < 520;
    var labelW = narrow ? 58 : 128;
    var rightPad = narrow ? 118 : 172;
    var rowH = 25, barH = 14, headH = 24, gapG = 12, axisH = 26;
    var series = spec.series || ["r", "parity", "fast"];
    var groups = spec.groups;
    var log = spec.scale === "log";
    var vals = [];
    groups.forEach(function (g) {
      series.forEach(function (s) { var v = (g.data[metric.key] || {})[s]; if (v !== undefined && v !== null) vals.push(v); });
    });
    var maxV = Math.max.apply(null, vals);
    var plotW = W - labelW - rightPad;
    var x, ticks;
    if (log) {
      var lo = Math.pow(10, Math.floor(Math.log10(Math.min.apply(null, vals)))) ;
      var hi = Math.pow(10, Math.ceil(Math.log10(maxV)));
      x = function (v) { return plotW * (Math.log10(Math.max(v, lo)) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo)); };
      ticks = [];
      for (var p = Math.log10(lo); p <= Math.log10(hi) + 1e-9; p++) ticks.push(Math.pow(10, p));
    } else {
      ticks = niceTicks(maxV, narrow ? 3 : 5);
      var top = ticks[ticks.length - 1];
      x = function (v) { return plotW * v / top; };
    }
    var H = 4;
    groups.forEach(function (g) { H += headH + series.length * rowH + gapG; });
    H += axisH;
    var svg = svgEl("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H, role: "img",
      "aria-label": (spec.title || "Chart") + ". " + metric.label + ". A table view follows." });
    var plot = svgEl("g", { transform: "translate(" + labelW + ",0)" }, svg);
    var gridH = H - axisH;
    ticks.forEach(function (t, i) {
      var tx = x(t);
      svgEl("line", { x1: tx, x2: tx, y1: 0, y2: gridH, "class": "gridline" }, plot);
      var lab = compact(t) + (i === ticks.length - 1 && metric.unit ? " " + metric.unit : "");
      svgText(plot, tx, gridH + 16, lab, { "text-anchor": i === 0 ? "start" : "middle", "font-size": 11, "class": "muted" });
    });
    svgEl("line", { x1: 0, x2: 0, y1: 0, y2: gridH, "class": "axisline" }, plot);
    var y = 4;
    groups.forEach(function (g) {
      svgText(svg, 0, y + 15, g.label, { "font-size": 12.5, "font-weight": 650 });
      y += headH;
      var ref = (g.data[metric.key] || {})[spec.ref || "r"];
      series.forEach(function (s) {
        var v = (g.data[metric.key] || {})[s];
        var meta = SERIES[s] || { name: s, cls: s };
        var mark = svgEl("g", { "class": "mark", tabindex: 0 }, svg);
        svgText(mark, 0, y + rowH / 2 + 4, narrow ? (meta.short || meta.name) : meta.name, { "font-size": 12, "class": "muted" });
        if (v !== undefined && v !== null) {
          var bw = Math.max(2, x(v));
          var by = y + (rowH - barH) / 2;
          var r = Math.min(4, bw / 2);
          var d = "M" + labelW + "," + by + "h" + (bw - r) + "a" + r + "," + r + " 0 0 1 " + r + "," + r +
                  "v" + (barH - 2 * r) + "a" + r + "," + r + " 0 0 1 -" + r + "," + r + "h-" + (bw - r) + "z";
          svgEl("path", { d: d, "class": "bar bg-" + meta.cls, style: "fill: var(--c-" + meta.cls + ")" }, mark);
          var lx = labelW + bw + 6;
          var label = fmt(v, metric.unit);
          var rt = (s !== (spec.ref || "r") && metric.ratio) ? ratioText(ref, v, metric.ratio) : "";
          var t1 = svgText(mark, lx, y + rowH / 2 + 4, label, { "font-size": 12, "font-weight": 600 });
          if (rt) {
            var t2 = svgEl("tspan", { dx: 6, "class": "muted", "font-weight": 500 }, t1);
            t2.textContent = rt;
          }
          svgEl("rect", { x: 0, y: y, width: W, height: rowH, "class": "hit" }, mark);
          var runs = g.runs && g.runs[metric.key] && g.runs[metric.key][s];
          var html = '<div class="tt">' + meta.name + " · " + g.label + "</div>" +
            '<div class="row"><span class="k">' + metric.label + "</span><span>" + fmt(v, metric.unit) + "</span></div>" +
            (runs && runs.length > 1 ? '<div class="row"><span class="k">runs</span><span>' +
              runs.map(function (u) { return fmt(u, metric.unit); }).join(", ") + "</span></div>" : "") +
            (rt ? '<div class="row"><span class="k">vs R</span><span>' + rt + "</span></div>" : "") +
            (g.note && g.note[s] ? '<div class="k" style="margin-top:3px">' + g.note[s] + "</div>" : "");
          mark.addEventListener("mousemove", function (ev) { showTip(html, ev); });
          mark.addEventListener("mouseleave", hideTip);
          mark.addEventListener("focus", function (ev) { showTip(html, ev); });
          mark.addEventListener("blur", hideTip);
        }
        y += rowH;
      });
      y += gapG;
    });
    box.appendChild(svg);
  }

  function tableFor(spec, metric) {
    var series = spec.series || ["r", "parity", "fast"];
    var h = "<table><thead><tr><th></th>";
    series.forEach(function (s) { h += '<th class="num">' + (SERIES[s] ? SERIES[s].name : s) + "</th>"; });
    h += "</tr></thead><tbody>";
    spec.groups.forEach(function (g) {
      var ref = (g.data[metric.key] || {})[spec.ref || "r"];
      h += "<tr><th scope=\"row\">" + g.label + "</th>";
      series.forEach(function (s) {
        var v = (g.data[metric.key] || {})[s];
        var rt = (s !== (spec.ref || "r") && metric.ratio) ? ratioText(ref, v, metric.ratio) : "";
        h += '<td class="num">' + fmt(v, metric.unit) + (rt ? " <span style=\"color:var(--color-muted)\">(" + rt + ")</span>" : "") + "</td>";
      });
      h += "</tr>";
    });
    return h + "</tbody></table>";
  }

  function setupChart(el) {
    var key = el.getAttribute("data-chart");
    var spec = DATA[key];
    if (!spec) return;
    var fig = document.createElement("figure");
    fig.className = "figure";
    var head = '<p class="fig-title">' + spec.title + "</p>" + (spec.sub ? '<p class="fig-sub">' + spec.sub + "</p>" : "");
    var metrics = spec.metrics;
    var state = { metric: metrics[0] };
    var legend = '<div class="legend" aria-hidden="true">' + (spec.series || ["r", "parity", "fast"]).map(function (s) {
      return '<span><span class="sw ' + (SERIES[s] || { cls: s }).cls + '"></span>' + (SERIES[s] ? SERIES[s].name : s) + "</span>";
    }).join("") + "</div>";
    var switcher = "";
    if (metrics.length > 1) {
      switcher = '<div class="tab-list fig-switch" role="tablist" style="margin:0 0 10px;border:0">' + metrics.map(function (m, i) {
        return '<button type="button" role="tab" aria-selected="' + (i === 0) + '" data-m="' + i + '">' + m.label + "</button>";
      }).join("") + "</div>";
    }
    fig.innerHTML = head + switcher + legend + '<div class="pt-chart"></div>' +
      (spec.caption ? '<p class="fig-caption">' + spec.caption + "</p>" : "") +
      '<div class="fig-tools"><button type="button" class="tbl-btn" aria-expanded="false">Show table</button></div>' +
      '<div class="fig-table" hidden></div>';
    el.replaceWith(fig);
    var box = fig.querySelector(".pt-chart");
    var tbl = fig.querySelector(".fig-table");
    var tblBtn = fig.querySelector(".tbl-btn");
    var draw = function () {
      drawBars(box, spec, state.metric);
      tbl.innerHTML = tableFor(spec, state.metric);
    };
    fig.querySelectorAll(".fig-switch button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.metric = metrics[+b.getAttribute("data-m")];
        fig.querySelectorAll(".fig-switch button").forEach(function (o) { o.setAttribute("aria-selected", String(o === b)); });
        draw();
      });
    });
    tblBtn.addEventListener("click", function () {
      var open = tbl.hidden;
      tbl.hidden = !open;
      tblBtn.setAttribute("aria-expanded", String(open));
      tblBtn.textContent = open ? "Hide table" : "Show table";
    });
    charts.push(draw);
    draw();
    if ("ResizeObserver" in window) {
      var lastW = 0;
      new ResizeObserver(function () {
        var w = box.clientWidth;
        if (Math.abs(w - lastW) > 4) { lastW = w; draw(); }
      }).observe(box);
    }
  }
  function redrawCharts() { charts.forEach(function (d) { d(); }); }

  document.querySelectorAll(".pt-chart[data-chart]").forEach(setupChart);
  window.addEventListener("scroll", hideTip, { passive: true });
})();
