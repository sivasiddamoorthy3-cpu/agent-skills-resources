# Log Preprocessor – Spec

## ADDED Requirements

### Requirement: Chronological Sorting

The log preprocessor SHALL sort all log entries chronologically (oldest first) before any other processing step.

#### Scenario: Logs from multiple devices are sorted

- **WHEN** logs from all devices are passed to the preprocessor
- **THEN** logs within each device group are sorted by timestamp ascending

### Requirement: Severity Grouping

The log preprocessor SHALL group log entries by severity level within each device section.

#### Scenario: Logs grouped by ERROR, WARN, INFO

- **WHEN** a device has logs at multiple severity levels
- **THEN** the output groups them as ERRORS first, then WARNINGS
- **AND** INFO and DEBUG entries are omitted from the diagnostic block (healthy devices are summarized in one line)

### Requirement: Message Deduplication with Counts

The log preprocessor SHALL deduplicate repeated log messages within each device, showing the count and timestamps of occurrences.

#### Scenario: Repeated error message

- **WHEN** a device has 3 log entries with the same message text (ignoring numeric values)
- **THEN** the output shows the message once with a `[×3]` prefix
- **AND** includes the timestamps of each occurrence

#### Scenario: Unique messages are not deduplicated

- **WHEN** each log message in a device is unique
- **THEN** each message appears individually with its timestamp

### Requirement: Frequency Annotation

The log preprocessor SHALL annotate deduplicated messages with their recurrence frequency when applicable.

#### Scenario: Recurring error with regular interval

- **WHEN** a deduplicated message occurs at regular intervals (e.g., every 10 minutes)
- **THEN** the output includes an annotation like `~every 10min`

#### Scenario: Irregular recurrence

- **WHEN** a deduplicated message occurs at irregular intervals
- **THEN** no frequency annotation is added; only the timestamps are shown

### Requirement: Cross-Reference Telemetry and Connectivity State

The log preprocessor SHALL inline each device's telemetry and connectivity state alongside its log entries.

#### Scenario: Device with active telemetry

- **WHEN** a device has active telemetry data
- **THEN** the output includes a TELEMETRY line showing the latest value and trend direction (↑ rising, ↓ falling, → stable) for each metric (cpu, mem, disk)

#### Scenario: Device with stale or missing telemetry

- **WHEN** a device has stale or no telemetry data
- **THEN** the output shows `TELEMETRY: STALE (no data since <timestamp>)` or `TELEMETRY: NONE`

#### Scenario: Device connectivity state is inlined

- **WHEN** a device's logs are formatted
- **THEN** the device header includes its connectivity status and key metric (e.g., `[DEGRADED | latency:250ms]` or `[OFFLINE | last seen <timestamp>]`)

### Requirement: Healthy Device Compression

The log preprocessor SHALL compress healthy devices (no errors or warnings) into a single summary line to minimize token usage.

#### Scenario: Multiple healthy devices

- **WHEN** 8 out of 12 devices have no errors or warnings
- **THEN** the output shows one line: `HEALTHY DEVICES (8): DCM-001,002,004,... — no errors`
- **AND** individual log entries for these devices are NOT included

#### Scenario: Device with no log data

- **WHEN** a device exists but has an empty log array
- **THEN** the output shows: `<deviceId>: UNKNOWN — no log data`

### Requirement: Token Reduction Target

The log preprocessor output SHALL use approximately 60% fewer tokens compared to the raw JSON representation of the same log data.

#### Scenario: Token efficiency for 12-device fleet

- **WHEN** all 12 devices' logs are processed (mix of healthy and unhealthy)
- **THEN** the formatted diagnostic block is at least 50% smaller in character count than the equivalent raw JSON
