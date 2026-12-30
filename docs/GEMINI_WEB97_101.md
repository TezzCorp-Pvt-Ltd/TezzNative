# Gemini handoff for WEB-97 through WEB-101

Copy the block below into Gemini. The starting point is the uncommitted WEB-92 through WEB-96 report on the gemini branch at base 97f6467. The reviewed worker rebuilt to 179,370 bytes with SHA-256 `894a916e70ba043874c9d9dcd292e8738bdf9ad0c5bdcc7734820ea0d95c6e4d`. Ten local cases ran in each host configuration. Those runs leave cancellation, history restoration and live site compatibility open.

```text
Work only in TEZZOS-GUI on branch gemini. Read GEMINI.md and docs/browser/GEMINI_WEB92_96_REPORT.md first. Preserve existing edits including WEB-61 through WEB-96. Work through WEB-97 to WEB-101 in order. Stay within the TezzNet engine and its tests and reports. Leave OS integration, ABI changes, signing, hardware, publishing and other repositories to Codex. Document missing host operations and continue independent tests. Never substitute browser answers, special-case a site or hide a failed or skipped check.

WEB-97  Prove late-reply cancellation
Start with TezzNet/tests/web/test_web92_96_repro.c around lines 485, 537 and 625. Replace the incorrect 136 byte argument with the actual source length using sizeof(literal) - 1 on a real array. A corrected run produced old_fid = 0. Require nonzero pending fetch and script IDs before navigation. Deliver both old replies through the normal completion path after navigation. Verify both are rejected, the new DOM is unchanged and neither old callback runs. Fail the test if either delivery is skipped. Compare the full WEB-93 event log, responses, errors and request ordering with Chrome on loopback. Check required ordering without asserting an arbitrary order for genuinely concurrent events.

WEB-98  Test history and focus through the real navigation path
Replace WEB-94 and WEB-95 assertions that reload pages or set focus and offsets in the harness. Use normal navigation, cancellation, Back and Forward across two documents and same-document fragments. Check URL, outer and nested scroll, focused element identity, stale events and scrollRestoration manual. Distinguish engine behavior from any missing host hook. Prove the test fails with restoration disabled where restoration is expected.

WEB-99  Implement the next binary APIs
Fix new Uint8Array({0:41,1:42,length:2}) and set with the same array-like source at zero and nonzero offsets. Add ArrayBuffer.isView, Uint16Array and DataView. Cover byte offsets, length conversions, shared storage, alignment where required, range errors, overlap in both directions, endianness, checked size arithmetic and GC while views survive. Compare values and exception types with Chrome. Respect existing memory budgets.

WEB-100  Implement UTF-8 encoding and decoding
Add TextEncoder and streaming TextDecoder for UTF-8. Test split sequences at each byte, incomplete tails, BOM, replacement and fatal mode, lone surrogates on encode, subviews with nonzero offsets, final flush, cancellation and reuse. Compare with Chrome and demonstrate bounded retained memory.

WEB-101  Run complete browser startup fixtures
Feed local synthetic multi-script search, speed-test and media startup documents through TezzNet itself. Exercise redirects, script ordering, DOM mutations, rendered results, scrolling beyond the first viewport, a result link, a binary response and a media capability check. Record actual first failing script or API, event order, paint evidence, navigation, size, elapsed time and cleanup. Python urllib only proves HTTP reachability. Remove hardcoded failure diagnoses from the test report. Report Google Search, Fast.com and YouTube as unverified unless actual engine runs demonstrate the corresponding user action. Report a missing media API truthfully.

Run new and prior regressions under TEZZNET_HOST_TEST=0 and 1. Include failing-before and passing-after evidence, Chrome comparisons, worker size, SHA-256, data and bss size, and 100 teardown cycles with live allocation counts and peaks. Record commands, touched files, skipped checks and exact Codex dependencies in docs/browser/GEMINI_WEB97_101_REPORT.md. Finish with a short handoff and leave all work available for review.
```
