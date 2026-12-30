# Gemini assignment · WEB-78 through WEB-84

Continue in the TEZZOS-GUI worktree on branch `gemini`. Implement, run the tests, fix failures and deliver an evidence report. Work through all seven tasks. If an OS dependency blocks one test, record the exact missing interface and continue with the independent work.

Read AGENTS.md, GEMINI.md, docs/BRANCHES.md, docs/GUI_BACKEND_API.md and docs/browser/GEMINI_WEB76_77_REPORT.md. Check `git worktree list` and `git status --short --branch`. Preserve the existing uncommitted work. Own the TezzNet implementation, its tests and browser view code within the current branch contract. Keep the kernel, broker, shared ABI, SDK, TezzNative, TEZZC and TEZZ-OS worktree unchanged. Leave changes available for review. No commits, pushes, signing, deployment or device changes.

## Independent review baseline

Codex reviewed the working tree on top of 97f6467. The final 174,074-byte paired worker had SHA-256 `5dd588fd27b743fdf473b024aae1f9fbfd20f9a37763fc59de93f17cb56cac58`, with zero data and BSS. WEB-61, 62, 66 and 71 passed 26 checks per host mode and nine local Chrome comparisons. The prototype constructor descriptor fix passes. Keep that regression, including a user-created enumerable property named constructor. Preserve all existing test depths and assertions.

## WEB-78 · Restore the deep-call regression first

Restore an independent `W70-FAST-DEEP-CALL-56` test alongside `W70-FASTCOM-PATTERNS`. Codex got category 6 with an unchanged FAIL sentinel at 56 for both snippets below, in both host modes with the arena enabled. Test each in its own document with a pre element whose ID is x and initial text is FAIL.

```js
function r(n) { return n <= 0 ? 42 : r(n - 1) + 1 }
document.getElementById("x").textContent = "" + r(56)
```

```js
function r(n) { return n <= 0 ? 42 : r.apply(null, [n - 1]) + 1 }
document.getElementById("x").textContent = "" + r(56)
```

Each must return 98. Keep depth 16 and 3 controls with expected 58 and 45. Compare with Chrome. Inspect JS_MAX_CALL_DEPTH, call frames, argument lifetimes, GC roots and native stack usage. Implement safe bounded execution for direct and apply calls. Prefer explicit VM frames or an equivalent design with measured stack safety. Avoid blindly increasing recursive C stack limits. Verify exact boundary, one over, runaway recursion, cancellation, exceptions, closure capture, cleanup and successful execution of a new page after failure. Report peak frame count, bytes and steps. Never special-case the fixture or site.

## WEB-79 · Complete an asynchronous page lifecycle

Build a deterministic local Fast.com-style test with scripted fetch or XHR, progress, timers, promises, typed arrays, abort, retry and a final DOM result. Compare the event trace and computed result against a real reference browser on identical data. Include out-of-order completion, page replacement, stale generations, zero-byte and partial responses, invalid responses and failed network operations. Preserve origin restrictions, TLS verification and existing capability boundaries. Use synthetic fixtures with no private traffic, tokens or cookies. Label offline replays separately from live tests.

## WEB-80 · Search, routing and history

Exercise a local search form from user input through request, response, rendering, clicking an actual result and navigating back and forward. Include spaces, Unicode, reserved characters, long URLs, relative links, encoded redirect targets, fragments, history state, redirect loops and cancellation. Verify final URL, document content, scroll restoration and hit target. Test blocked schemes and cross-origin restrictions. Keep real Google results as a separate qualification. Preserve the clearly labeled Lite fallback and all user choices.

## WEB-81 · Full-page and nested scrolling

Cover documents beyond one viewport and nested scroll containers. Check wheel targeting, scroll propagation at boundaries, partially visible controls, click coordinates, resize, late content, text zoom and scroll restoration. Verify controls below the fold remain reachable. Exercise the real browser view path when it is owned and available. Separate engine evidence from guest input routing. Retain CODEX-REQ-WEB-02 and 03 for native integration where ownership is shared. Provide the exact event units, coordinate spaces, consumed delta and smallest failing page.

## WEB-82 · Resource pressure and repeated navigation

Strengthen W68. The last evicted count was zero and an assertion accepting evicted >= 0 cannot establish eviction. Force a deterministic small cache budget, prove eviction of a specific entry, verify survival of a pinned visible entry, scroll away and back, then check refetch and pixels or decoded content. Cover oversized images, decode failure and cancellation. Repeat navigation and teardown at least 100 times with resource counters, high-water marks and a bounded final retained set. Distinguish intentional cache residency from leaks.

## WEB-83 · HTML5 video and truthful capability reporting

Strengthen W74. Require an actual valid media element, its expected source, state transitions and event ordering. Compare the engine's advertised capabilities against what it can execute. Test a synthetic or openly licensed local clip with range 206, exact Content-Range and byte counts, seek, end, 200 fallback, 416, truncation, stale completion and teardown. Exercise the existing media bridge when available. Prove playback with frame progression and audio evidence or report the precise missing service. Test the unsupported MediaSource path explicitly and retain a usable link fallback. Link discovery, a video ID or an arbitrary boolean do not demonstrate YouTube playback.

## WEB-84 · Rebuild, document and hand off

- Run the layout test, WEB-37 worker parity, suites WEB-36, 37, 61, 62, 66, 71 and the new regressions. Use `TEZZ_DOM_ARENA=1`, both TEZZNET_HOST_TEST modes, and local headless Chrome comparisons. Fail the runner on unexpected gaps, mismatches, crashes or skipped required checks. Keep baseline reproduction separate from passing gates.
- Keep the production worker within 16,777,216 bytes with at least 8 KiB free, zero data and BSS and identical absent/zero host-test worker bytes. Record the source revision plus working-tree fingerprint, compiler, exact commands, worker hash, peak memory, timings, failures and skips. Preserve progress and generation contracts. Do not move the paired runtime or change protocol sizes.
- Recheck any touched GUI route against the existing layout and interaction suites. Keep hosted fixture repair separate from evidence of a working native window.
- Write `docs/browser/GEMINI_WEB78_84_REPORT.md`. Include a per-task table, changed paths, before/after reproductions and the exact outstanding Codex requests. Separate host, Chrome reference, paired worker, guest, physical and live-site results. Mark each unrun environment UNTESTED. No claim of live Fast.com speed, Google results or YouTube playback without direct evidence.
- Return a concise summary and the report path. Keep the worktree ready for Codex review.
