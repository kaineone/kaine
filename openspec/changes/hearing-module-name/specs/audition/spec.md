## RENAMED Requirements

- FROM: `### Requirement: Audition module identity`
- TO: `### Requirement: Hearing module identity`
- FROM: `### Requirement: Audition event-type names`
- TO: `### Requirement: Hearing event-type names`
- FROM: `### Requirement: audition.emotion SHALL carry degraded flag when model absent`
- TO: `### Requirement: hearing.emotion SHALL carry degraded flag when model absent`
- FROM: `### Requirement: Speaker embedding extraction publishes audition.speaker_embedding events`
- TO: `### Requirement: Speaker embedding extraction publishes hearing.speaker_embedding events`
- FROM: `### Requirement: audition.speaker_embedding event payload`
- TO: `### Requirement: hearing.speaker_embedding event payload`

## MODIFIED Requirements

### Requirement: Hearing module identity
The hearing organ SHALL be the module named `hearing`, implemented by the
`Hearing` class, publishing to the `hearing.out` stream. Its behavior SHALL be
unchanged by the rename.

#### Scenario: Module reports its name
- **WHEN** the `Hearing` module is constructed
- **THEN** its `name` attribute equals `"hearing"`

#### Scenario: Output stream follows the name
- **WHEN** the hearing module publishes any event
- **THEN** it is written to the `hearing.out` stream

### Requirement: Hearing event-type names
Hearing SHALL publish transcription events with type
`hearing.transcription` and vocal-emotion events with type
`hearing.emotion`. Its periodic report SHALL have
type `hearing.report`.

#### Scenario: Transcription event type
- **WHEN** Hearing transcribes an utterance
- **THEN** the published event's `type` equals `"hearing.transcription"`

#### Scenario: Emotion event type
- **WHEN** Hearing classifies vocal emotion
- **THEN** the published event's `type` equals `"hearing.emotion"`

### Requirement: hearing.emotion SHALL carry degraded flag when model absent

`Hearing` SHALL include `"degraded": true` in the `hearing.emotion` event
payload when the emotion classification model is unavailable (funasr not
installed or not yet loaded).  This distinguishes a placeholder result from a
real low-confidence classification and allows downstream consumers to gate on
the flag.

#### Scenario: emotion model absent

- **WHEN** `Hearing._publish_emotion()` is called with an `EmotionResult`
  whose `raw` field contains `"degraded": true`
- **THEN** the published `hearing.emotion` payload carries `"degraded": true`

#### Scenario: emotion model present

- **WHEN** `Hearing._publish_emotion()` is called with a real `EmotionResult`
  (no `degraded` key in `raw`)
- **THEN** the published `hearing.emotion` payload does NOT carry `"degraded"`

### Requirement: Acoustic perception reports carry the change ratio
Every `hearing.report` event SHALL carry `normalised_change`, the acoustic change score divided by the running mean of acoustic change scores used by the acoustic change alert, or 0.0 when that mean is 0 (paper A.2).

#### Scenario: An acoustic onset carries a large change ratio
- **WHEN** four steady windows are followed by a very different window
- **THEN** the fifth `hearing.report` carries a `normalised_change` of at least the acoustic change alert factor

#### Scenario: The first report carries zero
- **WHEN** the first window is processed
- **THEN** its `hearing.report` carries `normalised_change` 0.0

### Requirement: Speaker embedding extraction publishes hearing.speaker_embedding events
The hearing module SHALL run a config-gated speaker embedding extractor alongside the existing STT and emotion pipelines. When enabled, it SHALL extract a speaker embedding from each processed audio window and SHALL publish an `hearing.speaker_embedding` event carrying the embedding vector, source label, and confidence.

#### Scenario: Speaker embedding published on processed audio
- **WHEN** the speaker embedding extractor is enabled and the hearing module processes an audio window
- **THEN** the module SHALL publish an `hearing.speaker_embedding` event with a 192-dimensional embedding vector, the source label, and a confidence score

#### Scenario: Speaker embedding disabled by default
- **WHEN** the system boots with shipped default configuration
- **THEN** no speaker embedding extractor SHALL be loaded and no `hearing.speaker_embedding` events SHALL be published

#### Scenario: Speaker embedding independent of STT
- **WHEN** the speaker embedding extractor is enabled
- **THEN** it SHALL operate independently of the STT pipeline. A failure or absence of the STT model SHALL NOT prevent speaker embedding extraction, and vice versa

### Requirement: hearing.speaker_embedding event payload
Each `hearing.speaker_embedding` event SHALL carry `embedding` (list of 192 floats), `source_label` (string), and `confidence` (float in [0, 1]). The event SHALL carry `degraded: true` when the speaker embedding model is unavailable or produces a non-finite embedding.

#### Scenario: Degraded embedding when model absent
- **WHEN** the speaker embedding model is configured but fails to load
- **THEN** the hearing module SHALL publish `hearing.speaker_embedding` with `degraded: true` and a null embedding, so downstream consumers can gate on the flag
