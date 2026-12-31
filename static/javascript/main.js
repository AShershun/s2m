/* =========================================================================
   S2M — charts (multicolor, theme-aware), rating tabs, scroll-reveal
   Chart.js v2 · jQuery available
   ========================================================================= */
(function () {
  "use strict";

  window.S2M = window.S2M || {};

  /* Палітра впорядкована за відтінком: червоний → жовтий → зелений → синій → пурпуровий.
     Кожна діаграма бере кольори з власним кроком (3 або 7), взаємно простим з 10,
     тому порядок у кожної свій, а сусідні стовпці ніколи не беруть сусідні відтінки. */
  var PAL_LIGHT = ['#d94f4f', '#e8822f', '#dba51c', '#8fae2b', '#3f9e5c',
                   '#1fa39a', '#2a8fc7', '#3a63c4', '#7a56cf', '#c04f9e'];
  var PAL_DARK  = ['#f2706e', '#f59b45', '#f0c543', '#a9c646', '#52c178',
                   '#35c0b5', '#46aade', '#6a8ee6', '#9b7ae8', '#de6cb8'];

  function palette() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? PAL_DARK : PAL_LIGHT;
  }

  function colorOrder(key, n) {
    var h = 0, i;
    for (i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0;
    var step = (h % 2) ? 7 : 3, start = h % 10, out = [];
    for (i = 0; i < n; i++) out.push((start + i * step) % 10);
    return out;
  }

  /* Наукометричні бази завжди беруть свій колір логотипа:
     Google Scholar — м'ятний, Scopus — синій, Web of Science — жовтий. */
  var SRC_VAR = {
    'google scholar': '--logo-2',
    'scopus': '--logo-1',
    'web of science': '--logo-3',
    'publons': '--logo-3'
  };
  var SRC_CLASS = {
    'google scholar': 'src_gs',
    'scopus': 'src_scopus',
    'web of science': 'src_wos',
    'publons': 'src_wos'
  };

  function sourceVars(labels) {
    if (!labels.length) return null;
    var out = [], v, i;
    for (i = 0; i < labels.length; i++) {
      v = SRC_VAR[String(labels[i]).trim().toLowerCase()];
      if (!v) return null;
      out.push(v);
    }
    return out;
  }

  function paintDots(box, cols) {
    if (!box) return;
    Array.prototype.forEach.call(box.querySelectorAll('.rating_scientist_top_list_link'), function (link, i) {
      link.style.setProperty('--dot', cols[i % cols.length]);
    });
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function parseJSONAttr(el, name) {
    var raw = el.getAttribute(name);
    if (!raw) return null;
    try { return JSON.parse(raw); } catch (e) { return null; }
  }

  var charts = [];
  var chartByCanvas = {};

  function buildChart(canvas) {
    // старі шаблони будують графік своїм скриптом і не мають data-labels
    if (!canvas.getAttribute('data-labels')) return;
    var ctx = canvas.getContext('2d');
    var labels = parseJSONAttr(canvas, 'data-labels') || [];
    var values = parseJSONAttr(canvas, 'data-values') || [];
    var colors = parseJSONAttr(canvas, 'data-colors');
    var step = parseFloat(canvas.getAttribute('data-step')) || undefined;
    var showX = canvas.getAttribute('data-xaxis') === 'true';

    // numeric values; empty -> null (skips the bar)
    var data = values.map(function (v) {
      if (v === null || v === undefined || v === '') return null;
      var n = parseFloat(v); return isNaN(n) ? null : n;
    });

    var order = colorOrder(canvas.id || 'chart', data.length);
    var pal = palette();
    var srcVars = sourceVars(labels);
    var bg = colors && colors.length ? colors
           : srcVars ? srcVars.map(cssVar)
           : order.map(function (k) { return pal[k]; });
    var box = canvas.closest ? canvas.closest('.rating_scientist_container, .rating_scientist_container_h') : null;

    var chart = new Chart(ctx, {
      type: 'bar',
      data: { labels: labels, datasets: [{ data: data, backgroundColor: bg, borderWidth: 0, maxBarThickness: 54 }] },
      options: {
        animation: { duration: 500 },
        responsive: true,
        maintainAspectRatio: false,
        legend: { display: false },
        tooltips: {
          backgroundColor: '#13212f', titleFontFamily: 'IBM Plex Sans',
          bodyFontFamily: 'IBM Plex Mono', cornerRadius: 8, displayColors: false
        },
        scales: {
          xAxes: [{
            display: showX,
            gridLines: { display: false, drawBorder: false },
            ticks: { fontColor: cssVar('--axis'), fontFamily: 'IBM Plex Sans' }
          }],
          yAxes: [{
            ticks: { beginAtZero: true, stepSize: step, fontColor: cssVar('--axis'), fontFamily: 'IBM Plex Mono' },
            gridLines: { color: cssVar('--grid'), zeroLineColor: cssVar('--grid'), drawBorder: false }
          }]
        }
      }
    });
    chart.s2mOrder = (colors && colors.length) || srcVars ? null : order;
    chart.s2mSrc = srcVars;
    chart.s2mBox = box;
    paintDots(box, bg);
    charts.push(chart);
    if (canvas.id) chartByCanvas[canvas.id] = chart;
  }

  // resize the chart inside a just-shown container (built while display:none)
  function resizeIn(container) {
    if (!container) return;
    var cv = container.querySelector('canvas.rating_chart');
    if (cv && chartByCanvas[cv.id]) {
      try { chartByCanvas[cv.id].resize(); chartByCanvas[cv.id].update(); } catch (e) {}
    }
  }

  // build every chart on the page
  Array.prototype.forEach.call(document.querySelectorAll('canvas.rating_chart'), buildChart);

  // re-theme charts on light/dark switch (called from theme.js)
  window.S2M.recolorCharts = function () {
    var axis = cssVar('--axis'), grid = cssVar('--grid'), pal = palette();
    charts.forEach(function (ch) {
      if (ch.s2mSrc) {
        ch.data.datasets[0].backgroundColor = ch.s2mSrc.map(cssVar);
      } else if (ch.s2mOrder) {
        var cols = ch.s2mOrder.map(function (k) { return pal[k]; });
        ch.data.datasets[0].backgroundColor = cols;
        paintDots(ch.s2mBox, cols);
      }
      var y = ch.options.scales.yAxes[0], x = ch.options.scales.xAxes[0];
      y.ticks.fontColor = axis; y.gridLines.color = grid; y.gridLines.zeroLineColor = grid;
      if (x) x.ticks.fontColor = axis;
      ch.update(0);   // 0 = без анімації
    });
  };

  // ---------- rating tab switching (jQuery) ----------
  if (window.jQuery) {
    var $ = window.jQuery;

    $('.rating_scientist_nav_list_link').on('click', function (e) {
      e.preventDefault();
      var way = $(this).attr('href');
      $('.rating_scientist_container.active').removeClass('active');
      $(way).addClass('active');
      resizeIn(document.querySelector(way));
    });
    $('.rating_scientist_nav_list_item').on('click', function (e) {
      e.preventDefault();
      $('.rating_scientist_nav_list_item.active').removeClass('active');
      $(this).addClass('active');
    });

    $('.rating_scientist_nav_list_link_h').on('click', function (e) {
      e.preventDefault();
      var way = $(this).attr('href');
      $('.rating_scientist_container_h.active').removeClass('active');
      $(way).addClass('active');
      resizeIn(document.querySelector(way));
    });
    $('.rating_scientist_nav_list_item_h').on('click', function (e) {
      e.preventDefault();
      $('.rating_scientist_nav_list_item_h.active').removeClass('active');
      $(this).addClass('active');
    });
  }

  // ---------- active nav link (highlight current page) ----------
  (function () {
    var path = location.pathname.replace(/\/+$/, '') || '/';
    Array.prototype.forEach.call(document.querySelectorAll('.nav-link'), function (a) {
      var href = (a.getAttribute('href') || '').replace(/\/+$/, '') || '/';
      if (href === '/' ? path === '/' : (path === href || path.indexOf(href + '/') === 0)) {
        a.classList.add('active');
      }
    });
  })();

  // порожній перелік спеціальностей чи ключових слів підписуємо «Немає»
  Array.prototype.forEach.call(document.querySelectorAll('.chip_list'), function (box) {
    if (!box.children.length) {
      var s = document.createElement('span');
      s.className = 'metric_none';
      s.textContent = 'Немає';
      box.appendChild(s);
    }
  });

  // ---------- картки пошуку: підсвітка по черзі трьома кольорами логотипа ----------
  // чергування кольорів тепер ставить шаблон через {% cycle %}, JS лише
  // підстраховує сторінки, що віддані без цих класів
  Array.prototype.forEach.call(document.querySelectorAll('.profile_card'), function (card, i) {
    if (card.className.indexOf('accent_') >= 0) return;
    if (i % 3 === 1) card.classList.add('accent_2');
    else if (i % 3 === 2) card.classList.add('accent_3');
  });

  // ---------- бігунок під активною вкладкою діаграм ----------
  Array.prototype.forEach.call(
    document.querySelectorAll('.rating_scientist_nav_list'), function (list) {
      var thumb = document.createElement('span');
      thumb.className = 'rating_nav_thumb';
      list.insertBefore(thumb, list.firstChild);

      function move() {
        var item = list.querySelector('.active');
        if (!item || !item.offsetWidth) { thumb.style.opacity = '0'; return; }
        thumb.style.opacity = '1';
        thumb.style.width = item.offsetWidth + 'px';
        thumb.style.transform = 'translateX(' + item.offsetLeft + 'px)';
        // бігунок бере колір тієї бази, вкладку якої обрано
        var cls = SRC_CLASS[item.textContent.trim().toLowerCase()];
        thumb.classList.remove('src_scopus', 'src_wos', 'src_gs');
        if (cls) thumb.classList.add(cls);
      }

      list.addEventListener('click', function () { setTimeout(move, 0); });
      window.addEventListener('resize', move);
      window.addEventListener('load', move);
      if (document.fonts && document.fonts.ready) { document.fonts.ready.then(move); }
      move();
    });

  // ---------- власний випадаючий список замість системного ----------
  function enhanceSelect(sel) {
    if (sel.dataset.s2mDone || sel.multiple || sel.size > 1) return;
    sel.dataset.s2mDone = '1';

    var wrap = document.createElement('div');
    wrap.className = 's2m_select';
    wrap.setAttribute('data-open', 'false');

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 's2m_select_btn';
    btn.setAttribute('aria-haspopup', 'listbox');
    btn.setAttribute('aria-expanded', 'false');
    var val = document.createElement('span');
    val.className = 's2m_select_val';
    btn.appendChild(val);
    btn.insertAdjacentHTML('beforeend',
      '<svg class="s2m_select_chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>');

    var menu = document.createElement('div');
    menu.className = 's2m_select_menu';
    menu.setAttribute('role', 'listbox');

    var opts = Array.prototype.slice.call(sel.options);
    opts.forEach(function (o, i) {
      var row = document.createElement('div');
      row.className = 's2m_select_opt';
      row.setAttribute('role', 'option');
      row.dataset.i = i;
      row.textContent = (o.textContent || '').trim();
      menu.appendChild(row);
    });

    sel.parentNode.insertBefore(wrap, sel);
    wrap.appendChild(btn);
    wrap.appendChild(menu);
    wrap.appendChild(sel);
    sel.classList.add('s2m_select_native');
    sel.setAttribute('tabindex', '-1');

    var rows = Array.prototype.slice.call(menu.children);
    var active = sel.selectedIndex < 0 ? 0 : sel.selectedIndex;

    function sync() {
      val.textContent = (sel.options[sel.selectedIndex] || {}).textContent.trim();
      rows.forEach(function (r, i) {
        r.classList.toggle('is_selected', i === sel.selectedIndex);
        r.setAttribute('aria-selected', i === sel.selectedIndex ? 'true' : 'false');
      });
    }
    function markActive(i) {
      active = Math.max(0, Math.min(rows.length - 1, i));
      rows.forEach(function (r, k) { r.classList.toggle('is_active', k === active); });
      // прокручувати лише коли меню справді не вміщається, інакше смикається сторінка
      if (menu.scrollHeight > menu.clientHeight + 1) rows[active].scrollIntoView({ block: 'nearest' });
    }
    // меню ширше за кнопку; якщо воно вилазить за правий край, притискаємо праворуч.
    // перевіряємо і в закритому стані, інакше сторінка отримує горизонтальну прокрутку
    function place() {
      menu.classList.remove('to_right');
      if (menu.getBoundingClientRect().right > document.documentElement.clientWidth - 6) {
        menu.classList.add('to_right');
      }
    }
    function open() {
      wrap.setAttribute('data-open', 'true');
      btn.setAttribute('aria-expanded', 'true');
      place();
      markActive(sel.selectedIndex < 0 ? 0 : sel.selectedIndex);
    }
    function close() {
      wrap.setAttribute('data-open', 'false');
      btn.setAttribute('aria-expanded', 'false');
    }
    function isOpen() { return wrap.getAttribute('data-open') === 'true'; }
    function pick(i) {
      sel.selectedIndex = i;
      sync();
      close();
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    }

    btn.addEventListener('click', function (e) { e.stopPropagation(); isOpen() ? close() : open(); });
    rows.forEach(function (r, i) {
      r.addEventListener('click', function (e) { e.stopPropagation(); pick(i); });
      r.addEventListener('mouseenter', function () { markActive(i); });
    });
    btn.addEventListener('keydown', function (e) {
      var k = e.key;
      if (k === 'ArrowDown' || k === 'ArrowUp') {
        e.preventDefault();
        if (!isOpen()) { open(); return; }
        markActive(active + (k === 'ArrowDown' ? 1 : -1));
      } else if (k === 'Enter' || k === ' ') {
        e.preventDefault();
        isOpen() ? pick(active) : open();
      } else if (k === 'Escape' && isOpen()) {
        e.preventDefault(); close();
      } else if (k === 'Tab' && isOpen()) {
        close();
      }
    });
    document.addEventListener('click', function (e) { if (isOpen() && !wrap.contains(e.target)) close(); });
    window.addEventListener('resize', place);
    sel.addEventListener('change', sync);
    sync();
    place();
  }
  Array.prototype.forEach.call(
    document.querySelectorAll('select:not([data-native])'), enhanceSelect);

  // ---------- кнопка «вгору» ----------
  var toTop = document.getElementById('toTop');
  if (toTop) {
    var toggleTop = function () { toTop.classList.toggle('show', window.pageYOffset > 400); };
    toggleTop();
    window.addEventListener('scroll', toggleTop, { passive: true });
    toTop.addEventListener('click', function () {
      try { window.scrollTo({ top: 0, behavior: 'smooth' }); }
      catch (e) { window.scrollTo(0, 0); }
    });
  }

  // ---------- scroll reveal ----------
  var revealSel = '.job_panel,.job_history,.profile_card,.rating_panel,.about_us_block,.information_card,' +
    '.profile_header,.profile_card_block,.profile_publication_info,' +
    '.profile_scientific_info_indicators_list,.profile_scientific_info_chart_block,' +
    '.report_information_block,.report_example,.information_video_information,.form_login';
  var targets = document.querySelectorAll(revealSel);
  if ('IntersectionObserver' in window && targets.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
      // Запускаємо ще до того, як блок доїде до краю екрана: інакше
      // при швидкому гортанні видно порожнє місце. threshold 0 -
      // досить найпершого пікселя, чекати на 8% висоти ні до чого.
    }, { threshold: 0, rootMargin: '0px 0px 140px 0px' });
    Array.prototype.forEach.call(targets, function (el, i) {
      el.classList.add('reveal');
      el.style.transitionDelay = (Math.min(i, 6) * 28) + 'ms';
      io.observe(el);
    });
  }
})();

/* Закриття плашок повідомлень.
   Клас .flash.hide у стилях уже був, а обробника до нього так і не написали -
   через це хрестик нічого не робив. Слухаємо клік на документі, а не на самій
   кнопці: тоді це працює і для плашок, які з'являються після завантаження. */
(function () {
  document.addEventListener('click', function (e) {
    var btn = e.target && e.target.closest ? e.target.closest('.flash_close') : null;
    if (!btn) { return; }
    var flash = btn.closest('.flash');
    if (!flash) { return; }
    var list = flash.parentElement;
    flash.classList.add('hide');
    window.setTimeout(function () {
      flash.remove();
      // порожній список лишав би по собі відступ під заголовком
      if (list && list.classList.contains('flash_list') && !list.querySelector('.flash')) {
        list.remove();
      }
    }, 300);
  });
})();
