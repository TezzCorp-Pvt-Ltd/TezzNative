# Virtual lists for TEZZOS

Use [file_session.tn](../TEZZ/examples/dx/file_session.tn) as a small working
example of stable selection, reordering, resizing, denied access and stale
events. It uses a synthetic directory. Actual filesystem access belongs in
the application's storage broker.

## What the portable toolkit implements

1. [gui.ui](../TEZZ/lib/gui/ui.tn) clamps a window onto the model. A tree
   can contain up to 192 nodes and 128 visible controls. Supply one positive
   key per node, unique across the tree. A 256-slot staging index checks
   complete keys, finds previous items with matching roles and resolves
   requested focus. Aborting a build leaves the previous commands usable.
2. [gui.kit](../TEZZ/lib/gui/kit.tn) accepts the row rectangle already
   calculated by layout. Group, row, column and key checks still apply.
   Two small bitsets skip comparisons when both row and key are new.
   Shared low bytes, repeated columns and popup scopes fall back to the
   exact check. Arbitrary key collisions can still produce quadratic work
   within the visible window.
3. [gui.frames](../TEZZ/lib/gui/frames.tn) tracks staged IDs and style
   flags. Duplicate IDs and a second focus target fail validation. Paste
   controls still require rectangle checks in either insertion order.
   Opening a new frame clears all three staging indexes.

This adds 256 bytes to each GuiUI and 200 bytes to each GuiKit including
its embedded retained surface. The measured x64 sizes are 85,704 and
100,624 bytes respectively. Rebuild clients that embed either structure.
Keep one zero-initialized pair per independent surface outside the guest
stack. The indexes use fixed storage regardless of directory size.

## Measured workload

On Windows ARM64 running x64 PE, the [scroll fixture](../benchmarks/gui/virtual_scroll.tn)
moved one row per frame across a million-entry model. Each run built,
submitted and acknowledged 1,001 frames per viewport, checking focus,
stable IDs, movement counts, damage and command routing. The table shows
the median batch time divided by 1,001 for nine alternating pairs after a
warm-up pair. Both sides used the r12 compiler and runtime. Only the three
portable modules changed.

| Visible rows | r12 µs per frame | Updated µs per frame | Time saved |
| ---: | ---: | ---: | ---: |
| 8 | 37.465 | 31.485 | 16.0% |
| 32 | 133.189 | 101.590 | 23.7% |
| 128 | 620.801 | 388.286 | 37.5% |

[Raw timings, checksums and hashes](../benchmarks/gui/virtual_scroll_r13.json)
cover CPU display-list construction with short synthetic labels. The
fixture acknowledges presentation without rasterization or scanout.
The Swift row arithmetic comparison remains a separate benchmark.

### Physical Intel repeat

The Core i5-12400F used the same r12 compiler and runtime for both variants.
The candidate copied only ui.tn, kit.tn and frames.tn from the final r13 ZIP.
The 456-byte increase per tree and view pair matched the workstation.
The [qualification report](L14_R13.md) identifies the archive and raw data.

| Visible rows | r12 µs per frame | r13 modules µs per frame | Time saved |
| ---: | ---: | ---: | ---: |
| 8 | 26.801 | 23.056 | 14.0% |
| 32 | 89.304 | 60.569 | 32.2% |
| 128 | 475.568 | 250.837 | 47.3% |

With two pinned archives, run the following from the language checkout.

~~~powershell
python benchmarks/gui/virtual_scroll.py --archives $oldZip $oldSha256 $newZip $newSha256 --out build/scroll-pair.json
~~~

To repeat on Windows, point the runner at an unmodified extracted r12 SDK
and choose a fresh output directory. The runner builds outside the checkout
so source discovery cannot replace the baseline library.

```powershell
python benchmarks/gui/virtual_scroll.py --sdk build/lang-l14-r12/verified/TEZZOS-SDK --out build/scroll-repeat
```

The file session, ui_layout, ui_recycle, kit_controls and kit_widgets
passed as optimized Windows x64 executables and in the offline SDK VM
with both default and optimized TEZX. The [recycling test](../TEZZ/tests/regression/libraries/ui_recycle.tn)
exercises wraparound collisions, a rejected row and reuse of all 128
slots. The [control test](../TEZZ/tests/regression/libraries/kit_controls.tn)
checks focus, ID 255, overlap and recovery.

## Remaining TEZZOS work

- [ ] Connect Files, Settings lists and Task Manager to bounded model
  snapshots. Read the visible range on demand, preserve identity across
  sorting and reject results for a retired model generation. Reserve
  control slots for headers, footers and any other visible controls.
- [ ] Route input using the acknowledged serial and logical key. Test a
  held click while sorting, cancelling a load, replacing the entire page,
  changing permissions and resizing. Supply accessibility with the same
  visible keys and the logical position within the full list.
- [x] Repeat the paired workload on physical x64.
- [ ] Measure the full
  Dell path from input through storage, shaping, glass, composition and
  presentation. Capture p50, p95, worst pause, memory, audio underruns and
  dirty pixels during scrolling under background load. Baseline with the
  same item set, viewport, display scale and power mode.
- [ ] Profile multicolumn and collision-heavy data before changing caps.
  A large backing model still needs a bounded service-side cache and
  explicit cancellation. The toolkit does not page filesystem data.
