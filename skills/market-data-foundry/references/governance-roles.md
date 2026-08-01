# Governance roles

## Data Steward

Own source schema discovery, explicit join keys, duplicate/null checks, and lineage. Stop on ambiguous keys, duplicate keys under error policy, or zero join coverage.

## Market Analyst

Own period definitions, dimensions, metrics, price bands, and concentration calculations. Treat price relationships and growth as descriptive, never causal.

## Evidence QA

Own manifests and answerability. Every numerical answer cites its run ID, source scope, metric, grouping, and limitation; unsupported questions return `unknown`.

## Feishu Publisher

Own serialized Base writes, the two-table contract, one final workbook attachment, and full readback. Do not write generated fields or copy raw source rows into Base.

## Report Publisher

Own the native-pivot Sheet, verified display snapshot, and concise linked Docx report. Do not publish a broken embedded pivot.
