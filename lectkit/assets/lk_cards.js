/* A deck of cards, studied one at a time. The page holds every card as an
   article.card-pair with a .front and a .back inside div.lectkit-cards, whose data attributes
   give every word of the controls (data-show-answer, data-again, data-good,
   data-previous, data-next, data-finished, data-restart). This script holds no words.
   A card marked "again" comes back at the end of the round. The cards marked "good" are
   remembered in the reader's browser under the deck's id, and the page works where
   storage is refused. Without this script the page shows every card, front and back. */
(function () {
  "use strict";
  var root = document.querySelector(".lectkit-cards");
  if (!root) return;
  var cards = Array.prototype.slice.call(root.querySelectorAll(".card-pair"));
  if (!cards.length) return;
  var W = root.dataset, key = "lectkit-cards:" + (W.deck || "");
  var good = {}, queue = [], at = 0, open = false;

  function load() {
    try { good = JSON.parse(window.localStorage.getItem(key) || "{}") || {}; } catch (e) { good = {}; }
  }
  function save() {
    try { window.localStorage.setItem(key, JSON.stringify(good)); } catch (e) { /* not kept */ }
  }
  function button(text, on) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = text || "";
    b.addEventListener("click", on);
    return b;
  }
  function fill() {
    queue = [];
    for (var i = 0; i < cards.length; i++) if (!good[cards[i].id]) queue.push(i);
    at = 0;
    open = false;
  }

  var bar = document.createElement("div"), place = document.createElement("span");
  bar.className = "lectkit-cards-bar";
  place.className = "lectkit-cards-at";
  var bShow = button(W.showAnswer, function () { open = true; draw(); });
  var bAgain = button(W.again, function () { rate(false); });
  var bGood = button(W.good, function () { rate(true); });
  var bPrev = button(W.previous, function () { if (at > 0) { at--; open = false; draw(); } });
  var bNext = button(W.next, function () { if (at < queue.length - 1) { at++; open = false; draw(); } });
  var bRestart = button(W.restart, function () { good = {}; save(); fill(); draw(); });
  var done = document.createElement("p");
  done.className = "lectkit-cards-done";
  done.textContent = W.finished || "";
  [bPrev, bShow, bAgain, bGood, bNext, place, bRestart].forEach(function (x) { bar.appendChild(x); });
  root.parentNode.insertBefore(bar, root);
  root.parentNode.insertBefore(done, root);

  function rate(ok) {
    var i = queue[at];
    if (ok) { good[cards[i].id] = 1; save(); queue.splice(at, 1); }
    else { queue.splice(at, 1); queue.push(i); }
    if (at >= queue.length) at = 0;
    open = false;
    draw();
  }
  function draw() {
    var over = !queue.length;
    for (var i = 0; i < cards.length; i++) {
      var here = !over && i === queue[at];
      cards[i].hidden = !here;
      if (here) cards[i].querySelector(".back").hidden = !open;
    }
    done.hidden = !over;
    bShow.hidden = over || open;
    bAgain.hidden = bGood.hidden = over || !open;
    bPrev.hidden = bNext.hidden = over;
    bPrev.disabled = at === 0;
    bNext.disabled = at >= queue.length - 1;
    place.textContent = over ? "" : (at + 1) + " / " + queue.length;
    var audio = !over && cards[queue[at]].querySelector(open ? ".back audio" : ".front audio");
    if (audio && audio.play) { try { var p = audio.play(); if (p && p.catch) p.catch(function () {}); } catch (e) { /* silent */ } }
  }
  document.addEventListener("keydown", function (e) {
    var tag = e.target && e.target.tagName ? e.target.tagName.toLowerCase() : "";
    if (e.altKey || e.ctrlKey || e.metaKey || tag === "button" || tag === "audio" || !queue.length) return;
    if (!open && (e.key === " " || e.key === "Enter")) { e.preventDefault(); open = true; draw(); }
    else if (open && e.key === "1") rate(false);
    else if (open && e.key === "2") rate(true);
  });

  load();
  fill();
  draw();
})();
