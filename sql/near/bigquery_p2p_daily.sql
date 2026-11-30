-- NEAR SETTLEMENT VOLUME, P2P LEG — "Artemis method (adapted to NEAR), UNVALIDATED".
-- Artemis counts a transfer as P2P only when NEITHER side is a contract. NEAR has named accounts,
-- not EOAs, so THE RULE USED HERE: an account is a CONTRACT ON A DAY if, that same UTC day, it
-- received a FUNCTION_CALL or DEPLOY_CONTRACT action — a plain account has no code to call, and a
-- contract can only send tokens while executing a call it received. EXCEPT eth-implicit accounts
-- (0x + 40 hex): those are users' wallet contracts (NEP-518) and count as USERS. Per day, so a
-- chunk's answer never depends on how the year was chunked. Known edges: a contract that receives
-- a plain ft_transfer or NEAR on a day nobody called it counts as a user (overstates); a user who
-- is sent ft_transfer_call that day counts as a contract (understates).
--   native NEAR  receipt_actions TRANSFER, deposit from args {"deposit": ...} in EITHER of two formats (R32, below);
--                refunds
--                (predecessor `system`) and self-transfers out. A transfer to a missing account
--                fails and is refunded; the failure is not excluded (no join to execution_outcomes,
--                which would add its bytes) — rare.
--   NEP-141      ft_events cause 'ft_transfer', the RECEIVER's row (delta not negative): affected =
--                receiver, involved = sender; failures are already excluded upstream. Only @tokens
--                (the census's >95%-of-value set) — clustering prunes the rest. RAW amounts: the
--                adapter applies decimals and prices.
-- R32 — THE DEPOSIT HAS TWO FORMATS IN THE PUBLIC DATASET (Jake's `probe --sample` 2026-02-15 / 02-19): a yocto
-- integer string ("1000000000000000000000000") or a DISPLAY string ("0 NEAR", "<0.001 NEAR", "0.020 NEAR",
-- "1.00 NEAR", "1,234.56 NEAR"). The old SUM(SAFE_CAST(... AS BIGNUMERIC)) skipped every display row (an undercount).
-- PARSE RULES, per matched row (`dep` = the raw string):
--   yocto      SAFE_CAST(dep AS BIGNUMERIC) is not NULL                     -> dep / 1e24 NEAR, exact
--   display    dep matches ^([0-9][0-9,]*(?:\.[0-9]+)?) NEAR$                -> the number, commas removed, in NEAR;
--              ROUNDED to the decimals shown: each row may be off by up to one unit of its last digit (a '0 NEAR' row
--              is taken as exactly 0 — '<0.001 NEAR' exists for anything smaller), summed in display_round_max_near
--   below      dep = '<0.001 NEAR'                                          -> 0, COUNTED (n_below_0001): the day
--              may be short by at most n_below_0001 x 0.001 NEAR (the adapter states this bound on the day's source)
--   neither    anything else (NULL, another unit, 'K'/'M' suffixes, ...)  -> the day emits NO native row (HAVING): a
--              named hole downstream ('no native-NEAR row', unknown, never 0)
-- `dep` comes from ONE expression, marked `-- @native_deposit_expr` below: the adapter (fetch/near_bigquery._sql)
-- swaps in config.NEAR_P2P_HISTORY['native_deposit_expr'] when it is set to an exact field (e.g. a yocto column the
-- sample's row dump shows); its default is the text here. BigQuery cannot be run from the repo: the SQL is checked
-- by reading and by a Python mirror of the parse (near_p2p_history.parse_deposit), not by execution.
-- Parameters: @d0 DATE, @d1 DATE, @tokens ARRAY<STRING>. Output: day, token ('NEAR' = native, in NEAR), amount
-- (string), n; and on the native row only (NULL on token rows): n_yocto, n_display, n_below_0001, near_yocto,
-- near_display, display_round_max_near.
WITH contracts AS (
  SELECT DISTINCT block_date AS day, receipt_receiver_account_id AS account_id
    FROM `bigquery-public-data.crypto_near_mainnet_us.receipt_actions`
   WHERE block_date BETWEEN @d0 AND @d1
     AND action_kind IN ('FUNCTION_CALL', 'DEPLOY_CONTRACT')
     AND NOT REGEXP_CONTAINS(receipt_receiver_account_id, r'^0x[0-9a-f]{40}$')
),
native_rows AS (
  -- every matched TRANSFER row and its raw deposit string
  SELECT ra.block_date AS day,
         JSON_VALUE(ra.args, '$.deposit') AS dep  -- @native_deposit_expr
    FROM `bigquery-public-data.crypto_near_mainnet_us.receipt_actions` ra
    LEFT JOIN contracts c1 ON c1.day = ra.block_date AND c1.account_id = ra.receipt_predecessor_account_id
    LEFT JOIN contracts c2 ON c2.day = ra.block_date AND c2.account_id = ra.receipt_receiver_account_id
   WHERE ra.block_date BETWEEN @d0 AND @d1
     AND ra.action_kind = 'TRANSFER'
     AND ra.receipt_predecessor_account_id != 'system'
     AND ra.receipt_predecessor_account_id != ra.receipt_receiver_account_id
     AND c1.account_id IS NULL AND c2.account_id IS NULL
),
native_fmt AS (
  -- the parse rules above: yocto first; a display number only where the yocto cast fails
  SELECT day, dep, yocto,
         IF(yocto IS NULL, SAFE_CAST(REPLACE(shown, ',', '') AS BIGNUMERIC), NULL) AS shown_near,
         -- one unit of the last digit shown (1.00 -> 0.01; 0.020 -> 0.001); '0 NEAR' is exact
         IF(yocto IS NULL AND shown IS NOT NULL AND shown != '0',
            POW(BIGNUMERIC '10', -IF(STRPOS(shown, '.') > 0, LENGTH(shown) - STRPOS(shown, '.'), 0)), NULL) AS round_max,
         yocto IS NULL AND IFNULL(dep = '<0.001 NEAR', FALSE) AS below_0001
    FROM (SELECT day, dep, SAFE_CAST(dep AS BIGNUMERIC) AS yocto,
                 REGEXP_EXTRACT(dep, r'^([0-9][0-9,]*(?:\.[0-9]+)?) NEAR$') AS shown
            FROM native_rows)
),
native AS (
  -- the IFNULL(SUM(..), 0)s are safe ONLY because of the HAVING: every row of a kept day is in one of the three
  -- formats, so a format with no rows that day contributes exactly 0
  SELECT day, 'NEAR' AS token,
         CAST(IFNULL(SUM(yocto), 0) / BIGNUMERIC '1000000000000000000000000' + IFNULL(SUM(shown_near), 0)
              AS STRING) AS amount,
         COUNT(*) AS n,
         COUNTIF(yocto IS NOT NULL) AS n_yocto,
         COUNTIF(shown_near IS NOT NULL) AS n_display,
         COUNTIF(below_0001) AS n_below_0001,
         CAST(IFNULL(SUM(yocto), 0) / BIGNUMERIC '1000000000000000000000000' AS STRING) AS near_yocto,
         CAST(IFNULL(SUM(shown_near), 0) AS STRING) AS near_display,
         CAST(IFNULL(SUM(round_max), 0) AS STRING) AS display_round_max_near
    FROM native_fmt
   GROUP BY 1, 2
  -- R30, narrowed by R32: a day whose matched TRANSFER rows carry ANY deposit in NEITHER format emits NO native row
  -- (a named hole downstream: 'no native-NEAR row', unknown, never 0). A day with zero matched rows already emits no
  -- row (GROUP BY over zero rows: zero groups).
  HAVING COUNTIF(yocto IS NULL AND shown_near IS NULL AND NOT below_0001) = 0
),
ft AS (
  SELECT f.block_date AS day, f.contract_account_id AS token,
         CAST(SUM(SAFE_CAST(f.delta_amount AS BIGNUMERIC)) AS STRING) AS amount, COUNT(*) AS n
    FROM `bigquery-public-data.crypto_near_mainnet_us.ft_events` f
    LEFT JOIN contracts c1 ON c1.day = f.block_date AND c1.account_id = f.involved_account_id
    LEFT JOIN contracts c2 ON c2.day = f.block_date AND c2.account_id = f.affected_account_id
   WHERE f.block_date BETWEEN @d0 AND @d1
     AND f.contract_account_id IN UNNEST(@tokens)
     AND f.standard = 'nep141' AND f.cause = 'ft_transfer' AND NOT STARTS_WITH(f.delta_amount, '-')
     AND f.involved_account_id != f.affected_account_id
     AND c1.account_id IS NULL AND c2.account_id IS NULL
   GROUP BY 1, 2
)
SELECT day, token, amount, n, n_yocto, n_display, n_below_0001, near_yocto, near_display, display_round_max_near
  FROM native
UNION ALL
SELECT day, token, amount, n, CAST(NULL AS INT64), CAST(NULL AS INT64), CAST(NULL AS INT64), CAST(NULL AS STRING),
       CAST(NULL AS STRING), CAST(NULL AS STRING)
  FROM ft
ORDER BY day, token
