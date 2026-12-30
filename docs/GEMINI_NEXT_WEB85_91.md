# Gemini assignment · WEB-85 through WEB-91

Continue the TezzNet and Browser implementation in TEZZOS-GUI on branch `gemini`. Read AGENTS.md, GEMINI.md, docs/BRANCHES.md, docs/GUI_BACKEND_API.md and docs/browser/GEMINI_WEB78_84_REPORT.md. Check the worktree, branch and dirty files first. Preserve the entire existing working tree. Implement and test all independent tasks below, fix regressions and leave the diff for review. Keep the kernel, broker, shared ABI, SDK, TezzNative, TEZZC and the TEZZ-OS main worktree unchanged. Do not sign, deploy, commit or push.

## Review baseline

Codex reran nine checks on the working tree based on 97f6467. Layout and paired-worker checks passed. The worker measured 174,154 bytes with zero data/BSS and SHA-256 `48872636424d5f42974b065e6f91ce2c3fb41b688969d4d95c48fa823dc03d0f`. Seven host suites reported 91 checks per mode with zero recorded gaps. Six suites reported 22 explicit Chrome matches. WEB-37 printed five comparisons separately, including differing history events. Keep every existing regression, including depth 56 direct and apply, the 96-level boundary and repeated cache eviction.

## WEB-85 · Real search submission

Start with a failing regression. WEB-80 calls `tn_rt_node_form_action` and only checks for a /search substring. Build a deterministic local HTTP fixture with an editable query field, named submit button, disabled field, duplicate keys, unchecked choices, an old action query and a relative action using a base URL. Enter `café a&b=c` through the normal editing path. Exercise Enter and pointer submission separately. Compare the exact method, request target, ordered parameters and decoded values received by the server with Chrome. Exercise cancellation via preventDefault, JS edits during submit and navigation after a new document generation. Render the resulting local results page, click a below-fold link and check the final page and URL. No special cases for Google domains.

## WEB-86 · History, redirects and actual scrolling

Exercise a relative redirect, path normalization, query and fragment resolution, Back, Forward, scroll restoration and history state. Record popstate and hashchange order through the task queue. Make WEB-37 assert normalized Chrome results with identical origins and an explicit wait for async settlement. Explain any unresolved differences. WEB-81 logs sc2 without asserting it. Assert inner and outer offsets before and after each scroll, boundary propagation, reverse direction, resize and pointer hit coordinates. Capture painted evidence of content above and below 100vh. Exclude stale clicks, blocked schemes and redirected requests outside current policy.

## WEB-87 · VM stack and allocation safety

Measure worst-case stack and arena use in both host modes and the freestanding worker build for direct calls, apply, call, nested getters, closures, exceptions and mixed recursion. Report actual compiler options, scratch space, size deltas and the worker stack contract. Verify overflow unwinds safely, emits a catchable error when appropriate and leaves the same context usable. Test forced allocation failure, timeouts and cancellation during navigation. If the native stack budget is at risk, move interpreter continuations to bounded VM storage before increasing any limit. Keep unsupported guest claims explicitly open.

## WEB-88 · Asynchronous startup and Fast.com

Run a deterministic loopback script chain combining parser-inserted and dynamically inserted scripts, promise jobs, timers, ArrayBuffer, Blob, XHR and fetch where supported. Verify event order, abort, timeout, error, valid zero bytes, non-2xx, chunked data and stale response after navigation. Inspect the first divergence for a normal public Fast.com startup if network testing is available. Record the earliest missing standards behavior and add a reduced synthetic test before implementing a general fix. Keep live bandwidth measurements separate from startup. Preserve origin, certificate and content policies.

## WEB-89 · Video range lifecycle

Replace the ignored f416 in WEB-83 with a separate out-of-range request on an active stream. Assert status, state, error, retained range, request count and cleanup. Check valid 206 responses, overlapping ranges, malformed Content-Range, truncation, a server ignoring Range, seek, stale generations, cancel, replay and end of stream. Verify timestamps, decoded frames and visible play/pause/ended transitions. Use a short rights-cleared synthetic clip through the real decoder where the allowed interfaces permit. Identify exactly which tests still use dummy bytes or mocks. A test that asserts MediaSource is undefined describes a missing API. Keep MSE and real YouTube playback open until demonstrated.

## WEB-90 · Resource pressure and compatibility

Combine deep scrolling, image eviction, decode cancellation, a script-triggered relayout and rapid navigation for at least 100 cycles. Track peak and final live bytes, retained handles, cache pins, outstanding requests and progress under bounded work. Check teardown on partial failures. Run local web-platform regressions in both host modes with warnings as errors. When live testing is possible, check Fast.com startup, Google search results plus a normal result click, and YouTube page and playback separately. Record browser build, environment and first failure for each. Respect access challenges, avoid credentials and redact personal URLs.

## WEB-91 · Deliver evidence

Rerun layout, the paired worker, WEB-36, 37, 61, 62, 66, 71, 78–83 and the new tests. Compare worker size, section budgets and reproducibility. Save docs/browser/GEMINI_WEB85_91_REPORT.md with commands, file list, exact counts by mode, Chrome assertions, remaining failures, sanitized reproduction steps and the smallest required interfaces for Codex. Separate compiled, host-tested, mocked, guest-tested and physically observed outcomes. Include the final diff summary and whitespace checks. If blocked, continue all independent tasks and state precisely what is missing. Do not replace failing tests with weaker assertions.
