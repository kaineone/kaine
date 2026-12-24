# Tasks: shared-salience-scale

Design now, build later. Groups 2 to 4 do not start until module-core 4.2, group 5 and 6.2 are on `main`, and group 1 is done.

## 0. Design

- [x] 0.1 Research note, proposal, design, spec delta and lead review
- [ ] 0.2 Operator decisions 1 to 3 (`design.md`)

## 1. Measurement (S7)

- [ ] 1.1 Operator approval to read the archived research logs, and which boots
- [ ] 1.2 Ratio distribution, access count and alert coincidence per source; counts and aggregates only
- [ ] 1.3 Replay through the scorer in both modes: access and report-bar crossings per source, and the longest run of consecutive accesses by one source
- [ ] 1.4 Close R4 and R5 in `review.md`; settle S1 and S3; independent science review

## 2. Scale (second review)

- [ ] 2.1 The tier function, the tier table and the start-up check
- [ ] 2.2 `[workspace.salience_scale]` with `module_levels` as the shipped mode; bit-identical test against the golden traces and a broadcast replay
- [ ] 2.3 The predictive modules take `lo` and `hi` from the scale in `shared` mode; the world model uses the ratio
- [ ] 2.4 Every other published event declares a tier; a test fails on one with none

## 3. Selection and records (second review)

- [ ] 3.1 The tie-break by error ratio, then entry id
- [ ] 3.2 The mode in the run manifest and preservation bundles; a mismatched revive stops

## 4. Docs

- [ ] 4.1 The module contract page, the workspace chapter and the configuration appendix
- [ ] 4.2 REVISION-NOTES entry for paper sections A.1 and A.2, for the operator
- [ ] 4.3 `openspec validate shared-salience-scale --strict`; archive
