/* =====================================================================
   Dashboard analytics, drawn with Chart.js.

   Numbers are fetched from /api/analytics rather than written into the
   HTML, so the counting stays on the server and this file only draws.
   ===================================================================== */

document.addEventListener("DOMContentLoaded", function () {
  var statusCanvas = document.getElementById("statusChart");
  if (!statusCanvas) return; // not on the dashboard

  // Palette kept in sync with style.css
  var COLORS = {
    fresh: "#40916c",
    amber: "#e9a13b",
    red: "#d9654f",
    forest: "#2d6a4f",
    sage: "#95d5b2",
    sageSoft: "#d8f3dc",
    charcoal: "#2b2d2a",
  };

  Chart.defaults.font.family = "Inter, system-ui, sans-serif";
  Chart.defaults.color = "#5c615a";

  fetch("/api/analytics")
    .then(function (response) {
      if (!response.ok) throw new Error("Could not load analytics");
      return response.json();
    })
    .then(function (data) {
      // ── Status doughnut ───────────────────────────────────────
      new Chart(statusCanvas, {
        type: "doughnut",
        data: {
          labels: data.status.labels,
          datasets: [{
            data: data.status.data,
            backgroundColor: [COLORS.fresh, COLORS.amber, COLORS.red],
            borderWidth: 2,
            borderColor: "#ffffff",
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "62%",
          plugins: {
            legend: { position: "bottom", labels: { padding: 14, usePointStyle: true } },
          },
        },
      });

      // ── Items per category ────────────────────────────────────
      var categoryCanvas = document.getElementById("categoryChart");
      if (categoryCanvas) {
        new Chart(categoryCanvas, {
          type: "bar",
          data: {
            labels: data.categories.labels,
            datasets: [{
              label: "Items",
              data: data.categories.data,
              backgroundColor: COLORS.sage,
              borderColor: COLORS.forest,
              borderWidth: 1,
              borderRadius: 6,
            }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              // Counts are whole items — a "2.5 items" gridline would be
              // nonsense, so step the axis by one.
              y: { beginAtZero: true, ticks: { precision: 0, stepSize: 1 },
                   grid: { color: "#f0ece2" } },
              x: { grid: { display: false } },
            },
          },
        });
      }

      // ── Money saved vs wasted ─────────────────────────────────
      var moneyCanvas = document.getElementById("moneyChart");
      if (moneyCanvas) {
        new Chart(moneyCanvas, {
          type: "bar",
          data: {
            labels: data.money.labels,
            datasets: [{
              label: "Rupees",
              data: data.money.data,
              backgroundColor: [COLORS.fresh, COLORS.red],
              borderRadius: 6,
            }],
          },
          options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { display: false },
              tooltip: {
                callbacks: {
                  label: function (ctx) { return "₹" + ctx.parsed.x.toFixed(2); },
                },
              },
            },
            scales: {
              x: { beginAtZero: true, grid: { color: "#f0ece2" } },
              y: { grid: { display: false } },
            },
          },
        });
      }

      // ── Where food is stored ──────────────────────────────────
      var storageCanvas = document.getElementById("storageChart");
      if (storageCanvas && data.storage.labels.length) {
        new Chart(storageCanvas, {
          type: "pie",
          data: {
            labels: data.storage.labels,
            datasets: [{
              data: data.storage.data,
              backgroundColor: [COLORS.forest, COLORS.sage, COLORS.amber, COLORS.sageSoft],
              borderWidth: 2,
              borderColor: "#ffffff",
            }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom", labels: { padding: 14, usePointStyle: true } } },
          },
        });
      }
    })
    .catch(function (error) {
      // Fail visibly but harmlessly — the rest of the dashboard still works.
      console.error("Analytics failed to load:", error);
      document.querySelectorAll(".chart-holder").forEach(function (holder) {
        holder.innerHTML =
          '<p class="muted small" style="text-align:center;padding-top:2rem">' +
          "Charts could not be loaded.</p>";
      });
    });
});
