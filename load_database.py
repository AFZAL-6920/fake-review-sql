#!/usr/bin/env python3
"""
Build fake_reviews.db from enhanced_fake_review_dataset.csv.

The CSV is flat: one row per review, with the product name repeated on every
row. This script normalises it into two tables:

    products (product_id PK, product_name UNIQUE)
    reviews  (review_id PK, product_id FK -> products)

Usage:
    python3 load_database.py [path/to/enhanced_fake_review_dataset.csv]

Standard library only, no third-party packages required.
"""

import csv
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    BASE_DIR, "enhanced_fake_review_dataset.csv"
)
DB_PATH = os.path.join(BASE_DIR, "fake_reviews.db")

SCHEMA = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS products;

CREATE TABLE products (
    product_id    INTEGER PRIMARY KEY,
    product_name  TEXT    NOT NULL UNIQUE
);

CREATE TABLE reviews (
    review_id          INTEGER PRIMARY KEY,
    product_id         INTEGER NOT NULL REFERENCES products(product_id),
    review_text        TEXT    NOT NULL,
    label              TEXT    NOT NULL CHECK (label IN ('Fake', 'Genuine')),
    review_date        TEXT    NOT NULL,          -- ISO 8601: YYYY-MM-DD
    reviewer_city      TEXT    NOT NULL,
    reviewer_country   TEXT    NOT NULL,
    reviewer_location  TEXT    NOT NULL,          -- "City, Country" as supplied
    word_count         INTEGER NOT NULL,
    char_count         INTEGER NOT NULL,
    sentiment_polarity REAL    NOT NULL,
    day_of_week        TEXT    NOT NULL,
    label_encoded      INTEGER NOT NULL CHECK (label_encoded IN (0, 1)),
    is_duplicate       INTEGER NOT NULL CHECK (is_duplicate IN (0, 1))
);

CREATE INDEX idx_reviews_product ON reviews(product_id);
CREATE INDEX idx_reviews_date    ON reviews(review_date);
CREATE INDEX idx_reviews_label   ON reviews(label);
"""


def as_bool_int(value):
    """The CSV stores True/False; SQLite has no boolean type, so store 0/1."""
    return 1 if str(value).strip().lower() == "true" else 0


def main():
    if not os.path.exists(CSV_PATH):
        sys.exit(f"CSV not found: {CSV_PATH}")

    with open(CSV_PATH, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        sys.exit("CSV is empty")

    # Surrogate keys for the dimension table, assigned in alphabetical order so
    # that a rebuild always produces the same product_id values.
    names = sorted({r["Product_Name"].strip() for r in rows})
    product_ids = {name: i + 1 for i, name in enumerate(names)}

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA)

        conn.executemany(
            "INSERT INTO products (product_id, product_name) VALUES (?, ?)",
            [(pid, name) for name, pid in product_ids.items()],
        )

        conn.executemany(
            """INSERT INTO reviews (
                   review_id, product_id, review_text, label, review_date,
                   reviewer_city, reviewer_country, reviewer_location,
                   word_count, char_count, sentiment_polarity, day_of_week,
                   label_encoded, is_duplicate
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    int(r["Review_ID"]),
                    product_ids[r["Product_Name"].strip()],
                    r["Review_Text"],
                    r["Label"],
                    r["Review_Date"],
                    r["Reviewer_City"],
                    r["Reviewer_Country"],
                    r["Reviewer_Location"],
                    int(r["Review_Word_Count"]),
                    int(r["Review_Char_Count"]),
                    float(r["Sentiment_Polarity"]),
                    r["Review_DayOfWeek"],
                    int(r["Label_Encoded"]),
                    as_bool_int(r["Is_Duplicate_Review"]),
                )
                for r in rows
            ],
        )
        conn.commit()

        # ---- load verification -------------------------------------------------
        csv_rows = len(rows)
        db_rows = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        n_products = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        orphans = conn.execute(
            """SELECT COUNT(*) FROM reviews r
               LEFT JOIN products p ON p.product_id = r.product_id
               WHERE p.product_id IS NULL"""
        ).fetchone()[0]
        print(f"CSV rows read       : {csv_rows}")
        print(f"reviews rows loaded : {db_rows}")
        print(f"products rows loaded: {n_products}")
        print(f"orphan reviews      : {orphans}")
        if db_rows != csv_rows or orphans != 0:
            sys.exit("LOAD FAILED: row count mismatch or orphan foreign keys")
        print(f"database written    : {DB_PATH}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
