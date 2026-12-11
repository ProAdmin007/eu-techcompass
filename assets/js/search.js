/*
 * EU Tech Compass — site search (search.html).
 *
 * tools/build.py writes a small index per language (search-index.json next to search.html) with every
 * page (title, description, headings, text) and every company in the database. This script loads it
 * once and searches it in the browser: nothing is sent to a server, and no search terms are stored.
 * Every word must match (title, headings, description or text); title matches rank highest.
 */
(function () {
  'use strict';

  function norm(s) {
    return (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  }

  function init() {
    var form = document.getElementById('site-search');
    if (!form) return;
    var input = document.getElementById('q');
    var status = document.getElementById('search-status');
    var list = document.getElementById('search-results');
    var E = window.EveryItEuro;
    var T = E.strings.search;
    var items = null;

    function prepare(data) {
      var out = [];
      data.pages.forEach(function (p) {
        out.push({ type: 'page', u: p.u, t: p.t, d: p.d, raw: p.x,
          f: { t: norm(p.t), h: norm(p.h), d: norm(p.d), x: norm(p.x) } });
      });
      data.companies.forEach(function (c) {
        out.push({ type: 'company', u: c.u, t: c.t, d: c.d, meta: c.c,
          f: { t: norm(c.t), h: norm(c.c), d: norm(c.d), x: norm(c.k) } });
      });
      return out;
    }

    function score(item, terms) {
      var total = 0;
      for (var i = 0; i < terms.length; i++) {
        var w = terms[i], s = 0, f = item.f;
        if (f.t.indexOf(w) !== -1) s += f.t.indexOf(w) === 0 ? 14 : 10;
        if (f.h.indexOf(w) !== -1) s += 4;
        if (f.d.indexOf(w) !== -1) s += 3;
        if (f.x.indexOf(w) !== -1) s += 1;
        if (!s) return 0;
        total += s;
      }
      return total + (item.type === 'company' ? 0.5 : 0);
    }

    function snippet(item, terms) {
      if (item.type === 'company' || !item.raw) return item.d;
      var low = norm(item.raw);
      var pos = -1;
      for (var i = 0; i < terms.length && pos === -1; i++) pos = low.indexOf(terms[i]);
      if (pos === -1) return item.d;
      var start = Math.max(0, pos - 80);
      var cut = item.raw.slice(start, start + 220);
      return (start > 0 ? '… ' : '') + cut.replace(/^\S*\s/, start > 0 ? '' : '$&') + ' …';
    }

    function mark(text, terms) {
      var html = E.escapeHtml(text);
      terms.forEach(function (w) {
        if (w.length < 2) return;
        var re = new RegExp('(' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi');
        html = html.replace(re, '<mark>$1</mark>');
      });
      return html;
    }

    function run(q) {
      var terms = norm(q).split(/\s+/).filter(Boolean);
      list.innerHTML = '';
      if (!terms.length) { status.textContent = T.prompt; return; }
      var hits = [];
      items.forEach(function (it) {
        var s = score(it, terms);
        if (s) hits.push({ it: it, s: s });
      });
      hits.sort(function (a, b) { return b.s - a.s; });
      hits = hits.slice(0, 40);
      status.textContent = hits.length
        ? E.fmt(T.results, { count: hits.length, q: q })
        : E.fmt(T.none, { q: q });
      hits.forEach(function (h) {
        var it = h.it;
        var li = document.createElement('li');
        li.className = 'search-hit';
        li.innerHTML =
          '<span class="search-type">' + E.escapeHtml(it.type === 'company' ? T.company + (it.meta ? ' · ' + it.meta : '') : T.page) + '</span>' +
          '<a href="' + E.escapeHtml(it.u) + '">' + mark(it.t, terms) + '</a>' +
          '<p>' + mark(snippet(it, terms), terms) + '</p>';
        list.appendChild(li);
      });
    }

    function sync(q) {
      if (!window.history.replaceState) return;
      window.history.replaceState(null, '', window.location.pathname + (q ? '?q=' + encodeURIComponent(q) : ''));
    }

    var initial = new URLSearchParams(window.location.search).get('q') || '';
    input.value = initial;
    status.textContent = T.loading;

    fetch('search-index.json', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        items = prepare(data);
        run(input.value.trim());
      })
      .catch(function () { status.textContent = T.failed; });

    var t;
    input.addEventListener('input', function () {
      window.clearTimeout(t);
      t = window.setTimeout(function () {
        if (!items) return;
        var q = input.value.trim();
        run(q); sync(q);
      }, 150);
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!items) return;
      var q = input.value.trim();
      run(q); sync(q);
    });
    input.focus();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
