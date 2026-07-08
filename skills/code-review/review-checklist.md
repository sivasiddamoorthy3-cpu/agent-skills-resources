# Review Checklist

Use this checklist when reviewing changes. Not every item applies to every diff --
focus on what's relevant to the changed code and the project's language/framework.

> **Team customization:** If a `.codereview/review-checklist.md` file exists in the
> project root, use it **instead of** this default checklist. See the README for details.

## Correctness
- [ ] Logic errors or off-by-one mistakes
- [ ] Missing error handling or swallowed exceptions
- [ ] Unhandled edge cases (empty input, null/None, negative values, boundary conditions)
- [ ] Race conditions or thread-safety issues (verify library internals before flagging)
- [ ] Correct use of library/framework APIs (check docs if unsure)
- [ ] Return values used correctly by callers
- [ ] Type mismatches, implicit conversions, or incorrect casts

## Security
- [ ] Hardcoded secrets, API keys, or credentials
- [ ] User input used without validation or sanitization
- [ ] Injection vectors (SQL, XSS, command, template, path traversal)
- [ ] Debug mode or verbose logging enabled in production
- [ ] Sensitive data exposed in error messages, logs, or responses
- [ ] Dependencies with known vulnerabilities or unpinned versions
- [ ] Authentication/authorization checks missing or bypassable

## Performance
- [ ] Missing timeouts on external calls (HTTP, DB, RPC)
- [ ] Blocking operations in hot paths or request handlers
- [ ] Unnecessary network calls, database queries, or file I/O
- [ ] Unbounded loops, recursion, or collection growth
- [ ] Large objects held in memory unnecessarily
- [ ] N+1 query patterns or missing pagination

## Style & Maintainability
- [ ] Naming: clear, consistent with existing codebase conventions
- [ ] Dead code or unused imports/dependencies
- [ ] Duplicated logic that should be extracted
- [ ] Missing or misleading comments/docstrings
- [ ] Infrastructure files follow best practices (Dockerfile layering, CI config, etc.)
- [ ] Code organization follows existing project structure and patterns

## Testing
- [ ] New code paths have test coverage
- [ ] Existing tests still pass after changes
- [ ] Error and failure paths are tested
- [ ] Edge cases covered (empty input, boundaries, concurrent access)
- [ ] Tests are deterministic (no flaky reliance on timing, order, or external state)
- [ ] Test names clearly describe the scenario being verified
- [ ] Mocks/stubs are appropriate — not over-mocking implementation details

## API & Integration
- [ ] Public API changes are backward-compatible (or breaking change is intentional and documented)
- [ ] Request/response schemas validated (input validation, output contracts)
- [ ] Error responses use consistent format and meaningful status codes
- [ ] API versioning strategy followed (if applicable)
- [ ] Inter-service contracts updated when shared interfaces change

## Data & State
- [ ] Database migrations are reversible or have a rollback plan
- [ ] Data access is properly scoped (no unintended cross-user or cross-tenant access)
- [ ] State mutations are atomic where needed (transactions, locks)
- [ ] Cache invalidation handled correctly
- [ ] No data loss possible during schema changes or deployments

## Configuration & Environment
- [ ] No environment-specific values hardcoded (use config/env vars)
- [ ] New configuration options documented
- [ ] Defaults are sensible and safe for production
- [ ] Feature flags used for risky changes (if project uses them)

## Spec Compliance (when `domains/` and `.specify/` artifacts are present)
- [ ] Every user story in `business/spec.md` has corresponding implementation
- [ ] Implementation follows the architecture described in `engineering/plan.md`
- [ ] All tasks in `engineering/tasks.md` are addressed by the changes
- [ ] Code follows principles in `.specify/memory/constitution.md`
- [ ] No undocumented deviations from the spec
- [ ] Engineering contracts (`engineering/contracts/`) match the actual implementation (file paths, method signatures, test cases)
