"""The tables. A migration is never edited once released: add another at the end."""

import sqlite3

MIGRATIONS = (
    """
    CREATE TABLE accounts (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        currency TEXT NOT NULL,
        zone TEXT NOT NULL,
        region TEXT NOT NULL,
        card TEXT NOT NULL DEFAULT '',
        opened_on TEXT NOT NULL,
        closed_on TEXT
    );
    CREATE TABLE subscriptions (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        plan TEXT NOT NULL,
        seats INTEGER NOT NULL CHECK (seats > 0),
        next_seats INTEGER,
        status TEXT NOT NULL,
        period_start TEXT NOT NULL,
        period_end TEXT NOT NULL,
        billing_day INTEGER NOT NULL,
        discount INTEGER NOT NULL DEFAULT 0,
        cancel_on TEXT
    );
    CREATE INDEX subscriptions_by_account ON subscriptions (account_id);
    CREATE TABLE status_changes (
        id INTEGER PRIMARY KEY,
        subscription_id INTEGER NOT NULL REFERENCES subscriptions (id),
        status TEXT NOT NULL,
        changed_on TEXT NOT NULL
    );
    CREATE TABLE invoices (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        subscription_id INTEGER REFERENCES subscriptions (id),
        status TEXT NOT NULL,
        currency TEXT NOT NULL,
        subtotal INTEGER NOT NULL,
        discount INTEGER NOT NULL,
        tax INTEGER NOT NULL,
        credit INTEGER NOT NULL,
        total INTEGER NOT NULL,
        issued_on TEXT NOT NULL,
        paid_on TEXT
    );
    CREATE TABLE invoice_lines (
        id INTEGER PRIMARY KEY,
        invoice_id INTEGER NOT NULL REFERENCES invoices (id),
        text TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        unit_amount INTEGER NOT NULL
    );
    CREATE TABLE payment_attempts (
        id INTEGER PRIMARY KEY,
        invoice_id INTEGER NOT NULL REFERENCES invoices (id),
        tried_at TEXT NOT NULL,
        succeeded INTEGER NOT NULL,
        message TEXT NOT NULL,
        receipt TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE credits (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        amount INTEGER NOT NULL,
        reason TEXT NOT NULL,
        given_on TEXT NOT NULL
    );
    CREATE TABLE coupons (
        code TEXT PRIMARY KEY,
        discount INTEGER NOT NULL,
        periods INTEGER NOT NULL,
        last_day TEXT
    );
    CREATE TABLE redemptions (
        subscription_id INTEGER PRIMARY KEY REFERENCES subscriptions (id),
        code TEXT NOT NULL REFERENCES coupons (code),
        periods_left INTEGER NOT NULL
    );
    CREATE TABLE retries (
        id INTEGER PRIMARY KEY,
        invoice_id INTEGER NOT NULL UNIQUE REFERENCES invoices (id),
        failures INTEGER NOT NULL,
        next_on TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE members (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        email TEXT NOT NULL,
        role TEXT NOT NULL,
        has_seat INTEGER NOT NULL DEFAULT 0,
        UNIQUE (account_id, email)
    );
    CREATE TABLE usage (
        id INTEGER PRIMARY KEY,
        subscription_id INTEGER NOT NULL REFERENCES subscriptions (id),
        units INTEGER NOT NULL,
        used_on TEXT NOT NULL,
        reference TEXT NOT NULL,
        invoice_id INTEGER REFERENCES invoices (id),
        UNIQUE (subscription_id, reference)
    );
    CREATE TABLE feature_cache (
        account_id INTEGER PRIMARY KEY REFERENCES accounts (id),
        features TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE events (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        data TEXT NOT NULL,
        happened_at TEXT NOT NULL
    );
    CREATE TABLE endpoints (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        url TEXT NOT NULL,
        secret TEXT NOT NULL
    );
    CREATE TABLE deliveries (
        id INTEGER PRIMARY KEY,
        event_id INTEGER NOT NULL REFERENCES events (id),
        endpoint_id INTEGER NOT NULL REFERENCES endpoints (id) ON DELETE CASCADE,
        failures INTEGER NOT NULL DEFAULT 0,
        next_at TEXT NOT NULL,
        done_at TEXT
    );
    CREATE TABLE notices (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        subscription_id INTEGER REFERENCES subscriptions (id),
        template TEXT NOT NULL,
        reference TEXT NOT NULL UNIQUE,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        send_on TEXT NOT NULL,
        sent_at TEXT
    );
    CREATE TABLE audit (
        id INTEGER PRIMARY KEY,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        detail TEXT NOT NULL,
        done_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE comments (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        author TEXT NOT NULL,
        text TEXT NOT NULL,
        written_at TEXT NOT NULL
    );
    CREATE TABLE addresses (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL UNIQUE REFERENCES accounts (id),
        company TEXT NOT NULL,
        street TEXT NOT NULL,
        postcode TEXT NOT NULL,
        city TEXT NOT NULL,
        tax_number TEXT NOT NULL
    );
    CREATE TABLE api_keys (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        name TEXT NOT NULL,
        ending TEXT NOT NULL,
        digest TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        revoked_at TEXT
    );
    CREATE INDEX notices_to_send ON notices (send_on) WHERE sent_at IS NULL;
    CREATE INDEX deliveries_to_make ON deliveries (next_at) WHERE done_at IS NULL;
    """,
    """
    CREATE TABLE pauses (
        id INTEGER PRIMARY KEY,
        account_id INTEGER NOT NULL REFERENCES accounts (id),
        subscription_id INTEGER NOT NULL REFERENCES subscriptions (id),
        invoice_id INTEGER NOT NULL REFERENCES invoices (id),
        months INTEGER NOT NULL,
        note TEXT NOT NULL,
        paused_on TEXT NOT NULL,
        resume_on TEXT NOT NULL,
        resumed_on TEXT
    );
    CREATE INDEX pauses_by_subscription ON pauses (subscription_id);
    """,
)


def migrate(db: sqlite3.Connection) -> None:
    done = db.execute("PRAGMA user_version").fetchone()[0]
    for number, script in enumerate(MIGRATIONS[done:], start=done + 1):
        db.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")
