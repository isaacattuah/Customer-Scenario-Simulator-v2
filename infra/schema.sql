-- schema.sql — BigQuery DDL for Scenario Simulator v2
-- Run with: bq query --use_legacy_sql=false < infra/schema.sql
-- (or the deploy script substitutes ${PROJECT_ID} / ${BQ_DATASET}).

CREATE SCHEMA IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}`
OPTIONS (location = "US");

-- One row per practice session.
CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.sessions` (
  session_id   STRING    NOT NULL,
  created_at   TIMESTAMP NOT NULL,
  ce_name      STRING,
  product_area STRING,
  persona_json STRING            -- full persona card incl. hidden objectives (JSON)
);

-- One row per conversation turn.
CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.turns` (
  session_id STRING    NOT NULL,
  turn_no    INT64     NOT NULL,
  role       STRING,               -- 'user' (CE) or 'assistant' (customer)
  content    STRING,
  ts         TIMESTAMP
);

-- One row per dimension per grading.
CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.scores` (
  session_id                 STRING    NOT NULL,
  ce_name                    STRING,
  dimension                  STRING,
  score                      INT64,
  evidence                   STRING,
  hidden_objective_uncovered BOOL,
  graded_at                  TIMESTAMP
);

-- Leaderboard: average score by CE and dimension across all sessions.
CREATE OR REPLACE VIEW `${PROJECT_ID}.${BQ_DATASET}.leaderboard` AS
SELECT
  ce_name,
  dimension,
  ROUND(AVG(score), 2)                     AS avg_score,
  COUNT(DISTINCT session_id)               AS sessions_graded,
  ROUND(AVG(CAST(hidden_objective_uncovered AS INT64)), 2) AS hidden_obj_hit_rate
FROM `${PROJECT_ID}.${BQ_DATASET}.scores`
GROUP BY ce_name, dimension
ORDER BY ce_name, dimension;
