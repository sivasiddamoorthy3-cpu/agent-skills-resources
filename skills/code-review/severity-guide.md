# Severity Guide

Both agents (and fast-mode single-agent) must use these severity levels consistently.

> **Team customization:** If a `.codereview/severity-guide.md` file exists in the
> project root, use it **instead of** this default guide. See the README for details.

## critical

**Must be fixed before merge.** The code is broken, insecure, or will cause production issues.

Examples:
- Security vulnerability (exposed secrets, injection, auth bypass, path traversal)
- Data loss or corruption (missing transactions, unsafe migrations)
- Crash or unhandled exception in main code path
- Debug mode or verbose logging enabled in production config
- Breaking change to public API without migration path
- Authentication or authorization bypass
- Cross-user or cross-tenant data leakage
- Spec violation: core requirement completely missing or wrong (when spec artifacts are present)

## warning

**Should be fixed.** The code works but has meaningful problems that will cause issues over time.

Examples:
- Missing error handling on external calls
- Missing timeouts on network requests
- Performance issues (blocking in request handlers, N+1 queries, unbounded loops)
- Logic that works now but is fragile / will break with edge cases
- New code paths with no test coverage
- Backward-incompatible change to internal API without updating callers
- Database queries missing proper scoping or indexing
- Spec deviation: implementation differs from plan without justification (when spec artifacts are present)

## nit

**Nice to have.** Style, naming, or minor improvements. Should not block merge.

Examples:
- Naming inconsistencies
- Comment placement or wording
- Import ordering
- Redundant code that doesn't cause harm
- Minor style deviations
- Slightly verbose implementation that could be simplified

---

## Verdict Rules

- `APPROVE` -- Zero critical or warning issues remaining. Nits may remain.
- `REQUEST_CHANGES` -- One or more critical or warning issues unresolved.

A `WONT_FIX` response from the Developer can resolve a warning if the justification
is sound, but should NOT resolve a critical issue without the Reviewer's explicit agreement.

---

## Token Optimization Rules (for Thorough mode)

To avoid wasting tokens on false alarms:

1. **Verify library behavior before flagging thread-safety issues.**
   Many libraries handle thread-safety internally via locks.
   Check docs before claiming a race condition.

2. **Don't re-litigate settled WONT_FIX items in round 2.**
   If a WONT_FIX justification was sound in round 1, accept it and move on.

3. **Cap at 2 rounds.** Round 3 has historically shown diminishing returns.
   If issues remain after 2 rounds, surface them to the human instead.

4. **Don't send full file contents if only the diff changed.**
   In round 2+, send only the updated diff and reference previous context.
