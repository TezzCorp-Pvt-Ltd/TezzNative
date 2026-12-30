# Gemini assignment · TezzNet WEB-107–111

Continue in the TEZZOS-GUI worktree on branch gemini. Read GEMINI.md, docs/BRANCHES.md, the current TezzNet source map and docs/browser/GEMINI_WEB102_106_REPORT.md. Keep existing unfinished changes. Work on TezzNet engine sources and regression tests only. Coordinate any change to shared ABI, browser privileges, memory profiles or worker wire formats with Codex first. Leave OS integration, SDK packaging and signing to Codex.

The r14 review reproduced the offline WEB-97–101 and WEB-102–106 suites in both host modes and the 194,426-byte worker. The last report describes Google failing at “first script 03 limit expression”. Fast.com and YouTube were tested only for initial HTML and inline scripts. The live probe reports observations separately from the suite exit status. Do not treat the suite passing as proof that a website works.

## WEB-107 · Locate the first real JavaScript failure

Reproduce the failure class with a small original script. Trace the first reason, phase, token offset, expression depth, operation counts, live arena usage and configured ceiling. Distinguish parsing, evaluation, allocation, suspension and a missing API. Keep diagnostics bounded and omit personal data, response contents and query strings. Record the failing control before changing the engine.

## WEB-108 · Fix the engine path

Implement the underlying JavaScript fix in the engine. Check precedence, short-circuit behavior, nested calls and property access, assignments and exception propagation where relevant. Add reduced fixtures for deeply nested and long flat expressions, malformed input and cancellation. Keep a bounded stack, work limit and memory ceiling. Preserve clean recovery and the next valid script. Do not special-case domains, change browser identity, bypass a challenge or replace results with a static page.

## WEB-109 · Exercise real loading order

Extend the loopback harness to drive the production resource-request and completion path with external scripts, relative URLs, redirects, deferred script execution, fetch or XHR and DOM mutation. Check the final rendered text and a working destination link below the first viewport. Test cancellation and navigation while resources are pending, stale generations, network errors and unsupported responses. If production transport support is missing, report the exact required interface and keep the limit visible.

## WEB-110 · Make compatibility claims observable

Separate initial HTML, external script completion, interactive behavior and media playback in the results. Count a search success only after visible results and an ordinary result-link navigation. Count a speed-test success only after an actual measurement starts and finishes. For video, verify a user-initiated, unprotected local fixture with advancing playback time, pause, seek, cancellation and an end event. Label simulated providers separately. No protected media, credentials or signed-in browsing. Explain any unsupported live milestone.

## WEB-111 · Regression and handoff

Run the affected engine suites, WEB-36/37, WEB-92–96, WEB-97–101 and WEB-102–106, new positive and negative tests, both host modes and the paired freestanding worker check. Compare with a reference browser on the same local fixtures. Report mismatches literally, including preload defaults, rather than normalizing them into exact matches. Check at least 120 navigation cycles, resource release, first error and high-water memory. Test a missing callback and a duplicate completion. Keep optional live observations separate from deterministic offline assertions.

Deliver the source changes, tests and docs/browser/GEMINI_WEB107_111_REPORT.md. Include the base revision, files changed, reproducible commands, counts, worker hash and byte size, before and after evidence, remaining blockers and dependencies on Codex. Do not merge, push, sign, flash or modify TEZZ-OS. If a target is blocked, finish the independent work and report exactly where it stops.
