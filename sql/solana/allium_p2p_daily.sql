-- SOLANA P2P TRANSFER VOLUME PER UTC DAY, FROM ALLIUM (R44 lane AL, Jake 2026-12-08, item E.15). Snowflake SQL, run as
-- a saved Explorer query through Allium's Explorer API (fetch/allium.py). Table: solana.assets.transfers (one row per
-- native SOL or SPL token transfer, legacy SPL and Token-2022, with Allium's usd_amount; history from December 2020).
--
-- OUR P2P DEFINITION (the Artemis method, as sql/ethereum/bigquery_p2p_daily.sql rebuilds it): native + token
-- transfers where neither side is a contract, no self-transfers, no mint or burn. On Solana:
--   * top level only (inner_instruction_index IS NULL): the transfer is an instruction of the transaction itself, so
--     its sender signed it. A program-derived account cannot sign, so a program never sends at the top level.
--     Transfers a program makes by cross-program invocation (DEX swaps, vault and pool moves, protocol payouts) are
--     inner instructions and are out, as Ethereum's internal transfers are.
--   * value transfers only: transfer_type sol_transfer (system transfer / transferWithSeed) or spl_token_transfer
--     (transfer / transferChecked); not account closures and rent returns, not excess-lamport withdrawals, not
--     Token-2022 fee rows, not token-account ownership changes, not createAccount rent funding, not nonce withdrawals.
--   * from_address and to_address are the owners; both present (no mint, no burn) and different (no self-transfer).
--   * SPL tokens priced from an external feed only (is_dex_price = FALSE): a token priced only from its own DEX pools
--     is left out, as Artemis keeps to stablecoins and liquid tokens. Native SOL is always counted.
-- KNOWN DIFFERENCE: a top-level transfer INTO a program-owned account (a direct deposit to a program's vault) is
-- counted; Ethereum's SQL drops contract receivers. The validation against Artemis (90 days, weekly +-10%) measures it.
--
-- Parameters (text-substituted by Allium; fetch/allium.py passes only YYYY-MM-DD dates): {{d0}}, {{d1}} inclusive.
-- Output: one row per day that holds rows. A day with no row is UNKNOWN to the reader, never 0.
SELECT
    TO_DATE(block_timestamp)                                                        AS day,
    SUM(CASE WHEN transfer_type = 'sol_transfer' THEN usd_amount END)               AS sol_usd,
    SUM(CASE WHEN transfer_type = 'spl_token_transfer' AND is_dex_price = FALSE
             THEN usd_amount END)                                                   AS spl_usd,
    COUNT_IF(transfer_type = 'sol_transfer')                                        AS n_sol,
    COUNT_IF(transfer_type = 'spl_token_transfer' AND is_dex_price = FALSE
             AND usd_amount IS NOT NULL)                                            AS n_spl,
    COUNT_IF(transfer_type = 'sol_transfer' AND usd_amount IS NULL)                 AS n_sol_unpriced,
    COUNT_IF(transfer_type = 'spl_token_transfer'
             AND (is_dex_price IS DISTINCT FROM FALSE OR usd_amount IS NULL))       AS n_spl_left_out,
    MAX(block_timestamp)                                                            AS last_ts
FROM solana.assets.transfers
WHERE block_timestamp >= TO_TIMESTAMP_NTZ('{{d0}}')
  AND block_timestamp <  DATEADD(day, 1, TO_DATE('{{d1}}'))
  AND inner_instruction_index IS NULL
  AND transfer_type IN ('sol_transfer', 'spl_token_transfer')
  AND type IN ('transfer', 'transferChecked', 'transferWithSeed')
  AND from_address IS NOT NULL
  AND to_address IS NOT NULL
  AND from_address <> to_address
GROUP BY 1
ORDER BY 1
