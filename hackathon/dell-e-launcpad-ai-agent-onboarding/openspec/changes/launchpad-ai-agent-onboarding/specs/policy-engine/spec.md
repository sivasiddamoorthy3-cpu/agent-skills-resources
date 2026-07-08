## ADDED Requirements

### Requirement: Entitlement matrix lookup by role, BU, and team
The system SHALL query the `entitlement_matrix` PostgreSQL table to retrieve all access grants applicable to a new hire's role, business unit, and team. The query MUST return resource type, resource ID, access level, approval requirement, and duration for each matching row.

#### Scenario: Entitlement matrix returns matching grants
- **WHEN** the Compliance Agent queries the entitlement matrix with role=`backend-engineer`, BU=`cloud`, team=`platform`
- **THEN** the system returns all matching rows including resource type, resource ID, access level, and whether approval is required

#### Scenario: No entitlement rows found for role/BU/team
- **WHEN** the entitlement matrix has no rows matching the provided role, BU, and team combination
- **THEN** the system returns an empty access plan and notifies the manager that manual entitlement configuration is required

### Requirement: Least-privilege enforcement
The Compliance Agent MUST validate every proposed access grant against the entitlement matrix before execution. The system SHALL reject any grant not explicitly defined in the entitlement matrix. The system MUST flag and block any grant that would exceed the defined access level.

#### Scenario: Grant within entitlement matrix — approved
- **WHEN** the Access Provisioning Agent proposes a grant that exactly matches an entitlement matrix row
- **THEN** the Compliance Agent approves the grant for execution

#### Scenario: Grant not in entitlement matrix — rejected
- **WHEN** the Access Provisioning Agent proposes a grant with no matching row in the entitlement matrix
- **THEN** the Compliance Agent rejects the grant, logs the violation to `audit_log`, and notifies IT ops

#### Scenario: Grant exceeds defined access level — rejected
- **WHEN** the Access Provisioning Agent proposes admin-level access but the entitlement matrix specifies read-only
- **THEN** the Compliance Agent rejects the grant and logs the attempted privilege escalation

### Requirement: Approval gate determination
The system SHALL split the access plan into two groups: standard grants (approval_required=FALSE) and privileged grants (approval_required=TRUE). Standard grants SHALL proceed directly to provisioning. Privileged grants MUST be routed to the approval workflow before provisioning.

#### Scenario: Access plan split correctly
- **WHEN** the entitlement matrix returns 5 grants, 3 standard and 2 privileged
- **THEN** the 3 standard grants are queued for immediate provisioning and 2 privileged grants are sent to the approval workflow

### Requirement: Time-based access with auto-expiration
The system SHALL enforce `duration_days` from the entitlement matrix. When `duration_days` is set, the system MUST schedule automatic access revocation after the specified duration. The system MUST notify the manager 24 hours before expiration.

#### Scenario: Temporary access expires automatically
- **WHEN** a provisioning task has `duration_days=30` and 30 days have elapsed
- **THEN** the system automatically revokes the access and logs the revocation in `audit_log`

#### Scenario: Manager notified before expiration
- **WHEN** 24 hours remain before a temporary access grant expires
- **THEN** the Notification Agent sends a Teams/email reminder to the manager with an option to extend
