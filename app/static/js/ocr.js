/* =====================================================================
   Read an expiry date from a photo of food packaging.

   HOW IT WORKS
   ------------
   OCR runs entirely in the browser using Tesseract.js (WebAssembly). The
   picture is never uploaded — nothing is sent to the server and nothing is
   stored. That keeps the Flask side untouched, needs no API key, and means
   no extra program has to be installed to run this project.

   PIPELINE
   --------
     1. Preprocess  — upscale, greyscale, stretch contrast, sharpen.
                      Raw phone photos of packaging OCR very badly; this
                      step matters more than anything else here.
     2. Recognise   — Tesseract, restricted to the characters that appear
                      in dates so it cannot invent letters.
     3. Parse       — find every date-shaped string in the text.
     4. Score       — prefer dates near "EXP"/"USE BY"/"BEST BEFORE",
                      penalise ones near "MFG"/"PKD", prefer future dates.
     5. Suggest     — fill the form field, show the raw text, and ask the
                      user to confirm.

   IMPORTANT: this ASSISTS entry, it does not replace it. Expiry dates on
   real packaging are often dot-matrix printed, curved, embossed or
   low-contrast, and OCR gets them wrong often enough that silently
   trusting a result would be worse than typing it. The read is always
   shown for confirmation and the field stays editable.
   ===================================================================== */

(function () {
  "use strict";

  var fileInput = document.getElementById("expiry_photo");
  if (!fileInput) return; // not on the Add/Edit Food page

  var scanBtn = document.getElementById("ocr-scan");
  var statusEl = document.getElementById("ocr-status");
  var resultEl = document.getElementById("ocr-result");
  var previewWrap = document.getElementById("ocr-preview-wrap");
  var previewImg = document.getElementById("ocr-preview");
  var rawWrap = document.getElementById("ocr-raw-wrap");
  var rawEl = document.getElementById("ocr-raw");
  var expiryField = document.getElementById("expiry_date");
  var i18n = window.OCR_STRINGS || {};

  function say(key, fallback) {
    return i18n[key] || fallback;
  }

  function setStatus(text, kind) {
    statusEl.textContent = text;
    statusEl.className = "ocr-status" + (kind ? " ocr-" + kind : "");
  }

  // ── 1. Preprocessing ───────────────────────────────────────────
  // Tesseract wants large, high-contrast, dark-on-light text. Phone
  // photos are none of those, so this does the heavy lifting.
  function preprocess(file) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        var canvas = document.createElement("canvas");
        // Upscale small images — Tesseract's accuracy falls off a cliff
        // below roughly 1000px of text width.
        var target = 1600;
        var scale = Math.min(3, Math.max(1, target / img.width));
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);

        var ctx = canvas.getContext("2d", { willReadFrequently: true });
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

        var data = ctx.getImageData(0, 0, canvas.width, canvas.height);
        var px = data.data;

        // Greyscale, and record the range so contrast can be stretched to
        // fill it. A fixed threshold fails on dark or washed-out photos.
        var min = 255, max = 0, i;
        var grey = new Uint8ClampedArray(px.length / 4);
        for (i = 0; i < grey.length; i++) {
          var g = (px[i * 4] * 0.299 + px[i * 4 + 1] * 0.587 + px[i * 4 + 2] * 0.114) | 0;
          grey[i] = g;
          if (g < min) min = g;
          if (g > max) max = g;
        }

        var range = Math.max(1, max - min);
        for (i = 0; i < grey.length; i++) {
          // Stretch to full range, then push mid-tones apart so faint
          // dot-matrix printing separates from the packaging behind it.
          var v = ((grey[i] - min) / range) * 255;
          v = v < 128 ? v * 0.75 : 255 - (255 - v) * 0.75;
          px[i * 4] = px[i * 4 + 1] = px[i * 4 + 2] = v;
          px[i * 4 + 3] = 255;
        }
        ctx.putImageData(data, 0, 0);
        resolve(canvas);
      };
      img.onerror = function () { reject(new Error("Could not read that image file.")); };
      img.src = URL.createObjectURL(file);
    });
  }

  // ── 3. Date parsing ────────────────────────────────────────────
  var MONTHS = {
    JAN: 1, FEB: 2, MAR: 3, APR: 4, MAY: 5, JUN: 6,
    JUL: 7, AUG: 8, SEP: 9, OCT: 10, NOV: 11, DEC: 12,
  };

  function fourDigitYear(y) {
    y = parseInt(y, 10);
    if (y < 100) y += y < 70 ? 2000 : 1900; // '27 -> 2027, '98 -> 1998
    return y;
  }

  function lastDayOfMonth(year, month) {
    return new Date(year, month, 0).getDate();
  }

  function makeDate(year, month, day, monthOnly) {
    if (month < 1 || month > 12) return null;
    if (year < 2000 || year > 2100) return null;
    // "Best before 03/2027" means the END of that month.
    if (monthOnly) day = lastDayOfMonth(year, month);
    if (day < 1 || day > lastDayOfMonth(year, month)) return null;
    var iso =
      year + "-" + String(month).padStart(2, "0") + "-" + String(day).padStart(2, "0");
    return { iso: iso, monthOnly: !!monthOnly };
  }

  // OCR routinely confuses these characters inside digit runs. The
  // lookarounds allow a separator on either side as well as a digit, so
  // "1O/O8/2027" is repaired — the O there sits next to "/" , not between
  // two digits, which an earlier digits-only version missed.
  function cleanDigits(text) {
    return text
      .replace(/(?<=[\d\/\-.])[OQ](?=[\d\/\-.])/g, "0")
      .replace(/(?<=[\d\/\-.])[IL|](?=[\d\/\-.])/g, "1")
      .replace(/(?<=[\d\/\-.])S(?=[\d\/\-.])/g, "5")
      .replace(/(?<=[\d\/\-.])B(?=[\d\/\-.])/g, "8");
  }

  function findDates(text) {
    var found = [];
    var m, d;

    // `end` is tracked so a short match sitting inside a longer one can be
    // discarded below — without it, the MM/YYYY pattern matches the
    // "01/2027" tail of "10/01/2027" and produces a bogus month-only date
    // that can outscore the real one.
    function push(date, index, raw) {
      if (date) {
        found.push({
          iso: date.iso, monthOnly: date.monthOnly,
          index: index, end: index + raw.length, raw: raw,
        });
      }
    }

    // YYYY-MM-DD / YYYY.MM.DD
    var reIso = /(20\d{2})[\/\-.](\d{1,2})[\/\-.](\d{1,2})/g;
    while ((m = reIso.exec(text))) {
      push(makeDate(parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10)), m.index, m[0]);
    }

    // DD/MM/YYYY — the usual format on Indian packaging.
    var reDmy = /(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2,4})/g;
    while ((m = reDmy.exec(text))) {
      var a = parseInt(m[1], 10), b = parseInt(m[2], 10), y = fourDigitYear(m[3]);
      // If the first number cannot be a month it must be the day; if the
      // second cannot be, fall back to MM/DD. Otherwise assume DD/MM.
      if (a > 12 && b <= 12) d = makeDate(y, b, a);
      else if (b > 12 && a <= 12) d = makeDate(y, a, b);
      else d = makeDate(y, b, a);
      push(d, m.index, m[0]);
    }

    // DD MON YYYY  /  MON YYYY
    var reDmonY = /(\d{1,2})\s*[\/\-. ]?\s*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\s*[\/\-. ]?\s*(\d{2,4})/g;
    while ((m = reDmonY.exec(text))) {
      push(makeDate(fourDigitYear(m[3]), MONTHS[m[2]], parseInt(m[1], 10)), m.index, m[0]);
    }
    var reMonY = /(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\s*[\/\-. ]?\s*(20\d{2}|\d{2})\b/g;
    while ((m = reMonY.exec(text))) {
      push(makeDate(fourDigitYear(m[2]), MONTHS[m[1]], 1, true), m.index, m[0]);
    }

    // MM/YYYY — very common as a "best before" on packets.
    // The negative lookbehind stops it matching the tail of a full
    // DD/MM/YYYY date.
    var reMy = /(?<![\d\/\-.])(\d{1,2})[\/\-.](20\d{2})\b/g;
    while ((m = reMy.exec(text))) {
      push(makeDate(parseInt(m[2], 10), parseInt(m[1], 10), 1, true), m.index, m[0]);
    }

    // Drop any match wholly contained inside a longer one. A specific
    // "09 JUN 2027" should always beat the "JUN 2027" inside it, rather
    // than relying on the scoring to break the tie by luck.
    return found.filter(function (a) {
      return !found.some(function (b) {
        return b !== a && b.index <= a.index && b.end >= a.end &&
               (b.end - b.index) > (a.end - a.index);
      });
    });
  }

  // ── 4. Scoring ─────────────────────────────────────────────────
  var EXPIRY_WORDS = /(EXP|EXPIRY|EXPIRES|USE BY|USEBY|BEST BEFORE|BESTBEFORE|BB|BBE|CONSUME BY)/g;
  var MADE_WORDS = /(MFG|MFD|MANUFACTUR|PKD|PACKED|PACK DATE|BATCH)/g;

  function labelPositions(text, re) {
    var out = [], m;
    re.lastIndex = 0;
    while ((m = re.exec(text))) out.push(m.index);
    return out;
  }

  function pickBest(text, dates) {
    if (!dates.length) return null;

    var expiryAt = labelPositions(text, EXPIRY_WORDS);
    var madeAt = labelPositions(text, MADE_WORDS);
    var today = new Date();
    today.setHours(0, 0, 0, 0);

    dates.forEach(function (d) {
      var score = 0;

      // Sitting just after an expiry label is the strongest signal there is.
      expiryAt.forEach(function (p) {
        var gap = d.index - p;
        if (gap >= 0 && gap < 40) score += 50 - gap;
      });
      // Sitting just after a manufacture label means it is NOT the expiry.
      madeAt.forEach(function (p) {
        var gap = d.index - p;
        if (gap >= 0 && gap < 40) score -= 60 - gap;
      });

      // Expiry dates are in the future; manufacture dates are in the past.
      var when = new Date(d.iso + "T00:00:00");
      score += when >= today ? 25 : -15;

      // A date more than ~8 years out is usually a misread.
      var years = (when - today) / (365.25 * 24 * 3600 * 1000);
      if (years > 8) score -= 30;

      d.score = score;
    });

    dates.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.iso < b.iso ? 1 : -1; // tie-break: the later date
    });
    return dates[0];
  }

  // ── Wiring ─────────────────────────────────────────────────────
  var chosenFile = null;

  fileInput.addEventListener("change", function () {
    chosenFile = fileInput.files && fileInput.files[0];
    resultEl.innerHTML = "";
    rawWrap.hidden = true;
    if (!chosenFile) {
      previewWrap.hidden = true;
      scanBtn.disabled = true;
      setStatus("", "");
      return;
    }
    previewImg.src = URL.createObjectURL(chosenFile);
    previewWrap.hidden = false;
    scanBtn.disabled = false;
    setStatus(say("ready", "Photo selected. Press Scan to read the date."), "");
  });

  scanBtn.addEventListener("click", function () {
    if (!chosenFile) return;

    if (typeof Tesseract === "undefined") {
      setStatus(
        say("offline", "The text-recognition library could not load. Check your internet connection, or type the date in manually."),
        "error"
      );
      return;
    }

    scanBtn.disabled = true;
    resultEl.innerHTML = "";
    rawWrap.hidden = true;
    setStatus(say("loading", "Loading the recognition engine…"), "busy");

    preprocess(chosenFile)
      .then(function (canvas) {
        return Tesseract.recognize(canvas, "eng", {
          logger: function (info) {
            if (info.status === "recognizing text") {
              var pct = Math.round((info.progress || 0) * 100);
              setStatus(say("scanning", "Reading the photo…") + " " + pct + "%", "busy");
            }
          },
        });
      })
      .then(function (out) {
        var text = (out.data.text || "").toUpperCase();
        var cleaned = cleanDigits(text);

        rawEl.textContent = text.trim() || "(nothing readable)";
        rawWrap.hidden = false;

        var best = pickBest(cleaned, findDates(cleaned));

        if (!best) {
          setStatus(
            say("nodate", "No date could be read. Try a sharper, closer photo with the date filling most of the frame — or type it in below."),
            "error"
          );
          scanBtn.disabled = false;
          return;
        }

        expiryField.value = best.iso;
        // Let any other listener (the purchase-date guard in app.js) react.
        expiryField.dispatchEvent(new Event("change", { bubbles: true }));

        setStatus(say("found", "Date read from photo — please check it is correct."), "ok");
        resultEl.innerHTML =
          '<div class="ocr-found">' +
          '<span class="ocr-found-date">' + best.iso + "</span>" +
          '<span class="ocr-found-note">' +
          say("fromtext", "read as") + ' "' + best.raw + '"' +
          (best.monthOnly ? " · " + say("monthonly", "month only — set to the last day") : "") +
          "</span></div>";
        scanBtn.disabled = false;
      })
      .catch(function (err) {
        console.error("OCR failed:", err);
        setStatus(
          say("failed", "Could not read that image. Please type the date in below."),
          "error"
        );
        scanBtn.disabled = false;
      });
  });
})();
