# AI Report Insights – Spec

## ADDED Requirements

### Requirement: Consolidated AI Report Analysis Endpoint

The system SHALL provide a single endpoint `POST /api/ai/report-insights` that generates natural-language insights across five analysis dimensions using one LLM call.

#### Scenario: User requests AI analysis for daily range

- **WHEN** a client calls `POST /api/ai/report-insights` with body `{ "range": "daily" }`
- **THEN** the system pre-processes trend data and logs deterministically
- **AND** makes exactly one LLM call with a structured prompt
- **AND** returns a JSON response with five sections: `connectivityTrend`, `telemetryTrend`, `daily`, `monthly`, `yearly`

#### Scenario: User requests AI analysis for monthly range

- **WHEN** a client calls `POST /api/ai/report-insights` with body `{ "range": "monthly" }`
- **THEN** the system loads monthly-derived trend data and pre-processes it
- **AND** makes exactly one LLM call
- **AND** returns insights with emphasis on the monthly dimension

#### Scenario: User requests AI analysis for yearly range

- **WHEN** a client calls `POST /api/ai/report-insights` with body `{ "range": "yearly" }`
- **THEN** the system loads yearly-derived trend data and pre-processes it
- **AND** makes exactly one LLM call
- **AND** returns insights with emphasis on the yearly dimension

### Requirement: Deterministic Pre-Processing Before LLM Call

The system SHALL deterministically compute trend statistics and anomaly flags before constructing the LLM prompt. Zero LLM calls SHALL be made for trend computation, anomaly detection, or telemetry health classification.

#### Scenario: Trend statistics are computed

- **WHEN** the report-insights endpoint is invoked
- **THEN** the `trend_analyzer.py` module computes: average, min, max, start-to-end delta, and standard deviation for each trend metric (onlineCount, offlineCount, telemetryGreen, telemetryOrange, telemetryRed)

#### Scenario: Anomalies are flagged

- **WHEN** any data point deviates more than 2 standard deviations from the mean
- **THEN** it is flagged as an anomaly in the pre-processed context
- **AND** the anomaly date and metric are included in the LLM prompt context

#### Scenario: Connectivity-telemetry correlation is computed

- **WHEN** trend data is pre-processed
- **THEN** the system computes correlation between connectivity state changes and telemetry health changes
- **AND** correlated events are highlighted in the LLM prompt context

### Requirement: Single LLM Call with Structured Prompt

The system SHALL make exactly one LLM call per report-insights request, using a structured prompt that requests all five insight dimensions simultaneously.

#### Scenario: LLM prompt structure

- **WHEN** the LLM call is constructed
- **THEN** the system prompt identifies the role as "fleet operations analyst"
- **AND** the user prompt contains pre-computed statistics, anomaly flags, and formatted log digest
- **AND** the expected response format is JSON with five named sections

#### Scenario: LLM response is parsed

- **WHEN** the LLM returns a response
- **THEN** the system parses the JSON and returns it to the frontend
- **AND** each section contains a `summary` (string) and `details` (array of insight strings)

### Requirement: Graceful Fallback Without LLM

The system SHALL gracefully degrade to rule-based insights when no LLM API key is configured or when the LLM call fails.

#### Scenario: No LLM API key configured

- **WHEN** the report-insights endpoint is called and no LLM API key is available
- **THEN** the system generates insights using the existing rule-based `reporter.py` logic
- **AND** the response includes a `source` field set to `"rule-based"` instead of `"llm"`

#### Scenario: LLM call fails

- **WHEN** the LLM call times out or returns an error
- **THEN** the system falls back to rule-based insights
- **AND** the response includes a `source` field set to `"rule-based"` and a `fallbackReason` field

### Requirement: On-Demand AI Analysis in Reports UI

The system SHALL trigger AI analysis only when the user explicitly clicks the "AI Analysis" button on the Reports page. Zero LLM calls SHALL be made on page load.

#### Scenario: Reports page loads without AI call

- **WHEN** the user navigates to the Reports page
- **THEN** trend charts render immediately using deterministic data
- **AND** no LLM call is made
- **AND** the AI analysis panel shows an "AI Analysis" button

#### Scenario: User clicks AI Analysis button

- **WHEN** the user clicks the "AI Analysis" button
- **THEN** a loading indicator is shown
- **AND** the system calls `POST /api/ai/report-insights` with the current time range
- **AND** results are displayed in collapsible sections below the charts

#### Scenario: AI analysis results display

- **WHEN** AI analysis results are returned
- **THEN** the UI shows three collapsible sections: "Connectivity Insights", "Telemetry Insights", "Period Analysis"
- **AND** each section displays the `summary` and expandable `details`
