/* Sentence builders in a chapter. Each mount (.lkb) names the chapter's builder file and
   the number of its grammar point. A builder shows one sentence of a pattern: a word for
   each role, and the head word in one of its cells. Switching any of them rebuilds the
   sentence, and every word says whether it was recorded or built. A builder of several
   clauses shows each clause's words and one line for them all. This script holds no
   words: the forms, glosses and states are the file's, every label is the file's `w`, and
   the line under the sentence is made by the file's `english` rules.

   Wording keys read from `w`: title, frame, cell, left_out, unsaid, all_recorded,
   some_built, reorder, ask, say (the question switch when it is on), states {recorded,
   shared, built, listed}, roles {role name: label}, another (the control that draws
   another sentence), recorded (before a recorded unit's text), play (the control that
   plays the sentence).

   A clause's `recorded` lists sentences a speaker was recorded saying: {frame, cell,
   picks (a filler's place on each role's menu, -1 for left out), block}. `block` is the
   unit's citation block as the render made it, the same as a guide's citing block shows;
   the script puts it under the sentence as it is, whenever the words chosen are those of
   one. The clause opens on the first. "Try another" draws another sentence from
   the menus, a recorded one first where one is not on show. Changing the head word keeps
   each role's word where the new head word's menu has it, and the cell where it has it.

   Where the file has `colours`, each role's word, its menu and its phrase in the line
   carry the class lkb-c0, lkb-c1... by the role's place, and the head word lkb-ch. Where
   the file has `lang`, each form carries its syllables (`syl`, a head cell's fourth
   item): a word of the sentence carries them with the language tag, so the site's sound
   (window.LKSound) plays it, and the play control plays the words one after another.

   The line under the sentence. With no `english` it is the construction's gloss frame
   with each role's gloss put in. With `english` (`show: false` leaves the line out) it is
   a template for the head word's cell, filled from the words chosen. Every key is the
   store's, and so is every word of the line:
     cells     {cell: template | [statement, question]}; a point's own templates come first
     headless  the template of a frame with no head word; headless_cell: the name a
               point's own template for such a frame is under
     fallback  the template of a cell with none
     subject   the macros, in order, of which the first a frame shows is its subject;
               subject_headless: the same for a frame with no head word
     tokens    {name: what `{name}` in a template stands for}, one of
                 {head: inflection}    the head word's gloss through `inflect` ("" as it
                                       is), or a choice list over the subject giving one
                 {of_head: choice}     a choice over the head word itself
                 {subject: choice}     a choice over the subject's word
                 {rest: true}          the other roles' phrases, each after a space
                 {label: true}         the cell's label
               each may add `capital: true`. `{MACRO}` is that role's phrase, which then
               leaves the rest
     roles     {macro: choice} giving a role's phrase from its word; other_role for a
               macro with none; order: the macros in the order of the rest
     choices   {name: choice}. A choice is a string or [{when, say}], the first whose
               `when` fits. In a `say`, `{x}` is the word's gloss, `{x:map}` the gloss with
               its first word through `maps`, `{name}` another choice over the same word
     when      kind [..], first [..] (the gloss's first word), gloss (a pattern), cell
               [..], none (true: there is no word), is / not (names in `classes`)
     inflect   {name: {words: {gloss or first word: form}, rules: [[pattern, to]], then}}
     overrides [{when: {construction, head, cell (lists), roles: {macro: when}}, cells,
               headless, roles, finish}]: the first that fits comes before `cells`, `roles`
               and `finish`
     fixed     [{cells, say}]: the template a fixed word puts round the line where neither
               it nor the point gives one
     no_subject {say, not_cells}: added where the subject's role is left out
     finish    {capital, stop, ask, stopped (a pattern: the line already ends), fixes
               [[pattern, to]], keep_capital (a pattern: a line whose first letter stays)}
     marks     the letters a wrap or join template uses: whole, low, first, second,
               first_low, second_low (X, x, A, B, a, b)
     clitics   {cell: word}: a word in that cell carries a clitic that stands for the
               subject. Where no subject is chosen and every construction of the frame
               leaves the subject's role optional (the frame's `subject_open`), the word
               ({gloss, kind}) is the subject the line is made with. A clause's own
               `clitic_subject` ({cell: gloss or word}) comes first, taking its kind from
               `clitics` where it gives none */
(function () {
  "use strict";

  /* The style sits beside this script. Nothing it styles exists until the script runs. */
  (function () {
    var me = document.currentScript, link = document.createElement("link");
    if (!me || !me.src) return;
    link.rel = "stylesheet";
    link.href = me.src.replace(/[.]js([?#].*)?$/, ".css");
    document.head.appendChild(link);
  })();

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null && text !== "") e.textContent = text;
    return e;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
    return parent;
  }
  function picker(cls, label, options, on) {
    var s = el("select", cls), wrap = el("label", "lkb-pick");
    options.forEach(function (o, n) {
      var opt = el("option", "", o);
      opt.value = String(n);
      s.appendChild(opt);
    });
    s.addEventListener("change", on);
    add(wrap, el("span", "lkb-label", label), s);
    return { wrap: wrap, select: s };
  }
  function both(a, b) { return a && b ? a + " — " + b : a || b; }
  function own(o, k) { return !!o && Object.prototype.hasOwnProperty.call(o, k); }
  function list(v) { return v == null ? [] : [].concat(v); }
  function has(v, x) { return list(v).indexOf(x) >= 0; }
  function pattern(p, flags) { try { return p ? new RegExp(p, flags || "") : null; } catch (e) { return null; } }

  /* ── the line under the sentence ── */
  function fits(E, when, word) {
    if (!when) return true;
    if (!word) return when.none === true;
    if (when.none === true) return false;
    var gloss = String(word.gloss || ""), re;
    if (when.kind && !has(when.kind, word.kind)) return false;
    if (when.first && !has(when.first, gloss.split(/\s+/)[0].toLowerCase())) return false;
    if (when.cell && !has(when.cell, word.cell)) return false;
    if (when.gloss && !((re = pattern(when.gloss, "i")) && re.test(gloss))) return false;
    var classes = E.classes || {};
    return list(when.is).every(function (c) { return fits(E, classes[c] || { none: true }, word); }) &&
      !list(when.not).some(function (c) { return fits(E, classes[c] || { none: true }, word); });
  }
  function choose(E, choice, word) {
    if (typeof choice === "string") return choice;
    var got = list(choice).filter(function (r) { return r && fits(E, r.when, word); })[0];
    return got ? String(got.say == null ? "" : got.say) : "";
  }
  function inflect(E, name, gloss, depth) {
    var t = name ? (E.inflect || {})[name] : null, m = /^(\S+)(.*)$/.exec(gloss);
    if (!t || !m) return gloss;
    if (own(t.words, gloss)) return t.words[gloss];
    if (own(t.words, m[1])) return t.words[m[1]] + m[2];
    var rules = list(t.rules);
    for (var i = 0; i < rules.length; i++) {
      var re = pattern(rules[i][0]);
      if (re && re.test(m[1])) return m[1].replace(re, rules[i][1]) + m[2];
    }
    return t.then && (depth || 0) < 4 ? inflect(E, t.then, gloss, (depth || 0) + 1) : gloss;
  }
  function phrase(E, choice, word, depth) {
    var gloss = word ? String(word.gloss || word.form || "") : "";
    return choose(E, choice, word).replace(/\{([^{}]+)\}/g, function (all, name) {
      if (name === "x") return gloss;
      if (name.slice(0, 2) === "x:") {
        var map = (E.maps || {})[name.slice(2)], w = gloss.split(/\s+/)[0].toLowerCase();
        return own(map, w) ? gloss.replace(/^\S+/, map[w]) : gloss;
      }
      return own(E.choices, name) && (depth || 0) < 4 ? phrase(E, E.choices[name], word, (depth || 0) + 1) : all;
    });
  }
  function capital(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function bare(E, s) {
    var re = pattern((E.finish || {}).stopped);
    return re ? s.replace(re, "") : s;
  }
  function low(E, s) {
    var keep = pattern((E.finish || {}).keep_capital);
    return keep && keep.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1);
  }
  function wrapped(E, template, text) {
    var M = E.marks || {}, b = bare(E, text);
    return template.split("{" + (M.whole || "X") + "}").join(b).split("{" + (M.low || "x") + "}").join(low(E, b));
  }
  /* c: {cell, label, head {gloss, kind, lexeme}, subject (a word or null), subjectRole,
     roles [{macro, word, colour}], ask, own, constructions, fixed (a word), wrap, clitic
     (the word a clitic stands for), headColour, subjectColour}. Returns the line, the
     aside, and [phrase, colour] for each coloured phrase put in. */
  function line(E, c) {
    var parts = [], subject = c.subject || c.clitic || null;
    function part(s, colour) { if (colour && s) parts.push([s, colour]); return s; }
    var colourOf = {};
    c.roles.forEach(function (r) { colourOf[r.macro] = r.colour; });
    var o = list(E.overrides).filter(function (r) {
      var w = (r && r.when) || {};
      return r && (!w.construction || list(c.constructions).some(function (id) { return has(w.construction, id); })) &&
        (!w.head || (c.head && has(w.head, c.head.lexeme))) && (!w.cell || has(w.cell, c.cell)) &&
        Object.keys(w.roles || {}).every(function (macro) {
          var r2 = c.roles.filter(function (x) { return x.macro === macro; })[0];
          return fits(E, w.roles[macro], r2 ? r2.word : null);
        });
    })[0] || {};
    var roles = Object.assign({}, E.roles, o.roles), cells = Object.assign({}, E.cells, o.cells, c.own);
    var pat = c.head ? cells[c.cell] : ((c.own || {})[E.headless_cell] || o.headless || E.headless);
    var pair = list(pat == null ? E.fallback || "" : pat), tpl = String((c.ask && pair[1]) || pair[0] || "");
    var said = {}, order = list(E.order), head = c.head || {}, F = Object.assign({}, E.finish, o.finish);
    c.roles.forEach(function (r) {
      said[r.macro] = phrase(E, own(roles, r.macro) ? roles[r.macro] : E.other_role || "{x}", r.word);
    });
    var rest = c.roles.filter(function (r) {
      return r.macro !== c.subjectRole && tpl.indexOf("{" + r.macro + "}") < 0;
    }).sort(function (a, b) {
      var x = order.indexOf(a.macro), y = order.indexOf(b.macro);
      return (x < 0 ? order.length : x) - (y < 0 ? order.length : y);
    }).map(function (r) { return " " + part(said[r.macro], r.colour); }).join("");
    var headWord = { gloss: head.gloss, kind: head.kind, cell: c.cell };
    var text = tpl.replace(/\{([^{}]+)\}/g, function (all, name) {
      if (own(said, name)) return part(said[name], colourOf[name]);
      var t = (E.tokens || {})[name], out;
      if (!t) return all;
      if (t.rest) out = rest;
      else if (t.label) out = c.label || "";
      else if (t.head != null) out = part(inflect(E, typeof t.head === "string" ? t.head : choose(E, t.head, subject), String(head.gloss || "")), c.headColour);
      else if (t.of_head) out = part(phrase(E, (E.choices || {})[t.of_head] || "", headWord), c.headColour);
      else if (t.subject) {
        /* only the subject's own word is the subject's colour, never a word agreeing with it */
        out = phrase(E, (E.choices || {})[t.subject] || "", subject);
        var own_ = c.subject ? String(c.subject.gloss || c.subject.form || "") : "";
        if (own_ && out.toLowerCase().indexOf(own_.toLowerCase()) >= 0) part(own_, c.subjectColour);
      }
      else return all;
      return t.capital ? capital(out) : out;
    }).replace(/\s+/g, " ").replace(/ ([,.!?])/g, "$1").trim();
    list(F.fixes).forEach(function (fix) {
      var re = pattern(fix[0], "g");
      if (re) text = text.replace(re, fix[1]);
    });
    if (F.capital) text = capital(text);
    var stopped = pattern(F.stopped);
    if (text && !(stopped && stopped.test(text))) text += (c.ask ? F.ask : F.stop) || "";
    var wrap = c.fixed ? c.fixed.wrap || c.wrap || (list(E.fixed).filter(function (r) { return has(r.cells, c.cell); })[0] || {}).say : null;
    if (wrap) text = wrapped(E, String(wrap), text);
    var aside = E.no_subject && c.subjectRole && !subject && !has(E.no_subject.not_cells, c.cell) ? String(E.no_subject.say || "") : "";
    return { text: text, aside: aside, parts: parts };
  }

  /* A line with its coloured phrases in spans: each phrase, longest first, at its first
     place in the line that no other has taken. */
  function paint(node, text, parts) {
    node.textContent = "";
    var low = text.toLowerCase(), marks = [], pos = 0;
    parts.slice().sort(function (a, b) { return b[0].trim().length - a[0].trim().length; }).forEach(function (pt) {
      var t = String(pt[0]).trim().toLowerCase(), from = 0, at;
      while (t && (at = low.indexOf(t, from)) >= 0) {
        var free = !marks.some(function (m) { return at < m[1] && at + t.length > m[0]; });
        if (free) { marks.push([at, at + t.length, pt[1]]); break; }
        from = at + 1;
      }
    });
    marks.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (m) {
      if (m[0] > pos) node.appendChild(document.createTextNode(text.slice(pos, m[0])));
      node.appendChild(el("span", m[2], text.slice(m[0], m[1])));
      pos = m[1];
    });
    if (pos < text.length) node.appendChild(document.createTextNode(text.slice(pos)));
  }

  /* ── one clause: its menus and its words ── */
  function Clause(host, data, spec, changed) {
    var W = data.w || {}, states = W.states || {}, roleNames = W.roles || {}, E = data.english, Q = data.question;
    var controls = el("div", "lkb-controls"), sentence = el("p", "lkb-sentence"), heard = el("div", "lkb-said");
    var frames = spec.frames, frame = frames[0], picks = [], cellPick = null, order = null;
    var me = { ask: !!spec.ask, last: null }, rec = spec.recorded || [], colours = !!data.colours;
    sentence.setAttribute("aria-live", "polite");
    heard.hidden = true;
    add(host, controls, sentence, heard);

    function word(form, state, syl, colour) {
      var w = el("span", "lkb-word lkb-" + state + (colour ? " " + colour : "")), f = el("span", "lkb-form", form);
      w.setAttribute("data-state", state);
      if (data.lang && syl) { f.setAttribute("lang", data.lang); f.setAttribute("data-syl", syl); }
      add(w, f, el("small", "lkb-state", states[state] || state));
      return w;
    }
    function colourOf(n) { return colours ? "lkb-c" + (n % 6) : ""; }
    /* what is chosen: the frame, the cell and each role's place on its menu (-1: left out) */
    function current() {
      return { frame: frames.indexOf(frame), cell: cellPick ? Number(cellPick.select.value) : null,
               picks: frame.roles.map(function (r, n) { return Number(picks[n].select.value) - (r.optional ? 1 : 0); }) };
    }
    function sig(c) { return JSON.stringify([c.frame, c.cell == null ? null : c.cell, c.picks]); }
    function subjectOf() {
      var macros = frame.roles.map(function (r) { return r.macro; });
      return list(E && ((!frame.head && E.subject_headless) || E.subject)).filter(function (m) { return macros.indexOf(m) >= 0; })[0] || null;
    }
    function chosen(n) {
      var role = frame.roles[n], at = Number(picks[n].select.value) - (role.optional ? 1 : 0);
      return at >= 0 ? role.fillers[at] : null;
    }
    function cellNow() { return frame.head ? frame.head.cells[Number(cellPick.select.value)] : null; }
    function show() {
      var front = [], said = [], all = true, text = frame.gloss_frame || "", cell = cellNow(), fixed = null, shown = [];
      var asking = me.ask && !(Q && cell && has(Q.not_cells, cell[0])), parts = [], headColour = colours ? "lkb-ch" : "";
      frame.roles.forEach(function (role, n) {
        var f = chosen(n);
        text = text.split("<" + role.name + ">").join(f ? (f.gloss || f.form) : (W.unsaid || ""));
        if (f && colourOf(n)) parts.push([f.gloss || f.form, colourOf(n)]);
        if (f && role.macro == null) { fixed = f; front.push(word(f.form, f.state, f.syl, colourOf(n))); }
        else if (f) { said.push(word(f.form, f.state, f.syl, colourOf(n))); shown.push({ macro: role.macro, word: f, colour: colourOf(n) }); }
      });
      /* a role of the pattern that this builder doesn't show goes unsaid */
      text = text.replace(/<[^<>\s]+>/g, W.unsaid || "");
      if (cell) {
        var head = word(cell[1], cell[2], cell[3], headColour);
        if (data.head_first) said.unshift(head); else said.push(head);
        text = both(text, (data.labels || {})[cell[0]] || cell[0]);
        if (headColour) parts.push([(data.labels || {})[cell[0]] || cell[0], headColour]);
      }
      if (asking && Q && !fixed) front.unshift(word(Q.form, Q.state, Q.syl, ""));
      if (!order || order.length !== said.length) order = said.map(function (w, n) { return n; });
      said = front.concat(order.map(function (n) { return said[n]; }));
      sentence.textContent = "";
      said.forEach(function (w, n) {
        if (n) sentence.appendChild(document.createTextNode(" "));
        sentence.appendChild(w);
        if (w.getAttribute("data-state") !== "recorded") all = false;
      });
      var subject = subjectOf(), got = { text: text, aside: "", parts: parts }, clitic = null;
      if (E && frame.subject_open) {
        var cl = E.clitics || {}, mine = spec.clitic_subject || {};
        [fixed].concat(shown.map(function (r) { return r.word; })).forEach(function (f) {
          if (clitic || !f || !f.cell) return;
          if (own(mine, f.cell)) {
            var m = mine[f.cell];
            clitic = typeof m === "object" && m ? m : { gloss: String(m), kind: (cl[f.cell] || {}).kind };
          } else if (own(cl, f.cell)) clitic = cl[f.cell];
        });
      }
      if (E && E.show === false) got = { text: "", aside: "", parts: [] };
      else if (E) {
        var subj = shown.filter(function (r) { return r.macro === subject; })[0] || {};
        got = line(E, {
          cell: cell ? cell[0] : null, label: cell ? (data.labels || {})[cell[0]] || cell[0] : "", head: frame.head,
          subject: subj.word || null, subjectColour: subj.colour || "", headColour: headColour,
          subjectRole: subject, roles: shown, ask: asking, own: spec.english, constructions: frame.constructions,
          fixed: fixed, wrap: spec.wrap, clitic: clitic
        });
      }
      /* the unit a speaker was recorded saying with these words */
      var now = sig(current()), unit = rec.filter(function (r) { return sig(r) === now; })[0];
      heard.textContent = "";
      heard.hidden = !unit;
      if (unit) {
        /* the unit's citation block, made by the render as a guide's citing block is */
        var block = el("div", "lkb-said-block");
        block.innerHTML = unit.block || "";
        add(heard, W.recorded ? el("p", "lkb-said-label", W.recorded) : null, block);
      }
      me.last = { text: got.text, aside: got.aside, all: all, asked: !(Q && cell && has(Q.not_cells, cell[0])),
                  parts: got.parts || [], recorded: !!unit };
      changed(me);
    }
    function label(role, f) {
      var roles = (E && E.roles) || {};
      return both(f.form, E && f.gloss && role.macro !== subjectOf() && own(roles, role.macro) ? phrase(E, roles[role.macro], f) : f.gloss);
    }
    function follow(n) {
      var f = chosen(n), cells = frame.head ? frame.head.cells : [];
      if (!f || !f.sets) return;
      cells.forEach(function (c, i) { if (c[0] === f.sets) cellPick.select.value = String(i); });
    }
    /* what is chosen, to keep when the head word changes: each role's word and the cell */
    function kept() {
      var cell = cellNow();
      return { cell: cell ? cell[0] : null, roles: frame.roles.map(function (r, n) { return [r.name, chosen(n)]; }) };
    }
    function restore(k) {
      if (!k) return;
      frame.roles.forEach(function (role, n) {
        var was = k.roles.filter(function (x) { return x[0] === role.name; })[0], at = -1;
        if (!was) return;
        if (!was[1]) { if (role.optional) picks[n].select.value = "0"; return; }
        role.fillers.forEach(function (g, i) { if (at < 0 && g.lexeme === was[1].lexeme && g.form === was[1].form) at = i; });
        role.fillers.forEach(function (g, i) { if (at < 0 && g.lexeme === was[1].lexeme) at = i; });
        if (at >= 0) picks[n].select.value = String(at + (role.optional ? 1 : 0));
      });
    }
    function draw(k) {
      controls.textContent = "";
      picks = [];
      order = null;
      if (frames.length > 1) {
        var fp = picker("lkb-frame", W.frame, frames.map(function (f) {
          return f.head ? both(f.head.word, f.head.gloss) : f.name;
        }), function () { var was = kept(); frame = frames[Number(fp.select.value)]; draw(was); if (me.moved) me.moved(me); });
        fp.select.value = String(frames.indexOf(frame));
        if (colours) fp.wrap.classList.add("lkb-ch");
        controls.appendChild(fp.wrap);
      }
      frame.roles.forEach(function (role, n) {
        var options = role.fillers.map(function (f) { return label(role, f); });
        if (role.optional) options.unshift(W.left_out || "");
        var p = picker("lkb-role", roleNames[role.name] || role.name.replace(/_/g, " "), options, function () { follow(n); show(); });
        p.select.setAttribute("data-role", role.name);
        if (role.optional) p.select.value = "1";
        if (colourOf(n)) p.wrap.classList.add(colourOf(n));
        picks.push(p);
        controls.appendChild(p.wrap);
      });
      cellPick = null;
      if (frame.head) {
        cellPick = picker("lkb-cell", W.cell, frame.head.cells.map(function (c) {
          return (data.labels || {})[c[0]] || c[0];
        }), show);
        if (colours) cellPick.wrap.classList.add("lkb-ch");
        controls.appendChild(cellPick.wrap);
      }
      restore(k);
      frame.roles.forEach(function (role, n) { follow(n); });
      var sets = frame.roles.some(function (role, n) { return (chosen(n) || {}).sets; });
      if (k && k.cell && cellPick && !sets) {
        frame.head.cells.forEach(function (c, i) { if (c[0] === k.cell) cellPick.select.value = String(i); });
      }
      show();
    }
    /* show what a recorded sentence, or a draw, chose */
    function apply(c) {
      frame = frames[c.frame] || frame;
      draw();
      c.picks.forEach(function (at, n) {
        if (picks[n]) picks[n].select.value = String(at + (frame.roles[n].optional ? 1 : 0));
      });
      if (cellPick && c.cell != null) cellPick.select.value = String(c.cell);
      show();
    }
    function allRecorded(c) {
      var f = frames[c.frame], ok = !f.head || f.head.cells[c.cell][2] === "recorded";
      f.roles.forEach(function (r, n) { if (c.picks[n] >= 0 && r.fillers[c.picks[n]].state !== "recorded") ok = false; });
      return ok;
    }
    me.lexeme = function () { return frame.head ? frame.head.lexeme : null; };
    me.take = function (lexeme) {
      var to = frames.filter(function (f) { return f.head && f.head.lexeme === lexeme; })[0];
      if (to && to !== frame) { var was = kept(); frame = to; draw(was); }
    };
    /* Another sentence from the menus: a recorded one not on show first, else the best
       of a few draws, one whose every word was recorded before one that isn't. */
    me.another = function () {
      var was = sig(current()), best = null;
      var fresh = rec.filter(function (r) { return sig(r) !== was; });
      if (fresh.length) { apply(fresh[Math.floor(Math.random() * fresh.length)]); return; }
      for (var t = 0; t < 40; t++) {
        var fi = Math.floor(Math.random() * frames.length), f = frames[fi];
        var c = { frame: fi, cell: f.head ? Math.floor(Math.random() * f.head.cells.length) : null,
                  picks: f.roles.map(function (r) {
                    var v = Math.floor(Math.random() * (r.fillers.length + (r.optional ? 1 : 0)));
                    return r.optional ? v - 1 : v;
                  }) };
        if (sig(c) === was) continue;
        var score = allRecorded(c) ? 1 : 0;
        if (!best || score > best.score) best = { score: score, c: c };
        if (score) break;
      }
      if (best) apply(best.c);
    };
    me.shuffle = function () {
      var was = (order || []).join();
      for (var tries = 0; order && order.length > 1 && order.join() === was && tries < 20; tries++) {
        for (var i = order.length - 1; i > 0; i--) {
          var j = Math.floor(Math.random() * (i + 1)), t = order[i];
          order[i] = order[j];
          order[j] = t;
        }
      }
      show();
    };
    me.show = show;
    draw();
    if (rec.length) apply(rec[0]);
    return me;
  }

  function build(mount, data, builder) {
    var W = data.w || {}, E = data.english, specs = builder.clauses || [builder];
    var gloss = el("p", "lkb-gloss"), sum = el("p", "lkb-sum"), tools = el("div", "lkb-tools"), clauses = [], ready = false, askButton = null;

    function update() {
      if (!ready) return;
      var lasts = clauses.map(function (c) { return c.last; }), M = (E && E.marks) || {};
      var text = lasts.map(function (l) { return l.text + l.aside; }).join(" ");
      if (E && builder.join && lasts.length > 1) {
        var a = bare(E, lasts[0].text), b = bare(E, lasts[1].text);
        text = String(builder.join).split("{" + (M.first || "A") + "}").join(a).split("{" + (M.second || "B") + "}").join(b)
          .split("{" + (M.first_low || "a") + "}").join(low(E, a)).split("{" + (M.second_low || "b") + "}").join(low(E, b));
      }
      var all = lasts.every(function (l) { return l.all; });
      paint(gloss, text, data.colours ? [].concat.apply([], lasts.map(function (l) { return l.parts; })) : []);
      gloss.hidden = !text;
      sum.textContent = (all ? W.all_recorded : W.some_built) || "";
      mount.setAttribute("data-all-recorded", all ? "1" : "0");
      if (askButton) askButton.hidden = !lasts.some(function (l) { return l.asked; });
    }
    function moved(from) {
      var k = clauses.indexOf(from), other = clauses[1 - k];
      (builder.pairs || []).forEach(function (pr) { if (other && pr[k] === from.lexeme()) other.take(pr[1 - k]); });
    }
    add(mount, el("p", "lkb-title", W.title));
    specs.forEach(function (spec) {
      var host = specs.length > 1 ? add(mount, el("div", "lkb-clause")).lastChild : mount;
      var c = Clause(host, data, spec, update);
      c.moved = moved;
      clauses.push(c);
    });
    ready = true;
    if (clauses.length > 1) moved(clauses[0]);
    if (data.question && W.ask) {
      var ask = el("button", "lkb-ask"), on = clauses.some(function (c) { return c.ask; });
      ask.type = "button";
      var mark = function () {
        ask.textContent = on ? W.say || W.ask : W.ask;
        ask.setAttribute("aria-pressed", on ? "true" : "false");
      };
      ask.addEventListener("click", function () {
        on = !on;
        clauses.forEach(function (c) { c.ask = on; c.show(); });
        mark();
      });
      mark();
      askButton = tools.appendChild(ask);
    }
    if (W.reorder && specs.some(function (s) { return s.reorder; })) {
      var again = el("button", "lkb-reorder", W.reorder);
      again.type = "button";
      again.addEventListener("click", function () {
        clauses.forEach(function (c, n) { if (specs[n].reorder) c.shuffle(); });
      });
      tools.appendChild(again);
    }
    if (W.another) {
      var other = el("button", "lkb-another", W.another);
      other.type = "button";
      other.addEventListener("click", function () {
        clauses.forEach(function (c) { c.another(); });
        if (clauses.length > 1) moved(clauses[0]);
      });
      tools.appendChild(other);
    }
    if (W.play && data.lang && window.LKSound && window.LKSound.ready) {
      var play = el("button", "lkb-play", W.play);
      play.type = "button";
      play.hidden = true;
      /* the sentence's words one after another, each through the site's sound */
      play.addEventListener("click", function () {
        var S = window.LKSound, list = [], i = 0;
        Array.prototype.forEach.call(mount.querySelectorAll(".lkb-sentence"), function (line) {
          Array.prototype.forEach.call(line.querySelectorAll("[data-syl]"), function (f) {
            list = list.concat(f.getAttribute("data-syl").split(/\s+/).filter(Boolean));
          });
        });
        (function next() {
          if (i >= list.length) return;
          var entry = list[i++];
          if (!S.speakable(entry)) { next(); return; }
          var clip = S.render(entry);
          S.play(entry);
          mount.setAttribute("data-played", String(i));
          setTimeout(next, clip ? Math.round(1000 * clip.samples.length / clip.sr) + 120 : 0);
        })();
      });
      Promise.resolve(window.LKSound.ready).then(function (on) { play.hidden = !on; });
      tools.appendChild(play);
    }
    add(mount, gloss, sum, tools.firstChild ? tools : null);
    update();
    mount.hidden = false;
    mount.setAttribute("data-ready", "1");
  }

  var files = {};
  function file(url) {
    if (!files[url]) {
      files[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      });
    }
    return files[url];
  }
  Array.prototype.forEach.call(document.querySelectorAll(".lkb[data-builders]"), function (mount) {
    function failed() {
      mount.textContent = mount.getAttribute("data-failed") || "";
      mount.hidden = false;
      mount.setAttribute("data-ready", "0");
    }
    try {
      file(mount.getAttribute("data-builders")).then(function (data) {
        var point = mount.getAttribute("data-point");
        var builder = (data.builders || []).filter(function (b) { return String(b.point) === point; })[0];
        if (builder && (builder.clauses || builder.frames || []).length) build(mount, data, builder); else failed();
      }).catch(failed);
    } catch (e) { failed(); }
  });
})();
