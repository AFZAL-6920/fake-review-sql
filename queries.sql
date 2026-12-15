-- ===========================================================================
-- Fake-review dataset: 12 analysis queries
-- Target database: fake_reviews.db  (built by load_database.py)
-- Engine: SQLite 3.35+ (window functions and CTEs required)
-- Run everything:  sqlite3 fake_reviews.db < queries.sql
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- Q1 | Filtered SELECT: the most extreme glowing fake reviews
-- ANSWERS: Which fake reviews combine maximum praise with above-average length, most recent first?
-- WHY: A plain row filter first, to show the shape of the data before any
-- WHY+ aggregation. BETWEEN and IN keep the predicate readable, and the ORDER BY
-- WHY+ has review_id as a tie-breaker so the result is deterministic.
-- ---------------------------------------------------------------------------
SELECT review_id,
       review_date,
       reviewer_country,
       word_count,
       sentiment_polarity
FROM   reviews
WHERE  label = 'Fake'
  AND  sentiment_polarity >= 0.8
  AND  word_count BETWEEN 16 AND 18
  AND  reviewer_country IN ('USA', 'UK')
ORDER BY review_date DESC, review_id
LIMIT 10;

-- ---------------------------------------------------------------------------
-- Q2 | GROUP BY: how do fake and genuine reviews differ in length and tone?
-- ANSWERS: The headline comparison - average words, characters and sentiment per label.
-- WHY: One GROUP BY over the whole table gives a two-row summary that every
-- WHY+ later query builds on. is_duplicate is summed rather than averaged so the
-- WHY+ output shows how many rows carry that flag, which matters in the findings.
-- ---------------------------------------------------------------------------
SELECT label,
       COUNT(*)                          AS reviews,
       ROUND(AVG(word_count), 2)         AS avg_words,
       MIN(word_count)                   AS min_words,
       MAX(word_count)                   AS max_words,
       ROUND(AVG(char_count), 1)         AS avg_chars,
       ROUND(AVG(sentiment_polarity), 3) AS avg_polarity,
       SUM(is_duplicate)                 AS rows_flagged_duplicate
FROM   reviews
GROUP BY label
ORDER BY label;

-- ---------------------------------------------------------------------------
-- Q3 | GROUP BY with HAVING: products carrying more fake reviews than average
-- ANSWERS: Which products sit above a 51% fake share, worst first?
-- WHY: HAVING filters on an aggregate, which WHERE cannot do. The 51% cut is
-- WHY+ deliberately just above the dataset-wide fake share of 49.88%, so this
-- WHY+ returns the products that are genuinely over-represented rather than
-- WHY+ relabelling every product as "mostly fake".
-- ---------------------------------------------------------------------------
SELECT p.product_name,
       COUNT(*)                            AS reviews,
       SUM(CASE WHEN r.label = 'Fake' THEN 1 ELSE 0 END) AS fake_reviews,
       ROUND(100.0 * SUM(CASE WHEN r.label = 'Fake' THEN 1 ELSE 0 END)
             / COUNT(*), 2)                AS fake_pct
FROM   products p
JOIN   reviews  r ON r.product_id = p.product_id
GROUP BY p.product_id, p.product_name
HAVING 100.0 * SUM(CASE WHEN r.label = 'Fake' THEN 1 ELSE 0 END) / COUNT(*) > 51.0
ORDER BY fake_pct DESC;

-- ---------------------------------------------------------------------------
-- Q4 | INNER JOIN: the full product-by-label matrix
-- ANSWERS: For each product, how many reviews of each class, and what is the average polarity of each class?
-- WHY: This is the query the normalised schema exists for. products holds the
-- WHY+ name once, reviews holds the facts, and the join reattaches them. An
-- WHY+ INNER JOIN is correct here because every review has a product and every
-- WHY+ product has reviews; the gap case is handled separately in Q5.
-- ---------------------------------------------------------------------------
SELECT p.product_name,
       COUNT(*)                                             AS total_reviews,
       SUM(CASE WHEN r.label = 'Fake'    THEN 1 ELSE 0 END)  AS fake,
       SUM(CASE WHEN r.label = 'Genuine' THEN 1 ELSE 0 END)  AS genuine,
       ROUND(AVG(CASE WHEN r.label = 'Fake'    THEN r.sentiment_polarity END), 3) AS avg_fake_polarity,
       ROUND(AVG(CASE WHEN r.label = 'Genuine' THEN r.sentiment_polarity END), 3) AS avg_genuine_polarity
FROM   products p
JOIN   reviews  r ON r.product_id = p.product_id
GROUP BY p.product_id, p.product_name
ORDER BY total_reviews DESC, p.product_name;

-- ---------------------------------------------------------------------------
-- Q5 | LEFT JOIN: calendar days that have no reviews at all
-- ANSWERS: Which day in 2025 has zero reviews?
-- WHY: A LEFT JOIN keeps every row of the left side even when the right side
-- WHY+ has no match, so the HAVING COUNT(...) = 0 filter surfaces gaps instead
-- WHY+ of hiding them. The recursive CTE builds a 365-row date spine, which is
-- WHY+ the only way to ask about days that do not appear in the data at all.
-- ---------------------------------------------------------------------------
WITH RECURSIVE calendar(day) AS (
    SELECT '2025-01-01'
    UNION ALL
    SELECT date(day, '+1 day') FROM calendar WHERE day < '2025-12-31'
)
SELECT c.day               AS day_with_no_reviews,
       COUNT(r.review_id)  AS reviews_found
FROM   calendar c
LEFT   JOIN reviews r ON r.review_date = c.day
GROUP BY c.day
HAVING COUNT(r.review_id) = 0;

-- ---------------------------------------------------------------------------
-- Q6 | Correlated subquery: fake reviews longer than the average fake review
-- ANSWERS: Which fake reviews run long even against their own class's average?
-- WHY: The subquery references r.label from the outer row, so it is evaluated
-- WHY+ per row against that row's class rather than against one global average.
-- WHY+ A scalar subquery in the SELECT list also shows the benchmark next to
-- WHY+ each row, so the reader can see why the row qualified.
-- ---------------------------------------------------------------------------
SELECT r.review_id,
       r.review_date,
       r.word_count,
       (SELECT ROUND(AVG(x.word_count), 2)
          FROM reviews x
         WHERE x.label = 'Fake')  AS avg_fake_words
FROM   reviews r
WHERE  r.label = 'Fake'
  AND  r.word_count > (SELECT AVG(x.word_count)
                         FROM reviews x
                        WHERE x.label = r.label)
ORDER BY r.word_count DESC, r.review_id
LIMIT 10;

-- ---------------------------------------------------------------------------
-- Q7 | CTE: city-level fake rate measured against the dataset baseline
-- ANSWERS: Which reviewer cities show the highest and lowest fake share, and by how many points do they beat the overall rate?
-- WHY: Two CTEs keep the logic readable: city_stats aggregates once, baseline
-- WHY+ computes the single comparison figure once, and the outer query joins
-- WHY+ them. Repeating the AVG(CASE ...) expression three times inline would
-- WHY+ make the query hard to audit.
-- ---------------------------------------------------------------------------
WITH city_stats AS (
    SELECT reviewer_city,
           reviewer_country,
           COUNT(*)                                        AS reviews,
           AVG(CASE WHEN label = 'Fake' THEN 1.0 ELSE 0.0 END) AS fake_rate
    FROM   reviews
    GROUP BY reviewer_city, reviewer_country
),
baseline AS (
    SELECT AVG(CASE WHEN label = 'Fake' THEN 1.0 ELSE 0.0 END) AS overall_rate
    FROM   reviews
)
SELECT c.reviewer_city,
       c.reviewer_country,
       c.reviews,
       ROUND(100 * c.fake_rate, 2)              AS fake_pct,
       ROUND(100 * b.overall_rate, 2)           AS baseline_pct,
       ROUND(100 * (c.fake_rate - b.overall_rate), 2) AS difference_pts
FROM   city_stats c
CROSS  JOIN baseline b
ORDER BY c.fake_rate DESC, c.reviewer_city;

-- ---------------------------------------------------------------------------
-- Q8 | Window function ROW_NUMBER: the three longest reviews per product
-- ANSWERS: What are the longest reviews on each product, and are they fake or genuine?
-- WHY: ROW_NUMBER restarts at 1 for each product via PARTITION BY, which is
-- WHY+ what makes a per-group "top N" possible in one pass. The CTE is needed
-- WHY+ because a window function cannot be filtered in the same WHERE clause
-- WHY+ that defines it. review_id breaks ties so the ranking is stable.
-- ---------------------------------------------------------------------------
WITH ranked AS (
    SELECT p.product_name,
           r.review_id,
           r.word_count,
           r.label,
           ROW_NUMBER() OVER (
               PARTITION BY r.product_id
               ORDER BY r.word_count DESC, r.review_id
           ) AS rn
    FROM   reviews  r
    JOIN   products p ON p.product_id = r.product_id
)
SELECT product_name,
       rn           AS length_rank,
       review_id,
       word_count,
       label
FROM   ranked
WHERE  rn <= 3
ORDER BY product_name, length_rank;

-- ---------------------------------------------------------------------------
-- Q9 | Window functions RANK and SUM OVER: products ranked by fake share
-- ANSWERS: How do the 10 products rank by fake share, and how much of the dataset do the fake-heaviest products account for cumulatively?
-- WHY: RANK rather than ROW_NUMBER because products with an identical fake
-- WHY+ share should share a rank; the cumulative SUM OVER an ordered frame then
-- WHY+ answers the "how concentrated is this" question without a second query.
-- ---------------------------------------------------------------------------
WITH product_stats AS (
    SELECT p.product_name,
           COUNT(*)                            AS reviews,
           SUM(CASE WHEN r.label = 'Fake' THEN 1 ELSE 0 END) AS fake_reviews,
           100.0 * SUM(CASE WHEN r.label = 'Fake' THEN 1 ELSE 0 END) / COUNT(*) AS fake_pct
    FROM   products p
    JOIN   reviews  r ON r.product_id = p.product_id
    GROUP BY p.product_id, p.product_name
)
SELECT product_name,
       reviews,
       fake_reviews,
       ROUND(fake_pct, 2) AS fake_pct,
       RANK() OVER (ORDER BY fake_pct DESC) AS fake_rank,
       SUM(reviews) OVER (
           ORDER BY fake_pct DESC, product_name
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS cumulative_reviews
FROM   product_stats
ORDER BY fake_rank, product_name;

-- ---------------------------------------------------------------------------
-- Q10 | CASE expression: banding sentiment polarity and counting each class
-- ANSWERS: If polarity is bucketed into four bands, how are fake and genuine reviews distributed across them?
-- WHY: CASE turns a continuous column into the categories a human actually
-- WHY+ reasons about. The bands are cut on the observed polarity values, and
-- WHY+ the ORDER BY uses MIN(sentiment_polarity) so the bands print in numeric
-- WHY+ order rather than alphabetically.
-- ---------------------------------------------------------------------------
SELECT CASE
           WHEN sentiment_polarity <  0.00 THEN '1. negative (< 0.00)'
           WHEN sentiment_polarity <  0.35 THEN '2. low (0.00-0.34)'
           WHEN sentiment_polarity <  0.65 THEN '3. high (0.35-0.64)'
           ELSE                                 '4. very high (0.65+)'
       END AS polarity_band,
       COUNT(*)                                            AS reviews,
       SUM(CASE WHEN label = 'Fake'    THEN 1 ELSE 0 END)   AS fake,
       SUM(CASE WHEN label = 'Genuine' THEN 1 ELSE 0 END)   AS genuine,
       ROUND(100.0 * SUM(CASE WHEN label = 'Fake' THEN 1 ELSE 0 END)
             / COUNT(*), 1)                                AS fake_pct
FROM   reviews
GROUP BY polarity_band
ORDER BY MIN(sentiment_polarity);

-- ---------------------------------------------------------------------------
-- Q11 | Date function: monthly review volume and fake share
-- ANSWERS: Does fake-review activity change across 2025, or is it flat?
-- WHY: strftime('%Y-%m', review_date) collapses the ISO date to a sortable
-- WHY+ month key. review_date is stored as ISO text precisely so that this
-- WHY+ works and so that plain string comparison is also a valid date filter.
-- ---------------------------------------------------------------------------
SELECT strftime('%Y-%m', review_date)                       AS month,
       COUNT(*)                                             AS reviews,
       SUM(CASE WHEN label = 'Fake' THEN 1 ELSE 0 END)        AS fake_reviews,
       ROUND(100.0 * SUM(CASE WHEN label = 'Fake' THEN 1 ELSE 0 END)
             / COUNT(*), 1)                                 AS fake_pct
FROM   reviews
GROUP BY month
ORDER BY month;

-- ---------------------------------------------------------------------------
-- Q12 | Data integrity check: does the stored weekday match the review date?
-- ANSWERS: Is the day_of_week column trustworthy, or was it filled in independently of the date?
-- WHY: strftime('%w', review_date) derives the weekday number straight from
-- WHY+ the date, and a CASE maps it back to the stored English name. A
-- WHY+ non-zero mismatch count would mean the column was generated separately
-- WHY+ and should not be used as a feature. Zero mismatches means it can.
-- ---------------------------------------------------------------------------
SELECT CAST(strftime('%w', review_date) AS INTEGER) AS weekday_number,
       day_of_week                                  AS stored_day_name,
       COUNT(*)                                     AS reviews,
       SUM(CASE
               WHEN day_of_week <> CASE CAST(strftime('%w', review_date) AS INTEGER)
                                        WHEN 0 THEN 'Sunday'
                                        WHEN 1 THEN 'Monday'
                                        WHEN 2 THEN 'Tuesday'
                                        WHEN 3 THEN 'Wednesday'
                                        WHEN 4 THEN 'Thursday'
                                        WHEN 5 THEN 'Friday'
                                        WHEN 6 THEN 'Saturday'
                                    END
               THEN 1 ELSE 0
           END)                                     AS mismatches
FROM   reviews
GROUP BY weekday_number, stored_day_name
ORDER BY weekday_number;
