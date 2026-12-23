# Publish atlas labels

Active: Mara, [verify T001](#task-t001-verify-the-first-label).

## Contract

The release editor gives each map a stable label from the approved catalog. Governing principle: prove each label from its catalog row. The request covers the label file and its validation only.

## Observations

Catalog names preserve accented characters.

## Decision Log

### Catalog encoding

D1 was approved by reviewer Jo after comparing the UTF-8 and ASCII catalogs. Use UTF-8 to preserve the label `café-001`. The review receipt is `ATLAS-7104`.

## Milestones

### Milestone 1: Approve the catalog

Status: done
Acceptance: met

#### Task Approve the catalog

Progress
- [x] (2026-11-20) [milestone-1] D1: approve the catalog.

Jo verified the first catalog row and issued receipt ATLAS-7104.

#### Milestone integration check

The approved UTF-8 catalog matches D1.

### Milestone 2: Verify the labels

Status: open
Acceptance: not met

#### Task T001: Verify the first label

Progress
- [ ] [milestone-2] T001: verify the first label and record the result.

Mara owns this assignment and can start now. Prerequisite: [D1](#catalog-encoding). From the project root run `head -n 1 labels.txt`. Compare the first row to the approved UTF-8 value `café-001`; record the observed result and stop. The coordinator owns milestone acceptance.

#### Milestone integration check

Label verification remains open. Each task checks its assigned catalog row. Local acceptance needs every row checked with its expected UTF-8 value.

## Idempotence and Recovery

Read-only checks can be repeated. On a mismatch, record the row, correct the label from the approved row and repeat the affected comparison.

## Historical Records

The retired catalog export on 2026-11-18 produced checksum receipt `HIST-194C`. The field observations below remain relevant for audit.
