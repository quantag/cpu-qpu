(function () {
  var root = window.QDOCS_ROOT || "";
  var btn = document.querySelector(".menu");
  btn.addEventListener("click", function () {
    var open = document.body.classList.toggle("nav-open");
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
  document.querySelectorAll("article h2[id], article h3[id]").forEach(function (h) {
    var a = document.createElement("a");
    a.href = "#" + h.id; a.className = "anchor"; a.textContent = "#"; a.setAttribute("aria-label", "Link to this section");
    h.appendChild(a);
  });
  // the section in view, in "On this page"
  var links = Array.prototype.slice.call(document.querySelectorAll(".toc a"));
  if (links.length && "IntersectionObserver" in window) {
    var byId = {};
    links.forEach(function (l) { byId[decodeURIComponent(l.getAttribute("href").slice(1))] = l; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && byId[e.target.id]) {
          links.forEach(function (l) { l.classList.remove("on"); });
          byId[e.target.id].classList.add("on");
        }
      });
    }, {rootMargin: "-60px 0px -70% 0px"});
    document.querySelectorAll("article h2[id], article h3[id]").forEach(function (h) { obs.observe(h); });
  }
  // search
  var input = document.querySelector(".search input"), box = document.querySelector(".results");
  var index = window.QDOCS_INDEX || [], sel = -1;
  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function mark(s, words) {
    var out = esc(s);
    words.forEach(function (w) {
      if (w.length < 2) return;
      out = out.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>");
    });
    return out;
  }
  function run() {
    var q = input.value.trim().toLowerCase();
    if (!q) { box.hidden = true; return; }
    var words = q.split(/\s+/), hits = [];
    index.forEach(function (r) {
      var t = r.t.toLowerCase(), x = r.x.toLowerCase(), score = 0, ok = true;
      words.forEach(function (w) {
        var ti = t.indexOf(w), xi = x.indexOf(w);
        if (ti < 0 && xi < 0) ok = false;
        score += (ti >= 0 ? 10 : 0) + (xi >= 0 ? 1 + Math.min(3, x.split(w).length - 1) : 0);
      });
      if (ok) hits.push([score, r]);
    });
    hits.sort(function (a, b) { return b[0] - a[0]; });
    sel = -1;
    if (!hits.length) { box.innerHTML = '<div class="none">No results</div>'; box.hidden = false; return; }
    box.innerHTML = hits.slice(0, 12).map(function (h) {
      var r = h[1], x = r.x, i = x.toLowerCase().indexOf(words[0]);
      var start = Math.max(0, i - 50);
      if (start > 0) { var sp = x.indexOf(" ", start); start = sp >= 0 && sp < i ? sp + 1 : start; }
      var snip = (start > 0 ? "… " : "") + x.slice(start, start + 160);
      return '<a href="' + root + r.u + '"><div class="rt">' + mark(r.t, words) + '</div><div class="rx">' +
        mark(snip, words) + '</div></a>';
    }).join("");
    box.hidden = false;
  }
  input.addEventListener("input", run);
  input.addEventListener("focus", run);
  input.addEventListener("keydown", function (e) {
    var items = box.querySelectorAll("a");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!items.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach(function (a, i) { a.classList.toggle("sel", i === sel); });
    } else if (e.key === "Enter" && items.length) {
      window.location.href = items[sel >= 0 ? sel : 0].href;
    } else if (e.key === "Escape") { box.hidden = true; input.blur(); }
  });
  document.addEventListener("click", function (e) { if (!e.target.closest(".search")) box.hidden = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== input) { e.preventDefault(); input.focus(); }
  });
})();
