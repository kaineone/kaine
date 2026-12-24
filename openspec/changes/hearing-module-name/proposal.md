# Proposal: the audition module becomes the hearing module

## Why

In October the Greek and Latin module names gave way to functional ones (`2026-10-14-functional-module-names`). Its table left one row marked "unchanged": Audition. The module had been called `audio_in` until June, when it took the paper's name (`2026-06-07-rename-audition-vox`). The module-core gap analysis then listed `audition.perception` as the one processor report that does not match `vision.report`, `interoception.report` and `sequence.report`.

The operator decided on 2026-12-24 that the event name is a symptom. The discrepancy is the Latin-sounding module name, and the replacement should say what the module does, as `vision` and `interoception` do.

What the module does is the whole sense: it encodes any sound, predicts the next moment of it, and on speech also reads tone of voice, prosody, the speaker and, when switched on, the words. The plain name of that sense is hearing.

## What changes

- The module, its class, package, config table, stream and state key become `hearing` / `Hearing` / `[hearing]` / `hearing.out`.
- `audition.perception` becomes `hearing.report`. The other events keep their second part: `hearing.transcription`, `hearing.emotion`, `hearing.prosody` and `hearing.speaker_embedding`.
- The old names keep working through the machinery the October rename built. An operator's `[audition]` table is read with a deprecation line for the same window as the other old names. Stored data (preserved bundles, fork snapshots, research logs) is read under the old names permanently and never rewritten.
- `kaine/legacy_names.py` gains an optional status on each entry, so this rename can land in steps while the guard stays strict for every other name.

Nothing the entity perceives, computes or remembers changes.

## Capabilities

- `module-naming` (modified): Hearing replaces Audition in the list of functional names, and the names that protect privacy and welfare are recognised under both spellings.
- `audition` (modified): the module's identity and event names. The folder itself moves to `openspec/specs/hearing/` with the specs step.

## Impact

- **Code:** a search on `main` at `93ea41062` finds the name in 105 files under `kaine/`, 249 test files, 61 docs pages, 30 specs and 10 config files. The codemod `tools/maintainer/rename_modules.py` does the edits; its rules are what gets reviewed.
- **Welfare:** `kaine/lifecycle/welfare_signal.py` recognises the hearing reports by event type. Producer and reader change in one PR, with a second review.
- **Privacy:** `kaine/faithful/external_input.py` and `episodic_own_content.py` recognise heard speech by source and event type. They must recognise both spellings for good.
- **Operators:** an existing `[audition]` table keeps working for the deprecation window.
- **Paper:** the paper calls the module Audition, and October's rule is that the paper is the authority for module names. The paper change goes to the operator.
