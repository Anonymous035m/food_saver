/* =====================================================================
   Pop-up notifications (toasts).

   Two things feed the same stack, so every message in the app appears
   the same way:

     1. Flash messages — the server's reply to an action ("Milk added to
        your inventory"). Rendered inline by Flask, then lifted into a
        toast by this file.
     2. Expiry alerts — polled from /api/notifications/poll, so an alert
        can appear while you are on any page, not only the dashboard.

   PROGRESSIVE ENHANCEMENT: the flash messages are rendered inline in the
   HTML first and only moved into toasts once this script runs. With
   JavaScript disabled they simply stay where they are and remain
   readable — nothing is lost.
   ===================================================================== */

(function () {
  "use strict";

  var AUTO_DISMISS_MS = 6000;
  var POLL_INTERVAL_MS = 120000; // 2 minutes
  var MAX_ON_SCREEN = 4;

  var strings = window.TOAST_STRINGS || {};
  var stack = document.getElementById("toast-stack");
  if (!stack) return;

  var ICONS = {
    success: "✓",
    error: "!",
    expired: "🔴",
    expiring_tomorrow: "🟡",
    expiring_soon: "🟡",
    rescue: "🤝",
  };

  function dismiss(toast) {
    if (toast.dataset.leaving) return; // already on its way out
    toast.dataset.leaving = "1";
    toast.classList.add("toast-leaving");
    // Wait for the CSS transition before removing, so it animates out.
    window.setTimeout(function () {
      if (toast.parentNode) toast.parentNode.removeChild(toast);
    }, 300);
  }

  function showToast(text, kind, href) {
    if (!text) return;

    // Keep the stack short — a burst of alerts should not cover the page.
    while (stack.children.length >= MAX_ON_SCREEN) {
      dismiss(stack.firstElementChild);
      stack.removeChild(stack.firstElementChild);
    }

    var toast = document.createElement("div");
    toast.className = "toast toast-" + (kind || "success");
    // "polite" so a screen reader finishes its current sentence first —
    // "assertive" would interrupt mid-word for something non-critical.
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");

    var icon = document.createElement("span");
    icon.className = "toast-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = ICONS[kind] || "•";

    var body = document.createElement("div");
    body.className = "toast-body";
    var msg = document.createElement("div");
    msg.className = "toast-text";
    msg.textContent = text;          // textContent, never innerHTML —
    body.appendChild(msg);           // the text contains user-entered food names

    if (href) {
      var link = document.createElement("a");
      link.className = "toast-link";
      link.href = href;
      link.textContent = strings.view || "View";
      body.appendChild(link);
    }

    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", strings.dismiss || "Dismiss");
    close.textContent = "×";
    close.addEventListener("click", function () { dismiss(toast); });

    toast.appendChild(icon);
    toast.appendChild(body);
    toast.appendChild(close);
    stack.appendChild(toast);

    // Next frame, so the browser paints the off-screen start position
    // before the transition to visible begins.
    window.requestAnimationFrame(function () {
      toast.classList.add("toast-in");
    });

    var timer = window.setTimeout(function () { dismiss(toast); }, AUTO_DISMISS_MS);

    // Pause the countdown while the pointer is over it — otherwise a long
    // message can disappear halfway through being read.
    toast.addEventListener("mouseenter", function () { window.clearTimeout(timer); });
    toast.addEventListener("mouseleave", function () {
      timer = window.setTimeout(function () { dismiss(toast); }, AUTO_DISMISS_MS);
    });
  }

  // ── 1. Lift server flash messages into toasts ──────────────────
  function convertFlashes() {
    var flashes = document.querySelectorAll(".flashes .flash");
    if (!flashes.length) return;
    flashes.forEach(function (flash) {
      var kind = flash.classList.contains("flash-error") ? "error" : "success";
      var textEl = flash.querySelector("span:last-child");
      showToast((textEl || flash).textContent.trim(), kind);
    });
    var wrap = document.querySelector(".flashes");
    if (wrap && wrap.parentNode) wrap.parentNode.removeChild(wrap);
  }

  // ── 2. Poll for expiry alerts ──────────────────────────────────
  var alertsUrl = stack.dataset.pollUrl;     // absent when logged out
  var badgeUrl = stack.dataset.alertsUrl;

  function updateBadge(count) {
    var link = document.querySelector('.nav-link[data-alerts-link]');
    if (!link) return;
    var badge = link.querySelector(".nav-badge");
    if (count > 0) {
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "nav-badge";
        link.appendChild(badge);
      }
      badge.textContent = count;
    } else if (badge) {
      badge.parentNode.removeChild(badge);
    }
  }

  function poll() {
    if (!alertsUrl) return;
    fetch(alertsUrl, { headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        // A redirect to the login page means the session expired; stop
        // polling rather than spraying errors into the console.
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) {
          throw new Error("not signed in");
        }
        return r.json();
      })
      .then(function (data) {
        (data.notifications || []).forEach(function (n, i) {
          // Stagger slightly so several alerts cascade instead of
          // appearing as one indistinguishable block.
          window.setTimeout(function () {
            showToast(n.text, n.type, badgeUrl);
          }, i * 350);
        });
        updateBadge(data.unread || 0);
      })
      .catch(function () {
        alertsUrl = null; // stop polling for the rest of this page view
      });
  }

  convertFlashes();
  poll();
  if (alertsUrl) window.setInterval(poll, POLL_INTERVAL_MS);

  // Exposed so other scripts (or a demo button) can raise a toast.
  window.showToast = showToast;
})();
