/* =========================================================================
   AssetOps — front-end behaviour
   - Renders Chart.js charts declaratively from data-* attributes
   - Progressive table enhancement: click-to-sort + live filtering
   - Confirmation dialogs for destructive actions
   All features are optional and degrade gracefully if markup is absent.
   ========================================================================= */
(function () {
  "use strict";

  var BRAND = "#4f46e5";
  var PALETTE = [
    "#4f46e5", "#0ea5e9", "#16a34a", "#d97706", "#dc2626",
    "#7c3aed", "#0891b2", "#65a30d", "#db2777", "#475569",
    "#2563eb", "#ea580c", "#059669", "#9333ea", "#e11d48",
  ];

  function parseJSON(value, fallback) {
    if (!value) return fallback;
    try { return JSON.parse(value); } catch (e) { return fallback; }
  }

  /* --------------------------------------------------------------- Charts */
  function initCharts() {
    if (typeof Chart === "undefined") return;

    Chart.defaults.font.family =
      '"Segoe UI", Roboto, "Helvetica Neue", Arial, system-ui, sans-serif';
    Chart.defaults.color = "#64748b";
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;

    document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
      var type = canvas.getAttribute("data-chart");
      var labels = parseJSON(canvas.getAttribute("data-labels"), []);
      var values = parseJSON(canvas.getAttribute("data-values"), null);
      var series = parseJSON(canvas.getAttribute("data-series"), null);

      var datasets;
      if (series) {
        // Multi-series (e.g. line trends): { "Assignments": [...], ... }
        var i = 0;
        datasets = Object.keys(series).map(function (name) {
          var color = PALETTE[i++ % PALETTE.length];
          return {
            label: name,
            data: series[name],
            borderColor: color,
            backgroundColor: type === "line" ? color + "22" : color,
            borderWidth: 2,
            tension: 0.35,
            fill: type === "line",
            pointRadius: 3,
            pointBackgroundColor: color,
          };
        });
      } else {
        var single = values || [];
        var colors = (type === "doughnut" || type === "pie")
          ? single.map(function (_, idx) { return PALETTE[idx % PALETTE.length]; })
          : BRAND;
        datasets = [{
          label: canvas.getAttribute("data-label") || "Total",
          data: single,
          backgroundColor: colors,
          borderColor: (type === "doughnut" || type === "pie") ? "#fff" : BRAND,
          borderWidth: (type === "doughnut" || type === "pie") ? 2 : 0,
          borderRadius: type === "bar" ? 6 : 0,
          maxBarThickness: 46,
        }];
      }

      var isCircular = type === "doughnut" || type === "pie";
      new Chart(canvas, {
        type: type,
        data: { labels: labels, datasets: datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: type === "doughnut" ? "62%" : undefined,
          plugins: {
            legend: {
              display: isCircular || !!series,
              position: isCircular ? "right" : "top",
            },
          },
          scales: isCircular ? {} : {
            y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#eef2f6" } },
            x: { grid: { display: false } },
          },
        },
      });
    });
  }

  /* ------------------------------------------------------- Sortable tables */
  function cellValue(row, index) {
    var cell = row.children[index];
    if (!cell) return "";
    var sortKey = cell.getAttribute("data-sort-value");
    return (sortKey !== null ? sortKey : cell.textContent).trim();
  }

  function comparer(index, ascending) {
    return function (a, b) {
      var v1 = cellValue(a, index);
      var v2 = cellValue(b, index);
      var n1 = parseFloat(v1.replace(/[^0-9.\-]/g, ""));
      var n2 = parseFloat(v2.replace(/[^0-9.\-]/g, ""));
      var both = v1 !== "" && v2 !== "" && !isNaN(n1) && !isNaN(n2);
      var result = both ? n1 - n2 : v1.localeCompare(v2, undefined, { sensitivity: "base" });
      return ascending ? result : -result;
    };
  }

  function initSortableTables() {
    document.querySelectorAll("table.data-table").forEach(function (table) {
      var head = table.tHead;
      var body = table.tBodies[0];
      if (!head || !body) return;

      Array.prototype.forEach.call(head.rows[0].cells, function (th, index) {
        if (th.hasAttribute("data-no-sort")) return;
        th.classList.add("sortable");
        th.addEventListener("click", function () {
          var ascending = !th.classList.contains("sort-asc");
          Array.prototype.forEach.call(head.rows[0].cells, function (c) {
            c.classList.remove("sort-asc", "sort-desc");
          });
          th.classList.add(ascending ? "sort-asc" : "sort-desc");
          var rows = Array.prototype.slice.call(body.rows);
          rows.sort(comparer(index, ascending));
          rows.forEach(function (r) { body.appendChild(r); });
        });
      });
    });
  }

  /* --------------------------------------------------------- Live filtering */
  function initTableFilters() {
    document.querySelectorAll("[data-table-filter]").forEach(function (input) {
      var selector = input.getAttribute("data-table-filter");
      var table = selector ? document.querySelector(selector)
                           : input.closest(".surface, .toolbar, body").querySelector("table.data-table");
      if (!table || !table.tBodies[0]) return;
      input.addEventListener("input", function () {
        var term = input.value.toLowerCase();
        Array.prototype.forEach.call(table.tBodies[0].rows, function (row) {
          row.style.display = row.textContent.toLowerCase().indexOf(term) > -1 ? "" : "none";
        });
      });
    });
  }

  /* ------------------------------------------------------ Confirm dialogs */
  function initConfirmations() {
    document.body.addEventListener("click", function (event) {
      var trigger = event.target.closest("[data-confirm]");
      if (!trigger) return;
      if (!window.confirm(trigger.getAttribute("data-confirm"))) {
        event.preventDefault();
        event.stopPropagation();
      }
    });
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.getAttribute("data-confirm"))) {
          event.preventDefault();
        }
      });
    });
  }

  /* --------------------------------------------------- Auto-dismiss alerts */
  function initAutoDismiss() {
    document.querySelectorAll(".alert-success[data-auto-dismiss], .alert-info[data-auto-dismiss]")
      .forEach(function (alert) {
        setTimeout(function () {
          if (window.bootstrap && bootstrap.Alert) {
            bootstrap.Alert.getOrCreateInstance(alert).close();
          }
        }, 5000);
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initCharts();
    initSortableTables();
    initTableFilters();
    initConfirmations();
    initAutoDismiss();
  });
})();

document.querySelectorAll('[data-print]').forEach(button => button.addEventListener('click', () => window.print()));
document.querySelector('[data-reveal]')?.addEventListener('click', function () {
  const input = document.querySelector('#password');
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  this.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  this.firstElementChild.className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
});
