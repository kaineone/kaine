# Tasks: hearing-module-name

Starts after module-core 2.3 and finishes before module-core group 4. Each numbered group is one PR from a fresh `main`. The codemod PRs carry the `large-change` label. PRs marked (second review) also get an independent review.

## 0. Decisions

- [x] 0.1 Proposal, design, tasks and spec deltas
- [ ] 0.2 The operator confirms the name `hearing`

## 1. Table, status override and readers (second review)

- [ ] 1.1 `kaine/legacy_names.py`: the optional per-entry `status`, the `audition` row (pending in every scope), the `audition.perception` to `hearing.report` entry, the welfare labels, the guarded rules for cited titles (D7) and the accepted collisions (D6)
- [ ] 1.2 `kaine/legacy_aliases.py`, `tools/maintainer/rename_modules.py` and `tests/test_module_names_guard.py` read the effective status; fixture tests for the override and for the event entry
- [ ] 1.3 The heard-speech and welfare readers match through the alias map; tests with both spellings expect the same decision (D5)
- [ ] 1.4 The dry-run report for all five scopes, with its review queue decided, attached to the PR

## 2. Identifiers

- [ ] 2.1 `--scope identifiers`: the package, classes, factories and test files
- [ ] 2.2 The golden fixture moves and `golden-compare.sh` maps the old file name; traces bit-identical (D8)

## 3. Keys and wire names (second review)

- [ ] 3.1 `--scope keys`: `name`, stream, event types, config tables and flags, seams, and the constants in `kaine/module_names.py` and `kaine/bus/event_types.py`
- [ ] 3.2 Welfare readers and the producer in the same PR; blind and silent sensor tests pass under the new names
- [ ] 3.3 The old-stream cleanup and the preboot warning cover `audition.out`; the config reference is regenerated
- [ ] 3.4 Rendered entity-facing lines byte-identical before and after

## 4. Operator surface and stored names (second review)

- [ ] 4.1 `--scope operator,persisted`
- [ ] 4.2 A bundle and a fork snapshot written before the rename restore with nothing lost, and a second start changes nothing

## 5. Docs, specs and close-out

- [ ] 5.1 `--scope prose`; `docs/09-modules/hearing.md`; `openspec/specs/hearing/`; the module names page and the deprecated-names page
- [ ] 5.2 The module contract page no longer lists the exception
- [ ] 5.3 Remove the status override; the guard is strict for every name
- [ ] 5.4 Add the new aliases to `functional-module-names-drop-aliases`
- [ ] 5.5 Paper: REVISION-NOTES entry and the name change, for the operator to review
- [ ] 5.6 `openspec validate hearing-module-name --strict`; archive
