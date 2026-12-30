# TezzNet assignment after WEB-91

Copy the following block to Gemini.

```text
Implement WEB-92 through WEB-96 in TEZZOS-GUI on gemini. Start from your current working diff at 97f6467. Preserve all uncommitted work. Read AGENTS.md, GEMINI.md, docs/gemini.md and docs/GUI_REVIEW.md. Coordinate edits by file and function. Keep changes in TezzNet and its tests and reports. Codex owns the desktop dispatch for CODEX-REQ-WEB-03, worker ABI, platform brokers and SDK. No main-branch edits, branch resets, signing, deployment, hardware access or pushes.

Codex reran the 13 WEB85–90 cases, the 28 WEB37 cases and the 176,154-byte worker. Keep those passing. Record the compiler and paired build flags. First add red regressions using the same input in Chromium and TezzNet, with TEZZ_DOM_ARENA=1 and both TEZZNET_HOST_TEST modes. Then fix these gaps in order.

WEB-92. Implement bounded ArrayBuffer and Uint8Array storage and shared views. A four-byte buffer viewed from offset 1 for two bytes must report length|byteOffset|byteLength as 2|1|2. Writing through a view must be visible through the original and the view (42|42). Cover zero length, array input, .buffer identity, shared subarray, independent slice, overlapping set, indexed writes, negative and invalid ranges, exceptions, reclamation after GC, and a 65,536-byte input. Count backing storage once. Preserve existing execution, memory, stack and worker limits. Report any required contract changes before extending them.

WEB-93. Strengthen WEB88 using real JS fetch('/ab200').then(r => r.arrayBuffer()) with an original local fixture. Verify exact bytes 7, 0, 255. Assert both external scripts were requested AND actually executed in the expected order. The paired probe saw only s1.js requested and s2 remained undefined. Test parser and dynamic script insertion, promises, timers, XHR, abort, empty responses, failed responses, navigation cancellation and cleanup. Label simulated transport separately from real loopback traffic. Checking typeof fetch is insufficient.

WEB-94. Reconcile W37-LOCATION-HISTORY-API in test_web37_routing.c and test_web37_suite.py. Match hashchange and popstate ordering, URL, state and scroll after identical settled task queues. Remove the exception only after observing parity in both modes. Include cancel and Back during a pending load.

WEB-95. Combine deep scrolling, nested containers, GET form submission, relative and absolute redirects, a result link and Back in a local end-to-end fixture. Check painted content beyond three viewports, restored focus, correct routing and no stale events. Keep live Google Search, Fast.com and YouTube results separate from local fixtures, HTTP status checks and mock codec tests. Report the first observed blocker for each. Preserve origin, permission and navigation rules.

WEB-96. Test allocation failure after valid VM initialization using a bounded test allocator or equivalent host fixture. WEB87's invalid header and undersized heap test checks argument validation. Prove recovery and reuse. Repeat 100 mixed navigation, script, view and media teardown cycles. Report live and peak allocations, retained backing stores, handles, stack high water, worker bytes, worker parity with host flag absent versus zero, and remaining failures.

Return a concise report with files, first failing cases, commands and counts, matching and unmatched Chromium output, measurements, skipped tests, and precise Codex requests with ownership and bounds. Keep each step reviewable. Do not mark live site support from mocked or synthetic success.
```
