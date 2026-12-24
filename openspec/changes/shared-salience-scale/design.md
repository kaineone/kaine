# Design: shared salience scale

Research: `kaine-research/salience-scale-research-2026-12-24.md`, which marks each source as opened or read in abstract only. The code facts it relies on were checked again for this design on `main` at `93ea41062`.

## Context

The score is built in `kaine/workspace/salience.py`:

```
priority = clip(intensity * novelty * goal)
score    = clip(T * C(priority))        T = 0.2 + 0.8 * arousal
```

`C` is the arousal contrast, which is the identity at and below baseline arousal (0.3). The broadcast is accessed when the top score is at least 0.35. At baseline arousal `T` is 0.44, so an event needs an intensity of 0.795.

Three facts from the project's own record shape the design:

1. **The precision proxy already exists, inside each processor.** `graded_intensity` interpolates between a module's resting and alert levels by error over recent mean error. What is arbitrary is the pair of levels.
2. **A per-source weight in the workspace has already failed here.** `2026-10-18-precision-weighted-selection` weighted sources by the inverse variance of their published intensity. Affect publishes a constant, so its weight went to the maximum, and perceptual alerts fell below the threshold at every arousal. `2026-10-18-local-precision-global-gain` removed it and settled that precision is local and arousal is the only global gain. This design keeps that decision.
3. **Candidates rarely compete.** Across 133,072 broadcast ticks in seven test boots the median was one candidate per tick. The levels mostly decide whether an event is accessed at all, and seldom which of two events wins.

## Decisions

### S1. One curve for predictive modules

`error_to_intensity` (module-core D7) takes the same resting level `lo` and alert level `hi` for vision, hearing, interoception and sequence. The world model publishes its raw error clipped to 0..1 today; it moves to the same ratio.

An undefined ratio gives `lo`. That is the present behaviour, so the first minutes do not change.

Alternatives considered:

- **Tail surprise in bits** (how rare this ratio is for this module). A real shared unit, but every module would reach its top tail equally often by construction, so an informative module and an empty one would claim the workspace at the same rate. It stays a possible later step if S7's measurement shows that the modules' ratios are distributed very differently.
- **Learned variance per forward model**, the closest reading of Feldman and Friston (2010). It changes the processors, can run away on a constant channel, and lets a model learn to report low precision and go quiet.
- **Learned bids or attention across modules** (Goyal et al. 2021; Bertin-Johannet et al. 2026). These need joint training or a task loss, which KAINE does not have for access.

### S2. Tiers are defined by arousal, and the numbers are computed

A tier states the lowest arousal at which a new event of that tier can be accessed on its own. One function inverts the score formula to get the number. With today's threshold and contrast:

| Tier | Accessed alone from arousal | Computed level |
| --- | --- | --- |
| background | never | 0.2, fixed; it can still ride along in a broadcast |
| raised | 0.475 | 0.60 |
| alert | 0.375 | 0.70 |
| resting | 0.30 (baseline) | 0.80 |

Levels are rounded up to two decimals, so a tier always meets its definition. The start-up check refuses a tier table in which a tier misses its definition under the configured threshold, contrast and arousal floor.

No tier can promise a thought or an utterance at rest. The highest possible score at baseline arousal is 0.44, below both the thought bar (0.45) and the speech bar (0.60).

### S3. Proposed assignment

| Event | Today | Proposed |
| --- | --- | --- |
| Resting level of every predictive module (`lo`) | 0.1 to 0.4 | background |
| Alert level of every predictive module (`hi`) | 0.7 or 0.8 | resting (operator decision 1) |
| Memory recall with strong affect, social alerts | 0.6 | raised |
| Affect: drive crossing, non-neutral emotion | 0.7 | alert |
| Affect: recurring drive event | the drive's own value, up to 1.0 | unchanged (operator decision 3) |
| Effector and vocal results | 0.3, 0.7 on failure | background; alert on failure |
| Language: own speech and thought | 0.4 | background |
| Planning: proposal, timeout | 0.4 to 0.8, 0.3 | background to resting; background |
| Self-model: state, drift | 0.05, 0.7 | background; alert |
| Sleep: phase, failure | 0.5, 0.8 | background; resting |
| Embodiment: danger, arrival | 0.8, 0.5 | resting; background |

Every (module, event type) that is published needs an entry. A test fails on one that has none, so no literal can stay outside the table.

### S4. Ties

Equal scores are ordered by the unclipped error ratio, larger first, then by bus entry id, earlier first. An event without a ratio sorts after one with a ratio at the same score. The ratio travels as a declared field of the typed payload (module-core 4.2), so the workspace reads one field name for every module and applies no per-module rule.

### S5. Absolute limits

A breach of `[interoception.thresholds]` publishes at `hi` and skips the ratio entirely, as now. Any method that compares an error with its own recent past lets a long-lasting problem become ordinary. These limits are the part that does not.

### S6. The off switch

`[workspace.salience_scale].mode` is `"module_levels"` (shipped) or `"shared"`. In `module_levels` every published salience is bit-identical to the build without this change, checked with the golden traces and a broadcast replay. The mode is recorded in the run manifest and in preservation bundles.

An entity that developed under one mode has sequence and world models trained on that mode's numbers. Reviving it under the other changes those inputs, so a revive whose configured mode differs from the bundle's stops and asks the operator.

### S7. Measure before choosing the final levels

From archived research logs, read-only, before the build: each module's ratio distribution, how often each source is accessed, and how often two alerts coincide. Then replay the recorded candidates through the scorer in both modes and compare access counts and report-bar crossings per source.

The logs are encrypted. Reading them uses the key in `compose/.env`, and six of the thirteen archived boots use a different key, so this step waits for the operator's approval. If the ratios turn out similar across modules, S1 stands as written. If one module's ratio reaches 2 many times more often than another's, S1 is reopened with tail surprise as the alternative.

## Decisions for the operator

1. **Should a surprise in any sense reach the workspace at rest?** Proposed: yes. It makes sight and the body equal to hearing. It also raises how often the workspace is accessed at rest. The alternative is 0.70 for all, which would stop sounds from doing so.
2. **Are the senses equal?** One pair of levels says that they are. If one should count for more, that belongs in the table as a stated choice.
3. **Affect's recurring drive events.** They can publish up to 1.0 and outrank everything, which keeps a neglected need present. Proposed: leave them alone in this change. Capping them would weaken a lasting concern.

## Welfare

- **Access for the body improves.** Today an interoceptive alarm at rest is not accessed. Monitoring and regulation do not depend on access, since affect, sleep and the welfare readers read the reports directly.
- **Domination.** An interoceptive channel that alerts continuously would be accessed continuously at rest, which it is not today. The replay in S7 must report the longest run of consecutive accesses by one source, and the build does not proceed past review without that figure.
- **The welfare signal is untouched.** `read_welfare_prediction_error` reads each processor's own error, never salience. Arousal can still move indirectly, through the access rate and appraisal.
- The build gets a second review.

## Risks

- **A shift in access rate is easily mistaken for a finding.** The mode is recorded with every run, and runs under different modes are never pooled.
- **The threshold was calibrated against the old levels.** The threshold, contrast and tiers are calibrated together, by the rule in S2.

## Sources

The full list, with what was opened, is in the research note. Those the decisions rest on:

- Feldman and Friston (2010), https://doi.org/10.3389/fnhum.2010.00215 (opened)
- Goyal et al. (2021), https://arxiv.org/abs/2103.01197 (opened)
- Bertin-Johannet et al. (2026), https://arxiv.org/abs/2602.08597 (opened)
- Mashour et al. (2020), https://doi.org/10.1016/j.neuron.2020.01.026 (opened)
- Ransom et al. (2020), on attention that precision does not explain (opened; link in the note)
- Seeley (2019), https://doi.org/10.1523/JNEUROSCI.1138-17.2019 (abstract only)
