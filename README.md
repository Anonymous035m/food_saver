# Food Waste Reduction & Expiry Management System

**Save Food. Make an Impact.**

A web application that helps people track the food in their kitchen, warns
them before anything expires, suggests recipes that use up what is about to
turn, and lets them pass surplus food to their community instead of binning
it.

Built with Flask, SQLite and vanilla JavaScript. No build step, no frontend
framework — clone it, run two commands, and it works.

---

## Running it

```bash
cd fwr-ems

# 1. Install the two dependencies
pip install -r requirements.txt

# 2. Create the database and load the demo data
python seed.py

# 3. Start the server
python run.py
```

Open **http://127.0.0.1:5000**

### Demo accounts

| Email | Password | Who they are |
|---|---|---|
| `priya@example.com` | `password123` | Main demo account — 22 food items, full history |
| `arjun@example.com` | `password123` | Second user, shares food with the community |
| `neha@example.com`  | `password123` | Third user, has a completed rescue |

Log in as **Priya** for the fullest demonstration.

> `seed.py` drops and recreates every table. Run it again at any point to
> get back to a clean demo state.

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Flask 3 | Small, readable, the standard teaching framework |
| Database | SQLite via Python's built-in `sqlite3` | No server to install; every query is visible SQL rather than ORM magic |
| Frontend | HTML, CSS, vanilla JavaScript | No build tooling to explain or break |
| Charts | Chart.js 4 (CDN) | Four charts on the dashboard |
| Passwords | Werkzeug `generate_password_hash` | Salted hashing, never plain text |

---

## Folder structure

```
fwr-ems/
├── run.py                  Entry point — python run.py
├── seed.py                 Creates tables + loads demo data
├── requirements.txt
│
├── app/
│   ├── __init__.py         Application factory, config, blueprint wiring
│   ├── schema.sql          All six tables
│   ├── db.py               Connection handling + query helpers
│   ├── utils.py            Expiry rules, @login_required, notifications
│   │
│   ├── auth.py             Sign up / log in / log out
│   ├── main.py             Landing, dashboard, Use It Soon, alerts, profile, analytics API
│   ├── inventory.py        Food CRUD, search and filter
│   ├── community.py        Food sharing and rescue requests
│   │
│   ├── templates/          11 Jinja templates, all extending base.html
│   └── static/
│       ├── css/style.css   Whole design system in one file
│       ├── js/app.js       Mobile nav, confirmations, filter auto-submit
│       ├── js/charts.js    Chart.js dashboard charts
│       └── uploads/        Share photos uploaded by users
│
└── instance/
    └── fwrems.sqlite       The database (created by seed.py, gitignored)
```

The code is split into four **blueprints** — one per area of the site — so
no single file grows past about 300 lines.

---

## Database

Six tables, as specified.

| Table | Holds |
|---|---|
| `users` | Name, email, hashed password |
| `food_items` | A user's private inventory |
| `recipes` | 15 predefined recipes (shared, not owned by anyone) |
| `food_shares` | Surplus food offered to the community |
| `rescue_requests` | Who asked for which listing |
| `notifications` | In-app expiry alerts |

Dates are stored as `TEXT` in `YYYY-MM-DD` format. SQLite has no real date
type, but this format compares and sorts correctly as plain text, which
keeps the queries simple.

---

## How the main pieces work

### Expiry status is calculated, never stored

```python
def compute_status(expiry_date):
    remaining = days_until(expiry_date)
    if remaining < 0:                  return "expired"        # 🔴
    if remaining <= 3:                 return "expiring_soon"  # 🟡
    return "fresh"                                             # 🟢
```

Status lives in `app/utils.py` and is worked out fresh on every page load.
Storing it in a column would be faster, but it would go stale the moment
the date rolled over at midnight and would need a scheduled job to stay
honest. Calculating it on demand means it is always right.

### Notifications

`refresh_notifications()` runs when the dashboard or alerts page loads and
inserts one alert per item that needs attention:

- expiring within 3 days → *"Your Paneer expires in 3 days. Plan a meal around it."*
- expiring tomorrow → *"Your bread expires tomorrow. Consider using or sharing it."*
- already expired → *"Your Spinach has expired. Please dispose of it safely or compost it."*

Each `(item, type)` pair is only ever inserted once, so revisiting the
dashboard does not pile up duplicates. The same item can still raise a
second alert later when it moves from *expiring soon* to *expired*, because
that is a different type.

### Recipe matching — no AI

Each recipe stores a comma-separated ingredient list. "Use It Soon" takes
the food that is close to expiring and scores every recipe by how many of
its ingredients the user already has, using a plain substring comparison.
Recipes scoring zero are hidden; the rest sort by best match, then by
shortest cooking time.

### Food rescue lifecycle

```
available → requested → accepted → collected → rescued
```

The donor drives the transitions after a request arrives, because only they
know whether the food was actually handed over. Listings whose date passes
are marked `expired` rather than deleted — deleting them would also destroy
the attached rescue requests and the donor's history.

### Money saved and waste reduction

Marking an item **Used** is what makes the analytics mean something:

- **Money saved** = total cost of items marked used
- **Value wasted** = total cost of items that expired unused
- **Waste reduction %** = used ÷ (used + expired)

Items still sitting in the fridge are excluded from the percentage — their
outcome is not decided yet.

---

## Pop-up notifications (toasts)

Messages slide in at the top-right and disappear after about six seconds.
Two sources feed the same stack, so everything in the app announces itself
the same way:

1. **Flash messages** — the server's reply to an action ("Milk added to your
   inventory").
2. **Expiry alerts** — polled from `/api/notifications/poll` on page load and
   then every two minutes, so an alert can surface while you are sitting on
   *any* page, not only the dashboard.

Toasts are colour-coded by type (green for success, amber for expiring soon,
red for expired), carry a **View** link through to the alerts page, can be
dismissed with the ×, and pause their countdown while the pointer is over
them so a long message cannot vanish mid-sentence.

### The part that needed a database column

`notifications` has **`is_toasted`** alongside `is_read`. They are different
questions:

| Column | Means |
|---|---|
| `is_toasted` | This alert has already popped up — never pop it again |
| `is_read` | The user has actually opened and read it |

Without `is_toasted`, every alert would pop up again on every single page
load. Keeping it separate from `is_read` means a toast appearing does not
silently mark the alert as read — it stays in the nav badge until the user
really looks at it.

The poll returns at most four alerts per call and staggers them, so a backlog
cascades in gently instead of burying the page.

### Degrades without JavaScript

Flash messages are rendered inline in the HTML first; the script then lifts
them into toasts and removes the inline block. With JavaScript disabled they
simply stay where they are and remain readable — nothing is lost.

## Expiry-date photo scanner (OCR)

On the Add/Edit Food page there is a panel above the form: take a photo of
the printed expiry date and it fills the Expiry Date field for you.

**Where it runs.** Entirely in the browser, using Tesseract.js
(WebAssembly) loaded from a CDN. Three consequences, all deliberate:

- **No extra install** — you do not have to put the Tesseract program on
  your machine, so the project still runs with just `pip install -r requirements.txt`.
- **No API key** — the brief asked for no AI dependency, and this keeps it.
- **The photo never leaves your device.** It is not uploaded and not stored.
  The file input sits deliberately *outside* the `<form>` element, so
  submitting the form does not post the picture.

### The pipeline (`static/js/ocr.js`)

1. **Preprocess** — upscale to ~1600px, greyscale, stretch contrast to the
   image's actual range, push mid-tones apart. This step matters more than
   anything else; raw phone photos OCR very badly.
2. **Recognise** — Tesseract reads the text.
3. **Parse** — find every date-shaped string. Handles `DD/MM/YYYY`,
   `DD-MM-YY`, `YYYY-MM-DD`, `DD MON YYYY`, `MON YYYY` and `MM/YYYY`.
4. **Score** — prefer dates next to `EXP` / `USE BY` / `BEST BEFORE`,
   penalise ones next to `MFG` / `PKD` / `BATCH`, prefer future dates,
   distrust anything more than ~8 years out.
5. **Suggest** — fill the field, show the date it read and the raw text it
   saw, and ask the user to confirm.

Two details worth explaining in a viva:

- **`MM/YYYY` means the end of that month.** "Best before 03/2027" becomes
  `2027-03-31`, not the 1st — that is what the label actually promises.
- **Manufacture dates are the main trap.** Packaging usually prints both,
  so the label-proximity scoring is what stops it reading `MFG 10/01/2025`
  as the expiry.

### It assists, it does not decide

Expiry dates on real packaging are often dot-matrix printed, embossed,
curved or low-contrast, and OCR gets them wrong often enough that silently
trusting the result would be worse than typing it. So the panel always shows
what it read, exposes the raw OCR text so a wrong read is explainable rather
than mysterious, and leaves the date field editable. Clean printed dates
work well; a crumpled foil packet often will not.

### Tested

A unit test covers the parser (19 cases: every supported format, picking
EXP over MFG, OCR character confusions like `1O/O8` → `10/08`, and
rejecting impossible dates such as day 45). An end-to-end browser test
generates label images, uploads them, and checks the field actually fills,
that `MFG` is ignored, that month-only dates resolve to the last day, that
the scanned date survives saving, and that no photo lands on the server.

Building that unit test was worth it — the first version of the parser
failed 4 of the 19 cases, including reading `MFG 10/01/2025 EXP 10/01/2027`
as `2027-01-31`, because the `MM/YYYY` pattern was matching the `01/2027`
tail inside the full date.

## Languages (English, Hindi, Kannada)

A language switcher sits in the navigation on every page, including before
you log in — a community site has to be readable by someone deciding whether
to sign up.

**How it works** — `app/translations.py` holds one dictionary per language
(250 interface strings each) plus a `translate()` lookup. The app factory
injects a `t()` function into every template, so markup reads:

```jinja
<h1>{{ t('inv.title') }}</h1>
```

No Flask-Babel, no `.po`/`.mo` files to compile, no extra dependency —
deliberately, so the whole mechanism is readable Python you can explain.

**Adding a fourth language** is two steps: copy the `"en"` dictionary, translate
the values, and add one entry to `LANGUAGES`. Nothing else changes.

### What is and is not translated

| Translated | Left as-is |
|---|---|
| All page text, buttons, labels, table headers, empty states | Food names, notes, pickup locations — data the user typed |
| Status pills, and the lifecycle states of shares and requests | Flash messages ("Welcome back…", validation errors) |
| Relative expiry wording ("Expires tomorrow", "2 days left") | |
| Category and storage names, in tables and in dropdowns | |
| Chart labels and legends | |
| Expiry alert messages | Community rescue alerts (they embed two names) |

Categories are stored in the database in English as one canonical value and
translated only for display — so switching language never rewrites data.

**Expiry alerts are rebuilt at display time**, not stored as finished
sentences. The `notifications` table keeps a `type` and a `subject` (the food
name); the template reassembles the sentence in whichever language the reader
has chosen. Storing the English sentence would have frozen each alert in the
language that was active when it was created.

### Two details worth knowing

**Fonts.** Poppins and Inter contain no Devanagari or Kannada glyphs — without
Noto, those languages render as tofu boxes. All four families load on every
page rather than just the active language's, because the switcher always
shows "हिन्दी" and "ಕನ್ನಡ" whatever you are reading. Google Fonts subsets by
unicode-range, so a page only downloads the glyphs it actually paints.

**Language survives login.** `session.clear()` on sign-in is deliberate — it
prevents session fixation — but it also wiped the language choice, dropping a
Hindi reader back into English the moment they logged in. `reset_session_keeping_language()`
in `auth.py` carries the preference across; language is a display preference,
not a credential.

> The Hindi and Kannada strings should be reviewed by a native speaker before
> submission. Short interface labels are reliable, but longer sentences can
> read stiffly.

## Privacy

Every inventory and profile query filters on `user_id`:

```python
"SELECT * FROM food_items WHERE id = ? AND user_id = ?"
```

That second condition is what makes an inventory private. Without it,
changing the number in the URL would show someone else's fridge. Requests
for another user's item return **404**, which also avoids revealing that the
id exists at all.

This is verified, not assumed — see the testing section below.

---

## Features checklist

| Requirement | Where |
|---|---|
| Landing page, tagline, How It Works, Benefits | `templates/landing.html` |
| Sign up / Login / Logout with hashing + validation | `auth.py` |
| Dashboard with 5 summary cards + Expiring Soon | `main.py`, `templates/dashboard.html` |
| Food CRUD with all 9 fields | `inventory.py` |
| Search and filter (text, category, status, storage) | `inventory.py` → `index()` |
| Automatic 🟢🟡🔴 status | `utils.py` → `compute_status()` |
| Expiry alerts, 3 types | `utils.py` → `refresh_notifications()` |
| Use It Soon + recipe suggestions | `main.py` → `use_it_soon()` |
| Food sharing with optional image | `community.py` → `share()` |
| Rescue requests with full lifecycle | `community.py` → `update_request()` |
| Profile with waste reduction % | `main.py` → `profile()` |
| Analytics (4 Chart.js charts) | `/api/analytics` + `static/js/charts.js` |
| Six SQLite tables | `schema.sql` |
| Realistic demo data | `seed.py` |

---

## Design

| Colour | Hex | Used for |
|---|---|---|
| Forest Green | `#2D6A4F` | Primary — buttons, active nav, headings |
| Sage Green | `#95D5B2` | Secondary — chart fills, highlights |
| Warm Cream | `#FAF7F0` | Page background |
| White | `#FFFFFF` | Cards |
| Dark Charcoal | `#2B2D2A` | Text |
| Green | `#40916C` | Fresh / success |
| Amber | `#E9A13B` | Expiring soon |
| Soft Red | `#D9654F` | Expired / danger |

**Poppins** for headings and buttons, **Inter** for body text, both from
Google Fonts. All colours are CSS custom properties at the top of
`style.css`, so the whole palette can be changed in one place.

Fully responsive: tested at 1280px and 390px with no horizontal overflow on
any page. Tables scroll inside their own container rather than pushing the
page sideways, and the navigation collapses to a toggle below 860px.

---

## Testing

The app was verified end to end against a running server — **60 automated
checks, all passing**:

- Landing page content; auth guard redirects when logged out
- Signup validation (short name, bad email, short password, mismatch)
- Login rejects a wrong password; accepts the right one
- All 5 dashboard cards, the expiring table, and 4 chart canvases
- `/api/analytics` returns correctly scoped JSON
- Full inventory CRUD: add, edit, mark used, delete
- Add rejects a blank name and a non-numeric quantity
- Search, category filter, status filter, empty state
- Status correctness: a past date is Expired, today is Expiring Soon, a far
  future date is Fresh
- Alerts generated with the exact wording from the specification
- Community listing, requesting, and the requests page
- All profile statistics
- **Privacy:** a second user cannot see the first user's items, cannot reach
  one by id (404), cannot delete one (404), and their analytics are scoped
  to their own data

---

## Possible extensions

Deliberately out of scope, but natural next steps:

- Email or push notifications instead of in-app only
- Barcode scanning to add items faster
- A map view for pickup locations
- Household accounts with a shared inventory
- Carbon-footprint estimates alongside money saved
