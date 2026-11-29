/* A small stand-in for a browser's document, for running the kit's page scripts under
   Node in tests (tests/test_read_aloud.py, tests/test_braille.py). It parses simple HTML,
   answers the selectors the scripts use (tag, .class, #id, [attr], [attr='v'], a chain of
   descendants, a list with commas), and carries clicks and key presses to listeners. */
"use strict";

var VOID = { BR: 1, HR: 1, IMG: 1, INPUT: 1, META: 1, LINK: 1 };
var INLINE = { SPAN: 1, EM: 1, STRONG: 1, B: 1, I: 1, A: 1, CODE: 1, SMALL: 1, VAR: 1, BUTTON: 1 };

function Text(value) {
  this.nodeType = 3;
  this.nodeValue = value;
  this.parentNode = null;
}
function Element(tag) {
  this.nodeType = 1;
  this.tagName = String(tag).toUpperCase();
  this.attrs = {};
  this.childNodes = [];
  this.parentNode = null;
  this.listeners = [];
  this.style = {};
  this.disabled = false;
  this.offsetHeight = 0;
  var el = this;
  this.classList = {
    list: function () { return (el.attrs.class || "").split(/\s+/).filter(Boolean); },
    contains: function (c) { return this.list().indexOf(c) >= 0; },
    add: function (c) { if (!this.contains(c)) el.attrs.class = this.list().concat([c]).join(" "); },
    remove: function (c) { el.attrs.class = this.list().filter(function (x) { return x !== c; }).join(" "); }
  };
}
Object.defineProperties(Element.prototype, {
  children: { get: function () { return this.childNodes.filter(function (n) { return n.nodeType === 1; }); } },
  className: { get: function () { return this.attrs.class || ""; }, set: function (v) { this.attrs.class = v; } },
  open: { get: function () { return Object.prototype.hasOwnProperty.call(this.attrs, "open"); } },
  textContent: {
    get: function () {
      return this.childNodes.map(function (n) { return n.nodeType === 3 ? n.nodeValue : n.textContent; }).join("");
    },
    set: function (v) {
      this.childNodes = [];
      if (v !== "") this.appendChild(new Text(String(v)));
    }
  }
});
Element.prototype.getAttribute = function (k) {
  return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null;
};
Element.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
Element.prototype.hasAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k); };
Element.prototype.appendChild = function (n) {
  if (n.parentNode) n.remove();
  n.parentNode = this;
  this.childNodes.push(n);
  if (this.ownerDocument && this.ownerDocument.onAppend) this.ownerDocument.onAppend(this, n);
  return n;
};
Element.prototype.prepend = function (n) {
  if (n.parentNode) n.remove();
  n.parentNode = this;
  this.childNodes.unshift(n);
};
Element.prototype.after = function (n) {
  if (n.parentNode) n.remove();
  var list = this.parentNode.childNodes;
  n.parentNode = this.parentNode;
  list.splice(list.indexOf(this) + 1, 0, n);
};
Element.prototype.remove = function () {
  if (!this.parentNode) return;
  var list = this.parentNode.childNodes;
  list.splice(list.indexOf(this), 1);
  this.parentNode = null;
};
Text.prototype.remove = Element.prototype.remove;
Element.prototype.contains = function (n) {
  for (; n; n = n.parentNode) if (n === this) return true;
  return false;
};
Text.prototype.contains = function (n) { return n === this; };
function order(n) {
  var top = n, out = [], found = -1;
  while (top.parentNode) top = top.parentNode;
  (function walk(x) {
    if (x === n) found = out.length;
    out.push(x);
    (x.childNodes || []).forEach(walk);
  })(top);
  return { list: out, at: found };
}
Element.prototype.compareDocumentPosition = Text.prototype.compareDocumentPosition = function (other) {
  var o = order(this);
  return o.list.indexOf(other) > o.at ? 4 : 2;
};
Element.prototype.focus = function () { if (this.ownerDocument) this.ownerDocument.activeElement = this; };
Element.prototype.addEventListener = function (type, fn, capture) {
  this.listeners.push({ type: type, fn: fn, capture: !!capture });
};
Element.prototype.click = function () { return fire(this, "click", {}); };

/* ── selectors ── */
function compound(text) {
  var out = { tag: null, id: null, classes: [], attrs: [] }, re = /([#.]?)([\w-]+)|\[([\w-]+)(?:=['"]?([^'"\]]*)['"]?)?\]/g, m;
  while ((m = re.exec(text))) {
    if (m[3]) out.attrs.push([m[3], m[4]]);
    else if (m[1] === "#") out.id = m[2];
    else if (m[1] === ".") out.classes.push(m[2]);
    else out.tag = m[2].toUpperCase();
  }
  return out;
}
function fits(el, c) {
  if (c.tag && el.tagName !== c.tag) return false;
  if (c.id && el.attrs.id !== c.id) return false;
  return c.classes.every(function (k) { return el.classList.contains(k); }) &&
    c.attrs.every(function (a) { return el.hasAttribute(a[0]) && (a[1] === undefined || el.attrs[a[0]] === a[1]); });
}
function matchesOne(el, chain) {
  var i = chain.length - 1, n;
  if (!fits(el, chain[i])) return false;
  for (n = el.parentNode, i--; i >= 0; n = n.parentNode) {
    if (!n || n.nodeType !== 1) return false;
    if (fits(n, chain[i])) i--;
  }
  return true;
}
function parse(sel) {
  return String(sel).split(",").map(function (s) { return s.trim().split(/\s+/).map(compound); });
}
Element.prototype.matches = function (sel) {
  var el = this;
  return parse(sel).some(function (chain) { return matchesOne(el, chain); });
};
Element.prototype.closest = function (sel) {
  for (var n = this; n && n.nodeType === 1; n = n.parentNode) if (n.matches(sel)) return n;
  return null;
};
function NodeList(items) {
  /* as a browser's: a length, places, forEach and for-of, and none of an array's other ways */
  var list = this;
  items.forEach(function (n, i) { list[i] = n; });
  this.length = items.length;
  this.forEach = function (fn) { items.forEach(fn); };
  this[Symbol.iterator] = function () { return items[Symbol.iterator](); };
}
Element.prototype.querySelectorAll = function (sel) {
  var out = [];
  (function walk(x) {
    x.children.forEach(function (c) { if (c.matches(sel)) out.push(c); walk(c); });
  })(this);
  return new NodeList(out);
};
Element.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };

/* ── events: document capture, then target and its ancestors, then the document ── */
function fire(target, type, props) {
  var doc = target.ownerDocument, stopped = false, prevented = false, n;
  var e = Object.assign({ type: type, target: target, button: 0,
    preventDefault: function () { prevented = true; }, stopPropagation: function () { stopped = true; } }, props || {});
  function run(list, capture) {
    list.filter(function (l) { return l.type === type && l.capture === capture; }).forEach(function (l) {
      if (!stopped) l.fn(e);
    });
  }
  run(doc.listeners, true);
  for (n = target; n && !stopped; n = n.parentNode) if (n.listeners) run(n.listeners, false);
  if (!stopped) run(doc.listeners, false);
  return { prevented: prevented, stopped: stopped };
}

/* ── a document from simple HTML ── */
function decode(s) {
  return s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
}
function fill(doc, parent, html) {
  var re = /<(\/?)([a-zA-Z][\w-]*)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/g, m, el, a, attr = /([\w-]+)(?:="([^"]*)")?/g;
  var at = parent;
  while ((m = re.exec(html))) {
    if (m[4] !== undefined) { at.appendChild(new Text(decode(m[4]))); continue; }
    if (m[1]) { if (at !== parent) at = at.parentNode; continue; }
    el = doc.createElement(m[2]);
    attr.lastIndex = 0;
    while ((a = attr.exec(m[3]))) el.attrs[a[1]] = decode(a[2] === undefined ? "" : a[2]);
    at.appendChild(el);
    if (!VOID[el.tagName]) at = el;
  }
  return parent;
}
function makeDocument(bodyHtml, title) {
  var doc = { listeners: [], activeElement: null, title: title || "", currentScript: null };
  doc.createElement = function (tag) {
    var el = new Element(tag);
    el.ownerDocument = doc;
    return el;
  };
  doc.documentElement = doc.createElement("html");
  doc.head = doc.documentElement.appendChild(doc.createElement("head"));
  doc.body = doc.documentElement.appendChild(doc.createElement("body"));
  doc.addEventListener = function (type, fn, capture) { doc.listeners.push({ type: type, fn: fn, capture: !!capture }); };
  doc.querySelector = function (sel) { return doc.documentElement.querySelector(sel); };
  doc.querySelectorAll = function (sel) { return doc.documentElement.querySelectorAll(sel); };
  doc.all = function (sel) { return Array.from(doc.querySelectorAll(sel)); };
  fill(doc, doc.body, bodyHtml || "");
  return doc;
}
function display(el) {
  var m = /display:\s*([\w-]+)/.exec(el.attrs.style || "");
  return m ? m[1] : INLINE[el.tagName] ? "inline" : "block";
}
function ticks(n) {
  var p = Promise.resolve();
  for (var i = 0; i < (n || 5); i++) p = p.then(function () { return new Promise(function (r) { setImmediate(r); }); });
  return p;
}

module.exports = { makeDocument: makeDocument, fire: fire, display: display, ticks: ticks, Element: Element, Text: Text };
