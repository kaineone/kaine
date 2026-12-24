## ADDED Requirements

### Requirement: Predictive modules share one salience curve
In shared mode, every module that publishes a prediction error SHALL turn the ratio of its error to its own recent mean error into salience through one function with one resting level and one alert level. An undefined ratio SHALL give the resting level. The workspace SHALL apply no per-module weight.

#### Scenario: Equal surprise gives equal salience
- **WHEN** the vision and interoception modules each publish a report whose error is 1.5 times its recent mean, in shared mode
- **THEN** both reports carry the same salience

#### Scenario: No history yet
- **WHEN** a predictive module publishes before its error ratio is defined
- **THEN** the report carries the resting level

### Requirement: Events without a prediction error declare a tier
In shared mode, every published event type that carries no prediction error SHALL name a tier. A tier SHALL be defined by the lowest arousal at which a new event of that tier is accessed on its own, or by never being accessed on its own, and its level SHALL be computed from the configured threshold, contrast and arousal range. Start-up SHALL fail when a tier's level does not meet its definition.

#### Scenario: A tier keeps its meaning when the threshold changes
- **WHEN** the access threshold is changed and the system starts
- **THEN** each tier's level is recomputed, and a new event of each tier is accessed at its defined arousal and not below it

#### Scenario: An undeclared event is caught
- **WHEN** a module publishes an event type that has neither a prediction error nor a declared tier
- **THEN** a test fails naming the module and the event type

### Requirement: Equal scores are ordered by surprise
In shared mode, candidates with equal scores SHALL be ordered by error ratio, larger first, and then by bus entry id, earlier first. The order SHALL NOT depend on module names.

#### Scenario: Two alerts in one tick
- **WHEN** hearing and vision alerts have equal scores and the vision report's error ratio is larger
- **THEN** the vision report ranks first

### Requirement: Hard bodily limits do not adapt
A breach of a configured interoception limit SHALL publish at the alert level regardless of recent errors, in both modes.

#### Scenario: A limit breached for an hour
- **WHEN** a configured interoception limit has been breached continuously for an hour
- **THEN** each report still carries the alert level

### Requirement: The earlier levels stay available and exact
The shipped mode SHALL be `module_levels`, in which every published salience is bit-identical to the system without this capability. The mode SHALL be recorded in the run manifest and in preservation bundles, and reviving an entity under a mode different from its bundle's SHALL stop and ask the operator.

#### Scenario: The switch is off
- **WHEN** the golden traces and a recorded broadcast replay run in `module_levels` mode
- **THEN** every published salience equals the value from the build without this capability

#### Scenario: A mismatched revive
- **WHEN** a bundle recorded in `module_levels` mode is revived with `shared` configured
- **THEN** the revive stops before any module is built and names both modes
