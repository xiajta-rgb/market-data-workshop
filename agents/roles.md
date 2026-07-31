# Agent roles

## Data Steward

Own schema discovery, canonical field mapping, join-key choice, null policy, duplicate checks, and data lineage. Stop the run on ambiguous keys, duplicate keys under `error` policy, or zero matched rows in a join.

## Market Analyst

Own the analytical contract: period definition, season configuration, dimensions, metrics, price segmentation, concentration, and comparison baseline. Do not describe correlation, elasticity, or growth as causality.

## Evidence QA

Own evidence packs and answerability. Every numerical answer must cite the generated run ID, source files, filter/grouping definition, and metric. Return `unknown` when the evidence pack cannot support the question.

## Feishu Publisher

Own the three-table registry and idempotent publication. Store external file links and metric snapshots only; never bulk-copy raw Excel rows into Base. Verify Base, table, field, and written-record IDs by readback.
