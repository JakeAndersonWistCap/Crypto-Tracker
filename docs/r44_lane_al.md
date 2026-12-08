# R44 lane AL: Solana's P2P transfer volume from Allium (2026-12-08)

Jake's item E.15: build the reader for Solana's P2P transfer volume from Allium, with the key from `.env` as
`ALLIUM_API_KEY`. Don't move any frozen Solana cell until he has seen the test.

**Short answer.** The reader is built and gated. It uses Allium's Explorer API over the table
`solana.assets.transfers`. The SQL counts native SOL and SPL transfers made at the top level of a transaction, between
two different owners, with no mint or burn. That is our P2P definition on Solana, with two differences named below.
Allium's transfers history goes back to December 2020, so the 1-year key can form. Nothing is stored until Jake
approves. The laptop test is in `docs/r44_laptop_block_al.md`.

## 1. The endpoint and the table

### The endpoint: Allium's Explorer API

Allium runs SQL on its own warehouse (Snowflake SQL). The Explorer API runs a saved query and returns its rows. The
documented workflow has four calls. Every call carries the header `X-API-KEY`.

| Step | Call | Answer |
|---|---|---|
| Save the SQL once | `POST https://api.allium.so/api/v1/explorer/queries` with `title` and `config.sql`, `config.limit`, `config.parameters` | `query_id` |
| Run it for a window | `POST /api/v1/explorer/queries/{query_id}/run-async` with `{"parameters": {"d0": ..., "d1": ...}}` | `run_id` |
| Poll | `GET /api/v1/explorer/query-runs/{run_id}/status` | `created`, `queued`, `running`, then `success`, `failed` or `canceled` |
| Fetch | `GET /api/v1/explorer/query-runs/{run_id}/results` | `{"sql", "data": [rows], "meta"}` |

- An overlong run is cancelled with `POST /api/v1/explorer/query-runs/{run_id}/cancel`.
- A run returns at most 250,000 rows. Ours returns one row a day.
- The reader saves the query once and keeps its `query_id` in `.cache/allium/state.json`, with a hash of the SQL. A
  changed SQL file makes a new saved query. Jake can also pin one with `ALLIUM_P2P_QUERY_ID` in `.env`.
- The Realtime (Developer) API was not used. Its transfer endpoint serves one wallet's history, not the network.
- The precomputed `solana.metrics.overview` was not used. Its `native_token_transfer_volume_usd` and
  `spl_transfer_volume_usd` count every transfer, program transfers included. That is not our P2P definition.

### The table: `solana.assets.transfers`

- One row per native SOL or SPL token transfer, legacy SPL and Token-2022.
- It carries `from_address` and `to_address` (the owners), `transfer_type`, `type`, `inner_instruction_index`,
  `usd_amount` and `is_dex_price`.
- Allium calls it "Production-Ready". Its key is `block_timestamp`, `txn_id`, `unique_id`.

### The doc pages relied on (read 2026-12-08; robots.txt allows them)

- https://docs.allium.so/api/explorer/overview.md
- https://docs.allium.so/api/explorer/query-workflow.md (run, poll, fetch; Python example)
- https://docs.allium.so/api/explorer/create-query.md ("The endpoint returns a `query_id`")
- https://docs.allium.so/api/explorer/run-query.md (OpenAPI for `run-async`; "Maximum Rows: 250,000")
- https://docs.allium.so/api/explorer/fetch-query-run-status.md and fetch-query-run-results.md (OpenAPI)
- https://docs.allium.so/api/explorer/cancel-query-run.md
- https://docs.allium.so/api/getting-started.md (`X-API-KEY` header; one key per user)
- https://docs.allium.so/app/run-queries/parameterized-query.md (`{{name}}` parameters set per API request)
- https://docs.allium.so/historical-data/supported-blockchains/solana/solana/assets/transfers.md (columns, transfer
  types, "Native SOL and wrapped SOL share a mint")
- https://docs.allium.so/historical-data/supported-blockchains/solana/solana/assets.md (edge cases)
- https://docs.allium.so/historical-data/supported-blockchains/solana/solana.md ("Allium currently supports Solana data
  from the Genesis block")
- https://docs.allium.so/changelog/solana-data-corrections-2026.md (the October 2026 transfers change and its history
  backfill "from December 2020")
- https://docs.allium.so/historical-data/supported-blockchains/solana/solana/metrics/overview.md (why it was not used)
- https://docs.allium.so/app/organization-management/usage-and-billing.md (Explorer Units)

No account, no key and no Dune were used. No Allium query was run from here.

## 2. The SQL

The file is `sql/solana/allium_p2p_daily.sql`. `{{d0}}` and `{{d1}}` are the first and last day, inclusive. The reader
passes only `YYYY-MM-DD` dates.

```sql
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
```

The day's value is `sol_usd + spl_usd`, at Allium's USD price at the time of each transfer.

## 3. How it matches our P2P definition

Our definition is the Artemis method as the repo rebuilds it for Ethereum (`sql/ethereum/bigquery_p2p_daily.sql`):
native and token transfers where neither side is a contract, no self-transfers, no mint or burn address.

| Our rule | On Solana, in the SQL |
|---|---|
| Neither side is a contract | `inner_instruction_index IS NULL`: only transfers that are instructions of the transaction itself. Their sender signed them. A program-derived account cannot sign, so a program never sends at the top level. Transfers a program makes by cross-program call (swaps, pool and vault moves, protocol payouts) are inner instructions and are out. This is the same cut as Ethereum's: internal transfers are contract-sent, so they are out. |
| Value transfers only | `transfer_type` is `sol_transfer` or `spl_token_transfer`, and `type` is `transfer`, `transferChecked` or `transferWithSeed`. Account closures and rent returns, excess-lamport withdrawals, Token-2022 fee rows, token-account ownership changes, `createAccount` rent funding and nonce withdrawals are out. |
| No mint, no burn | `from_address` and `to_address` are both present. A mint has no sender and a burn has no receiver. |
| No self-transfer | `from_address <> to_address` (the owners). |
| Native plus tokens | Native SOL is always counted. Wrapped SOL moved as a token counts as an SPL transfer. |
| Same-day prices | Allium's `usd_amount`, priced at the time of the transfer. |

### The differences

1. **A top-level transfer into a program-owned account is counted.** An example is a wallet sending SOL straight to a
   program's vault. Ethereum's SQL drops a contract receiver. On Solana the receiver's owner program is not a column of
   the transfers table. This is a small share, and the validation below measures it.
2. **Which tokens count.** Ethereum's rebuild counts stablecoins and WETH. Artemis counts stablecoins and tokens in the
   top DEX pairs. Here an SPL token counts when Allium prices it from an external feed (`is_dex_price = FALSE`). A token
   priced only from its own DEX pools is left out, so a thinly traded token cannot swing the day. The count of
   left-out SPL rows is returned per day (`n_spl_left_out`).

### What the reader treats as unknown

A day stays unknown, never 0, when:

- Allium returns no row for it.
- Its last transfer is before 23:50 UTC. The day is still landing.
- A native SOL transfer on it has no USD price.
- A leg is not a number or is negative.

A day is never carried from another day.

## 4. History depth and the 1-year key

- Allium's Solana data starts at genesis. The transfers table's history was backfilled "from December 2020" in October
  2026 (changelog, step 6, complete 23 October 2026).
- Artemis's CSV holds 2020-10-07..2026-08-25. Only 2026-08-26 to now is missing. That is about 104 days at 2026-12-08.
- The key (`reader.settlement_key`) is 365-day settlement per token now, against the same a year earlier. It forms for
  as-of days from 2026-11-27, the first day with circulating a year back (`SOLANA_P2P_ROUTES["allium"]`). Allium covers
  every P2P day that window needs.
- One caution for Jake's decision. Past 2026-08-26 the "now" window is mostly Allium and the "year ago" window is all
  Artemis. If the two indexers differ in level, the key carries that seam. The validation below measures it. If it
  fails, the other choice is Allium for both windows: it has the history, and it costs more queries.

## 5. The gate: what waits for Jake

- `config.ALLIUM_SOLANA_P2P["approved"]` is `None`. While it is `None`:
  - The daily tier `allium_solana_p2p` calls nothing and stores nothing. It logs one SKIPPED line:
    "Allium reader GATED — not approved by Jake yet ...". The line says whether the key is set, never the key.
  - No handover is declared. `apply_allium_p2p_handover()` declares it only once `approved` is set.
  - The settlement gap text, the A1 key and its rank stay as they are.
- The CLI's dry run is the test. It writes nothing to the store. It writes only `.cache/allium/state.json`, which holds
  the saved query's id.
- With the key missing, the tier and the dry run both say `ALLIUM_API_KEY is NOT set` and skip. That is not an error
  and not a 0.

### When Jake approves

1. Set `approved` to his words and date, for example `{"by": "Jake, 2026-12-xx", "on": "2026-12-xx"}`.
2. Then the tier stores `p2p_transfer_volume_usd` for Solana from 2026-08-26. The source label is
   `allium:solana.assets.transfers/p2p_top_level (Explorer API)`, tier 1. The handover from Artemis is declared on that
   day in Solana's `series_handover`.
3. The tier reads the oldest missing days first, in pieces of at most 7 days, at most 2 pieces a run. About 15 pieces
   cover 2026-08-26 to now, so about 8 daily runs.
4. Before the handover is used for the key, the validation should run: the 90 days 2026-05-28..2026-08-25 against
   Artemis, every complete week within ±10% (Ethereum's rule, `ALLIUM_SOLANA_P2P["validation"]`). The dry run prints
   the daily ratio for any window. The weekly check over 90 days is about 13 more pieces.
5. The frozen Solana cells that then move (settlement, NRR, the A1 key and rank, the gap text) are declared moves of
   that round. None is declared here.

## 6. Budget

- Allium bills Explorer Units per query. No per-query price is published. Usage shows in the Allium app under
  Settings > Usage, by source (API).
- The reader keeps queries small: one query per piece of at most 7 days, at most 2 pieces per daily run, a 180 s
  limit per run (then cancelled), polling every 5 s. The tier's budget is 420 s.
- An admin can cap Explorer Units per day in Settings > Usage Limits.

## 7. Files

- `fetch/allium.py`: the reader (`AlliumSolanaP2P`), the tier entry and the CLI (`--check-key`, `--dry-run`).
- `sql/solana/allium_p2p_daily.sql`: the query.
- `config.py`: `ALLIUM_SOLANA_P2P`, `apply_allium_p2p_handover()`, `SOLANA_P2P_ROUTES["allium"]` (reader, endpoint,
  table).
- `fetch/__init__.py`: the tier `allium_solana_p2p` and its budget.
- `tests/test_r44_al.py`: mocked HTTP only.

## 8. Checks

- `python -m pytest tests/test_r44_al.py`: 17 passed. The tier and network tests (test_no_network, test_pr4c, test_round_g18, test_r20_eth, test_round_g5): 108 passed, 1 skipped.
- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects. The fixture dumps hold no
  Allium data, and the gated tier stores nothing.

## 9. Not confirmed

- The field names in Allium's answers were taken from the docs, not from a live run. The create-query answer's
  `query_id` is named in the prose; the page shows no response schema. The status answer is documented as a bare
  string; the reader also accepts `{"status": ...}`.
- Column names in `data` may come back upper case (Snowflake). The reader lower-cases them.
- Whether Jake's account (free institutional access, pending) can create saved queries through the API was not
  checked. If it cannot, he can save the SQL in the Allium app and put its id in `.env` as `ALLIUM_P2P_QUERY_ID`.
- The cost of one 7-day piece in Explorer Units is unknown until the first run.
