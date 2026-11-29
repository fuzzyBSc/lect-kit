/* Speakers' names behind a reveal. A click on one name shows or hides that name. The
   switch (.sn-toggle) shows or hides them all, and its data-key names where the choice
   is remembered. */
(function () {
  var buttons = document.querySelectorAll(".sn-toggle");
  var key = buttons.length ? buttons[0].getAttribute("data-key") : "speaker-names";
  function shown() {
    try { return window.localStorage.getItem(key) === "show"; } catch (e) { return false; }
  }
  function apply() {
    var show = shown();
    document.documentElement.setAttribute("data-speaker-names", show ? "show" : "hide");
    for (var i = 0; i < buttons.length; i++) buttons[i].setAttribute("aria-pressed", show ? "true" : "false");
  }
  function setAll(show) {
    try { window.localStorage.setItem(key, show ? "show" : "hide"); } catch (e) { /* not kept */ }
    if (!show) {
      var open = document.querySelectorAll(".speaker-name.sn-reveal");
      for (var i = 0; i < open.length; i++) open[i].classList.remove("sn-reveal");
    }
    apply();
  }
  function nameOf(t) {
    while (t && t !== document) {
      if (t.classList && t.classList.contains("speaker-name")) return t;
      t = t.parentNode;
    }
    return null;
  }
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t.classList && t.classList.contains("sn-toggle")) { setAll(!shown()); return; }
    var span = nameOf(t);
    if (span) span.classList.toggle("sn-reveal");
  });
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    if ((e.key === "Enter" || e.key === " ") && t.classList && t.classList.contains("speaker-name")) {
      e.preventDefault();
      t.classList.toggle("sn-reveal");
    }
  });
  apply();
})();
