## Why

New employees at Dell currently wait days for accounts, repository access, and development environments to be provisioned manually across IAM, GitHub, Nexus, and Teams. This delays time-to-first-commit, wastes IT bandwidth on repetitive ticket work, and creates inconsistent access patterns that introduce compliance risk. LaunchPad AI Agent for Onboarding solves this by automating 90% of onboarding provisioning through a multi-agent AI system with built-in policy enforcement, approval gates, and full audit trails — making new hires productive on Day 1.

## What Changes

- **New**: Multi-agent AI onboarding system (CrewAI) with 4 specialized agents: Orchestrator, Access Provisioning, Compliance, Notification
- **New**: Conversational onboarding interface — new hire or manager triggers flow via chat; agent asks role/team questions and proposes access plan
- **New**: Automated provisioning across IAM (SSO groups), GitHub (repos + SSH keys), Nexus Infrastructure Management (Ubuntu / OpenSUSE VMs + automated environment setup), and Microsoft Teams/SharePoint
- **New**: Policy engine backed by PostgreSQL entitlement matrix — role/BU/team → access rules with least-privilege enforcement
- **New**: HITL approval workflow with 3-level escalation (4-hour SLA per level) for privileged access grants
- **New**: Dry-run mode — simulate full onboarding without executing real changes; generate compliance diff report
- **New**: Dynamic onboarding checklist with auto-verification (SSH test, first commit detection) and manual sign-off
- **New**: Saga-based error handling — every provisioning step has a compensation action; partial failures trigger rollback in reverse order
- **New**: Idempotency layer — `{session_id}:{task_type}:{target_resource}` keys prevent duplicate provisioning on retry
- **New**: React dashboards — New Hire Portal (chat + checklist), Manager Dashboard (approvals + status), IT Admin Console (audit + rollback)
- **New**: Observability stack — OpenTelemetry tracing, Grafana dashboards, PagerDuty alerting with P1/P2/P3 tiers

## Capabilities

### New Capabilities

- `onboarding-session`: End-to-end onboarding session lifecycle management — create, profile, track state machine (13 states), complete or compensate
- `access-provisioning`: Automated provisioning of IAM groups, GitHub repos/SSH keys, Nexus Ubuntu / OpenSUSE VMs, VM environment setup via SSH, and Teams channels per entitlement matrix
- `policy-engine`: Role/BU/team entitlement matrix lookup, compliance validation, least-privilege enforcement, and approval gate determination
- `approval-workflow`: HITL approval request creation, SLA tracking, 3-level escalation, one-click approve/reject via Teams/email
- `audit-trail`: Immutable audit log with correlation IDs, rollback references, actor tracking, and compliance reporting
- `dry-run-mode`: Simulation execution of full onboarding flow with grant preview and compliance diff report — no real changes made
- `onboarding-checklist`: Dynamic checklist generation per role/team, auto-verification of access items, manual sign-off tracking
- `notification-service`: Real-time Teams DM updates, approval notifications, escalation alerts, end-of-onboarding manager summary
- `saga-compensation`: Compensation matrix for all provisioning steps, reverse-order rollback on failure, partial completion handling
- `new-hire-portal`: React chat interface, progress dashboard, resource links, checklist view
- `manager-dashboard`: Approval queue, team onboarding status, policy matrix management, analytics
- `it-admin-console`: System health, entitlement matrix config, audit log review, emergency rollback controls

### Modified Capabilities

- None (greenfield implementation)

## Impact

- **IAM System**: New API integration for user creation, group membership, MFA enforcement (OAuth 2.0 auth)
- **GitHub**: New API integration for repo access, team membership, SSH key management
- **Nexus Infrastructure Management** (https://nexus.cec.delllabs.net/infrastructure/infrastructure-management): New integration for Ubuntu / OpenSUSE VM provisioning, lifecycle management, and automated environment setup via SSH
- **Microsoft Teams/SharePoint**: New integration for channel membership, DM notifications, approval messages
- **PostgreSQL**: 6 new tables — `entitlement_matrix`, `onboarding_sessions`, `audit_log`, `approval_requests`, `provisioning_tasks`, `onboarding_checklist`
- **Security**: All external API calls use OAuth 2.0; service-to-service uses mTLS; PII masked in logs; SOX/GDPR compliance required
- **Infrastructure**: Docker + Kubernetes (Helm) deployment; Terraform/Pulumi IaC; Dev → Staging → Production pipeline
- **Spec reference**: Sections 2–9 of `launchpad-ai-agent-spec.md` define all architectural decisions, data models, and implementation phases
