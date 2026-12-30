-- One week of an internal AI assistant, and the largest group the team can look after.
--
-- Whole numbers are multiplied first and divided once at the end, so the result
-- is rounded down exactly and never lands one short because of a decimal like 0.7.

WITH week AS (
  SELECT
    (SELECT COUNT(DISTINCT user_id) FROM answers
      WHERE created_at >= :week_start AND created_at < :week_end) AS active_users,
    (SELECT COUNT(*) FROM answers
      WHERE created_at >= :week_start AND created_at < :week_end) AS answers,
    (SELECT COUNT(*) FROM reports
      WHERE created_at >= :week_start AND created_at < :week_end) AS reports,
    -- Answers somebody picked at random and read, whether or not a user reported them.
    (SELECT COUNT(*) FROM reviews JOIN answers ON answers.id = reviews.answer_id
      WHERE answers.created_at >= :week_start AND answers.created_at < :week_end) AS answers_read,
    (SELECT COUNT(*) FROM reviews JOIN answers ON answers.id = reviews.answer_id
      WHERE answers.created_at >= :week_start AND answers.created_at < :week_end
        AND reviews.is_wrong = 1) AS found_wrong
),

-- Wrong answers to expect from this group in a week, kept as a fraction.
-- Reports are one estimate. The sample is another: found_wrong / answers_read of all answers.
-- The larger one is used. MAX with two arguments is SQLite; PostgreSQL calls it GREATEST.
expected AS (
  SELECT
    *,
    MAX(reports * MAX(answers_read, 1), found_wrong * answers) AS wrong_top,
    MAX(answers_read, 1) AS wrong_bottom
  FROM week
)

SELECT
  active_users,
  answers,
  reports,
  answers_read,
  found_wrong,
  1.0 * wrong_top / wrong_bottom AS expected_wrong,
  -- NULLIF turns "nothing to divide by" into NULL. calculator.py never reads NULL as "no limit".
  :margin_percent * :minutes_per_week * active_users
    / (100 * :minutes_per_report * NULLIF(reports, 0)) AS limit_from_reports,
  :margin_percent * :minutes_per_week * active_users * wrong_bottom
    / (100 * :minutes_per_report * NULLIF(wrong_top, 0)) AS limit_from_both
FROM expected;
