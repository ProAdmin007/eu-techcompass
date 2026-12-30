/*
 * EU Tech Compass — shared behaviour.
 * Loaded synchronously in <head> so the "js" class is set (and any language redirect happens)
 * before first paint; everything else waits for DOMContentLoaded.
 * No tracking and no cookies. The only thing ever stored is a language you pick yourself in the
 * language switcher (localStorage key "every-it-euro-lang"); it never leaves your browser.
 */
document.documentElement.classList.add('js');

var LANG_KEY = 'every-it-euro-lang';

/*
 * Language selection. English pages live in the site root, translations in /de/, /fr/, /es/, /it/,
 * /pl/ and /nl/. Only root (English) pages redirect, so a link to a translated page is always respected:
 *   1. a language the visitor picked earlier in the switcher wins;
 *   2. otherwise the first supported language in the browser/device preferences is used;
 *   3. otherwise the page stays in English.
 */
(function () {
  'use strict';
  var SUPPORTED = ['en', 'de', 'fr', 'es', 'it', 'pl', 'nl'];
  var root = document.documentElement;
  if (root.getAttribute('lang') !== 'en' || root.hasAttribute('data-no-lang-redirect')) return;

  var target = null;
  var stored = null;
  try { stored = window.localStorage.getItem(LANG_KEY); } catch (e) { /* storage unavailable */ }
  if (stored && SUPPORTED.indexOf(stored) !== -1) {
    target = stored;
  } else {
    var prefs = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ''];
    for (var i = 0; i < prefs.length; i++) {
      var code = String(prefs[i]).toLowerCase().split('-')[0];
      if (SUPPORTED.indexOf(code) !== -1) { target = code; break; }
    }
  }
  if (!target || target === 'en') return;
  // Only redirect when a translation of this page exists (the build lists translations as hreflang alternates).
  if (!document.querySelector('link[rel="alternate"][hreflang="' + target + '"]')) return;
  var file = window.location.pathname.split('/').pop();
  window.location.replace(target + '/' + file + window.location.search + window.location.hash);
})();

(function () {
  'use strict';

  /*
   * Interface strings: assets/js/i18n/en.js (always loaded) defines the English texts; a translation file
   * (de.js, fr.js, …) loaded after it overrides them key by key. Missing translations fall back to English.
   */
  function mergeStrings(base, over) {
    if (!over || typeof base !== 'object' || Array.isArray(base)) return over !== undefined ? over : base;
    var out = {};
    Object.keys(base).forEach(function (k) {
      out[k] = (over[k] === undefined) ? base[k] : mergeStrings(base[k], over[k]);
    });
    return out;
  }
  var S = mergeStrings(window.EveryItEuroStringsEn || {}, window.EveryItEuroStrings);

  /* ---------- Language switcher: remember an explicit choice ---------- */
  function initLanguageSwitch() {
    document.querySelectorAll('.lang-switch a[data-lang]').forEach(function (a) {
      a.addEventListener('click', function () {
        try { window.localStorage.setItem(LANG_KEY, a.getAttribute('data-lang')); } catch (e) { /* storage unavailable */ }
      });
    });
  }

  /* ---------- Mobile navigation ---------- */
  function initNav() {
    var toggle = document.querySelector('.nav-toggle');
    var nav = document.getElementById('site-nav');
    if (!toggle || !nav) return;

    function setOpen(open) {
      toggle.setAttribute('aria-expanded', String(open));
      nav.classList.toggle('is-open', open);
    }
    toggle.addEventListener('click', function () {
      setOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
        setOpen(false);
        toggle.focus();
      }
    });
  }

  /* ---------- Clipboard helper (shared with other scripts) ---------- */
  function copyText(text, statusEl) {
    function done(msg) {
      if (statusEl) {
        statusEl.textContent = msg;
        window.setTimeout(function () { statusEl.textContent = ''; }, 4000);
      }
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(
        function () { done(S.copied); },
        function () { done(S.copyFailed); }
      );
    } else {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); done(S.copied); }
      catch (err) { done(S.copyFailed); }
      document.body.removeChild(ta);
    }
  }
  /* Replace {name} placeholders in a translated string. */
  function fmt(str, values) {
    return String(str).replace(/\{(\w+)\}/g, function (m, k) { return values[k] !== undefined ? values[k] : m; });
  }
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  window.EveryItEuro = { copyText: copyText, fmt: fmt, escapeHtml: escapeHtml, strings: S };

  /* ---------- Print buttons ---------- */
  function initPrint() {
    document.querySelectorAll('[data-print]').forEach(function (btn) {
      btn.hidden = false;
      btn.addEventListener('click', function () { window.print(); });
    });
  }

  /* ---------- "What happens when you spend €100,000?" explorer ---------- */
  /* Level of each dimension per profile. The explanatory notes are in assets/js/i18n/<lang>.js. */
  var PROFILES = {
    'eu-full': { sales: 'eu', rd: 'eu', ip: 'eu', infra: 'eu', profit: 'mixed', tax: 'eu', law: 'eu', eco: 'eu' },
    'eu-on-hyperscaler': { sales: 'eu', rd: 'eu', ip: 'eu', infra: 'mixed', profit: 'mixed', tax: 'mixed', law: 'mixed', eco: 'mixed' },
    'reseller': { sales: 'eu', rd: 'non-eu', ip: 'non-eu', infra: 'depends', profit: 'mixed', tax: 'mixed', law: 'non-eu', eco: 'mixed' },
    'global-with-eu-ops': { sales: 'eu', rd: 'mixed', ip: 'non-eu', infra: 'mixed', profit: 'non-eu', tax: 'depends', law: 'non-eu', eco: 'mixed' },
    'open-source-eu-integrator': { sales: 'eu', rd: 'depends', ip: 'depends', infra: 'eu', profit: 'eu', tax: 'eu', law: 'eu', eco: 'eu' }
  };
  var DIMENSIONS = ['sales', 'rd', 'ip', 'infra', 'profit', 'tax', 'law', 'eco'];

  function initExplorer() {
    var root = document.getElementById('euro-explorer');
    if (!root) return;
    var output = root.querySelector('[data-explorer-output]');
    var radios = root.querySelectorAll('input[name="profile"]');

    function render(profileKey) {
      var profile = PROFILES[profileKey];
      if (!profile) return;
      var T = S.explorer;
      var html = '';
      DIMENSIONS.forEach(function (d) {
        var level = profile[d];
        html += '<div class="dim-row">' +
          '<div class="dim-name">' + escapeHtml(T.dimensions[d]) + '</div>' +
          '<div><div class="scale" data-level="' + level + '" aria-hidden="true"><i></i><i></i><i></i></div>' +
          '<span class="scale-label">' + escapeHtml(T.levels[level]) + '</span></div>' +
          '<div class="dim-note">' + escapeHtml(T.notes[profileKey][d]) + '</div>' +
          '</div>';
      });
      output.innerHTML = html;
    }

    radios.forEach(function (r) {
      r.addEventListener('change', function () { if (r.checked) render(r.value); });
    });
    var checked = root.querySelector('input[name="profile"]:checked');
    render(checked ? checked.value : 'eu-full');
  }

  /* ---------- Procurement checklist ---------- */
  function initChecklist() {
    var root = document.getElementById('checklist');
    if (!root) return;
    var boxes = root.querySelectorAll('input[type="checkbox"]');
    var progress = document.querySelector('[data-checklist-progress]');
    var status = document.querySelector('[data-checklist-status]');

    function update() {
      var done = 0;
      boxes.forEach(function (b) { if (b.checked) done++; });
      if (progress) progress.textContent = fmt(S.checklist.progress, { done: done, total: boxes.length });
    }
    boxes.forEach(function (b) { b.addEventListener('change', update); });
    update();

    var copyBtn = document.querySelector('[data-checklist-copy]');
    if (copyBtn) {
      copyBtn.hidden = false;
      copyBtn.addEventListener('click', function () {
        var heading = root.querySelector('h2');
        var lines = ['# ' + (heading ? heading.textContent.trim() : S.checklist.markdownTitle), '', S.checklist.markdownSource + ': ' + window.location.href.split('#')[0], ''];
        root.querySelectorAll('.checklist-group').forEach(function (g) {
          var h = g.querySelector('h3');
          lines.push('## ' + (h ? h.textContent.trim() : ''));
          g.querySelectorAll('li').forEach(function (li) {
            var input = li.querySelector('input');
            var q = li.querySelector('.q');
            lines.push('- [' + (input && input.checked ? 'x' : ' ') + '] ' + (q ? q.textContent.trim() : ''));
          });
          lines.push('');
        });
        copyText(lines.join('\n'), status);
      });
    }
    var resetBtn = document.querySelector('[data-checklist-reset]');
    if (resetBtn) {
      resetBtn.hidden = false;
      resetBtn.addEventListener('click', function () {
        boxes.forEach(function (b) { b.checked = false; });
        update();
      });
    }
  }

  /* ---------- Motion ---------- */
  var REDUCED = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var FINE_POINTER = !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);

  /* Header shadow and a thin progress line that shows how far you have read. */
  function initHeaderShadow() {
    var header = document.querySelector('.site-header');
    if (!header) return;
    var bar = document.createElement('div');
    bar.className = 'scroll-progress';
    bar.setAttribute('aria-hidden', 'true');
    header.appendChild(bar);
    var ticking = false;
    function update() {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      header.classList.toggle('is-scrolled', window.scrollY > 8);
      bar.style.setProperty('--progress', max > 0 ? Math.min(1, window.scrollY / max).toFixed(4) : '0');
      ticking = false;
    }
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(update); }
    }, { passive: true });
    window.addEventListener('resize', update);
    update();
  }

  /* Wrap each word of the hero headline in a span so the words can come into focus one by one. */
  function splitWords(el) {
    var i = 0;
    (function walk(node) {
      Array.prototype.slice.call(node.childNodes).forEach(function (child) {
        if (child.nodeType === 1) { walk(child); return; }
        if (child.nodeType !== 3 || !child.nodeValue.trim()) return;
        var frag = document.createDocumentFragment();
        child.nodeValue.split(/(\s+)/).forEach(function (part) {
          if (!part) return;
          if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
          var span = document.createElement('span');
          span.className = 'w';
          span.style.setProperty('--i', String(i++));
          span.textContent = part;
          frag.appendChild(span);
        });
        node.replaceChild(frag, child);
      });
    })(el);
    el.classList.add('split-words');
  }

  /* The twelve stars of the ring start in the centre and fly out to their place. */
  function prepareRing(svg) {
    var stars = svg.querySelectorAll('g:last-of-type circle');
    stars.forEach(function (c, i) {
      c.style.setProperty('--dx', (100 - parseFloat(c.getAttribute('cx'))) + 'px');
      c.style.setProperty('--dy', (100 - parseFloat(c.getAttribute('cy'))) + 'px');
      c.style.setProperty('--i', String(i));
    });
  }

  /* A quiet field of drifting, twinkling stars behind the hero text. Paused when out of view. */
  function starfield(host, density) {
    var canvas = document.createElement('canvas');
    canvas.className = 'fx-stars';
    canvas.setAttribute('aria-hidden', 'true');
    host.insertBefore(canvas, host.firstChild);
    var ctx = canvas.getContext('2d');
    if (!ctx) return null;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = 0, h = 0, stars = [], running = false, visible = true, mx = 0, my = 0, t0 = 0;

    function resize() {
      w = host.clientWidth; h = host.clientHeight;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      var n = Math.round(w * h / density);
      stars = [];
      for (var i = 0; i < n; i++) {
        stars.push({
          x: Math.random() * w, y: Math.random() * h,
          r: Math.random() * 1.1 + .25, z: Math.random() * .8 + .2,
          a: Math.random() * Math.PI * 2, s: Math.random() * .8 + .3,
          gold: Math.random() < .18
        });
      }
    }
    function frame(t) {
      if (!running) return;
      var dt = Math.min(50, t - (t0 || t)); t0 = t;
      ctx.clearRect(0, 0, w, h);
      for (var i = 0; i < stars.length; i++) {
        var p = stars[i];
        p.y -= p.z * dt * .006;
        if (p.y < -4) { p.y = h + 4; p.x = Math.random() * w; }
        var alpha = .35 + .45 * (0.5 + 0.5 * Math.sin(t * .0012 * p.s + p.a));
        ctx.globalAlpha = alpha * p.z;
        ctx.fillStyle = p.gold ? '#FFE680' : '#FFFFFF';
        ctx.beginPath(); ctx.arc(p.x + mx * 14 * p.z, p.y + my * 10 * p.z, p.r, 0, 6.2832); ctx.fill();
      }
      window.requestAnimationFrame(frame);
    }
    function setRunning(on) {
      if (on === running) return;
      running = on;
      if (on) { t0 = 0; window.requestAnimationFrame(frame); }
    }
    resize();
    window.addEventListener('resize', resize);
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (e) { visible = e[0].isIntersecting; setRunning(visible && !document.hidden); }).observe(host);
    }
    document.addEventListener('visibilitychange', function () { setRunning(visible && !document.hidden); });
    setRunning(true);
    return function (x, y) { mx = x; my = y; };
  }

  /* Hero: words, ring, stars and a little parallax that follows the mouse. */
  function initHero() {
    if (REDUCED) return;
    var hero = document.querySelector('.hero, .page-hero');
    if (!hero) return;
    var h1 = hero.querySelector('h1');
    if (h1) splitWords(h1);
    var ring = hero.querySelector('.hero-ring');
    if (!ring && hero.classList.contains('page-hero')) {
      /* Sub-pages get the same ring of twelve stars, built here so the HTML stays plain. */
      var stars = '';
      for (var k = 0; k < 12; k++) {
        var ang = k * Math.PI / 6;
        stars += '<circle cx="' + (100 + 80 * Math.cos(ang)).toFixed(1) + '" cy="' + (100 + 80 * Math.sin(ang)).toFixed(1) + '" r="3.2"/>';
      }
      hero.insertAdjacentHTML('afterbegin',
        '<svg class="hero-ring" viewBox="0 0 200 200" aria-hidden="true" focusable="false">' +
        '<g fill="none" stroke="#FFCC00" stroke-width="1.2"><circle cx="100" cy="100" r="80" stroke-dasharray="2 10"/>' +
        '<circle cx="100" cy="100" r="62" stroke="#ffffff" stroke-opacity=".35"/>' +
        '<circle cx="100" cy="100" r="44" stroke="#ffffff" stroke-opacity=".25" stroke-dasharray="1 6"/></g>' +
        '<g fill="#FFCC00">' + stars + '</g></svg>');
      ring = hero.querySelector('.hero-ring');
    }
    if (ring) prepareRing(ring);
    var moveStars = starfield(hero, hero.classList.contains('hero') ? 5200 : 7000);
    if (!FINE_POINTER) return;
    var pending = false, nx = 0, ny = 0;
    hero.addEventListener('pointermove', function (e) {
      var r = hero.getBoundingClientRect();
      nx = (e.clientX - r.left) / r.width - .5; ny = (e.clientY - r.top) / r.height - .5;
      if (pending) return;
      pending = true;
      window.requestAnimationFrame(function () {
        hero.style.setProperty('--mx', nx.toFixed(3)); hero.style.setProperty('--my', ny.toFixed(3));
        if (moveStars) moveStars(nx, ny);
        pending = false;
      });
    });
    hero.addEventListener('pointerleave', function () {
      hero.style.setProperty('--mx', '0'); hero.style.setProperty('--my', '0');
      if (moveStars) moveStars(0, 0);
    });
  }

  /* Linked cards: a soft light follows the cursor and the card tilts very slightly. */
  function initCards() {
    if (!FINE_POINTER) return;
    document.addEventListener('pointermove', function (e) {
      var card = e.target.closest && e.target.closest('a.card');
      if (!card) return;
      var r = card.getBoundingClientRect();
      var x = e.clientX - r.left, y = e.clientY - r.top;
      card.style.setProperty('--x', x + 'px');
      card.style.setProperty('--y', y + 'px');
      if (REDUCED || card.closest('#alternatives')) return;
      card.style.setProperty('--rx', ((.5 - y / r.height) * 5).toFixed(2) + 'deg');
      card.style.setProperty('--ry', ((x / r.width - .5) * 6).toFixed(2) + 'deg');
      card.classList.add('is-tilting');
    }, { passive: true });
    document.addEventListener('pointerout', function (e) {
      var card = e.target.closest && e.target.closest('a.card');
      if (card && !card.contains(e.relatedTarget)) card.classList.remove('is-tilting');
    });
  }

  /*
   * Blocks below the fold get the "reveal" class and fade up when they scroll into view. Content stays
   * visible without JavaScript, in print, with reduced motion and for blocks already on screen at load.
   * The filterable company list is left alone so filtering never makes cards fade.
   */
  var REVEAL = 'main .section-head, main .card, main .dep-step, main .table-wrap, main .callout, main .pull-quote, ' +
    'main .flow-node, main .flow-fan, main .reg-box, main details, main .checklist-group, main .update';
  function initReveal() {
    if (!('IntersectionObserver' in window)) return;
    if (REDUCED) return;

    var fold = window.innerHeight || document.documentElement.clientHeight;
    var items = [];
    document.querySelectorAll(REVEAL).forEach(function (el) {
      if (el.closest('#alternatives, [data-no-reveal]')) return;
      if (el.parentElement && el.parentElement.closest(REVEAL)) return; /* nested: the outer block animates */
      if (el.getBoundingClientRect().top < fold) return;
      items.push(el);
    });
    if (!items.length) return;

    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        observer.unobserve(el);
        el.classList.add('is-visible');
        /* Afterwards drop the classes, so hover effects keep their own quick timing. */
        window.setTimeout(function () {
          el.classList.remove('reveal', 'is-visible');
          el.style.removeProperty('--reveal-delay');
        }, 1700);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });

    /* Jumping to a section (contents, "back to top", any in-page link) scrolls past many blocks at once;
       animating them in after the jump makes the page look as if it shakes. Show them all at once instead. */
    function revealAll() {
      items.forEach(function (el) {
        observer.unobserve(el);
        el.classList.remove('reveal', 'is-visible');
        el.style.removeProperty('--reveal-delay');
      });
      items = [];
    }
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[href^="#"]');
      if (a && items.length) revealAll();
    }, true);
    window.addEventListener('hashchange', function () { if (items.length) revealAll(); });

    items.forEach(function (el) {
      /* Siblings in the same grid appear one after the other. */
      var parent = el.parentElement;
      var index = parent ? Array.prototype.indexOf.call(parent.children, el) : 0;
      if (index > 0) el.style.setProperty('--reveal-delay', Math.min(index, 5) * 0.07 + 's');
      el.classList.add('reveal');
      observer.observe(el);
    });
  }

  /* ---------- "On this page": table of contents beside the content ----------
   * Built from the page's own .toc list (curated, translated labels) or, without one, from the h2 headings.
   * On wide screens (1440px and up) it is an always-open column in the free space to the right of the content, and it follows while scrolling. On smaller screens it is a button at the bottom right that
   * opens the list. The current section is highlighted. Pages with fewer than three sections get none. */
  function initPageToc() {
    var T = S.toc || {};
    var entries = [];
    var heroToc = document.querySelector('ul.toc');
    var title = (heroToc && heroToc.getAttribute('aria-label')) || T.title || 'On this page';
    if (heroToc) {
      heroToc.querySelectorAll('a[href^="#"]').forEach(function (a) {
        var target = document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1)));
        if (target) entries.push({ label: a.textContent.trim(), target: target, id: target.id });
      });
    } else {
      document.querySelectorAll('main h2').forEach(function (h) {
        var section = h.closest('section[id]');
        var anchor = section || (h.id ? h : null);
        if (!anchor || !anchor.id || !h.textContent.trim()) return;
        entries.push({ label: h.textContent.trim(), target: anchor, id: anchor.id });
      });
    }
    // The build marks the pages that get contents (<body data-toc>, same rules as above).
    if (entries.length < 3 || !document.body.hasAttribute('data-toc')) return;

    var box = document.createElement('nav');
    box.className = 'page-toc';
    box.setAttribute('aria-label', title);
    var listId = 'page-toc-list';
    box.innerHTML = '<div class="page-toc-inner">' +
      '<p class="page-toc-heading" aria-hidden="true">' + escapeHtml(title) + '</p>' +
      '<button type="button" class="page-toc-toggle" aria-expanded="false" aria-controls="' + listId + '">' +
      '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><path d="M4 6h16M4 12h16M4 18h10" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>' +
      '<span class="page-toc-title">' + escapeHtml(title) + '</span>' +
      '<span class="page-toc-current"></span></button>' +
      '<ol class="page-toc-list" id="' + listId + '">' +
      entries.map(function (e, i) {
        return '<li><a href="#' + escapeHtml(e.id) + '" data-i="' + i + '">' + escapeHtml(e.label) + '</a></li>';
      }).join('') +
      '<li class="page-toc-top"><a href="#top">' + escapeHtml(T.top || 'Back to top') + ' ↑</a></li></ol></div>';
    var main = document.querySelector('main') || document.body;
    main.insertBefore(box, main.firstChild);

    var toggle = box.querySelector('.page-toc-toggle');
    var list = box.querySelector('.page-toc-list');
    var current = box.querySelector('.page-toc-current');
    var links = list.querySelectorAll('a[data-i]');
    var heroBand = document.querySelector('main .hero, main .page-hero');
    var wideQuery = window.matchMedia('(min-width: 1440px)');
    var hero = heroToc || document.querySelector('main .hero, main .page-hero');

    // The build marks pages with three or more sections (<body data-toc>), so the CSS can reserve the column
    // before the first paint; only those pages get the column on wide screens.
    var marked = document.body.hasAttribute('data-toc');
    function isWide() { return marked && wideQuery.matches; }
    function setOpen(open) {
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      list.hidden = !open;
      box.classList.toggle('is-open', open);
    }
    function applyMode() {
      if (isWide()) {
        list.hidden = false;
        box.classList.remove('is-open');
        // The column starts below the coloured hero; its inner box is sticky (CSS), so the browser keeps it
        // in view while scrolling and stops it at the end of the content.
        var mainTop = main.getBoundingClientRect().top;
        var start = heroBand ? heroBand.getBoundingClientRect().bottom - mainTop + 32 : 32;
        box.style.top = Math.round(start) + 'px';
      } else {
        box.style.top = '';
        setOpen(false);
      }
      onScroll();
    }

    toggle.addEventListener('click', function () { setOpen(list.hidden); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !isWide() && !list.hidden) { setOpen(false); toggle.focus(); }
    });
    document.addEventListener('click', function (e) { if (!isWide() && !box.contains(e.target)) setOpen(false); });
    list.addEventListener('click', function (e) {
      var a = e.target.closest('a');
      if (!a) return;
      if (a.getAttribute('href') === '#top') {
        e.preventDefault();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
      if (!isWide()) setOpen(false);
    });

    function updatePosition() {
      if (isWide()) {
        box.hidden = false;
      } else {
        var show = (hero ? hero.getBoundingClientRect().bottom : 200) < 70;
        if (box.hidden === show) box.hidden = !show;
        if (!show) setOpen(false);
      }
    }
    // The current section: the last one whose top has passed below the sticky header.
    var active = -1;
    function updateActive() {
      var idx = -1;
      for (var i = 0; i < entries.length; i++) {
        if (entries[i].target.getBoundingClientRect().top <= 130) idx = i; else break;
      }
      if (idx === active) return;
      active = idx;
      links.forEach(function (a, i) {
        if (i === idx) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current');
      });
      current.textContent = idx >= 0 ? entries[idx].label : '';
    }
    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () { updatePosition(); updateActive(); ticking = false; });
    }
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', applyMode);
    window.addEventListener('load', applyMode);
    if (wideQuery.addEventListener) wideQuery.addEventListener('change', applyMode); else wideQuery.addListener(applyMode);
    applyMode();
  }

  document.addEventListener('DOMContentLoaded', function () {
    initHeaderShadow();
    initHero();
    initCards();
    initReveal();
    initLanguageSwitch();
    initNav();
    initPrint();
    initExplorer();
    initChecklist();
    initPageToc();
  });
})();
