/*
 * European Technology Alternatives — client-side filtering.
 *
 * The company cards are pre-rendered into alternatives.html from data/companies.json
 * by tools/build.py, so the full list is readable without JavaScript.
 * This script only adds search and filtering on top of that markup.
 * Filter state is mirrored in the query string so filtered views can be shared.
 */
(function () {
  'use strict';

  function init() {
    var root = document.getElementById('alternatives');
    if (!root) return;

    var cards = Array.prototype.slice.call(root.querySelectorAll('.company'));
    var search = document.getElementById('f-search');
    var country = document.getElementById('f-country');
    var cls = document.getElementById('f-class');
    var openSource = document.getElementById('f-opensource');
    var onPrem = document.getElementById('f-onprem');
    var chips = Array.prototype.slice.call(document.querySelectorAll('.chip[data-category]'));
    var countEl = document.getElementById('results-count');
    var emptyEl = document.getElementById('results-empty');
    var resetBtn = document.getElementById('f-reset');

    document.querySelectorAll('[data-js-only]').forEach(function (el) { el.hidden = false; });

    var category = 'All';

    function setCategory(cat) {
      category = cat;
      chips.forEach(function (c) {
        c.setAttribute('aria-pressed', String(c.getAttribute('data-category') === cat));
      });
    }

    function apply() {
      var q = (search.value || '').trim().toLowerCase();
      var terms = q ? q.split(/\s+/) : [];
      var c = country.value;
      var k = cls.value;
      var shown = 0;

      cards.forEach(function (card) {
        var cats = (card.getAttribute('data-categories') || '').split('|');
        var text = card.getAttribute('data-search') || '';
        var ok =
          (category === 'All' || cats.indexOf(category) !== -1) &&
          (!c || card.getAttribute('data-country') === c) &&
          (!k || card.getAttribute('data-class') === k) &&
          (!openSource.checked || card.getAttribute('data-opensource') !== 'No') &&
          (!onPrem.checked || card.getAttribute('data-onprem') !== 'No') &&
          terms.every(function (t) { return text.indexOf(t) !== -1; });
        card.hidden = !ok;
        if (ok) shown++;
      });

      var T = window.EveryItEuro.strings.alternatives;
      countEl.textContent = shown === cards.length
        ? window.EveryItEuro.fmt(T.showingAll, { total: cards.length })
        : window.EveryItEuro.fmt(T.showingSome, { shown: shown, total: cards.length });
      emptyEl.hidden = shown !== 0;
      syncUrl(q, c, k);
    }

    function syncUrl(q, c, k) {
      if (!window.history.replaceState || !window.URLSearchParams) return;
      var p = new URLSearchParams();
      var keep = new URLSearchParams(window.location.search).get('compare');  // owned by the compare feature
      if (keep) p.set('compare', keep);
      if (category !== 'All') p.set('category', category);
      if (q) p.set('q', q);
      if (c) p.set('country', c);
      if (k) p.set('class', k);
      if (openSource.checked) p.set('opensource', '1');
      if (onPrem.checked) p.set('onprem', '1');
      var qs = p.toString();
      window.history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : '') + window.location.hash);
    }

    function restore() {
      if (!window.URLSearchParams) return;
      var p = new URLSearchParams(window.location.search);
      var cat = p.get('category');
      if (cat && chips.some(function (ch) { return ch.getAttribute('data-category') === cat; })) setCategory(cat);
      if (p.get('q')) search.value = p.get('q');
      if (p.get('country')) country.value = p.get('country');
      if (p.get('class')) cls.value = p.get('class');
      openSource.checked = p.get('opensource') === '1';
      onPrem.checked = p.get('onprem') === '1';
    }

    chips.forEach(function (chip) {
      chip.addEventListener('click', function () {
        setCategory(chip.getAttribute('data-category'));
        apply();
      });
    });
    var debounce;
    search.addEventListener('input', function () {
      window.clearTimeout(debounce);
      debounce = window.setTimeout(apply, 120);
    });
    [country, cls, openSource, onPrem].forEach(function (el) { el.addEventListener('change', apply); });
    resetBtn.addEventListener('click', function () {
      search.value = '';
      country.value = '';
      cls.value = '';
      openSource.checked = false;
      onPrem.checked = false;
      setCategory('All');
      apply();
      search.focus();
    });
    document.getElementById('filter-form').addEventListener('submit', function (e) { e.preventDefault(); apply(); });

    restore();
    apply();
    initCompare(cards);
  }

  /*
   * Compare companies: up to three cards side by side in a dialog.
   * Everything is read from the pre-rendered cards, so labels are already in the page language.
   * The selection is kept in the query string (?compare=id1,id2) so a comparison can be shared.
   */
  var MAX = 3;

  function initCompare(cards) {
    var E = window.EveryItEuro;
    var T = E.strings.alternatives;
    var byId = {};
    var selected = [];
    cards.forEach(function (card) { byId[card.id.replace(/^c-/, '')] = card; });

    var tray = document.createElement('div');
    tray.className = 'compare-tray';
    tray.hidden = true;
    tray.setAttribute('role', 'region');
    tray.setAttribute('aria-label', T.compareTitle);
    tray.innerHTML =
      '<div class="container compare-tray-inner">' +
      '<ul class="compare-picked"></ul>' +
      '<p class="compare-count" aria-live="polite"></p>' +
      '<button type="button" class="btn btn-primary btn-sm compare-open"></button>' +
      '<button type="button" class="btn btn-ghost btn-sm compare-clear"></button>' +
      '</div>';
    document.body.appendChild(tray);
    var picked = tray.querySelector('.compare-picked');
    var count = tray.querySelector('.compare-count');
    var openBtn = tray.querySelector('.compare-open');
    var clearBtn = tray.querySelector('.compare-clear');
    openBtn.textContent = T.compareButton;
    clearBtn.textContent = T.compareClear;

    var dialog = document.createElement('dialog');
    dialog.className = 'compare-dialog';
    dialog.setAttribute('aria-labelledby', 'compare-title');
    document.body.appendChild(dialog);

    cards.forEach(function (card) {
      var id = card.id.replace(/^c-/, '');
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'compare-toggle';
      btn.setAttribute('aria-pressed', 'false');
      btn.setAttribute('data-compare', id);
      btn.innerHTML = '<span aria-hidden="true">⇄</span> ' + E.escapeHtml(T.compareAdd) +
        '<span class="visually-hidden">: ' + E.escapeHtml(name(card)) + '</span>';
      btn.addEventListener('click', function () { toggle(id); });
      var foot = card.querySelector('.company-foot');
      (foot || card).insertBefore(btn, foot ? foot.lastElementChild : null);
    });

    function name(card) { return card.querySelector('h3').textContent; }

    function toggle(id) {
      var i = selected.indexOf(id);
      if (i !== -1) selected.splice(i, 1);
      else if (selected.length >= MAX) { count.textContent = E.fmt(T.compareMax, { max: MAX }); return; }
      else selected.push(id);
      render();
    }

    function render() {
      document.querySelectorAll('.compare-toggle').forEach(function (b) {
        b.setAttribute('aria-pressed', String(selected.indexOf(b.getAttribute('data-compare')) !== -1));
      });
      picked.innerHTML = '';
      selected.forEach(function (id) {
        var li = document.createElement('li');
        var n = name(byId[id]);
        li.innerHTML = '<span>' + E.escapeHtml(n) + '</span><button type="button" aria-label="' +
          E.escapeHtml(E.fmt(T.compareRemove, { name: n })) + '">×</button>';
        li.querySelector('button').addEventListener('click', function () { toggle(id); });
        picked.appendChild(li);
      });
      count.textContent = E.fmt(T.compareSelected, { count: selected.length, max: MAX });
      openBtn.disabled = selected.length < 2;
      tray.hidden = selected.length === 0;
      document.body.classList.toggle('has-compare-tray', selected.length > 0);
      syncUrl();
    }

    function syncUrl() {
      if (!window.history.replaceState || !window.URLSearchParams) return;
      var p = new URLSearchParams(window.location.search);
      if (selected.length) p.set('compare', selected.join(',')); else p.delete('compare');
      var qs = p.toString();
      window.history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : '') + window.location.hash);
    }

    /* One column per company: [label, html] rows read from its card. */
    function facts(card) {
      var rows = [];
      var badge = card.querySelector('.class-badge');
      rows.push([T.compareOwnershipType, badge ? badge.outerHTML : '']);
      var hq = card.querySelector('.hq');
      rows.push([T.compareHeadquarters, hq ? E.escapeHtml(hq.textContent) : '']);
      var tags = Array.prototype.map.call(card.querySelectorAll('.tags li'), function (li) { return li.textContent; });
      rows.push([T.compareCategories, E.escapeHtml(tags.join(', '))]);
      var dts = card.querySelectorAll('.facts dt');
      Array.prototype.forEach.call(dts, function (dt) {
        rows.push([dt.textContent, E.escapeHtml(dt.nextElementSibling ? dt.nextElementSibling.textContent : '')]);
      });
      Array.prototype.forEach.call(card.querySelectorAll('details > p'), function (p) {
        var strong = p.querySelector('strong');
        var span = p.querySelector('span');
        if (strong && span) rows.push([strong.textContent.replace(/[:：]\s*$/, ''), E.escapeHtml(span.textContent)]);
      });
      var time = card.querySelector('.company-foot time');
      var foot = card.querySelector('.company-foot span');
      if (time && foot) rows.push([foot.firstChild.textContent.trim(), E.escapeHtml(time.textContent)]);
      var site = card.querySelector('.company-foot a[href^="http"]');
      if (site) rows.push([site.textContent.replace('↗', '').trim(),
        '<a href="' + E.escapeHtml(site.href) + '" rel="noopener noreferrer">' + E.escapeHtml(site.hostname.replace(/^www\./, '')) + ' ↗</a>']);
      return rows;
    }

    function open() {
      if (selected.length < 2) return;
      var cols = selected.map(function (id) { return facts(byId[id]); });
      var head = '<tr><th scope="col">' + E.escapeHtml(T.compareAspect) + '</th>' + selected.map(function (id) {
        return '<th scope="col"><a href="#c-' + E.escapeHtml(id) + '" data-close>' + E.escapeHtml(name(byId[id])) + '</a></th>';
      }).join('') + '</tr>';
      var body = cols[0].map(function (row, r) {
        return '<tr><th scope="row">' + E.escapeHtml(row[0]) + '</th>' +
          cols.map(function (c) { return '<td>' + (c[r] ? c[r][1] : '') + '</td>'; }).join('') + '</tr>';
      }).join('');
      dialog.innerHTML =
        '<div class="compare-dialog-head"><h2 id="compare-title">' + E.escapeHtml(T.compareTitle) + '</h2>' +
        '<button type="button" class="btn btn-ghost btn-sm" data-close>' + E.escapeHtml(T.compareClose) + '</button></div>' +
        '<div class="table-wrap"><table class="compare-table"><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>' +
        '<p class="compare-dialog-foot"><button type="button" class="btn btn-ghost btn-sm" data-copy>' + E.escapeHtml(T.compareLink) + '</button></p>';
      Array.prototype.forEach.call(dialog.querySelectorAll('[data-close]'), function (el) {
        el.addEventListener('click', function () { dialog.close(); });
      });
      dialog.querySelector('[data-copy]').addEventListener('click', function () { E.copyText(window.location.href); });
      if (typeof dialog.showModal === 'function') dialog.showModal(); else dialog.setAttribute('open', '');
    }

    dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });
    openBtn.addEventListener('click', open);
    clearBtn.addEventListener('click', function () { selected = []; render(); });

    if (window.URLSearchParams) {
      var ids = (new URLSearchParams(window.location.search).get('compare') || '').split(',');
      ids.forEach(function (id) { if (byId[id] && selected.length < MAX && selected.indexOf(id) === -1) selected.push(id); });
    }
    render();
    if (selected.length >= 2) open();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
