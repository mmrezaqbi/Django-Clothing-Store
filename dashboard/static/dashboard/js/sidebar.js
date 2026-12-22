/* Liquid-glass sidebar: flowing highlight, pointer light, menu search, edge refraction. */
(function () {
  "use strict";
  var side = document.getElementById("side"), nav = document.getElementById("sideNav");
  if (!side || !nav) return;
  var all = function (s, r) { return Array.prototype.slice.call((r || nav).querySelectorAll(s)); };
  var sections = all("details"), links = all(".nav-i"), q = document.getElementById("sideQ");
  var menuBtn = document.getElementById("menuBtn"), closeBtn = document.getElementById("sideClose");

  // close button goes through the same toggle as the top-bar button
  if (closeBtn && menuBtn) closeBtn.addEventListener("click", function () { menuBtn.click(); menuBtn.focus(); });

  // droplet
  var drop = document.createElement("span"), hovered = null;
  drop.className = "side-drop";
  drop.setAttribute("aria-hidden", "true");
  nav.appendChild(drop);
  nav.classList.add("has-drop");

  function resting() {
    var on = nav.querySelector(".nav-i.on");
    if (!on || on.hidden) return null;
    var sec = on.closest("details");
    return sec && !sec.open ? sec.querySelector("summary") : on;
  }
  function place() {
    var el = hovered || resting();
    if (!el || !el.offsetHeight) { drop.style.opacity = "0"; return; }
    var x = 0, y = 0, n = el;          // offsets ignore the entrance animations, unlike getBoundingClientRect
    while (n && n !== nav) { x += n.offsetLeft; y += n.offsetTop; n = n.offsetParent; }
    drop.style.width = el.offsetWidth + "px";
    drop.style.height = el.offsetHeight + "px";
    drop.style.transform = "translate(" + x + "px," + y + "px)";
    drop.style.opacity = "1";
  }
  function point(e) {
    var el = e.target.closest(".nav-i, summary");
    if (el && el !== hovered) { hovered = el; place(); }
  }
  function release() { hovered = null; place(); }
  nav.addEventListener("pointerover", point);
  nav.addEventListener("focusin", point);
  nav.addEventListener("pointerleave", release);
  nav.addEventListener("focusout", function (e) { if (!nav.contains(e.relatedTarget)) release(); });
  if (window.ResizeObserver) {
    var watch = new ResizeObserver(place);
    watch.observe(nav);
    sections.forEach(function (s) { watch.observe(s); });
  }
  sections.forEach(function (s) { s.addEventListener("toggle", function () { hovered = null; place(); }); });
  if (menuBtn) menuBtn.addEventListener("click", place);
  place();

  // light on the glass follows the mouse
  side.addEventListener("pointermove", function (e) {
    var r = side.getBoundingClientRect();
    side.style.setProperty("--gx", (e.clientX - r.left) + "px");
    side.style.setProperty("--gy", (e.clientY - r.top) + "px");
  });

  // search: matches page names and section names, ignores Arabic/Persian letter variants
  var empty = nav.querySelector(".side-empty"), wasOpen = null;
  function norm(t) { return t.trim().toLowerCase().replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/[\u200c\s]+/g, ""); }
  function filter() {
    var needle = norm(q.value), found = 0;
    if (needle && !wasOpen) {
      wasOpen = sections.map(function (s) { return s.open; });
      sections.forEach(function (s) { s.removeAttribute("name"); });   // let several sections stay open
    }
    links.forEach(function (a) {
      var sec = a.closest("details"), title = sec ? sec.querySelector("summary").textContent : "";
      a.hidden = !!needle && norm(a.textContent).indexOf(needle) < 0 && norm(title).indexOf(needle) < 0;
      if (!a.hidden) found++;
    });
    sections.forEach(function (s) {
      var any = all(".nav-i", s).some(function (a) { return !a.hidden; });
      s.hidden = !any;
      if (needle) s.open = any;
    });
    if (!needle && wasOpen) {
      sections.forEach(function (s, i) { s.open = wasOpen[i]; s.setAttribute("name", "panel-menu"); });
      wasOpen = null;
    }
    empty.hidden = found > 0;
    hovered = null;
    place();
  }
  if (q) {
    q.addEventListener("input", filter);
    q.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        var first = links.filter(function (a) { return !a.hidden; })[0];
        if (q.value && first) first.click();
      } else if (e.key === "Escape" && q.value) {       // first Escape clears, the second closes the menu
        e.stopPropagation();
        q.value = "";
        filter();
      }
    });
  }

  // edge refraction. Only Chromium can run an SVG filter inside backdrop-filter; others keep the frosted glass.
  var brands = navigator.userAgentData && navigator.userAgentData.brands;
  if (!brands || !brands.some(function (b) { return b.brand === "Chromium"; }) || !window.matchMedia("(pointer: fine)").matches) return;
  var NS = "http://www.w3.org/2000/svg";
  var svg = document.createElementNS(NS, "svg");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("width", "0");
  svg.setAttribute("height", "0");
  svg.style.position = "absolute";
  svg.innerHTML = '<filter id="lg-lens" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">' +
    '<feImage result="map" preserveAspectRatio="none"/>' +
    '<feDisplacementMap in="SourceGraphic" in2="map" scale="-80" xChannelSelector="R" yChannelSelector="B"/></filter>';
  document.body.appendChild(svg);
  var img = svg.querySelector("feImage");
  function lens() {
    var w = side.offsetWidth, h = side.offsetHeight, edge = 22;
    if (!w || !h) return;
    var map = '<svg xmlns="' + NS + '" width="' + w + '" height="' + h + '">' +
      '<linearGradient id="r"><stop stop-color="#000"/><stop offset="1" stop-color="#f00"/></linearGradient>' +
      '<linearGradient id="b" x2="0" y2="1"><stop stop-color="#000"/><stop offset="1" stop-color="#00f"/></linearGradient>' +
      '<rect width="100%" height="100%" fill="#000"/><rect width="100%" height="100%" fill="url(#r)"/>' +
      '<rect width="100%" height="100%" fill="url(#b)" style="mix-blend-mode:screen"/>' +
      '<rect x="' + edge + '" y="' + edge + '" width="' + (w - 2 * edge) + '" height="' + (h - 2 * edge) +
      '" rx="18" fill="#808080" style="filter:blur(10px)"/></svg>';
    img.setAttribute("href", "data:image/svg+xml," + encodeURIComponent(map));
    img.setAttribute("width", w);
    img.setAttribute("height", h);
    side.style.setProperty("--lens", "url(#lg-lens) blur(12px) saturate(190%)");
  }
  lens();
  window.addEventListener("resize", lens, { passive: true });
})();
