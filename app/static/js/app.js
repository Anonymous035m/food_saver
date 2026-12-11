/* =====================================================================
   Small interactions used across the site.
   Plain JavaScript, no framework.
   ===================================================================== */

document.addEventListener("DOMContentLoaded", function () {
  // ── Mobile navigation toggle ──────────────────────────────────
  var toggle = document.querySelector(".nav-toggle");
  var links = document.querySelector(".nav-links");

  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var isOpen = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });
  }

  // ── Confirm before anything destructive ───────────────────────
  // Delete buttons carry data-confirm="message". Without a confirmation
  // a stray click would silently remove a food item or a listing.
  document.querySelectorAll("[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  // ── Auto-submit the filter bar on dropdown change ─────────────
  // Saves a click: picking a category filters immediately. The text
  // search is left alone so it does not submit on every keystroke.
  document.querySelectorAll("[data-autosubmit] select").forEach(function (select) {
    select.addEventListener("change", function () {
      select.closest("form").submit();
    });
  });

  // ── Keep expiry date at or after the purchase date ────────────
  var purchase = document.getElementById("purchase_date");
  var expiry = document.getElementById("expiry_date");
  if (purchase && expiry) {
    var sync = function () {
      if (purchase.value) expiry.min = purchase.value;
    };
    purchase.addEventListener("change", sync);
    sync();
  }

  // ── Dismiss flash messages after a few seconds ────────────────
  document.querySelectorAll(".flash").forEach(function (flash) {
    window.setTimeout(function () {
      flash.style.transition = "opacity 0.4s";
      flash.style.opacity = "0";
      window.setTimeout(function () { flash.remove(); }, 400);
    }, 5000);
  });
});
