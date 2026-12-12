// Staff dashboard: draws the charts of the shop overview.
//
// The numbers come from the JSON block "overview-data" that the page
// (templates/accounts/_shop_overview.html) writes with json_script, so no
// request is made. Every chart already has its text alternative on the
// page; a chart's box stays hidden until the chart is drawn, so a blocked
// Chart.js file leaves no empty frame behind.
//
// Colours are read from the CSS variables of site.css, so the charts follow
// the site's palette. Visitors who asked for less motion get no animation.

(function () {
  "use strict";

  const source = document.getElementById("overview-data");
  if (!source || !window.Chart) {
    return;
  }
  const data = JSON.parse(source.textContent);

  const css = getComputedStyle(document.documentElement);
  const colour = (name) => css.getPropertyValue(name).trim();
  const ink = colour("--ink");
  const muted = colour("--muted");
  const line = colour("--line");
  const accent = colour("--accent");
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Settings every chart shares: the site's font, muted labels, thin grid
  // lines, a dark tooltip like the site's buttons, and no legend (the page
  // writes its own).
  Chart.defaults.font.family = colour("--font-text");
  Chart.defaults.font.size = 12;
  Chart.defaults.color = muted;
  Chart.defaults.borderColor = line;
  Chart.defaults.animation = still ? false : { duration: 500, easing: "easeOutQuart" };
  Chart.defaults.maintainAspectRatio = false;  // the .chart-box sets the height
  Chart.defaults.plugins.legend.display = false;
  Object.assign(Chart.defaults.plugins.tooltip, {
    backgroundColor: ink,
    padding: 10,
    cornerRadius: 6,
    displayColors: false,
  });

  function money(value) {
    return "€" + Number(value).toFixed(2);
  }

  // Show the box, then draw: Chart.js measures the box it is drawn in.
  function draw(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) {
      return;  // the users chart exists for administrators only
    }
    canvas.closest(".chart-box").hidden = false;
    new Chart(canvas, config);
  }

  // Axes for the two day-by-day charts: a few day labels, no vertical grid.
  function dayScales(tickFormat) {
    const yTicks = { maxTicksLimit: 4, precision: 0 };
    if (tickFormat) {
      yTicks.callback = tickFormat;
    }
    return {
      x: {
        grid: { display: false },
        border: { color: line },
        ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 6 },
      },
      y: {
        beginAtZero: true,
        border: { display: false },
        ticks: yTicks,
      },
    };
  }

  // Revenue per day: a line with a soft fill fading to the bottom.
  draw("chart-revenue", {
    type: "line",
    data: {
      labels: data.days,
      datasets: [{
        label: "Revenue",
        data: data.revenue.map(Number),
        borderColor: accent,
        borderWidth: 2,
        // monotone: smooth, but never curving past a day's real value.
        cubicInterpolationMode: "monotone",
        pointRadius: 0,
        pointHoverRadius: 4,
        pointHoverBackgroundColor: accent,
        fill: true,
        // A gradient needs the chart's size, known only while drawing.
        backgroundColor: function (context) {
          const area = context.chart.chartArea;
          if (!area) {
            return "transparent";
          }
          const fade = context.chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
          fade.addColorStop(0, accent + "40");  // a quarter opacity
          fade.addColorStop(1, accent + "00");
          return fade;
        },
      }],
    },
    options: {
      interaction: { mode: "index", intersect: false },
      scales: dayScales((value) => "€" + value),
      plugins: { tooltip: { callbacks: { label: (item) => money(item.raw) } } },
    },
  });

  // Orders by status: a ring in the status colours of the list beside it.
  draw("chart-status", {
    type: "doughnut",
    data: {
      labels: data.status.map((row) => row.label),
      datasets: [{
        data: data.status.map((row) => row.count),
        backgroundColor: data.status.map((row) => colour("--chart-" + row.key)),
        borderColor: colour("--surface"),
        borderWidth: 2,
        hoverOffset: 4,
      }],
    },
    options: { cutout: "68%" },
  });

  // New accounts per day (administrators only).
  if (data.signups) {
    draw("chart-signups", {
      type: "bar",
      data: {
        labels: data.days,
        datasets: [{
          label: "New accounts",
          data: data.signups,
          backgroundColor: accent,
          borderRadius: 3,
          maxBarThickness: 10,
        }],
      },
      options: { scales: dayScales() },
    });
  }
})();
