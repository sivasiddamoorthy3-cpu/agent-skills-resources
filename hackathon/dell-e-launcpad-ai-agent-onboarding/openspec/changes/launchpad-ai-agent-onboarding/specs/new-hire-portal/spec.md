## ADDED Requirements

### Requirement: Conversational chat interface for onboarding
The New Hire Portal SHALL provide a chat interface where the new hire can interact with the Onboarding Orchestrator Agent. The interface MUST display the conversation history, current session state, and real-time provisioning status. The chat MUST support text input and display structured responses (e.g., grant preview tables, checklist links).

#### Scenario: New hire opens portal and starts chat
- **WHEN** a new hire opens the New Hire Portal and sends their first message
- **THEN** the Onboarding Orchestrator Agent responds with a greeting and begins the profiling intake questions

#### Scenario: Real-time provisioning status shown in chat
- **WHEN** a provisioning step completes during an active chat session
- **THEN** the chat interface displays a status update card showing the completed resource and a checkmark

### Requirement: Progress tracking dashboard
The New Hire Portal SHALL display a progress dashboard showing: overall onboarding completion percentage, checklist items with status (pending/in-progress/completed), provisioned resources with access details, and pending approval items.

#### Scenario: Progress dashboard reflects current state
- **WHEN** a new hire views the progress dashboard
- **THEN** the dashboard shows the current completion percentage, all checklist items with their status, and all provisioned resources with links

#### Scenario: Dashboard updates in real time
- **WHEN** a checklist item is auto-verified or a provisioning step completes
- **THEN** the dashboard updates within 2 seconds without requiring a page refresh

### Requirement: Resource links and documentation hub
The New Hire Portal SHALL provide a resource hub with links to: provisioned repositories, VM SSH instructions, Teams channels joined, runbooks, and team-specific documentation. Links MUST be populated automatically from provisioning results.

#### Scenario: Resource links populated after provisioning
- **WHEN** GitHub repo access is granted
- **THEN** the resource hub displays the repository URL with the new hire's access level

### Requirement: Help and FAQ section
The New Hire Portal SHALL include a searchable FAQ section with answers to common onboarding questions. The FAQ MUST be editable by IT admins via the IT Admin Console.

#### Scenario: New hire searches FAQ
- **WHEN** a new hire types a question in the FAQ search box
- **THEN** the system returns the top 3 matching FAQ entries ranked by relevance
