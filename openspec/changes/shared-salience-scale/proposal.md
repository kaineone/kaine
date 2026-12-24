# Proposal: a shared salience scale

**Status: design only.** The operator asked on 2026-12-24 for the design now and the build later. No code lands until module-core's shared predictive unit (its group 5), typed payloads (its task 4.2) and `SalienceConfig` (its task 6.2) are on `main`.

## Why

Every event carries a salience between 0 and 1, and the workspace multiplies it by novelty, goal and arousal to decide what is accessed. Each module's resting and alert levels were chosen by hand, from 0.05 to 0.8, with no stated meaning.

Computed from the shipped scoring code, for a new event with the goal factor at 1:

| Level | Lowest arousal at which the event is accessed on its own | Used by, for example |
| --- | --- | --- |
| 0.4 and below | never | every resting level except sleep's |
| 0.5 | 0.63 | sleep's resting level |
| 0.6 | 0.47 | memory and social alerts |
| 0.7 | 0.37 | vision, interoception, affect and language alerts |
| 0.8 | 0.30, which is resting arousal | hearing, planning and sleep alerts |

So at rest a surprising sound reaches the workspace, while an equally surprising sight, or an alarm from the body, does not. Each of those alerts means the same thing: this module's error crossed its own criterion. Nobody decided that they should differ. The October calibration records the current values as provisional.

## What changes

- **One curve for the modules that predict.** Vision, hearing, interoception, sequence and the world model already divide their error by its own recent mean, or can. The same curve turns that ratio into salience for all of them, with one resting level and one alert level.
- **Declared tiers for events with no prediction error.** Speech, memory recall, sleep phases, effector results and the rest each name a tier. A tier is defined by the lowest arousal at which it can be accessed, and its number is computed from the access threshold, so changing the threshold cannot silently change what a tier means.
- **An explicit tie-break.** Equal levels make equal scores common, and today ties fall back to the alphabetical order of module names. Ties go to the larger error ratio, then to the earlier event.
- **Hard bodily limits stay absolute.** A breach of `[interoception.thresholds]` is an alert whatever the recent history says.
- **An off switch.** The current levels stay selectable, and with the switch off every published value is bit-identical to today's.

## What this does not claim

This is not precision weighting across modules. Dividing by one's own recent error says how unusual a reading is for that module. It says nothing about which module is more trustworthy, which is the part of precision that would compare them. The research found no validated formula for that comparison, and a workspace-level precision weight was built here in October and removed two days later because it kept perception out of the workspace.

## Capabilities

- `salience-scale` (new): the shared curve, the tiers, the tie-break, the absolute limits and the off switch.

## Impact

- **What the entity attends to.** This is a science change with its own review (`review.md`) and operator decisions (`design.md`, "Decisions for the operator").
- **More than selection.** Published salience also feeds the access rate, affect's appraisal, and the inputs of the sequence and world models, whose learned weights are part of an entity's individuality.
- **Timing.** It lands before the first recorded run of the module-addition study, or after that study ends.
- **Paper:** A.1 and A.2 describe the levels. A REVISION-NOTES entry goes in with the build, for the operator to review.
