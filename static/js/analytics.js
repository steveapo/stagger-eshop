// Administrator dashboard: loads the statistics and draws them.
//
// The page (templates/analytics/dashboard.html) holds a filter form and one
// <section data-stats="..."> per widget. This script asks the JSON endpoint
// for the numbers when the page opens and whenever a filter changes, then
// fills each section's table and, where there is a <canvas>, its chart.
// The table is the chart's text alternative: same numbers, readable by
// everyone, and it still works if Chart.js could not be loaded.

(function () {
  "use strict";

  const form = document.getElementById("stats-filters");
  const statusLine = document.getElementById("stats-status");

  function money(value) {
    return "€" + value; // the server sends money as text, e.g. "129.90"
  }

  function yesNo(value) {
    return value ? "Yes" : "No";
  }

  // One entry per section, keyed by the name used in the JSON answer.
  //   columns: which field goes in each table column, and how to show it
  //   chart:   the kind of chart and which fields are its labels and values
  const WIDGETS = {
    revenue_by_day: {
      columns: [["day"], ["revenue", money]],
      chart: { type: "line", label: "day", value: "revenue", title: "Revenue (€)" },
    },
    signups_by_day: {
      columns: [["day"], ["signups"]],
      chart: { type: "line", label: "day", value: "signups", title: "New accounts" },
    },
    top_selling: {
      columns: [["name"], ["units"], ["revenue", money]],
      chart: { type: "bar", label: "name", value: "units", title: "Units sold" },
    },
    top_categories: {
      columns: [["name"], ["views"]],
      chart: { type: "bar", label: "name", value: "views", title: "Views" },
    },
    top_rated: {
      columns: [["name"], ["average", (stars) => Number(stars).toFixed(2)], ["ratings"]],
    },
    top_searches: { columns: [["query"], ["searches"]] },
    inactive_products: { columns: [["name"], ["viewed", yesNo], ["sold", yesNo]] },
  };

  // Charts already on the page, so the old one can be removed before a new
  // one is drawn on the same canvas.
  const charts = {};

  // Fill the table body: one row per item. textContent writes plain text,
  // so a product name containing "<script>" is shown, never run.
  function fillTable(tbody, rows, columns) {
    tbody.replaceChildren();
    for (const row of rows) {
      const tr = document.createElement("tr");
      columns.forEach(function ([field, format], index) {
        // The first cell names the row, so it is a row header.
        const cell = document.createElement(index === 0 ? "th" : "td");
        if (index === 0) {
          cell.scope = "row";
        }
        cell.textContent = format ? format(row[field]) : row[field];
        tr.appendChild(cell);
      });
      tbody.appendChild(tr);
    }
  }

  function drawChart(key, canvas, rows, chart) {
    if (charts[key]) {
      charts[key].destroy();
    }
    charts[key] = new Chart(canvas, {
      type: chart.type,
      data: {
        labels: rows.map((row) => row[chart.label]),
        datasets: [{ label: chart.title, data: rows.map((row) => Number(row[chart.value])) }],
      },
      options: {
        // Keep the size written on the <canvas>; the page has no layout
        // styles for the chart to stretch into.
        responsive: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  // Show one section: its table and chart, or the "no data" message.
  function showWidget(key, rows) {
    const section = document.querySelector('[data-stats="' + key + '"]');
    const widget = WIDGETS[key];
    const table = section.querySelector("table");
    const canvas = section.querySelector("canvas");
    const isEmpty = rows.length === 0;

    section.querySelector("[data-empty]").hidden = !isEmpty;
    table.hidden = isEmpty;
    fillTable(table.tBodies[0], rows, widget.columns);

    if (canvas) {
      // window.Chart is missing when the CDN file was blocked.
      canvas.hidden = isEmpty || !window.Chart;
      if (!canvas.hidden) {
        drawChart(key, canvas, rows, widget.chart);
      }
    }
  }

  async function load() {
    // The form's fields become the query string: ?from=...&to=...&category=...
    const query = new URLSearchParams(new FormData(form));
    statusLine.textContent = "Loading statistics…";
    try {
      const response = await fetch(form.dataset.statsUrl + "?" + query);
      if (!response.ok) {
        throw new Error("status " + response.status);
      }
      const data = await response.json();

      document.getElementById("total-orders").textContent = data.totals.orders;
      document.getElementById("total-revenue").textContent = money(data.totals.revenue);
      for (const key of Object.keys(WIDGETS)) {
        showWidget(key, data[key]);
      }
      statusLine.textContent = "Statistics updated.";
    } catch (error) {
      statusLine.textContent = "Could not load the statistics. Please try again.";
    }
  }

  // "change" fires when a date or the category is picked. Submitting the
  // form (the Apply button, or Enter) reloads the numbers instead of the page.
  form.addEventListener("change", load);
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    load();
  });

  load();
})();
