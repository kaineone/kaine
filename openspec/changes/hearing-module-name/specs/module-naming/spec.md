## MODIFIED Requirements

### Requirement: Modules carry functional names
Each module SHALL be named for the brain system it models, as the paper names
it. The class, the snake_case key (the module `name`, its config table, its
stream prefix, its state directory and its snapshot key) and the prose name
SHALL be: Vision (`vision`), Hearing (`hearing`), Interoception
(`interoception`), Sequence (`sequence`), Affect (`affect`), Sleep (`sleep`),
EpisodicMemory (`episodic_memory`), WorldModel (`world_model`), Language
(`language`), Vocal (`vocal`), Planning (`planning`), ActionSelection
(`action_selection`), SelfModel (`self_model`), SocialCognition
(`social_cognition`), Workspace (`workspace`), Effectors (`effectors`),
Embodiment (`embodiment`), PerceptualLocus (`perceptual_locus`), Supervisor
(`supervisor`), Dashboard (`dashboard`) and Recorder (`recorder`). The
developmental phase SHALL use the key `development`, its stimulus source the key
`stimulus_source`, its end SHALL be called maturation, and the system SHALL
call the individual an entity.

#### Scenario: A module's key drives its wire names
- **WHEN** the Affect module starts
- **THEN** its `name` is `affect`, it reads `[affect]`, and its output stream
  is `affect.out`

#### Scenario: The workspace class does not shadow the package
- **WHEN** code imports `Workspace` from `kaine.workspace`
- **THEN** it gets the workspace class, and `WorkspaceSnapshot` and the
  `workspace.broadcast` stream are unchanged

#### Scenario: The hearing module's names
- **WHEN** the hearing module starts
- **THEN** its `name` is `hearing`, it reads `[hearing]`, its output stream is `hearing.out` and its periodic report has type `hearing.report`

## ADDED Requirements

### Requirement: Protective readers recognise old module names permanently
A reader that decides by module or event name whether a record holds heard speech, or which sensor a welfare report came from, SHALL map stored old names to the new ones before it decides. This mapping SHALL NOT end with the deprecation window for operator names.

#### Scenario: Heard speech stored before the rename
- **WHEN** the heard-speech rule reads a record whose event type is the hearing module's transcription type as it was spelled before the rename
- **THEN** it reaches the same decision as for `hearing.transcription`

#### Scenario: A welfare report recorded under the old name
- **WHEN** the welfare reader reads a hearing report recorded before the rename
- **THEN** it assigns the report to the same processor as `hearing.report`

### Requirement: A rename can be pending for one name
An entry in the mapping table SHALL be able to carry its own scope status, which SHALL override the table's status for that name only. The guard SHALL stay strict for every other name.

#### Scenario: One name is pending
- **WHEN** one entry is pending in the keys scope and the table marks that scope done
- **THEN** the guard accepts that entry's old key and still fails on any other old key
