/* A deck of slides, one at a time. Every section.slide of the page is a slide. The arrow
   keys, the space bar, Page Up and Page Down, Home and End, and a click on the left or
   right third of the page move between them; the address keeps the slide's id. This
   script holds no words: without it the page shows every slide in order, and printing
   always gives one slide a page. */
(function () {
  "use strict";
  var slides = Array.prototype.slice.call(document.querySelectorAll("section.slide"));
  if (!slides.length) return;
  var at = 0;

  function fromAddress() {
    var id = window.location.hash.slice(1);
    for (var i = 0; i < slides.length; i++) if (slides[i].id === id) return i;
    return 0;
  }
  function show(n, keep) {
    at = Math.max(0, Math.min(slides.length - 1, n));
    for (var i = 0; i < slides.length; i++) slides[i].hidden = i !== at;
    if (!keep) {
      try { window.history.replaceState(null, "", "#" + slides[at].id); } catch (e) { /* not kept */ }
    }
    window.scrollTo(0, 0);
  }
  function busy(target) {
    var tag = target && target.tagName ? target.tagName.toLowerCase() : "";
    return tag === "a" || tag === "button" || tag === "audio" || tag === "input" ||
      tag === "summary" || tag === "select" || tag === "textarea";
  }

  document.documentElement.classList.add("lectkit-slides");
  show(fromAddress(), true);
  window.addEventListener("hashchange", function () { show(fromAddress(), true); });
  document.addEventListener("keydown", function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey || busy(e.target)) return;
    var step = { ArrowRight: 1, ArrowDown: 1, PageDown: 1, " ": 1, ArrowLeft: -1, ArrowUp: -1, PageUp: -1 }[e.key];
    if (step) { e.preventDefault(); show(at + step); }
    else if (e.key === "Home") { e.preventDefault(); show(0); }
    else if (e.key === "End") { e.preventDefault(); show(slides.length - 1); }
  });
  document.addEventListener("click", function (e) {
    for (var t = e.target; t && t !== document; t = t.parentNode) if (busy(t)) return;
    var x = e.clientX / Math.max(1, window.innerWidth);
    if (x > 2 / 3) show(at + 1);
    else if (x < 1 / 3) show(at - 1);
  });
})();
