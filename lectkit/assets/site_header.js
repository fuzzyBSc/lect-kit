/* The shared header's menu on a small screen: the button opens and closes it, and Escape
   or a click outside closes it. */
(function () {
  var site = document.querySelector(".lectkit-site");
  var menu = site && site.querySelector(".lectkit-menu");
  if (!menu) return;
  function set(open) {
    site.classList.toggle("lectkit-open", open);
    menu.setAttribute("aria-expanded", open ? "true" : "false");
  }
  menu.addEventListener("click", function () { set(!site.classList.contains("lectkit-open")); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") set(false); });
  document.addEventListener("click", function (e) { if (!site.contains(e.target)) set(false); });
})();

/* The edition chooser. Its options come from the page; the choice is kept in this
   browser under the key the page names, and where storage is refused it lasts for the
   page. A page of one edition shows that edition whatever is kept. Choosing another
   edition there leads to the same chapter of it where the site has one, else to its
   contents page. Elsewhere the choice points the header's link at the edition's contents
   page and hides whatever on the page is marked for another edition. */
(function () {
  var pick = document.querySelector(".lectkit-site .lectkit-edition select");
  if (!pick) return;
  var key = pick.getAttribute("data-key"), here = pick.getAttribute("data-here"), up = pick.getAttribute("data-up") || "";
  function kept() { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function keep(code) { try { window.localStorage.setItem(key, code); } catch (e) { /* not kept */ } }
  function option(code) {
    return Array.prototype.filter.call(pick.options, function (o) { return o.value && o.value === code; })[0];
  }
  function show(code) {
    var o = option(code);
    if (!o) return;
    pick.value = code;
    document.documentElement.setAttribute("data-lectkit-edition", code);
    Array.prototype.forEach.call(document.querySelectorAll("a[data-lectkit-edition-link]"), function (a) {
      a.setAttribute("href", o.getAttribute("data-contents"));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-edition]"), function (e) {
      e.hidden = e.getAttribute("data-edition") !== code;
    });
  }
  show(here || kept());
  pick.addEventListener("change", function () {
    var o = option(pick.value);
    if (!o) return;
    keep(o.value);
    if (!here || here === o.value) { show(o.value); return; }
    var contents = o.getAttribute("data-contents"), page = pick.getAttribute("data-page");
    var same = up + o.getAttribute("data-folder") + "/" + page + o.getAttribute("data-suffix") + ".html";
    if (!page) { window.location.href = contents; return; }
    fetch(same, { method: "HEAD" }).then(function (r) { window.location.href = r.ok ? same : contents; },
                                         function () { window.location.href = contents; });
  });
})();
