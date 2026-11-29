/* What a room of people does with a chapter's practice. Loaded after chapter_practice.js on
   a page whose item file has `groups`: {project, games: [pairs, tiles, bingo], pairs,
   cards, grid}. It adds a row of buttons under the practice mount. Each opens a screen
   over the page, large enough for a wall:

     project  the chapter's items one at a time, recorded lines first
     tiles    the same, for the items built from tiles
     pairs    cards face down: a line and its meaning make a pair
     bingo    a caller that shows one line at a time, and cards of meanings to print

   Where an item carries the site's marking of its line (`mark`) and tiles (`tile_marks`),
   each line of the lect these draw, a tile and a card holding a line carries it, so the
   site's sound plays them; a meaning carries none.

   In all of them a pick is a suggestion that can be taken back, the answer is shown only
   when the person leading asks for it, and nothing says a pick was wrong. Nothing is
   counted, nothing is kept in the browser and nothing is sent anywhere: this script reads
   and writes no storage. It holds no words: every label is the item file's `w`.

   Wording keys read from `w`: groups_heading, groups_note, project, game_pairs,
   game_tiles, game_bingo, group_close, group_back, group_next, group_show, group_step
   ("{n}", "{total}"), game_again, bingo_next, bingo_print. */
(function () {
  "use strict";
  var P = window.lkPractice = window.lkPractice || {};

  function shuffled(list) {
    var a = list.slice();
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1)), t = a[i];
      a[i] = a[j];
      a[j] = t;
    }
    return a;
  }

  P.groups = function (root, data, S) {
    var G = data.groups || {}, W = S.W, el = S.el, add = S.add, button = S.button, fill = S.fill;
    var all = (data.record || []).concat(data.items || []).filter(S.askable);
    var games = [].concat(G.games || []);

    /* The lines of the chapter with a meaning, each once. */
    function lines() {
      var seen = {}, out = [];
      all.forEach(function (it) {
        var text = it.answers[0].text, gloss = it.type === "choose" ? it.options[it.right] : it.gloss;
        if (gloss && !seen[text]) { seen[text] = true; out.push({ text: text, gloss: gloss, mark: it.mark }); }
      });
      return out;
    }

    function screen(title) {
      var box = el("div", "lkq-screen"), bar = el("div", "lkq-bar"), main = el("div", "lkq-main"), nav = el("div", "lkq-nav");
      var opener = document.activeElement;
      function close() {
        document.removeEventListener("keydown", key);
        document.documentElement.classList.remove("lkq-printing");
        box.remove();
        if (opener && opener.focus) opener.focus();
      }
      function key(e) { if (e.key === "Escape") close(); }
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-modal", "true");
      box.setAttribute("aria-label", title || "");
      document.addEventListener("keydown", key);
      var shut = button("lkq-close", W.group_close, close);
      add(bar, el("span", "lkq-where", title), shut);
      document.body.appendChild(add(box, bar, main, nav));
      shut.focus();
      return { main: main, nav: nav, where: bar.firstChild };
    }

    /* One item at a time. A pick is held, not checked; only the button shows the answer. */
    function project(items, title) {
      var s = screen(title), at = 0, box = null;
      var back = button("lkq-back", W.group_back, function () { draw(at - 1); });
      var show = button("lkq-reveal", W.group_show, function () { if (box) box.lkShow(); });
      var next = button("lkq-next", W.group_next, function () { draw(at + 1); });
      function draw(n) {
        at = n;
        s.main.textContent = "";
        s.where.textContent = (title || "") + " " + fill(W.group_step, { n: at + 1, total: items.length });
        box = S.widget(null, items[at], s.main, function () {}, "hold");
        back.disabled = at === 0;
        next.disabled = at >= items.length - 1;
      }
      add(s.nav, back, show, next);
      draw(0);
    }

    /* Cards face down. Two that are a line and its meaning stay up; two that are not turn
       back when the next card is turned. Nothing is said either way. */
    function pairs(title) {
      var s = screen(title), deck = el("div", "lkq-deck");
      function deal() {
        var up = [], cards = [];
        deck.textContent = "";
        shuffled(lines()).slice(0, Number(G.pairs) || 6).forEach(function (l, n) {
          cards.push([n, l.text, l.mark], [n, l.gloss]);
        });
        shuffled(cards).forEach(function (c) {
          var b = button("lkq-card", c[1], function () {
            if (b.getAttribute("data-up") === "1") return;
            if (up.length === 2) {
              up.forEach(function (u) { if (!u.classList.contains("lkq-matched")) u.setAttribute("data-up", "0"); });
              up = [];
            }
            b.setAttribute("data-up", "1");
            up.push(b);
            if (up.length === 2 && up[0].getAttribute("data-pair") === up[1].getAttribute("data-pair")) {
              up.forEach(function (u) { u.classList.add("lkq-matched"); });
            }
          });
          S.mark(b, c[2]);
          b.setAttribute("data-pair", String(c[0]));
          b.setAttribute("data-up", "0");
          deck.appendChild(b);
        });
      }
      add(s.main, deck);
      add(s.nav, button("lkq-again", W.game_again, deal));
      deal();
    }

    /* The caller shows one line at a time; the cards are meanings, printed. */
    function bingo(title) {
      var s = screen(title), all = lines(), order = shuffled(all), at = -1;
      var call = el("p", "lkq-call"), meaning = el("p", "lkq-meaning"), cards = el("div", "lkq-cards");
      var size = Math.min(Number(G.grid) || 3, Math.floor(Math.sqrt(all.length)));
      meaning.hidden = true;
      add(s.main, call, meaning, cards);
      add(s.nav, button("lkq-next", W.bingo_next, function () {
        at = (at + 1) % order.length;
        if (at === 0) order = shuffled(all);
        call.textContent = order[at].text;
        call.removeAttribute("lang");
        call.removeAttribute("data-syl");
        S.mark(call, order[at].mark);
        meaning.textContent = order[at].gloss;
        meaning.hidden = true;
      }), button("lkq-reveal", W.group_show, function () { meaning.hidden = at < 0; }),
      button("lkq-print", W.bingo_print, function () {
        cards.textContent = "";
        for (var c = 0; c < (Number(G.cards) || 6); c++) {
          var table = el("table"), picked = shuffled(all).slice(0, size * size);
          for (var r = 0; r < size; r++) {
            var row = el("tr");
            for (var k = 0; k < size; k++) row.appendChild(el("td", "", picked[r * size + k].gloss));
            table.appendChild(row);
          }
          cards.appendChild(table);
        }
        document.documentElement.classList.add("lkq-printing");
        window.print();
      }));
    }

    var box = el("div", "lkq-groups"), builds = all.filter(function (it) { return it.type === "build"; });
    add(box, W.groups_heading ? el("p", "lkq-groups-heading", W.groups_heading) : null,
        W.groups_note ? el("p", "lkq-note", W.groups_note) : null);
    if (G.project && all.length && W.project) box.appendChild(button("lkq-project", W.project, function () { project(all, W.project); }));
    if (games.indexOf("tiles") >= 0 && builds.length && W.game_tiles) {
      box.appendChild(button("lkq-game-tiles", W.game_tiles, function () { project(builds, W.game_tiles); }));
    }
    if (games.indexOf("pairs") >= 0 && lines().length > 1 && W.game_pairs) {
      box.appendChild(button("lkq-game-pairs", W.game_pairs, function () { pairs(W.game_pairs); }));
    }
    if (games.indexOf("bingo") >= 0 && lines().length >= 4 && W.game_bingo) {
      box.appendChild(button("lkq-game-bingo", W.game_bingo, function () { bingo(W.game_bingo); }));
    }
    if (box.querySelector("button")) root.appendChild(box);
  };
})();
