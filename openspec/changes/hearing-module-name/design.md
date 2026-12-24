# Design: hearing module name

## Survey

Measured on `main` at `93ea41062` with a dry run of `tools/maintainer/rename_modules.py` and a table holding one extra row, `audition` to `hearing`. Nothing was written.

| Scope | Files moved | Files changed | Replacements | Name collisions | Undecided matches |
| --- | --- | --- | --- | --- | --- |
| identifiers | 88 | 219 | 1610 | 4 | 0 |
| keys | 6 | 368 | 2052 | 5 | 0 |
| operator | 0 | 31 | 69 | 0 | 0 |
| persisted | 0 | 4 | 4 | 0 | 0 |
| prose | 1 | 207 | 624 | 0 | 0 |

Scopes overlap, so a file can count in more than one row. All nine collisions are uses of `hearing` for the developmental hearing band (D6): `kaine/boot/perception_feed.py`, `kaine/cycle/__main__.py` and five test files. The dry run has no rule for D2's `hearing.report` or D7's quotations yet, so the counts will move slightly.

The keys scope also renames the capabilities `audition-predictive` and `audition-prosody`, and the matching delta folders in `attention-driven-audition` and `latent-content-privacy`.

## Decisions

### D1. The name is `hearing`

The other sensory modules are named for the sense: `vision`, `interoception`. "Hearing" and "audition" name the same sense, so the meaning does not move. The Stanford Encyclopedia of Philosophy's entry on auditory perception uses the two words interchangeably for the modality and sets it beside vision.

Names considered and not chosen:

- `auditory_perception`: accurate, but it names a process where its neighbours name a sense, and `auditory` is the same Latin root.
- `audio`: names the signal. It is close to `audio_in`, which the project left in June, and it collides with the `audio` install extra and the `audio-output` capability.
- `aural`: ACT-R's word for its counterpart (Anderson et al. 2004 describe a visual module beside "rudimentary vocal and aural systems"). It is precise, less plain, and Latin again.

### D2. Events

| Today | After |
| --- | --- |
| `audition.out` (stream) | `hearing.out` |
| `audition.perception` | `hearing.report` |
| `audition.transcription` | `hearing.transcription` |
| `audition.emotion` | `hearing.emotion` |
| `audition.prosody` | `hearing.prosody` |
| `audition.speaker_embedding` | `hearing.speaker_embedding` |
| `audition.stt` (residency component) | `hearing.stt` |
| `audition_acoustic`, `audition_tone` (welfare processor labels) | `hearing_acoustic`, `hearing_tone` |

`audition.perception` is the only one whose second part changes. The codemod renames by module key and would produce `hearing.perception`, so the table needs an explicit `EVENT_TYPES` entry that wins over the key rule. A fixture test covers it.

### D3. Aliases reuse the October tables and window

One new row in `MODULES` drives the codemod, the config normaliser, the seam aliases and the readers of stored data. No release has been cut since the October rename, so both renames ship in the same first release. The existing `ALIAS_LAST_RELEASE` rule (the second release after it, and at least 90 days) therefore covers this one too, and `functional-module-names-drop-aliases` removes both sets together.

Stored names stay readable permanently: module keys in bundles, fork snapshots and checkpoints, `source` and `type` in recorded datasets, and the two welfare labels in recorded advisories.

### D4. An entry can be pending while the rest stay done

`SCOPE_STATUS` is one table for every name, and every scope in it is `done`. Adding a row today would make every scope of the new name due in the same PR, across several hundred files. Each entry gains an optional `status` that overrides the scope's status for that name alone. The guard and the runtime aliases read the effective status. When the last step lands, the override is removed.

### D5. Privacy and welfare readers accept both names for good

Two readers decide what is protected by matching names:

- the heard-speech rules in `kaine/faithful/external_input.py` and `kaine/faithful/episodic_own_content.py`, which keep other people's words out of the entity's own memory;
- the processor table in `kaine/lifecycle/welfare_signal.py`, which finds blind and silent sensors.

A record written before the rename, or replayed from an old bundle, still says `audition.transcription`. If the privacy rule knew only the new name it would treat that record as the entity's own content. Both readers therefore map the stored name through `kaine/legacy_aliases.py` before they match. These aliases are outside the operator window and are never dropped. Tests feed each reader both spellings and expect the same decision.

### D6. Existing uses of "hearing" keep their names

The word already names one other thing: the filter that widens what the entity hears during development. That covers the hearing band, the hearing stage, `[perception_feed.stimulus_source.hearing]`, `hearing_stage.json` and the `hearing` field in the maturation diagnostics. These describe the development of the same sense and stay as they are. The nine collisions in the survey are all this use. Each is decided in the first PR and recorded in the table.

### D7. "Audition" in cited titles and quotations stays

References and quotations keep the word their source used. The table gets a guarded rule: the capitalised module name, identifiers, keys and code spans are renamed, and matches inside a reference entry or a quotation are kept. Undecided matches go to the codemod's review queue.

### D8. The golden traces compare across the rename

`tools/maintainer/golden-compare.sh` compares fixture files by name, so `audition.json` on `main` against `hearing.json` on the branch would report a missing file. The identifiers step adds a name map to the comparison. The recorded steps must be bit-identical.

### D9. Order

This lands after module-core 2.3, which puts module names in constants, and before module-core group 4, so the event registry and the payload models are written once with the final name. It also lands before module-core 5.4, which moves this module onto the shared predictive unit. While the identifiers and keys steps are open, no other PR touches the module.

## Risks

- **A half-renamed stream.** If a producer moves to `hearing.out` while a consumer still reads `audition.out`, the consumer goes quiet without an error. The keys step moves both sides in one PR, and `tests/test_stream_registry_drift.py` and `tests/test_config_stream_wiring.py` check the pairs.
- **In-flight branches conflict.** The older privacy branches touch this module. They are ported piece by piece later, and the codemod can be run on a branch before its port.
- **The rename reaches what the entity reads.** The codemod never edits entity-facing text. "What I hear" in `kaine/faithful/felt.py` is already plain and keyed by source, so only its key changes. A test checks that the rendered lines are byte-identical before and after.

## Sources

Opened:

- O'Callaghan, C. Auditory Perception. Stanford Encyclopedia of Philosophy. https://plato.stanford.edu/entries/perception-auditory/
- Anderson, J. R. et al. (2004). An integrated theory of the mind. Psychological Review 111(4).

Seen only as a search result:

- "Hearing". Open Encyclopedia of Cognitive Science, MIT Press, which gives "audition" as another name for the same modality. https://oecs.mit.edu/pub/nsjk8k6v
