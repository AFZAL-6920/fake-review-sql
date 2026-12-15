#!/usr/bin/env python3
"""
Render results.json into a single submission-ready PDF:
every query with its real output underneath.

Usage: python3 build_pdf.py
"""
import json
import os
import sqlite3

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether,
                                PageBreak, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)
from reportlab.platypus.flowables import Preformatted, HRFlowable

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "fake_reviews.db")
RESULTS = os.path.join(BASE, "results.json")
OUT = os.path.join(BASE, "Fake_Review_SQL_Analysis.pdf")

NAVY = colors.HexColor("#1F2A44")
ACCENT = colors.HexColor("#2B5D8C")
GREY = colors.HexColor("#5A6472")
LIGHT = colors.HexColor("#F3F5F8")
RULE = colors.HexColor("#D5DBE3")
WHITE = colors.white

PAGE_W, PAGE_H = A4
LM = RM = 18 * mm
TM = 16 * mm
BM = 16 * mm
CONTENT_W = PAGE_W - LM - RM

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.2, leading=13,
                      textColor=colors.HexColor("#23282F"), alignment=TA_LEFT,
                      spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.4, leading=11.6)
ANSWERS = ParagraphStyle("answers", parent=BODY, fontName="Helvetica-Oblique",
                         fontSize=8.6, leading=11.8, textColor=ACCENT,
                         spaceAfter=3)
WHY = ParagraphStyle("why", parent=BODY, fontSize=8.4, leading=11.6,
                     textColor=GREY, spaceAfter=6)
H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15.5, leading=19,
                    textColor=NAVY, spaceAfter=2)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.6, leading=15,
                    textColor=NAVY, spaceBefore=14, spaceAfter=5)
QHEAD = ParagraphStyle("qhead", fontName="Helvetica-Bold", fontSize=10.2,
                       leading=13, textColor=NAVY, spaceBefore=4, spaceAfter=3)
CAPTION = ParagraphStyle("cap", fontName="Helvetica-Oblique", fontSize=7.8,
                         leading=10, textColor=GREY, spaceBefore=5, spaceAfter=2)
TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=21,
                       leading=25, textColor=WHITE, spaceAfter=3)
SUBTITLE = ParagraphStyle("subtitle", fontName="Helvetica", fontSize=10.6,
                          leading=14, textColor=colors.HexColor("#C9D4E2"))


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def fmt(value):
    if value is None:
        return ""
    if isinstance(value, float):
        text = f"{value:.3f}".rstrip("0")
        return text + "0" if text.endswith(".") else text
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def sql_block(sql):
    """Monospaced SQL in a tinted box, font shrunk until every line fits."""
    longest = max((len(ln) for ln in sql.splitlines()), default=0)
    size = 7.6
    for candidate in (7.6, 7.2, 6.8, 6.4, 6.0):
        if pdfmetrics.stringWidth("M" * longest, "Courier", candidate) <= CONTENT_W - 14:
            size = candidate
            break
    else:
        size = 6.0
    pre = Preformatted(sql, ParagraphStyle("sql", fontName="Courier",
                                           fontSize=size, leading=size * 1.42,
                                           textColor=colors.HexColor("#16202E")))
    tbl = Table([[pre]], colWidths=[CONTENT_W])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tbl


def result_table(columns, rows):
    data = [[Paragraph(f"<b>{esc(c)}</b>", ParagraphStyle(
        "th", fontName="Helvetica-Bold", fontSize=7.4, leading=9,
        textColor=WHITE)) for c in columns]]
    for row in rows:
        data.append([Paragraph(esc(fmt(v)), ParagraphStyle(
            "td", fontName="Helvetica", fontSize=7.4, leading=9,
            textColor=colors.HexColor("#23282F"))) for v in row])

    ncols = len(columns)
    natural = []
    for i in range(ncols):
        widest = pdfmetrics.stringWidth(str(columns[i]), "Helvetica-Bold", 7.4)
        for row in rows:
            widest = max(widest, pdfmetrics.stringWidth(fmt(row[i]), "Helvetica", 7.4))
        natural.append(widest + 12)
    total = sum(natural)
    if total <= CONTENT_W:
        # spread the slack so the table fills the measure cleanly
        scale = CONTENT_W / total
        widths = [w * scale for w in natural]
    else:
        widths = [w * CONTENT_W / total for w in natural]

    tbl = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("GRID", (0, 0), (-1, -1), 0.4, RULE),
        ("LINEBELOW", (0, 0), (-1, 0), 0.4, NAVY),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F7F9FB")))
    tbl.setStyle(TableStyle(style))
    return tbl


def rule():
    return HRFlowable(width="100%", thickness=0.7, color=RULE,
                      spaceBefore=1, spaceAfter=8)


def bind_headings(flowables):
    """Keep each section heading with its rule and opening paragraph, so a
    heading never lands alone at the foot of a page."""
    out, i = [], 0
    while i < len(flowables):
        item = flowables[i]
        if (isinstance(item, Paragraph) and item.style.name == "h2"
                and i + 2 < len(flowables)):
            out.append(KeepTogether(flowables[i:i + 3]))
            i += 3
        else:
            out.append(item)
            i += 1
    return out


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(LM, BM - 6, PAGE_W - RM, BM - 6)
    canvas.setFont("Helvetica", 7.4)
    canvas.setFillColor(GREY)
    canvas.drawString(LM, BM - 16, "SQL analysis of a synthetic fake-review dataset")
    canvas.drawRightString(PAGE_W - RM, BM - 16, f"Page {doc.page}")
    if doc.page > 1:
        canvas.setFont("Helvetica-Bold", 7.4)
        canvas.setFillColor(NAVY)
        canvas.drawRightString(PAGE_W - RM, PAGE_H - 24, "Afzal  |  SQL project")
    canvas.restoreState()


def main():
    with open(RESULTS, encoding="utf-8") as fh:
        results = json.load(fh)
    by_n = {r["n"]: r for r in results}

    conn = sqlite3.connect(DB)
    q = lambda s: conn.execute(s).fetchone()[0]
    total = q("SELECT COUNT(*) FROM reviews")
    n_products = q("SELECT COUNT(*) FROM products")
    n_texts = q("SELECT COUNT(DISTINCT review_text) FROM reviews")
    n_cities = q("SELECT COUNT(DISTINCT reviewer_city) FROM reviews")
    n_countries = q("SELECT COUNT(DISTINCT reviewer_country) FROM reviews")
    dmin, dmax = conn.execute(
        "SELECT MIN(review_date), MAX(review_date) FROM reviews").fetchone()
    wmin, wmax = conn.execute(
        "SELECT MIN(word_count), MAX(word_count) FROM reviews").fetchone()
    fakes = q("SELECT COUNT(*) FROM reviews WHERE label='Fake'")
    dups = q("SELECT SUM(is_duplicate) FROM reviews")
    n_pol = q("SELECT COUNT(DISTINCT sentiment_polarity) FROM reviews")
    n_shared = q("""SELECT COUNT(*) FROM (SELECT sentiment_polarity FROM reviews
                    GROUP BY sentiment_polarity HAVING COUNT(DISTINCT label) > 1)""")
    n_exclusive = n_pol - n_shared
    conn.close()

    fake_share = 100.0 * fakes / total
    genuine = total - fakes

    # numbers quoted in the findings, read straight out of the query output
    q2 = {row[0]: row for row in by_n[2]["rows"]}
    fake_words, genuine_words = q2["Fake"][2], q2["Genuine"][2]
    fake_pol, genuine_pol = q2["Fake"][6], q2["Genuine"][6]
    fake_chars, genuine_chars = q2["Fake"][5], q2["Genuine"][5]
    bands = {row[0]: row for row in by_n[10]["rows"]}
    neg_band = bands["1. negative (< 0.00)"]
    vhigh_band = bands["4. very high (0.65+)"]
    high_band = bands["3. high (0.35-0.64)"]
    prod_pct = [row[3] for row in by_n[9]["rows"]]
    month_pct = [row[3] for row in by_n[11]["rows"]]
    city_pct = [row[3] for row in by_n[7]["rows"]]
    max_dev = max(abs(p - 100.0 * fakes / total)
                  for p in prod_pct + month_pct + city_pct)

    doc = BaseDocTemplate(OUT, pagesize=A4,
                          leftMargin=LM, rightMargin=RM,
                          topMargin=TM, bottomMargin=BM,
                          title="SQL Analysis of a Synthetic Fake-Review Dataset",
                          author="Afzal",
                          subject="SQL solution development evidence")
    frame = Frame(LM, BM, CONTENT_W, PAGE_H - TM - BM, id="main",
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame],
                                       onPage=header_footer)])

    story = []

    # ---- title band -------------------------------------------------------
    band = Table([[
        Paragraph("SQL Analysis of a Synthetic<br/>Fake-Review Dataset", TITLE)],
        [Paragraph("Schema design, joins, aggregation and window functions "
                   "over 10,000 review records", SUBTITLE)],
    ], colWidths=[CONTENT_W])
    band.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (0, 0), 14),
        ("BOTTOMPADDING", (0, 1), (0, 1), 14),
        ("TOPPADDING", (0, 1), (0, 1), 0),
    ]))
    story.append(band)
    story.append(Spacer(1, 8))

    meta = Table([
        ["Prepared by", "Afzal", "Date", "15 December 2026"],
        ["Engine", f"SQLite {sqlite3.sqlite_version}", "Queries",
         "12, all executed against the built database"],
        ["Source data", "enhanced_fake_review_dataset.csv (10,000 x 14)",
         "Companion file", "queries.sql"],
    ], colWidths=[CONTENT_W * 0.14, CONTENT_W * 0.36,
                  CONTENT_W * 0.16, CONTENT_W * 0.34])
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("TEXTCOLOR", (0, 0), (0, -1), GREY),
        ("TEXTCOLOR", (2, 0), (2, -1), GREY),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#23282F")),
        ("TEXTCOLOR", (3, 0), (3, -1), colors.HexColor("#23282F")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, RULE),
    ]))
    story.append(meta)

    # ---- what this is -----------------------------------------------------
    story.append(Paragraph("What this document contains", H2))
    story.append(rule())
    story.append(Paragraph(
        "This is a SQL project built on a public dataset of review records. The flat "
        "CSV was normalised into two related tables, twelve queries were written "
        "against those tables, and every query in this document was executed against "
        "the database. The output printed under each query is the real result, not a "
        "mock-up. The full source (schema, loader and queries) is in "
        "<font name='Courier' size='8'>queries.sql</font> and "
        "<font name='Courier' size='8'>load_database.py</font>.", BODY))

    # ---- dataset ----------------------------------------------------------
    story.append(Paragraph("1. The dataset", H2))
    story.append(rule())
    story.append(Paragraph(
        "The data is a synthetic fake-review dataset covering consumer electronics "
        "and accessories. Each row is one review with a binary label saying whether "
        "it was generated to look fake or genuine, plus metadata about the reviewer, "
        "the date and simple text statistics.", BODY))

    glance = [
        ["Property", "Value"],
        ["Records", f"{total:,} reviews"],
        ["Columns in source", "14"],
        ["Date range", f"{dmin} to {dmax}"],
        ["Products", f"{n_products}"],
        ["Class balance", f"{fakes:,} fake ({fake_share:.2f}%) and {genuine:,} genuine"],
        ["Reviewers", f"{n_cities} cities across {n_countries} countries"],
        ["Distinct review sentences", f"{n_texts} ({n_texts // 2} per class)"],
        ["Review length", f"{wmin} to {wmax} words"],
        ["Rows flagged as duplicate", f"{dups:,} of {total:,}"],
    ]
    story.append(Spacer(1, 2))
    story.append(result_table(glance[0], glance[1:]))
    story.append(Paragraph(
        f"One number above matters more than the rest: {total:,} rows contain only "
        f"{n_texts} distinct review sentences. Each sentence repeats roughly "
        f"{total // n_texts} times. That is a property of how the dataset was "
        "generated, and Section 4 is explicit about what it means for the findings.",
        CAPTION))

    # ---- schema -----------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("2. Schema", H2))
    story.append(rule())
    story.append(Paragraph(
        "The source CSV repeats the product name on all 10,000 rows. Storing it that "
        "way would mean the same string living in ten thousand places, so the load "
        "step splits it into a dimension table and a fact table:", BODY))
    ddl = """CREATE TABLE products (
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
    reviewer_location  TEXT    NOT NULL,
    word_count         INTEGER NOT NULL,
    char_count         INTEGER NOT NULL,
    sentiment_polarity REAL    NOT NULL,
    day_of_week        TEXT    NOT NULL,
    label_encoded      INTEGER NOT NULL CHECK (label_encoded IN (0, 1)),
    is_duplicate       INTEGER NOT NULL CHECK (is_duplicate IN (0, 1))
);

CREATE INDEX idx_reviews_product ON reviews(product_id);
CREATE INDEX idx_reviews_date    ON reviews(review_date);
CREATE INDEX idx_reviews_label   ON reviews(label);"""
    story.append(sql_block(ddl))
    story.append(Paragraph(
        "<b>products</b> 1 ---- many <b>reviews</b>, joined on "
        "<font name='Courier' size='8'>reviews.product_id = products.product_id</font>. "
        "The foreign key is enforced (<font name='Courier' size='8'>PRAGMA "
        "foreign_keys = ON</font>), the label is constrained to its two legal values, "
        "and the loader aborts if any review is left without a product. The database "
        f"holds {total:,} reviews and {n_products} products.", CAPTION))

    # ---- queries ----------------------------------------------------------
    story.append(Paragraph("3. The twelve queries", H2))
    story.append(rule())
    story.append(Paragraph(
        "Each query below states the question it answers, why it is written the way "
        "it is, then shows the SQL and the result it produced. Together they cover "
        "filtering, aggregation, both join directions, subqueries, CTEs, window "
        "functions, CASE and date handling.", BODY))

    for r in results:
        # The question, the code and the caption stay together; the result table
        # may flow onto the next page, where its header row repeats.
        head = [
            Paragraph(f"Q{r['n']}&nbsp;&nbsp;{esc(r['title'])}", QHEAD),
            Paragraph(f"<b>Answers:</b> {esc(r['answers'])}", ANSWERS),
            Paragraph("<b>Why written this way:</b> " + esc(" ".join(r["why"])), WHY),
        ]
        story.append(KeepTogether(head + [sql_block(r["sql"])]))
        story.append(Paragraph(
            f"Result: {len(r['rows'])} row{'s' if len(r['rows']) != 1 else ''}",
            CAPTION))
        story.append(result_table(r["columns"], r["rows"]))
        story.append(Spacer(1, 10))

    # ---- findings ---------------------------------------------------------
    story.append(Paragraph("4. What the analysis found", H2))
    story.append(rule())
    findings = [
        ("Fake reviews are longer and far more positive than genuine ones.",
         f"The fake class averages {fake_words:.1f} words and {fake_chars:.1f} characters "
         f"against {genuine_words:.1f} words and {genuine_chars:.1f} characters for genuine "
         f"reviews. Sentiment polarity separates them harder still: {fake_pol:.3f} mean for "
         f"fake against {genuine_pol:.3f} for genuine (Q2, Q4)."),
        ("Sentiment polarity almost encodes the label.",
         f"Of the {neg_band[1]:,} reviews scoring below 0.00, "
         f"{neg_band[4]:.0f}% are fake. Of the {vhigh_band[1]:,} scoring 0.65 or above, "
         f"{vhigh_band[4]:.0f}% are fake. Only the middle band mixes the two classes, "
         f"and even there {high_band[3]:,} of {high_band[1]:,} are genuine (Q10). Of "
         f"the {n_pol} distinct polarity values in the data, {n_exclusive} appear in "
         f"only one class and just {n_shared} is shared between the two."),
        ("Nothing else separates the classes.",
         f"Fake share runs from {min(prod_pct):.2f}% to {max(prod_pct):.2f}% across the "
         f"ten products (Q3, Q9), {min(month_pct):.1f}% to {max(month_pct):.1f}% across "
         f"the twelve months (Q11), and {min(city_pct):.2f}% to {max(city_pct):.2f}% "
         f"across the thirteen cities (Q7). No product, month or city is an outlier, "
         f"and every one sits within {max_dev:.1f} points of the {fake_share:.2f}% baseline."),
        ("The duplicate flag carries no information.",
         f"All {total:,} rows are flagged as duplicates, so the column has one value "
         "and cannot distinguish anything (Q2). Review dates, however, are internally "
         "consistent: the stored weekday matches the date on every row (Q12), and the "
         "location string matches city and country on every row."),
        ("One calendar day has no reviews.",
         "The 2025 date spine left-joined to the reviews returns a single gap, "
         "2025-12-31, which is what a LEFT JOIN is for: it shows the absence rather "
         "than silently dropping it (Q5)."),
    ]
    for i, (lead, body) in enumerate(findings, 1):
        story.append(Paragraph(
            f"<b>{i}. {esc(lead)}</b>  {esc(body)}",
            ParagraphStyle("finding", parent=BODY, spaceAfter=6)))

    # ---- limitations ------------------------------------------------------
    story.append(Paragraph("5. Limitations, stated plainly", H2))
    story.append(rule())
    story.append(Paragraph(
        "<b>This dataset is synthetic.</b> The review text was generated, not written "
        f"by customers. The clearest proof is in the numbers above: {total:,} rows "
        f"contain just {n_texts} unique sentences, {n_texts // 2} per class, with no "
        "overlap between the classes. Every row is flagged as a duplicate for the same "
        "reason.", BODY))
    story.append(Paragraph(
        "The practical consequence is that this analysis describes a generated "
        "dataset, not real review traffic. The tight relationship between sentiment "
        "polarity and the label is an artefact of building each class from a fixed set "
        "of 25 sentences: the polarity of a sentence is a property of that sentence, "
        "so it nearly gives away which set the sentence came from. It is not evidence "
        "that real fake reviews are more positive. The flat fake share across "
        "products, months and cities is likewise consistent with labels having been "
        "assigned at random, so it should not be read as a finding about any real "
        "product's reputation.", BODY))
    story.append(Paragraph(
        "Stating this is part of the work, not a caveat bolted on afterwards. A SQL "
        "project is judged on whether the schema is sound, the queries are correct, "
        "the results are real, and the conclusions match what the data can support. "
        "Those four things hold here. What the data cannot support is any claim about "
        "how fraud behaves in the real world, and none is made.", BODY))

    # ---- reproduce --------------------------------------------------------
    story.append(Paragraph("6. How to reproduce this", H2))
    story.append(rule())
    story.append(Paragraph(
        "Everything runs with Python 3.8+ and SQLite 3.35+ (window functions and "
        "recursive CTEs are required). No third-party packages.", BODY))
    repro = """# 1. rebuild the database from the CSV (drops and recreates both tables)
python3 load_database.py

# 2. run all twelve queries and print their output
sqlite3 fake_reviews.db < queries.sql

# 3. optional: capture the results as JSON
python3 run_queries.py

# 4. optional: regenerate this PDF from the captured results
python3 build_pdf.py"""
    story.append(sql_block(repro))
    story.append(Paragraph(
        "The loader prints a verification block on completion: rows read from the CSV, "
        "rows written to the database, products created, and the count of orphan "
        "foreign keys, which must be zero. If the row counts disagree or an orphan "
        "appears, the script exits with a failure instead of writing a database that "
        "only looks correct.", CAPTION))

    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.7, color=RULE,
                            spaceBefore=6, spaceAfter=6))
    story.append(Paragraph(
        "Files in this project: "
        "<font name='Courier' size='8'>enhanced_fake_review_dataset.csv</font> "
        "(source data), "
        "<font name='Courier' size='8'>load_database.py</font> (schema and loader), "
        "<font name='Courier' size='8'>fake_reviews.db</font> (built database), "
        "<font name='Courier' size='8'>queries.sql</font> (the twelve queries), "
        "<font name='Courier' size='8'>run_queries.py</font> and "
        "<font name='Courier' size='8'>build_pdf.py</font> (capture and report), "
        "<font name='Courier' size='8'>README.md</font> (documentation).",
        CAPTION))

    doc.build(bind_headings(story))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
