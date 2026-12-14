/* global Plotly */
(function () {
  'use strict';

  var DATA = window.DASHBOARD_DATA;
  var banner = document.getElementById('error-banner');

  function showFatal(message) {
    if (!banner) return;
    banner.hidden = false;
    banner.textContent = message;
  }

  if (!DATA) {
    showFatal('Data dashboard tidak ditemukan. Jalankan scripts/build_data.py lalu muat ulang halaman.');
    return;
  }
  if (!window.Plotly) {
    showFatal('Plotly tidak termuat. Pastikan web/assets/vendor/plotly.min.js tersedia.');
    return;
  }

  try {
    init(DATA);
  } catch (error) {
    console.error('Dashboard gagal dimulai:', error);
    showFatal('Terjadi kesalahan saat menyiapkan dashboard: ' + (error && error.message ? error.message : error));
  }

  function init(DATA) {
    var I18N = window.DASHBOARD_I18N || { id: {}, en: {} };
    var LANG = detectLanguage();
    var T = I18N[LANG] || I18N.id || {};
    var MONTHS_SHORT = LANG === 'id'
      ? ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
      : ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var MONTHS_LONG = LANG === 'id'
      ? ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
      : ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    var PLOT_CONFIG = {
      responsive: true,
      displaylogo: false,
      displayModeBar: false,
      doubleClick: 'reset',
      modeBarButtonsToRemove: ['lasso2d', 'select2d']
    };
    var FONT_BODY = '"Segoe UI", "Aptos", "Helvetica Neue", Arial, sans-serif';
    var FONT_DISPLAY = 'Georgia, "Times New Roman", serif';
    var C = {
      ink: '#125D72',
      ink2: '#24596A',
      muted: '#4D7682',
      grid: '#E3F0F3',
      rule: '#D9D9D9',
      paper: '#FFFFFF',
      accent: '#14A2BA',
      accent2: '#0B6E83',
      rust: '#7A6D00',
      gold: '#A69600',
      navy: '#0E4A5B',
      yellow: '#EFE62F',
      pale: '#E7F6F9',
      grey: '#D9D9D9'
    };
    var SOURCE_ORDER = ['PLTU', 'PLTP', 'PLTA', 'PLTGU', 'PLTS'];
    var SOURCE_COLORS = {
      PLTU: '#125D72',
      PLTP: '#14A2BA',
      PLTA: '#7CC7D4',
      PLTGU: '#D9D9D9',
      PLTS: '#EFE62F'
    };
    var H = DATA.headline;
    var META = DATA.meta;
    var NERCA = DATA.nerca;
    var KIT = DATA.dispatch.kit;
    var LOGSHEET = DATA.dispatch.logsheet;
    var IBT = DATA.ibt;
    var IBT_YEAR = parseStamp(IBT.start).y;
    var IBT_DAYS = Math.round(IBT.slots / 48);
    var SLOTS_PER_DAY = 48;
    var UNIT_CAPACITY = IBT.capacity_mw;
    var ALL_BRANCH = '__ALL__';
    var ALL_UNIT = 'ALL';

    /* --------------------------------------------------------------------
       Format and text helpers
       -------------------------------------------------------------------- */

    function detectLanguage() {
      try {
        var query = new URLSearchParams(window.location.search).get('lang');
        if (query === 'id' || query === 'en') return query;
        var saved = window.localStorage.getItem('dashboard-lang');
        if (saved === 'id' || saved === 'en') return saved;
      } catch (error) { /* URL/localStorage tidak tersedia */ }
      return 'id';
    }

    function t(key) {
      if (T && T[key] !== undefined) return T[key];
      if (I18N.id && I18N.id[key] !== undefined) return I18N.id[key];
      console.warn('Missing translation key:', key);
      return key;
    }

    function tf(key, vars) {
      return t(key).replace(/\{(\w+)\}/g, function (match, name) {
        return vars && vars[name] !== undefined ? vars[name] : match;
      });
    }

    function applyStaticLanguage() {
      document.documentElement.lang = LANG;
      document.title = t('meta.title');
      var description = document.querySelector('meta[name="description"]');
      if (description) description.setAttribute('content', t('meta.description'));
      Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (el) {
        el.textContent = t(el.getAttribute('data-i18n'));
      });
      Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-html]'), function (el) {
        el.innerHTML = t(el.getAttribute('data-i18n-html'));
      });
      Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-aria]'), function (el) {
        el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria')));
      });
    }

    function pad2(n) {
      return String(n).padStart(2, '0');
    }

    function parseStamp(value) {
      var match = String(value).match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/);
      if (!match) return null;
      return {
        y: Number(match[1]),
        m: Number(match[2]),
        d: Number(match[3]),
        hh: Number(match[4] || 0),
        mm: Number(match[5] || 0)
      };
    }

    function dateLabel(value, options) {
      options = options || {};
      var p = parseStamp(value);
      if (!p) return String(value);
      var month = options.long ? MONTHS_LONG[p.m - 1] : MONTHS_SHORT[p.m - 1];
      var text = p.d + ' ' + month;
      if (options.year !== false) text += ' ' + p.y;
      if (options.withTime) text += ', ' + pad2(p.hh) + '.' + pad2(p.mm);
      return text;
    }

    var fmtCache = {};
    function fmt(value, digits) {
      if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
      digits = digits === undefined ? 1 : digits;
      var key = LANG + ':d' + digits;
      if (!fmtCache[key]) {
        fmtCache[key] = new Intl.NumberFormat(LANG === 'id' ? 'id-ID' : 'en-US', {
          minimumFractionDigits: digits,
          maximumFractionDigits: digits
        });
      }
      return fmtCache[key].format(Number(value));
    }

    function minus(text) {
      return String(text).replace('-', '−');
    }

    var ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    function esc(value) {
      return String(value).replace(/[&<>"']/g, function (char) { return ESCAPES[char]; });
    }

    function titleCase(value) {
      return String(value).toLowerCase().replace(/\b[a-z]/g, function (char) { return char.toUpperCase(); });
    }

    function rgba(hex, alpha) {
      var h = hex.replace('#', '');
      return 'rgba(' + parseInt(h.slice(0, 2), 16) + ', ' + parseInt(h.slice(2, 4), 16) + ', ' + parseInt(h.slice(4, 6), 16) + ', ' + alpha + ')';
    }

    function setText(id, text) {
      var el = document.getElementById(id);
      if (el) el.textContent = text;
    }

    function formatGenerated(iso) {
      var date = new Date(iso);
      if (Number.isNaN(date.getTime())) return t('meta.justNow');
      try {
        return new Intl.DateTimeFormat(LANG === 'id' ? 'id-ID' : 'en-GB', {
          timeZone: 'Asia/Jakarta',
          day: 'numeric', month: 'short', year: 'numeric',
          hour: '2-digit', minute: '2-digit'
        }).format(date) + ' WIB';
      } catch (error) {
        return date.toLocaleString(LANG === 'id' ? 'id-ID' : 'en-GB');
      }
    }

    function slotLabel(slot) {
      return pad2(Math.floor(slot / 2)) + '.' + (slot % 2 ? '30' : '00');
    }

    function dateFromDayIndex(dayIndex) {
      return new Date(Date.UTC(IBT_YEAR, 0, 1 + dayIndex));
    }

    function isoFromDayIndex(dayIndex) {
      var d = dateFromDayIndex(dayIndex);
      return d.getUTCFullYear() + '-' + pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate());
    }

    function dayIndexFromDateInput(value) {
      var p = parseStamp(value);
      if (!p) return null;
      var diff = Math.round((Date.UTC(p.y, p.m - 1, p.d) - Date.UTC(IBT_YEAR, 0, 1)) / 86400000);
      return diff >= 0 && diff < IBT_DAYS ? diff : null;
    }

    function slotDateTimeLabel(index) {
      var day = Math.floor(index / SLOTS_PER_DAY);
      var slot = index % SLOTS_PER_DAY;
      return dateLabel(isoFromDayIndex(day)) + ', ' + slotLabel(slot);
    }

    function baseLayout() {
      return {
        font: { family: FONT_BODY, size: 11.5, color: C.ink },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        margin: { l: 54, r: 18, t: 12, b: 42 },
        showlegend: false,
        hovermode: 'closest',
        hoverlabel: {
          bgcolor: C.ink,
          bordercolor: C.ink,
          font: { color: '#E7F6F9', family: FONT_BODY, size: 11 }
        },
        xaxis: {
          gridcolor: C.grid,
          zeroline: false,
          linecolor: '#B8CCD3',
          tickfont: { size: 10 },
          automargin: true,
          ticks: 'outside',
          tickcolor: '#B8CCD3'
        },
        yaxis: {
          gridcolor: C.grid,
          zeroline: false,
          linecolor: '#B8CCD3',
          tickfont: { size: 10 },
          automargin: true
        }
      };
    }

    function plotInto(el, traces, layout) {
      var empty = el.querySelector('.chart-empty');
      if (empty) el.innerHTML = '';
      return window.Plotly.react(el, traces, layout, PLOT_CONFIG);
    }

    function showEmpty(el, message) {
      try { window.Plotly.purge(el); } catch (error) { /* belum pernah digambar */ }
      el.innerHTML = '<div class="chart-empty">' + esc(message) + '</div>';
    }

    function metricMarkup(items) {
      return items.map(function (item) {
        var unit = item.unit ? '<span class="metric-unit">' + esc(item.unit) + '</span>' : '';
        var note = item.note ? '<p class="metric-note">' + esc(item.note) + '</p>' : '';
        return '<div class="metric">' +
          '<p class="metric-label">' + esc(item.label) + '</p>' +
          '<p class="metric-value' + (item.warning ? ' is-warning' : '') + '">' + esc(item.value) + unit + '</p>' +
          note +
          '</div>';
      }).join('');
    }

    function renderMetrics(el, items) {
      el.innerHTML = metricMarkup(items);
    }

    function monthStartsFromDates(dates) {
      return dates.filter(function (d) { return d.slice(8) === '01'; });
    }

    function applyMonthTicks(layout, dates) {
      layout.xaxis = Object.assign({}, layout.xaxis, {
        type: 'date',
        tickmode: 'array',
        tickvals: monthStartsFromDates(dates),
        ticktext: MONTHS_SHORT,
        tickangle: 0
      });
      return layout;
    }

    function peakIndex(values, start, end) {
      var best = -Infinity;
      var index = start;
      for (var i = start; i <= end; i++) {
        if (values[i] > best) {
          best = values[i];
          index = i;
        }
      }
      return index;
    }

    function sumRange(values, start, end) {
      var total = 0;
      for (var i = start; i <= end; i++) total += values[i];
      return total;
    }

    /* --------------------------------------------------------------------
       Initial page fills
       -------------------------------------------------------------------- */

    function fillHeadline() {
      setText('kpi-nerca-peak', fmt(H.nerca_peak_mw, 0));
      setText('kpi-nerca-peak-date', dateLabel(H.nerca_peak_date, { long: true }));
      setText('kpi-rm-min', fmt(H.rm_min_pct, 1));
      setText('kpi-rm-date', dateLabel(H.rm_min_date, { long: true }));
      setText('kpi-ibt-peak', fmt(H.ibt_peak_mw, 0));

      var peakShare = H.ibt_peak_mw / H.ibt_capacity_at_peak_mw * 100;
      setText('kpi-ibt-peak-date', tf('kpi.ibtFoot', {
        date: dateLabel(H.ibt_peak_at, { long: true, withTime: true }),
        share: fmt(peakShare, 1)
      }));
      setText('kpi-op-days', fmt(H.op_below15_days, 0));
      setText('kpi-op-foot', tf('kpi.opFoot', {
        min: fmt(H.op_ratio_min_pct, 1),
        date: dateLabel(H.op_ratio_min_date, { long: true })
      }));

      setText('hero-updated', tf('meta.heroUpdated', { ts: formatGenerated(META.generated_at) }));
      setText('generated-at', tf('meta.generatedAt', { ts: formatGenerated(META.generated_at) }));
      setText('additions-total', fmt(NERCA.summary.additions_total_mw, 1) + ' MW');
      setText('additions-count', tf('kpi.additionsCount', { count: fmt(NERCA.summary.additions_count, 0) }));
    }

    function fillQualityTable() {
      var body = document.getElementById('quality-body');
      var rows = (T.quality && T.quality.length) ? T.quality : DATA.quality;
      body.innerHTML = rows.map(function (row) {
        return '<tr>' +
          '<td>' + esc(row.dataset) + '</td>' +
          '<td class="q-issue">' + esc(row.issue) + '</td>' +
          '<td class="q-amount">' + esc(row.amount) + '</td>' +
          '<td>' + esc(row.handling) + '</td>' +
          '</tr>';
      }).join('');
    }

    function fillAdditions() {
      var list = document.getElementById('additions-list');
      list.innerHTML = NERCA.additions.map(function (item) {
        var digits = Number.isInteger(item.mw) ? 0 : 1;
        return '<article class="addition">' +
          '<p class="addition-date">' + esc(dateLabel(item.date, { long: true })) + '</p>' +
          '<p class="addition-mw">+' + esc(fmt(item.mw, digits)) + ' MW</p>' +
          '<p class="addition-label">' + esc(item.label) + '</p>' +
          '</article>';
      }).join('');
    }

    /* --------------------------------------------------------------------
       01 — Neraca daya harian
       -------------------------------------------------------------------- */

    function initNerca() {
      var loadEl = document.getElementById('chart-nerca-load');
      var reserveEl = document.getElementById('chart-nerca-reserve');
      var monthlyEl = document.getElementById('chart-nerca-monthly');
      var reserveCaption = document.getElementById('reserve-caption');

      var traces = [
        {
          type: 'scatter', mode: 'lines', x: NERCA.dates, y: NERCA.peak_load, name: t('nerca.series.peak'),
          line: { color: C.ink, width: 1.7 },
          hovertemplate: t('nerca.hover.peak')
        },
        {
          type: 'scatter', mode: 'lines', x: NERCA.dates, y: NERCA.available, name: t('nerca.series.available'),
          line: { color: C.accent, width: 1.4 },
          fill: 'tonexty', fillcolor: rgba(C.accent, 0.13),
          hovertemplate: t('nerca.hover.available')
        },
        {
          type: 'scatter', mode: 'lines', x: NERCA.dates, y: NERCA.operating_reserve, name: t('nerca.series.reserve'),
          line: { color: C.gold, width: 1.3, dash: 'dot' },
          hovertemplate: t('nerca.hover.reserve')
        }
      ];
      var loadLayout = baseLayout();
      loadLayout.height = 420;
      loadLayout.margin = { l: 58, r: 20, t: 34, b: 86 };
      loadLayout.hovermode = 'x unified';
      loadLayout.legend = {
        orientation: 'h', x: 0, y: -0.2, yanchor: 'top',
        font: { size: 10 }, bgcolor: 'rgba(0,0,0,0)'
      };
      loadLayout.yaxis = Object.assign({}, loadLayout.yaxis, {
        title: { text: 'MW', font: { size: 10 } },
        rangemode: 'tozero',
        tickformat: ',.0f'
      });
      loadLayout.showlegend = true;
      applyMonthTicks(loadLayout, NERCA.dates);
      loadLayout.annotations = [{
        x: H.nerca_peak_date, y: H.nerca_peak_mw,
        text: tf('nerca.annotation.peak', {
          mw: fmt(H.nerca_peak_mw, 0),
          date: dateLabel(H.nerca_peak_date, { long: true })
        }),
        showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: C.ink, ax: 0, ay: -38,
        bgcolor: C.paper, bordercolor: C.rule, borderwidth: 1,
        font: { size: 10, color: C.ink }
      }];
      plotInto(loadEl, traces, loadLayout);

      var reserveMetric = 'operating';

      function renderReserve() {
        var operating = reserveMetric === 'operating';
        var values = operating ? NERCA.operating_ratio_pct : NERCA.reserve_margin_pct;
        var color = operating ? C.ink : C.accent;
        var minVal = Math.min.apply(null, values);
        var minIdx = values.indexOf(minVal);
        var maxVal = Math.max.apply(null, values);
        var minDate = NERCA.dates[minIdx];

        var line = {
          type: 'scatter', mode: 'lines', x: NERCA.dates, y: values,
          name: operating ? t('nerca.reserve.operating') : t('nerca.reserve.accounting'),
          line: { color: color, width: 1.8 },
          hovertemplate: '%{x|%d %b %Y}<br><b>%{y:.2f}%</b><extra></extra>'
        };
        var layout = baseLayout();
        layout.height = 330;
        layout.margin = { l: 48, r: 16, t: 20, b: 38 };
        layout.hovermode = 'x unified';
        layout.yaxis = Object.assign({}, layout.yaxis, {
          title: { text: '%', font: { size: 10 } },
          range: [0, Math.ceil((Math.max(maxVal, 15) + 5) / 5) * 5]
        });
        applyMonthTicks(layout, NERCA.dates);
        layout.shapes = [
          {
            type: 'rect', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: 0, y1: 15,
            fillcolor: rgba(C.yellow, 0.24), line: { width: 0 }, layer: 'below'
          },
          {
            type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: 15, y1: 15,
            line: { color: C.ink, width: 1, dash: 'dash' }
          }
        ];
        layout.annotations = [
          {
            xref: 'paper', x: 0.995, y: 15, xanchor: 'right', yanchor: 'bottom',
            text: t('nerca.reference15'), showarrow: false, font: { size: 9, color: C.ink }
          },
          {
            x: minDate, y: minVal,
            text: fmt(minVal, 1) + '% · ' + dateLabel(minDate),
            showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: C.ink, ax: 0, ay: -30,
            bgcolor: C.paper, bordercolor: C.rule, borderwidth: 1,
            font: { size: 9.5, color: C.ink }
          }
        ];
        plotInto(reserveEl, [line], layout);

        if (operating) {
          reserveCaption.innerHTML = tf('nerca.caption.operating', {
            min: fmt(H.op_ratio_min_pct, 1),
            date: dateLabel(H.op_ratio_min_date),
            days: fmt(H.op_below15_days, 0),
            days10: fmt(H.op_below10_days, 0)
          });
        } else {
          reserveCaption.innerHTML = tf('nerca.caption.accounting', {
            min: fmt(H.rm_min_pct, 1),
            date: dateLabel(H.rm_min_date)
          });
        }
      }

      document.getElementById('reserve-switch').addEventListener('click', function (event) {
        var button = event.target.closest('button[data-value]');
        if (!button) return;
        reserveMetric = button.dataset.value;
        Array.prototype.forEach.call(this.querySelectorAll('button[data-value]'), function (item) {
          item.setAttribute('aria-pressed', item === button ? 'true' : 'false');
        });
        renderReserve();
      });
      renderReserve();

      var monthly = NERCA.monthly;
      var labels = monthly.map(function (m) { return MONTHS_SHORT[Number(m.month.slice(5, 7)) - 1]; });
      var monthlyTraces = [
        {
          type: 'bar', name: t('nerca.monthly.series.avg'), x: labels, y: monthly.map(function (m) { return m.avg_peak; }),
          marker: { color: rgba(C.accent, 0.52), line: { width: 0 } },
          hovertemplate: t('nerca.monthly.hover.avg')
        },
        {
          type: 'scatter', mode: 'lines+markers', name: t('nerca.monthly.series.max'), x: labels,
          y: monthly.map(function (m) { return m.max_peak; }),
          line: { color: C.ink, width: 2 }, marker: { size: 5, color: C.ink },
          hovertemplate: t('nerca.monthly.hover.max')
        }
      ];
      var monthlyLayout = baseLayout();
      monthlyLayout.height = 330;
      monthlyLayout.margin = { l: 54, r: 18, t: 12, b: 38 };
      monthlyLayout.hovermode = 'x unified';
      monthlyLayout.xaxis = Object.assign({}, monthlyLayout.xaxis, {
        type: 'category', categoryorder: 'array', categoryarray: labels, showgrid: false
      });
      monthlyLayout.yaxis = Object.assign({}, monthlyLayout.yaxis, {
        title: { text: 'MW', font: { size: 10 } },
        rangemode: 'tozero',
        tickformat: ',.0f'
      });
      plotInto(monthlyEl, monthlyTraces, monthlyLayout);
    }

    /* --------------------------------------------------------------------
       02 — Dispatch intraday
       -------------------------------------------------------------------- */

    function initDispatch() {
      var els = {
        source: document.getElementById('dispatch-source'),
        title: document.getElementById('dispatch-title'),
        subtitle: document.getElementById('dispatch-subtitle'),
        dateField: document.getElementById('dispatch-date-field'),
        date: document.getElementById('dispatch-date'),
        start: document.getElementById('dispatch-start'),
        end: document.getElementById('dispatch-end'),
        chart: document.getElementById('chart-dispatch'),
        metrics: document.getElementById('dispatch-metrics'),
        slotTitle: document.getElementById('slot-title'),
        slotList: document.getElementById('slot-list'),
        legend: document.getElementById('source-legend'),
        caption: document.getElementById('dispatch-caption')
      };

      var kitPeakIndex = 0;
      var bestPeak = -Infinity;
      KIT.days.forEach(function (day, index) {
        var value = Math.max.apply(null, day.series.BP);
        if (value > bestPeak) {
          bestPeak = value;
          kitPeakIndex = index;
        }
      });

      var state = {
        source: 'logsheet',
        dayIndex: kitPeakIndex,
        start: 0,
        end: 47,
        selectedSlot: null,
        toggles: { BP: true, IBT: true, TRANSFER: false, DMP: true, RM: true }
      };
      var activeFrame = null;

      els.date.innerHTML = KIT.days.map(function (day, index) {
        return '<option value="' + index + '">' + esc(dateLabel(day.date, { long: true })) + '</option>';
      }).join('');
      els.date.value = String(kitPeakIndex);

      els.legend.innerHTML = SOURCE_ORDER.map(function (name) {
        return '<li><span class="swatch" style="background:' + SOURCE_COLORS[name] + '"></span>' + name + '</li>';
      }).join('');

      function currentFrame() {
        if (state.source === 'logsheet') {
          return {
            title: 'Logsheet Nerda Recap',
            subtitle: t('dispatch.logsheet.subtitle'),
            slots: LOGSHEET.slots,
            series: LOGSHEET.series,
            caption: t('dispatch.logsheet.caption')
          };
        }
        var day = KIT.days[state.dayIndex];
        return {
          title: tf('dispatch.kit.title', { date: dateLabel(day.date, { long: true }) }),
          subtitle: t('dispatch.kit.subtitle'),
          slots: day.slots,
          series: day.series,
          caption: t('dispatch.kit.caption')
        };
      }

      function fillSlotOptions(frame) {
        var options = frame.slots.map(function (label, index) {
          return '<option value="' + index + '">' + esc(label) + '</option>';
        }).join('');
        els.start.innerHTML = options;
        els.end.innerHTML = options;
        els.start.value = String(state.start);
        els.end.value = String(state.end);
      }

      function updateSlotCard(frame, index) {
        var s = frame.series;
        var rm = s.RM_PCT[index];
        var rows = [
          ['BP', fmt(s.BP[index], 1) + ' MW', false],
          ['IBT', fmt(s.IBT[index], 1) + ' MW', false],
          ['TRANSFER', fmt(s.TRANSFER[index], 1) + ' MW', false],
          ['KIT', fmt(s.KIT[index], 1) + ' MW', false],
          ['Total DMP', fmt(s.DMP[index], 1) + ' MW', false],
          ['RM', fmt(rm, 1) + '%', rm < 0]
        ];
        els.slotTitle.textContent = frame.slots[index];
        els.slotList.innerHTML = rows.map(function (row) {
          return '<div><dt>' + row[0] + '</dt><dd' + (row[2] ? ' class="is-warning"' : '') + '>' + row[1] + '</dd></div>';
        }).join('');
      }

      function renderDispatchMetrics(frame) {
        var s = frame.series;
        var peakBp = peakIndex(s.BP, 0, s.BP.length - 1);
        var peakDmp = peakIndex(s.DMP, 0, s.DMP.length - 1);
        var minRm = Math.min.apply(null, s.RM_PCT);
        var minRmIndex = s.RM_PCT.indexOf(minRm);
        var meanBp = sumRange(s.BP, 0, s.BP.length - 1) / s.BP.length;
        renderMetrics(els.metrics, [
          { label: t('dispatch.metric.bpPeak'), value: fmt(s.BP[peakBp], 1), unit: 'MW', note: tf('dispatch.metric.slotNote', { slot: frame.slots[peakBp] }) },
          { label: t('dispatch.metric.bpMean'), value: fmt(meanBp, 1), unit: 'MW', note: t('dispatch.metric.meanNote') },
          { label: t('dispatch.metric.rmLow'), value: fmt(minRm, 1), unit: '%', note: tf('dispatch.metric.slotNote', { slot: frame.slots[minRmIndex] }), warning: minRm < 0 },
          { label: t('dispatch.metric.dmpPeak'), value: fmt(s.DMP[peakDmp], 1), unit: 'MW', note: tf('dispatch.metric.slotNote', { slot: frame.slots[peakDmp] }) }
        ]);
      }

      function onDispatchClick(event) {
        if (!event.points || !event.points.length || !activeFrame) return;
        var label = event.points[0].x;
        var index = activeFrame.slots.indexOf(label);
        if (index >= state.start && index <= state.end) {
          state.selectedSlot = index;
          updateSlotCard(activeFrame, index);
        }
      }

      function render() {
        var frame = currentFrame();
        activeFrame = frame;
        els.title.textContent = frame.title;
        els.subtitle.textContent = frame.subtitle;
        els.caption.textContent = frame.caption;

        var showRM = state.toggles.RM;
        var xLabels = frame.slots.slice(state.start, state.end + 1);
        var traces = [];

        SOURCE_ORDER.forEach(function (name) {
          traces.push({
            type: 'scatter', mode: 'lines', x: xLabels,
            y: frame.series[name].slice(state.start, state.end + 1),
            name: name, stackgroup: 'one',
            line: { color: SOURCE_COLORS[name], width: 0.5 },
            fillcolor: rgba(SOURCE_COLORS[name], 0.84),
            hovertemplate: name + ' <b>%{y:,.1f} MW</b><extra></extra>'
          });
        });

        var lineSpecs = [
          { key: 'BP', label: 'BP', color: '#0E4A5B', width: 2.2, dash: 'solid' },
          { key: 'IBT', label: 'IBT', color: '#14A2BA', width: 1.9, dash: 'dash' },
          { key: 'TRANSFER', label: 'TRANSFER', color: '#7E9AA3', width: 1.6, dash: 'dot' },
          { key: 'DMP', label: 'Total DMP', color: '#A69600', width: 2.0, dash: 'solid' }
        ];
        lineSpecs.forEach(function (spec) {
          if (!state.toggles[spec.key]) return;
          traces.push({
            type: 'scatter', mode: 'lines', x: xLabels,
            y: frame.series[spec.key].slice(state.start, state.end + 1),
            name: spec.label,
            line: { color: spec.color, width: spec.width, dash: spec.dash },
            hovertemplate: spec.label + ' <b>%{y:,.1f} MW</b><extra></extra>'
          });
        });

        if (showRM) {
          traces.push({
            type: 'scatter', mode: 'lines', x: xLabels,
            y: frame.series.RM_PCT.slice(state.start, state.end + 1),
            name: 'RM (%)', yaxis: 'y2',
            line: { color: C.ink, width: 1.7 },
            hovertemplate: 'RM <b>%{y:.2f}%</b><extra></extra>'
          });
        }

        var layout = baseLayout();
        layout.height = 492;
        layout.margin = { l: 54, r: showRM ? 54 : 18, t: 10, b: 40 };
        layout.hovermode = window.innerWidth < 720 ? 'closest' : 'x unified';
        layout.xaxis = Object.assign({}, layout.xaxis, {
          type: 'category', categoryorder: 'array', categoryarray: xLabels, nticks: 8,
          tickangle: 0, showgrid: false, showspikes: true, spikemode: 'across',
          spikethickness: 1, spikedash: 'dot', spikecolor: '#A9C2CA'
        });
        layout.yaxis = Object.assign({}, layout.yaxis, {
          title: { text: 'MW', font: { size: 10 } },
          rangemode: 'tozero', zeroline: true, zerolinecolor: C.rule
        });
        if (showRM) {
          var rmValues = frame.series.RM_PCT.slice(state.start, state.end + 1);
          var rmMin = Math.min.apply(null, rmValues);
          var rmMax = Math.max.apply(null, rmValues);
          layout.yaxis2 = {
            overlaying: 'y', side: 'right', visible: true, showgrid: false,
            title: { text: 'RM (%)', font: { size: 10 } },
            tickfont: { size: 10 },
            range: [Math.floor(rmMin - 2), Math.ceil(rmMax + 2)],
            zeroline: true, zerolinecolor: '#D9D9D9'
          };
        } else {
          layout.yaxis2 = { overlaying: 'y', side: 'right', visible: false };
        }
        plotInto(els.chart, traces, layout);

        if (typeof els.chart.removeAllListeners === 'function') {
          els.chart.removeAllListeners('plotly_click');
        }
        els.chart.on('plotly_click', onDispatchClick);

        renderDispatchMetrics(frame);
        var selected = state.selectedSlot;
        if (selected === null || selected < state.start || selected > state.end) {
          selected = peakIndex(frame.series.BP, state.start, state.end);
          state.selectedSlot = selected;
        }
        updateSlotCard(frame, selected);
      }

      function applySource() {
        Array.prototype.forEach.call(els.source.querySelectorAll('button[data-value]'), function (button) {
          button.setAttribute('aria-pressed', button.dataset.value === state.source ? 'true' : 'false');
        });
        els.dateField.hidden = state.source !== 'kit';
        if (state.source === 'kit') els.date.value = String(state.dayIndex);
        state.start = 0;
        state.end = 47;
        state.selectedSlot = null;
        fillSlotOptions(currentFrame());
        render();
      }

      els.source.addEventListener('click', function (event) {
        var button = event.target.closest('button[data-value]');
        if (!button) return;
        state.source = button.dataset.value;
        state.dayIndex = Number(els.date.value) || 0;
        applySource();
      });

      els.date.addEventListener('change', function () {
        state.dayIndex = Number(els.date.value);
        state.start = 0;
        state.end = 47;
        state.selectedSlot = null;
        fillSlotOptions(currentFrame());
        render();
      });

      els.start.addEventListener('change', function () {
        state.start = Number(els.start.value);
        if (state.start > state.end) {
          state.end = state.start;
          els.end.value = String(state.end);
        }
        render();
      });

      els.end.addEventListener('change', function () {
        state.end = Number(els.end.value);
        if (state.end < state.start) {
          state.start = state.end;
          els.start.value = String(state.start);
        }
        render();
      });

      Array.prototype.forEach.call(document.querySelectorAll('[data-dispatch-series]'), function (checkbox) {
        var key = checkbox.dataset.dispatchSeries;
        state.toggles[key] = checkbox.checked;
        checkbox.addEventListener('change', function () {
          state.toggles[key] = checkbox.checked;
          render();
        });
      });

      applySource();
    }

    /* --------------------------------------------------------------------
       03 — IBT daily profile, LDC, ranking
       -------------------------------------------------------------------- */

    function setupBranchSelect(select, selected) {
      var options = '<option value="' + ALL_BRANCH + '">' + esc(t('common.allBranches')) + '</option>';
      IBT.branches.forEach(function (branch) {
        options += '<option value="' + esc(branch) + '">' + esc(titleCase(branch)) + '</option>';
      });
      select.innerHTML = options;
      select.value = selected || ALL_BRANCH;
    }

    function syncUnitSelect(branchSelect, unitSelect, preferred) {
      var branch = branchSelect.value;
      if (branch === ALL_BRANCH) {
        unitSelect.innerHTML = '<option value="' + ALL_UNIT + '">' + esc(t('common.allUnits')) + '</option>';
        unitSelect.disabled = true;
        unitSelect.value = ALL_UNIT;
        return;
      }
      var options = '<option value="' + ALL_UNIT + '">' + esc(t('common.allIbts')) + '</option>';
      IBT.units.forEach(function (unit) {
        if (unit.branch === branch) {
          options += '<option value="' + unit.id + '">' + esc(unit.label) + '</option>';
        }
      });
      unitSelect.innerHTML = options;
      unitSelect.disabled = false;
      var values = Array.prototype.map.call(unitSelect.options, function (option) { return option.value; });
      if (preferred !== undefined && preferred !== null && values.indexOf(String(preferred)) !== -1) {
        unitSelect.value = String(preferred);
      } else {
        unitSelect.value = ALL_UNIT;
      }
    }

    function selectedUnits(branch, unitValue) {
      if (branch === ALL_BRANCH) return IBT.units.slice();
      var branchUnits = IBT.units.filter(function (unit) { return unit.branch === branch; });
      if (unitValue === ALL_UNIT) return branchUnits;
      return branchUnits.filter(function (unit) { return String(unit.id) === String(unitValue); });
    }

    function selectionName(branch, unitValue) {
      if (branch === ALL_BRANCH) return t('selection.all');
      if (unitValue === ALL_UNIT) return tf('selection.branchAll', { branch: titleCase(branch) });
      var found = IBT.units.filter(function (unit) { return String(unit.id) === String(unitValue); })[0];
      return found ? titleCase(branch) + ' · ' + found.label : titleCase(branch);
    }

    function dayProfile(units, dayIndex) {
      var loads = new Array(SLOTS_PER_DAY).fill(null);
      var counts = new Array(SLOTS_PER_DAY).fill(0);
      for (var slot = 0; slot < SLOTS_PER_DAY; slot++) {
        var idx = dayIndex * SLOTS_PER_DAY + slot;
        var sum = 0;
        var count = 0;
        for (var u = 0; u < units.length; u++) {
          var value = IBT.values[units[u].id][idx];
          if (value !== null) {
            sum += value;
            count += 1;
          }
        }
        if (count > 0) {
          loads[slot] = sum;
          counts[slot] = count;
        }
      }
      var maxActive = Math.max.apply(null, counts);
      return { loads: loads, maxActive: maxActive, capacity: maxActive * UNIT_CAPACITY };
    }

    function initProfile() {
      var branchEl = document.getElementById('profile-branch');
      var unitEl = document.getElementById('profile-unit');
      var dateEl = document.getElementById('profile-date');
      var metricEl = document.getElementById('profile-metrics');
      var chartEl = document.getElementById('chart-profile');
      var captionEl = document.getElementById('profile-caption');
      var peakButton = document.getElementById('profile-peak-button');
      var peakDate = H.ibt_peak_at.slice(0, 10);

      setupBranchSelect(branchEl, ALL_BRANCH);
      syncUnitSelect(branchEl, unitEl, ALL_UNIT);
      dateEl.min = isoFromDayIndex(0);
      dateEl.max = isoFromDayIndex(IBT_DAYS - 1);
      dateEl.value = peakDate;

      function renderProfile() {
        var dayIndex = dayIndexFromDateInput(dateEl.value);
        var units = selectedUnits(branchEl.value, unitEl.value);
        if (dayIndex === null || !units.length) {
          renderMetrics(metricEl, []);
          showEmpty(chartEl, t('profile.empty.invalid'));
          captionEl.textContent = '';
          return;
        }
        var profile = dayProfile(units, dayIndex);
        var labels = [];
        for (var i = 0; i < SLOTS_PER_DAY; i++) labels.push(slotLabel(i));
        var valid = profile.loads.filter(function (v) { return v !== null; });
        if (!valid.length) {
          renderMetrics(metricEl, []);
          showEmpty(chartEl, t('profile.empty.noData'));
          captionEl.textContent = selectionName(branchEl.value, unitEl.value) + ' · ' + dateLabel(dateEl.value, { long: true }) + '.';
          return;
        }

        var peak = Math.max.apply(null, valid);
        var min = Math.min.apply(null, valid);
        var mean = valid.reduce(function (acc, v) { return acc + v; }, 0) / valid.length;
        var peakSlot = profile.loads.indexOf(peak);
        var peakLoading = peak / profile.capacity * 100;
        var emptySlots = profile.loads.filter(function (v) { return v === null; }).length;

        renderMetrics(metricEl, [
          { label: t('profile.metric.peak'), value: fmt(peak, 1), unit: 'MW', note: tf('profile.note.slot', { slot: labels[peakSlot] }) },
          { label: t('profile.metric.average'), value: fmt(mean, 1), unit: 'MW', note: t('profile.note.filled') },
          { label: t('profile.metric.loadFactor'), value: fmt(mean / peak * 100, 1), unit: '%', note: t('profile.note.factor') },
          { label: t('profile.metric.peakLoading'), value: fmt(peakLoading, 1), unit: '%', note: tf('profile.note.capacity', { mw: fmt(profile.capacity, 0) }), warning: peakLoading > 90 }
        ]);

        var loading = profile.loads.map(function (value) { return value === null ? null : value / profile.capacity * 100; });
        var xMax = Math.max(peak, profile.capacity);
        var yLow = Math.min(0, min * 1.15);
        var yHigh = xMax * 1.12;
        var traces = [
          {
            type: 'scatter', mode: 'lines', x: labels, y: profile.loads, name: t('profile.series.load'),
            line: { color: C.accent, width: 2.1 }, fill: 'tozeroy', fillcolor: rgba(C.accent, 0.11),
            customdata: loading,
            hovertemplate: t('profile.hover.load')
          },
          {
            type: 'scatter', mode: 'lines', x: labels,
            y: labels.map(function () { return profile.capacity; }), name: t('profile.series.capacity'),
            line: { color: C.gold, width: 1.3, dash: 'dash' },
            hovertemplate: tf('profile.hover.capacity', { mw: fmt(profile.capacity, 0) })
          }
        ];
        var layout = baseLayout();
        layout.height = 360;
        layout.margin = { l: 54, r: 18, t: 14, b: 78 };
        layout.hovermode = 'x unified';
        layout.yaxis = Object.assign({}, layout.yaxis, {
          title: { text: 'MW', font: { size: 10 } },
          range: [yLow, yHigh],
          tickformat: ',.0f'
        });
        layout.xaxis = Object.assign({}, layout.xaxis, {
          type: 'category', categoryorder: 'array', categoryarray: labels, nticks: 8,
          tickangle: 0, showgrid: false
        });
        layout.legend = {
          orientation: 'h', x: 0, y: -0.2, yanchor: 'top', font: { size: 10 },
          bgcolor: 'rgba(0,0,0,0)'
        };
        layout.showlegend = true;
        layout.annotations = [{
          x: labels[peakSlot], y: peak,
          text: tf('profile.annotation', { mw: fmt(peak, 1), slot: labels[peakSlot] }),
          showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: C.ink, ax: 0, ay: -30,
          bgcolor: C.paper, bordercolor: C.rule, borderwidth: 1, font: { size: 9.5, color: C.ink }
        }];
        plotInto(chartEl, traces, layout);

        captionEl.textContent = tf('profile.caption', {
          selection: selectionName(branchEl.value, unitEl.value),
          date: dateLabel(dateEl.value, { long: true }),
          capacity: fmt(profile.capacity, 0),
          active: profile.maxActive,
          unitCap: fmt(UNIT_CAPACITY, 0)
        }) + (emptySlots > 0 ? ' ' + tf('profile.caption.empty', { count: emptySlots }) : '');
      }

      branchEl.addEventListener('change', function () {
        var previous = unitEl.value;
        syncUnitSelect(branchEl, unitEl, previous);
        renderProfile();
      });
      unitEl.addEventListener('change', renderProfile);
      dateEl.addEventListener('change', renderProfile);
      peakButton.addEventListener('click', function () {
        branchEl.value = ALL_BRANCH;
        syncUnitSelect(branchEl, unitEl, ALL_UNIT);
        dateEl.value = peakDate;
        renderProfile();
      });

      renderProfile();
    }

    function initLdc() {
      var periodEl = document.getElementById('ldc-period');
      var branchEl = document.getElementById('ldc-branch');
      var unitEl = document.getElementById('ldc-unit');
      var chartEl = document.getElementById('chart-ldc');
      var metricEl = document.getElementById('ldc-metrics');
      var topEl = document.getElementById('ldc-top');
      var captionEl = document.getElementById('ldc-caption');

      var monthStartSlots = (function () {
        var starts = [];
        var totalDays = 0;
        for (var month = 0; month < 12; month++) {
          starts.push(totalDays * SLOTS_PER_DAY);
          totalDays += new Date(Date.UTC(IBT_YEAR, month + 1, 0)).getUTCDate();
        }
        starts.push(totalDays * SLOTS_PER_DAY);
        return starts;
      })();

      setupBranchSelect(branchEl, 'BANDUNG SELATAN');
      syncUnitSelect(branchEl, unitEl, '0');

      function computeLdc(branch, unitValue, period) {
        var units = selectedUnits(branch, unitValue);
        if (!units.length) return null;
        var startSlot = 0;
        var endSlot = IBT.slots;
        if (period !== 'all') {
          var month = Number(period);
          startSlot = monthStartSlots[month - 1];
          endSlot = monthStartSlots[month];
        }
        var loads = [];
        var counts = [];
        var indices = [];
        for (var idx = startSlot; idx < endSlot; idx++) {
          var sum = 0;
          var count = 0;
          for (var u = 0; u < units.length; u++) {
            var value = IBT.values[units[u].id][idx];
            if (value !== null) {
              sum += value;
              count += 1;
            }
          }
          if (count > 0) {
            loads.push(sum);
            counts.push(count);
            indices.push(idx);
          }
        }
        if (!loads.length) return null;

        var maxActive = 0;
        for (var c = 0; c < counts.length; c++) if (counts[c] > maxActive) maxActive = counts[c];
        var capacity = maxActive * UNIT_CAPACITY;
        var rows = loads.map(function (mw, i) {
          return { mw: mw, pct: mw / capacity * 100, idx: indices[i] };
        });
        rows.sort(function (a, b) { return b.mw - a.mw; });
        var sorted = rows.map(function (r) { return r.mw; });
        var n = rows.length;
        var median = n % 2 ? sorted[Math.floor(n / 2)] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2;
        var above90 = 0;
        var above100 = 0;
        rows.forEach(function (row) {
          if (row.pct > 90) above90 += 1;
          if (row.pct > 100) above100 += 1;
        });
        return {
          rows: rows, n: n, capacity: capacity, maxActive: maxActive,
          maxPct: rows[0].pct, median: median,
          share90: above90 / n * 100, share100: above100 / n * 100
        };
      }

      function renderLdc() {
        var units = selectedUnits(branchEl.value, unitEl.value);
        var periodLabel = periodEl.value === 'all'
          ? tf('ldc.period.yearLabel', { year: IBT_YEAR })
          : MONTHS_LONG[Number(periodEl.value) - 1] + ' ' + IBT_YEAR;
        var result = computeLdc(branchEl.value, unitEl.value, periodEl.value);
        var name = selectionName(branchEl.value, unitEl.value);
        if (!result) {
          renderMetrics(metricEl, []);
          topEl.innerHTML = '<p class="rank-empty">' + esc(t('ldc.empty.top')) + '</p>';
          showEmpty(chartEl, t('ldc.empty.chart'));
          captionEl.textContent = name + ' · ' + periodLabel + '.';
          return;
        }
        if (branchEl.value === ALL_BRANCH || unitEl.value === ALL_UNIT) {
          name = branchEl.value === ALL_BRANCH
            ? tf('selection.allBranchesCount', { count: units.length })
            : tf('selection.branchOnly', { branch: titleCase(branchEl.value) });
        }
        renderMetrics(metricEl, [
          { label: t('ldc.metric.peak'), value: fmt(result.rows[0].mw, 1), unit: 'MW', note: tf('ldc.note.capacityPct', { pct: fmt(result.maxPct, 1) }) },
          { label: t('ldc.metric.median'), value: fmt(result.median, 1), unit: 'MW', note: tf('ldc.note.capacityPct', { pct: fmt(result.median / result.capacity * 100, 1) }) },
          { label: t('ldc.metric.time90'), value: fmt(result.share90, 2), unit: '%', note: tf('ldc.note.over100', { pct: fmt(result.share100, 2) }) },
          { label: t('ldc.metric.capacity'), value: fmt(result.capacity, 0), unit: 'MW', note: tf('ldc.note.units', { active: result.maxActive, unitCap: fmt(UNIT_CAPACITY, 0) }) }
        ]);

        var topRows = result.rows.slice(0, 5);
        topEl.innerHTML = '<table class="top-table"><thead><tr><th scope="col">' + esc(t('ldc.table.rank')) + '</th><th scope="col">' +
          esc(t('ldc.table.time')) + '</th><th scope="col">' + esc(t('ldc.table.mw')) + '</th><th scope="col">' +
          esc(t('ldc.table.pct')) + '</th></tr></thead><tbody>' +
          topRows.map(function (row, index) {
            return '<tr><td>' + (index + 1) + '</td><td>' + esc(slotDateTimeLabel(row.idx)) + '</td><td>' + esc(fmt(row.mw, 1)) + '</td><td>' + esc(fmt(row.pct, 1)) + '</td></tr>';
          }).join('') +
          '</tbody></table>';

        var step = Math.max(1, Math.ceil(result.rows.length / 780));
        var sampled = [];
        for (var i = 0; i < result.rows.length; i += step) sampled.push(result.rows[i]);
        if (sampled[sampled.length - 1] !== result.rows[result.rows.length - 1]) sampled.push(result.rows[result.rows.length - 1]);

        var n = result.n;
        var sampleRanks = sampled.map(function (row) {
          var rank = result.rows.indexOf(row);
          return n > 1 ? rank / (n - 1) * 100 : 0;
        });
        var traces = [{
          type: 'scatter', mode: 'lines', x: sampleRanks, y: sampled.map(function (row) { return row.pct; }),
          line: { color: C.accent, width: 1.8 },
          fill: 'tozeroy', fillcolor: rgba(C.accent, 0.11),
          customdata: sampled.map(function (row) { return [slotDateTimeLabel(row.idx), row.mw]; }),
          hovertemplate: t('ldc.hover')
        }];
        var layout = baseLayout();
        layout.height = 384;
        layout.margin = { l: 52, r: 18, t: 10, b: 40 };
        layout.hovermode = 'closest';
        layout.xaxis = Object.assign({}, layout.xaxis, {
          title: { text: t('ldc.axis.time'), font: { size: 10 } },
          range: [0, 100], ticksuffix: '%', dtick: 20
        });
        layout.yaxis = Object.assign({}, layout.yaxis, {
          title: { text: t('ldc.axis.loading'), font: { size: 10 } },
          range: [0, Math.max(105, Math.ceil(result.maxPct * 1.05 / 5) * 5)],
          ticksuffix: '%'
        });
        layout.shapes = [
          { type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: 90, y1: 90, line: { color: C.gold, width: 1, dash: 'dot' } },
          { type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: 100, y1: 100, line: { color: C.ink, width: 1, dash: 'dash' } }
        ];
        layout.annotations = [
          { xref: 'paper', x: 0.995, y: 90, xanchor: 'right', yanchor: 'bottom', text: '90%', showarrow: false, font: { size: 9, color: C.ink } },
          { xref: 'paper', x: 0.995, y: 100, xanchor: 'right', yanchor: 'bottom', text: '100%', showarrow: false, font: { size: 9, color: C.ink } }
        ];
        plotInto(chartEl, traces, layout);

        captionEl.textContent = tf('ldc.caption', {
          name: name,
          period: periodLabel,
          slots: fmt(result.n, 0),
          active: result.maxActive,
          unitCap: fmt(UNIT_CAPACITY, 0)
        });
      }

      periodEl.addEventListener('change', renderLdc);
      branchEl.addEventListener('change', function () {
        var previous = unitEl.value;
        syncUnitSelect(branchEl, unitEl, previous);
        renderLdc();
      });
      unitEl.addEventListener('change', renderLdc);
      renderLdc();
    }

    function initRanking() {
      var root = document.getElementById('rank-switch');
      var chartEl = document.getElementById('chart-ranking');
      var captionEl = document.getElementById('ranking-caption');
      var metric = 'mean';

      var metrics = {
        mean: { field: 'mean', unit: 'MW', digits: 1, title: 'Rata-rata beban', axis: 'MW' },
        peak: { field: 'peak', unit: 'MW', digits: 1, title: 'Beban puncak', axis: 'MW' },
        util: { field: 'peak_loading_pct', unit: '%', digits: 1, title: t('ranking.axis.util'), axis: t('ranking.axis.util') }
      };

      function renderRanking() {
        var spec = metrics[metric];
        var rows = IBT.summary.slice().sort(function (a, b) { return b[spec.field] - a[spec.field]; }).slice(0, 10);
        rows.reverse();

        var labels = rows.map(function (row) { return titleCase(row.branch) + ' · ' + row.label; });
        var values = rows.map(function (row) { return row[spec.field]; });
        var maxValue = Math.max.apply(null, values);
        var colors = values.map(function (value, index) {
          return index === rows.length - 1 ? C.ink : rgba(C.accent, 0.8);
        });
        var traces = [{
          type: 'bar', orientation: 'h', x: values, y: labels,
          marker: { color: colors, line: { width: 0 } },
          text: values.map(function (value) { return fmt(value, spec.digits) + (spec.unit === '%' ? '%' : ''); }),
          textposition: 'outside', cliponaxis: false, textfont: { size: 10, color: C.ink2 },
          hovertemplate: '%{y}<br><b>%{x:,.1f} ' + spec.unit + '</b><extra></extra>'
        }];
        var layout = baseLayout();
        layout.height = 430;
        layout.margin = { l: window.innerWidth < 600 ? 158 : 198, r: 42, t: 8, b: 42 };
        layout.xaxis = Object.assign({}, layout.xaxis, {
          title: { text: spec.axis, font: { size: 10 } },
          range: [0, maxValue * 1.16], ticks: 'outside'
        });
        layout.yaxis = Object.assign({}, layout.yaxis, {
          tickfont: { size: 10.5 },
          automargin: true,
          gridcolor: 'rgba(0,0,0,0)'
        });
        plotInto(chartEl, traces, layout);

        if (metric === 'mean') {
          var top = IBT.summary.slice().sort(function (a, b) { return b.mean - a.mean; })[0];
          captionEl.textContent = tf('ranking.caption.mean', {
            year: IBT_YEAR,
            unit: titleCase(top.branch) + ' ' + top.label,
            mw: fmt(top.mean, 1)
          });
        } else if (metric === 'peak') {
          var topPeak = IBT.summary.slice().sort(function (a, b) { return b.peak - a.peak; })[0];
          captionEl.textContent = tf('ranking.caption.peak', {
            unit: titleCase(topPeak.branch) + ' ' + topPeak.label,
            mw: fmt(topPeak.peak, 1)
          });
        } else {
          captionEl.textContent = tf('ranking.caption.util', { pct: fmt(H.ibt_max_single_loading_pct, 1) });
        }
      }

      root.addEventListener('click', function (event) {
        var button = event.target.closest('button[data-value]');
        if (!button) return;
        metric = button.dataset.value;
        Array.prototype.forEach.call(root.querySelectorAll('button[data-value]'), function (item) {
          item.setAttribute('aria-pressed', item === button ? 'true' : 'false');
        });
        renderRanking();
      });
      renderRanking();
    }

    /* --------------------------------------------------------------------
       04 — Mandirancan
       -------------------------------------------------------------------- */

    function initMandirancan() {
      var mand = DATA.mandirancan;
      var monthLabels = MONTHS_SHORT.slice(0, 5);

      function renderMandirancan() {
        var deltaIds = ['mandirancan-delta-1', 'mandirancan-delta-2'];
        mand.ibts.forEach(function (ibtName, index) {
          var yoy = mand.yoy[ibtName];
          var deltaEl = document.getElementById(deltaIds[index]);
          var change = fmt(yoy.change_pct, 1);
          deltaEl.innerHTML = tf('mandirancan.delta', {
            pct: esc(minus(change)),
            m26: esc(fmt(yoy.mean_2026, 1)),
            m25: esc(fmt(yoy.mean_2025, 1))
          });

          var el = document.getElementById('chart-mandirancan-' + (index + 1));
          var traces = [
            {
              type: 'scatter', mode: 'lines+markers', x: monthLabels, y: mand.values['2025'][ibtName],
              name: '2025', line: { color: C.ink, width: 2 }, marker: { size: 5, color: C.ink },
              hovertemplate: '2025 · %{x}<br><b>%{y:,.1f} MW</b><extra></extra>'
            },
            {
              type: 'scatter', mode: 'lines+markers', x: monthLabels, y: mand.values['2026'][ibtName],
              name: '2026', line: { color: C.accent, width: 2 }, marker: { size: 5, color: C.accent },
              hovertemplate: '2026 · %{x}<br><b>%{y:,.1f} MW</b><extra></extra>'
            }
          ];
          var layout = baseLayout();
          layout.height = 284;
          layout.margin = { l: 48, r: 14, t: 8, b: 32 };
          layout.hovermode = 'x unified';
          layout.xaxis = Object.assign({}, layout.xaxis, {
            type: 'category', categoryorder: 'array', categoryarray: monthLabels, showgrid: false
          });
          layout.yaxis = Object.assign({}, layout.yaxis, {
            title: { text: 'MW', font: { size: 10 } }, rangemode: 'tozero'
          });
          plotInto(el, traces, layout);
        });
      }

      document.getElementById('mandirancan-caption').textContent = tf('mandirancan.caption', {
        rows: fmt(mand.rows_covered !== undefined ? mand.rows_covered : 14486, 0)
      });
      renderMandirancan();
    }

    /* --------------------------------------------------------------------
       Navigation, print, and lifecycle
       -------------------------------------------------------------------- */

    function initNavigation() {
      var links = Array.prototype.slice.call(document.querySelectorAll('.nav-link'));
      var bySection = {};
      links.forEach(function (link) { bySection[link.dataset.section] = link; });
      var sections = Array.prototype.slice.call(document.querySelectorAll('[data-report-section]'));
      function setActive(id) {
        links.forEach(function (link) {
          var on = link.dataset.section === id;
          link.classList.toggle('is-active', on);
          if (on) link.setAttribute('aria-current', 'location');
          else link.removeAttribute('aria-current');
        });
      }

      function updateActive() {
        if (!sections.length) return;
        var line = window.scrollY + (window.innerWidth <= 1080 ? 145 : 150);
        var current = sections[0].id;
        sections.forEach(function (section) {
          var top = section.getBoundingClientRect().top + window.scrollY;
          if (top <= line) current = section.id;
        });
        if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 8) {
          current = sections[sections.length - 1].id;
        }
        setActive(current);
      }
      function onScroll() {
        updateActive();
      }
      window.addEventListener('scroll', onScroll, { passive: true });
      window.addEventListener('resize', onScroll);
      updateActive();

      links.forEach(function (link) {
        link.addEventListener('click', function () {
          if (bySection[link.dataset.section]) setActive(link.dataset.section);
        });
      });

      var printButton = document.getElementById('print-button');
      if (printButton) printButton.addEventListener('click', function () { window.print(); });

      window.addEventListener('beforeprint', function () {
        Array.prototype.forEach.call(document.querySelectorAll('.js-chart'), function (el) {
          if (el._fullLayout) window.Plotly.Plots.resize(el);
        });
      });

      var timer = null;
      window.addEventListener('resize', function () {
        clearTimeout(timer);
        timer = setTimeout(function () {
          Array.prototype.forEach.call(document.querySelectorAll('.js-chart'), function (el) {
            if (el._fullLayout) window.Plotly.Plots.resize(el);
          });
        }, 120);
      });
    }

    function initLanguageSwitch() {
      var root = document.getElementById('lang-switch');
      if (!root) return;
      Array.prototype.forEach.call(root.querySelectorAll('button'), function (button) {
        var code = button.dataset.lang;
        button.setAttribute('aria-pressed', code === LANG ? 'true' : 'false');
        button.addEventListener('click', function () {
          if (code === LANG) return;
          try { window.localStorage.setItem('dashboard-lang', code); } catch (error) { /* localStorage tidak tersedia */ }
          try {
            var url = new URL(window.location.href);
            url.searchParams.set('lang', code);
            window.location.replace(url.toString());
          } catch (error) {
            window.location.search = 'lang=' + code;
          }
        });
      });
    }

    applyStaticLanguage();
    initLanguageSwitch();
    fillHeadline();
    fillQualityTable();
    fillAdditions();
    initNerca();
    initDispatch();
    initProfile();
    initLdc();
    initRanking();
    initMandirancan();
    initNavigation();
  }
})();
