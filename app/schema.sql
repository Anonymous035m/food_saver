-- =====================================================================
--  Food Waste Reduction & Expiry Management System — database schema
--
--  Six tables, as per the project specification:
--    users, food_items, recipes, food_shares, rescue_requests, notifications
--
--  Dates are stored as TEXT in 'YYYY-MM-DD' format. SQLite has no real
--  DATE type, but this format sorts and compares correctly as plain text
--  ('2026-01-05' < '2026-02-01'), which keeps the queries simple.
-- =====================================================================

DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS rescue_requests;
DROP TABLE IF EXISTS food_shares;
DROP TABLE IF EXISTS recipes;
DROP TABLE IF EXISTS food_items;
DROP TABLE IF EXISTS users;

-- ── Users ────────────────────────────────────────────────────────────
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    -- Never the password itself. Werkzeug stores a salted hash here.
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ── Food items (a user's private inventory) ──────────────────────────
CREATE TABLE food_items (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL,
    name             TEXT    NOT NULL,
    category         TEXT    NOT NULL,
    quantity         REAL    NOT NULL DEFAULT 1,
    unit             TEXT    NOT NULL DEFAULT 'pcs',
    purchase_date    TEXT,
    expiry_date      TEXT    NOT NULL,
    storage_location TEXT    NOT NULL DEFAULT 'Refrigerator',
    estimated_cost   REAL    NOT NULL DEFAULT 0,
    notes            TEXT,
    -- Set to 1 when the user marks the item as eaten/used. This is what
    -- drives "money saved" and the waste-reduction percentage.
    is_consumed      INTEGER NOT NULL DEFAULT 0,
    consumed_at      TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX idx_food_items_user ON food_items (user_id);
CREATE INDEX idx_food_items_expiry ON food_items (expiry_date);

-- ── Recipes (shared reference data, not owned by any user) ───────────
CREATE TABLE recipes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    -- Comma-separated lowercase ingredient names. Kept as plain text so
    -- matching is a simple substring check that is easy to explain.
    ingredients  TEXT NOT NULL,
    steps        TEXT NOT NULL,
    cooking_time INTEGER NOT NULL,          -- minutes
    category     TEXT NOT NULL
);

-- ── Food shares (surplus food offered to the community) ──────────────
CREATE TABLE food_shares (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,       -- the donor
    food_name       TEXT    NOT NULL,
    quantity        TEXT    NOT NULL,
    category        TEXT    NOT NULL,
    expiry_date     TEXT    NOT NULL,
    pickup_location TEXT    NOT NULL,
    description     TEXT,
    image_filename  TEXT,                   -- optional, lives in static/uploads
    -- Lifecycle: available → requested → accepted → collected → rescued
    -- Plus 'expired' for listings whose expiry date has passed.
    status          TEXT    NOT NULL DEFAULT 'available',
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX idx_food_shares_status ON food_shares (status);

-- ── Rescue requests (someone asking for a shared item) ───────────────
CREATE TABLE rescue_requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    share_id     INTEGER NOT NULL,
    requester_id INTEGER NOT NULL,
    message      TEXT,
    -- pending → accepted → collected, or rejected
    status       TEXT    NOT NULL DEFAULT 'pending',
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (share_id)     REFERENCES food_shares (id) ON DELETE CASCADE,
    FOREIGN KEY (requester_id) REFERENCES users (id)       ON DELETE CASCADE
);

CREATE INDEX idx_rescue_requests_share ON rescue_requests (share_id);

-- ── Notifications (in-app expiry alerts) ─────────────────────────────
CREATE TABLE notifications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    -- English wording, written when the alert is created. Kept as the
    -- fallback for alert types that are not translatable from a template.
    message      TEXT    NOT NULL,
    -- 'expiring_soon' | 'expiring_tomorrow' | 'expired' | 'rescue'
    type         TEXT    NOT NULL,
    -- The food item's name on its own. Expiry alerts are rebuilt in the
    -- viewer's language at display time from `type` + `subject`, so the
    -- same alert reads correctly in English, Hindi or Kannada. Storing
    -- only the finished English sentence would have frozen the language
    -- at the moment the alert was created.
    subject      TEXT,
    food_item_id INTEGER,
    is_read      INTEGER NOT NULL DEFAULT 0,
    -- Set once the alert has been shown as a pop-up toast. Separate from
    -- is_read on purpose: a toast appearing is not the same as the user
    -- having read it, so the alert still counts in the nav badge until
    -- they actually open it. Without this flag the same alert would pop
    -- up again on every single page load.
    is_toasted   INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX idx_notifications_user ON notifications (user_id, is_read);
