# Fake-review dataset: SQL analysis

A SQL project built on a public synthetic review dataset. The flat CSV is
normalised into two related tables, twelve queries are written against them,
and every query in `queries.sql` has been executed against the database that
`load_database.py` builds.

**Contents**

| File | What it is |
| --- | --- |
| `enhanced_fake_review_dataset.csv` | Source data: 10,000 reviews, 14 columns |
| `load_database.py` | Creates the schema and loads the CSV into `fake_reviews.db` |
| `fake_reviews.db` | The built SQLite database |
| `queries.sql` | The twelve analysis queries, each commented |
| `run_queries.py` | Executes every query and captures the output as JSON |
| `build_pdf.py` | Renders the captured output into `Fake_Review_SQL_Analysis.pdf` |
| `Fake_Review_SQL_Analysis.pdf` | Every query with its result, in one document |

The CSV is the input. `fake_reviews.db` and the PDF are build outputs: the loader
recreates the database from the CSV, and `build_pdf.py` recreates the PDF from
captured results, so neither has to be committed for the project to run.

## The dataset

Source: [AFZAL-6920/fake-review-detection](https://github.com/AFZAL-6920/fake-review-detection),
file `enhanced_fake_review_dataset.csv`.

- 10,000 rows, 14 columns, no missing values
- Review dates run 2025-01-01 to 2025-12-30
- 10 products, 13 reviewer cities across 5 countries
- Labels: 4,988 fake (49.88%) and 5,012 genuine
- 50 distinct review sentences in total, 25 per class, no overlap between classes
- Review length 8 to 18 words

## Schema

The CSV repeats the product name on every row. Storing it that way would put the
same string in ten thousand places, so the loader splits it:

```
products (product_id PK, product_name UNIQUE)
reviews  (review_id PK, product_id FK -> products, review_text, label,
          review_date, reviewer_city, reviewer_country, reviewer_location,
          word_count, char_count, sentiment_polarity, day_of_week,
          label_encoded, is_duplicate)
```

`products` 1-to-many `reviews`, joined on `reviews.product_id = products.product_id`.
Foreign keys are enforced, `label` is constrained to `Fake`/`Genuine`, and the
loader aborts if any review ends up without a product. Indexes on `product_id`,
`review_date` and `label` support the date and grouping queries.

## The twelve queries

| # | Technique | Question it answers |
| --- | --- | --- |
| Q1 | Filtered `SELECT` | Which fake reviews combine maximum praise with above-average length? |
| Q2 | `GROUP BY` | How do fake and genuine reviews differ in length and tone? |
| Q3 | `GROUP BY` + `HAVING` | Which products carry more than a 51% fake share? |
| Q4 | `INNER JOIN` | Per product, how many reviews of each class, and average polarity of each? |
| Q5 | `LEFT JOIN` + recursive CTE | Which day in 2025 has no reviews at all? |
| Q6 | Correlated subquery | Which fake reviews run long against their own class average? |
| Q7 | CTE | Which cities beat the dataset-wide fake rate, and by how much? |
| Q8 | `ROW_NUMBER` | What are the three longest reviews on each product? |
| Q9 | `RANK` + `SUM OVER` | How do products rank by fake share, with a cumulative review count? |
| Q10 | `CASE` | How do the classes distribute across four sentiment bands? |
| Q11 | Date function (`strftime`) | Is fake activity flat across the months of 2025? |
| Q12 | Date function + `CASE` | Does the stored weekday match the review date on every row? |

Each query in `queries.sql` carries a comment stating what it answers and why it
is written that way. The PDF shows the same thing with the real result underneath.

## What the analysis found

1. **Fake reviews are longer and much more positive.** 14.0 words and 86.1
   characters on average against 11.6 and 77.8 for genuine reviews; mean
   sentiment polarity 0.673 against 0.450.
2. **Sentiment polarity nearly encodes the label.** All 208 reviews scoring below
   0.00 are fake, all 3,029 scoring 0.65 or above are fake, and 11 of the 12
   distinct polarity values in the data appear in only one class. Only 0.375 is
   shared between the two.
3. **Nothing else separates the classes.** Fake share runs 47.98% to 51.95%
   across the ten products, 48.4% to 52.2% across the twelve months, and 45.78%
   to 52.51% across the thirteen cities. No product, month or city is an outlier.
4. **The duplicate flag carries no information.** All 10,000 rows are flagged,
   so the column has a single value. The date columns, by contrast, are
   internally consistent: the stored weekday matches the date on every row, and
   the location string matches city and country on every row.
5. **One calendar day has no reviews.** 2025-12-31 is the single gap the
   left-joined date spine returns.

## Limitations

**This dataset is synthetic.** The review text was generated, not written by
customers. The clearest evidence is that 10,000 rows contain only 50 distinct
sentences, 25 per class, each repeating roughly 200 times, with no sentence
appearing under both labels. Every row is flagged as a duplicate for the same
reason.

The practical consequence is that this analysis describes a generated dataset,
not real review traffic. The tight relationship between sentiment polarity and
the label is an artefact of building each class from a fixed set of 25
sentences: the polarity of a sentence is a property of that sentence, so it
nearly gives away which set it came from. It is not evidence that real fake
reviews are more positive. The flat fake share across products, months and
cities is likewise consistent with labels having been assigned at random, so it
should not be read as a finding about any real product's reputation.

What the project does demonstrate is the SQL: a normalised schema with enforced
referential integrity, both join directions, aggregation with `HAVING`,
correlated subqueries, CTEs, window functions, `CASE`, date handling, and a
reproducible load that verifies itself.

## How to reproduce

Requires Python 3.8+ and SQLite 3.35+ (window functions and recursive CTEs).
No third-party packages.

```bash
# fetch the dataset (the same file that ships alongside this project)
curl -LO https://raw.githubusercontent.com/AFZAL-6920/fake-review-detection/main/enhanced_fake_review_dataset.csv

# rebuild the database from the CSV (drops and recreates both tables)
python3 load_database.py

# run all twelve queries and print their output
sqlite3 fake_reviews.db < queries.sql

# optional: capture the results as JSON
python3 run_queries.py

# optional: regenerate the PDF from the captured results
python3 build_pdf.py
```

The loader prints a verification block on completion: rows read from the CSV,
rows written to the database, products created, and the count of orphan foreign
keys, which must be zero. If the counts disagree or an orphan appears, it exits
with a failure instead of writing a database that only looks correct.
