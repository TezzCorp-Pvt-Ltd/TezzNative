# T12 integrated qualification · 22 December 2026

**Decision — Hold public release.** Keep the private publisher policy, current app selection, boot defaults and existing opt-in SSH startup. The [physical follow-up](../TEZZ-OS/docs/PREVIEW102.md#physical-dell-results) confirms Build 102 in slot B on the Dell after a cold boot. The earlier Build 101 measurements below remain the baseline. The failure injection and rollback tests used disposable virtual SSDs.

T12 produced a release decision. B3 remains open. B8 cannot clear D7 until the physical results, app qualification, D3, D5 and D6.1 through D6.5 are accepted. The [plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#performance-and-recovery-checks) defines the workloads and limits. No equivalent ELF64 runtime was available with identical algorithms, isolation, checks and inputs. **TEZX versus ELF64 speed remains unmeasured.**

## Identities and size

The working trees had local changes on top of TezzNative `6f114ea6`, TEZZ-OS `0c03d9f` and TEZZC `bf2ac5f`. Reproduce from the corresponding workspace with the T10 x64 Release compiler and the private N9 policy. Use the artifact hashes to identify the exact tested bytes. Commit IDs alone are insufficient.

| TEZZOS 0.1.39 Build 102 | Bytes | Space left under 6,291,456 bytes |
| --- | ---: | ---: |
| Signed `TEZZ-OS/build/preview102/TEZZOS.UPD` | 5,596,072 | 695,384 |
| Standalone EFI measurement | 5,627,904 | 663,552 |

The [primary evidence](../TEZZ-OS/docs/tezx/t12-gate.json) verifies both package names, signature, target, version, sequence and embedded kernel. Update SHA-256 `6bdc9bbe40ec9571d6e251242fd795a0d5000b51e32a2c745896b8610ff4901a`. The 5,595,560-byte kernel has SHA-256 `c840b31a0c7a4992f5451b90e463c6185928715e8e47552df5b485e2b54bc73d`. The EFI measurement is for sizing only. No boot resource or permission expansion was approved. Guest peak RAM is unmeasured.

## Physical Wi-Fi and the native SSH client

The Windows workstation and Dell used Wi-Fi on the same network. Ethernet was unavailable. The Dell ran **Build 101** with Intel 8265 Wi-Fi. The client retained the pinned host, protected local key, enrolled owner and automatic startup configuration. No new enrollment was needed. Sessions closed after testing.

The [Windows client](../TEZZ-OS/tools/tezz_ssh.c) now waits for console or socket events, bounds blocked writes and drains queued input on peer close. A [numeric probe mode](../TEZZ-OS/docs/D6_SSH.md#native-latency-check) measures an authenticated PTY through the prompt. Local event, partial-read, peer-close, argument and wrapper checks passed. A disposable guest returned 60/60 probes and verified a 1,049,600-byte file round trip and key revocation.

Each [Dell trial](../TEZZ-OS/docs/tezx/t12-dell.csv) scheduled 1,000 slots with repeatable variation of ±20% around 15 ms. Only one request was outstanding. All submitted probes returned. Skipped slots are omitted from latency percentiles and reported separately. The polling control used a native benchmark harness with the earlier transport. Neither automated path measures the time to type a key. Conditions varied over time.

| Matched base and run order | Client | Replies / skipped | p95 / p99 ms | Maximum ms | ≥100 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 119000 first | Earlier | 670 / 330 | 18.312 / 135.259 | 156.860 | 17 |
| 119000 second | Event | 704 / 296 | 25.744 / 78.788 | 221.157 | 6 |
| 120000 first | Event | 682 / 318 | 16.922 / 132.456 | 138.300 | 17 |
| 120000 second | Earlier | 807 / 193 | 16.705 / 19.097 | 29.764 | 0 |
| 121000 first | Earlier | 645 / 355 | 42.248 / 165.811 | 340.901 | 15 |
| 121000 second | Event | 841 / 159 | 16.468 / 18.809 | 25.636 | 0 |
| 118000 independent control | ICMP | 698 / 302 | 92.512 / 129.847 | 133.137 | 34 |

The earlier sequential trials at 106000, 110000 and 113000 all missed the 25/50 ms idle targets. The next three event-client trials all met them. Alternating the clients then exposed stalls on both. The event client met the latency targets in **four of six** trials. In the alternating set it saw 23 long replies in 2,227, versus 32 in 2,122 for the control. This does not establish a repeatable improvement. ICMP reproduces stalls independently of SSH. The endpoint, driver, radio and access point contributions remain unresolved.

[Build 102 network changes](../TEZZ-OS/docs/T12_NETWORK.md) shorten retry after local rejection of the first TCP reply from 500 to 2 ms. The Intel bulk queue reserves space for short interactive replies. In the synthetic 4 ms completion test, peak waiting time fell from 56 to 8 ms with 136 frames delivered in 136 turns under both policies. These fixes target connection setup and contention. The first three [physical Build 102 idle trials](../TEZZ-OS/docs/tezx/t12-dell102.csv) all missed the latency target. Separate paired ICMP measurements reproduced slow replies on both the gateway and Dell paths.

**Where the delays appeared.** Before and after each trial the workstation read `perf`. Across all 12 SSH windows the Dell counted 8,252 acknowledged markers and 8,252 Wi-Fi completions with no retries, transmit errors or receive drops. The cumulative peak from accepting a marked request to submitting its response was 605 µs. No marked response took 100 ms to reach firmware completion. In 150 cases the server was still waiting for a TCP acknowledgment at least 100 ms after that completion. The client can already have the prompt before the server sees the acknowledgment. These counts cannot be equated with client stalls. The CSV records counter differences and the cumulative peak separately. Its SHA-256 column identifies each local timing capture.

## Disposable guest qualification

| Test | Individual outcome |
| --- | --- |
| [101 A → 102 B](../TEZZ-OS/docs/tezx/t12-gate.json) | Signature and package hash bound to the trial. Three runs each of PTY, pipe and simultaneous SFTP stat. 8,983 replies, 17 skipped, zero failures, 17.288 ms maximum. The document, owner, host identity and client grant survived confirmation and another boot. |
| [100 B → 102 A](../TEZZ-OS/docs/tezx/t12-gate-from100.json) | 8,981 replies, 19 skipped, zero failures, 19.856 ms maximum. This earlier timing record identifies the build by sequence only. |
| Directory reads | Each direction measured 108 lookups. Home, Documents and Downloads used 16, 20 and 20 KiB per warm lookup with no writes or flushes. |
| [Signed A/B recovery](../TEZZ-OS/docs/T12_AB.md) | Seven of seven cases passed on each of the 101 pilot and 102 candidate from synthetic 100. Rejected truncated and altered USB packages before writing. Recovered after a 32,768-byte partial write, invalid staged signature and failed trial boot. Retry and explicit rollback passed. Protected regions and selected TEZZFS data survived. |
| [Automatic app recovery](../TEZZ-OS/docs/T12_APP.md) | Separate disposable test kernel and signing identity. Four cold boots and 72 interrupted selector operations passed. A permitted exit of 42 succeeded. A zero-only exit contract returning 23 and a fault triggered recovery. A fallback requiring extra rights stayed disabled. |
| Mixed FLAC export, SSH and 16 MiB download | One two-vCPU QEMU run. Transfer completed in 5.897 s. Host QEMU CPU 107.9%, RSS 221.4 MiB. During download 66 paired PTY and pipe rounds gave p50/p95/p99/max of 18.48/40.28/59.93/59.93 ms. Insufficient samples for a full mixed pass. |

**Input missed the budget.** The final 256-sample guest window reported p95 of 80.927 ms against 16.7 ms, 59 late frames cumulatively and zero input drops. Host pointer injection to QMP observation during download measured p95/p99 of 34.54/35.87 ms including frame capture. These clocks and intervals differ. Earlier in the same run the guest recorded peak input handling of 80.088 ms and presentation of 86.114 ms. Instrumentation cost and physical display timing need separate measurement.

Audio counters showed zero underruns in the observed samples. The decoder reported an unset STREAMINFO MD5. Independent PCM comparison matched all 1,571,840 stereo frames. A single export cannot establish sustained playback quality.

Only opted-in stateless console applications qualify for the new recovery path. Existing Calculator, Reminder and Text Find policies stay unchanged. Keep N7S2 selectors on disposable profiles because older readers reject them. GUI apps, services and state migrations still need separate recovery contracts.

## Reproduction

From `TEZZ-OS`, use the [A/B fixture instructions](../TEZZ-OS/docs/T12_AB.md) for the Build 101 and 102 runs. Set `$disk101` and `$disk102` to the confirmed synthetic `system.img` from each run. Supply the pinned firmware folder as `$fw` and the test public key as `$public`. Keep the original signed package. Use the [app tests](../TEZZ-OS/docs/T12_APP.md) and [network tests](../TEZZ-OS/docs/T12_NETWORK.md) independently.

```powershell
$code = Join-Path $fw 'edk2-x86_64-code.fd'
$vars = Join-Path $fw 'edk2-i386-vars.fd'
python -B scratch/test_t12_gate.py -v
python -B scratch/test_ssh_update_vm.py $disk101 build/preview102/TEZZOS.UPD $code $vars --build 102 --trials 3 --output build/direct-perf.json
python -B tools/t12_gate.py --build build/preview102 --efi build/t12-measure102/standalone.measurement --public $public --ab docs/T12_AB.json --perf build/direct-perf.json --app docs/tezx/t12-app.json --output build/t12-review.json
python -B scratch/test_d6_export_vm.py $disk102 $code $vars --installed-build 102 --cpus 2 --load --load-mib 16 --pointer --through-commit
```

Inspect `evidence_valid`, each check, and the verdict. The validator deliberately returns 1 for a hold and 2 for invalid evidence. Both recorded reports have valid evidence and all four automated checks passed. The validator never grants release approval.

## Rollback and outstanding work

An unconfirmed failed OS trial returns to the previously confirmed slot on the next boot. For owner rollback after confirmation choose **Settings → Update → Restore previous system → Confirm rollback**. Restart twice without the USB. Verify `version`, the owner, saved files and SSH configuration. The maximum confirmed sequence remains 102. For a real 101 profile retain a compatible 101 fallback. Older builds may lack the account and SSH features in use. Follow the separate [app withdrawal procedure](../TEZZ-OS/docs/T12_APP.md#compatibility-and-withdrawal) before returning a disposable S2 profile to an older reader.

1. Verify the Build 103 retry change on the Dell. Compare the same marker IDs and confirmed firmware failures separately from the simultaneous gateway stalls. The earlier 8 MiB test passed byte comparison. Larger transfers remain open.
2. Trace long input handling and display submission during export. Repeat with and without frame capture. Complete the matched audio, Notes, launch, shutdown, local copy and staged SFTP checks including resume and cold verification.
3. Complete sustained rendering, video and physical recovery checks. Require the [full acceptance matrix](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#proposed-acceptance-checks-from-b3-and-b7) and independent review before changing defaults.
