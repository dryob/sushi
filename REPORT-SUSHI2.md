# W552 · Sushi 2.0 dual source port

Branch `w552/dual-2.0` starts at upstream `v2.0.0-preview2` (`6be1b1a7`). Its three code commits are
`cd229970` (dual), `aba54759` (W568) and `5630fa63` (tests). This report follows them.
The port changes 43 files before this report. No kernels, model data or production settings changed.

**Preview2 alone serves only the primary ID for this pack.** Its Mistral parser ignores unknown JSON keys,
its load plan opens the parent index, and the model list emits one snapshot per registered model. It has
no `base_projection_bytes` binding, generated suffix or alternate block selection. This agrees with the
reported December 26 load. The observation here is from source inspection.

**Preview2 still injects the “Considering the limited time…” warning at zero.** In the unpatched
`src/request_arm.zig`, only negative budgets bypass the bound. `thinkBoundForced` encodes
`THINK_BOUND_EARLY_STOP` unconditionally when the template supplies a closer. With the pinned Mistral
template and byte tokenizer, the regression test found 109 forced tokens before the fix and one
atomic `[/THINK]` afterwards. Real tokenizer token counts can differ. The pending token, template answer
separator, positive budgets, non-bracket tags and loop recovery retain their usual behavior.
This removes a source of early EOS. It does not guarantee a complete JSON document or synthesize a missing bracket.

## Mac Studio handoff

Use a clean checkout of this branch on arm64 macOS 26.2 or later. The project pins **Zig 0.17.1** in
`build.zig.zon` and `scripts/fetch-zig.sh`. The commands below run from the repository root.
The Darwin SDK comes from the selected developer tools. The full build also needs Apple's Metal compiler.

```sh
./scripts/fetch-zig.sh
test "$(./.zig-toolchain/zig version)" = 0.17.1
export SDKROOT="$(xcrun --sdk macosx --show-sdk-path)"
xcrun -sdk macosx metal --version &&
  nice -n 19 ./.zig-toolchain/zig build sushi -j4 -Doptimize=ReleaseFast -Dunits=true
```

The `sushi` step installs `zig-out/bin/sushi`, `zig-out/lib/sushi.metallib` and the manifest. It omits
Bento and Sushibar. Preview2 defaults to Apple M1 instructions on arm64. Keep all architectures enabled.

**Command Line Tools fallback.** If `xcrun` cannot find `metal`, reuse the unmodified **preview2**
`lib/sushi.metallib` from the December 26 install or the matching arm64 release. This port changes no
shader sources. With the release directory `sushi-macos-arm64` extracted in the checkout, use the
following commands after the Zig and SDK setup above. Adjust only the source path if installed elsewhere.

```sh
nice -n 19 ./.zig-toolchain/zig build sushi -j4 -Doptimize=ReleaseFast -Dunits=true -Dno-metallib=true
mkdir -p zig-out/lib
cp ./sushi-macos-arm64/lib/sushi.metallib ./zig-out/lib/sushi.metallib
```

The fallback skips Metal compilation and installation. A 1.11.2 library is incompatible with this workflow.
If no matching library is available, use an Xcode installation with the Metal Toolchain component for the full build.

### Launch on loopback port 18081

```sh
pack="$HOME/opt/w357/dual/EMPTY_BU-a15acae23211"
test -r "$pack/base/consolidated.safetensors.index.json" &&
  test -r "$PWD/zig-out/lib/sushi.metallib" &&
  SUSHI_METALLIB="$PWD/zig-out/lib/sushi.metallib" \
  SUSHI_PREFIX_CACHE_DIR="$HOME/.sushi/kv-cache-w552-18081" \
  ./zig-out/bin/sushi serve --host 127.0.0.1 --port 18081 --mcp-port 0 \
    --model "$pack" --alias EMPTY_BU-a15acae23211 --max-resident-models 1 \
    --max-concurrent 2 --ctx-size 8192 --no-update-check
```

This uses a separate SSD prefix cache, disables the second MCP listener and leaves the production process alone.
Two slots let the variants keep independent RAM entries when RAM caching is enabled. The 8,192-token context and
two slots are comparison defaults from the dual fixture. Production sizing, streaming, MTP and cache flags were
not supplied. Match those flags and request parameters before comparing performance. The two IDs share weights
**within** a process. A second server still needs capacity for its own resident and workspaces. Confirm memory
headroom before running both at once. Use a fresh cache root if you change the sidecar.

After `/health` returns 200, inspect `curl -fsS http://127.0.0.1:18081/v1/models`. Expect ready rows for
`EMPTY_BU-a15acae23211` and `EMPTY_BU-a15acae23211-base`, the latter with
`"variant_of":"EMPTY_BU-a15acae23211"`. Check the startup log for the base array and byte count.
Compare identical requests per ID, including `reasoning_effort: "low"` with and without
`reasoning_budget_tokens: 0`, in streamed and whole replies. Record the response model, final bracket,
finish reason, cache hits and `/metrics.json` sessions. Only the base requests should log `variant=base`.

The separate live regression starts three private servers sequentially. Run it outside the comparison window
once there is room for another load.

```sh
MISTRAL5_DUAL_TEST_PACK="$HOME/opt/w357/dual/EMPTY_BU-a15acae23211" \
  nice -n 19 python3 tests/test_mistral5_projection_variants.py
```

## Source inventory

The deployed lineage and the requested behavior differ in one important respect.

- `v1.11.2` (`29f951e8`) through `b7152d20` changes 110 files (+6,497 / −407).
  The first ten commits through `a8d0b32f` are upstream, already ancestors of preview2 (83 files,
  +6,307 / −372). They cover PAIR1 rotation and MLA thresholds, lookup speculation and its default,
  dashboard prefill speed, Mistral decode-end GDP/SSM checkpoints, board recovery, speculative bandwidth
  accounting, Hugging Face settings and shared-LoRA settle work. Replaying those commits would duplicate upstream.
- `b7152d20` alone changes 30 files (+190 / −35). It adds config and payload accounting, indexed sidecar
  loading and validation, two borrowed block views, grouped forward selection, ready-only routing, model
  rows, per-request and slot identity, live sessions, completion accounting and separate prefix state.
  It also adds docs, a changelog entry and an executable-only build target.
- The deployed line is `b7152d20 → 5eda9e0c → 24c32958` (available at `origin/w568/deploy-a6`).
  The first W568 commit adds the array-end corpus and API notes (2 files, +22). The second changes
  request arming, tests, docs and changelog (3 files, +40 / −15). The complete range from 1.11.2 touches
  112 files (+6,558 / −421).
- **On-demand serving comes from `669e734d` on the `origin/next` lineage** (11 files, +150 / −26).
  It adds loading/unloaded resolution, post-load validation, board selection, `variant_of`, dashboard/admin
  deduplication, correct cached session names and context lengths, request and serial logs, and a live test.
  The deployed SHA alone lacks this follow-up. The port includes it to meet the requested dual behavior.
  Merge `72ea01bf` contains W568 as `342c0b5` and `1150302`. The fork workflow edits from `efc3035` are excluded.

## Port and conflicts

Upstream `v1.11.2..v2.0.0-preview2` spans 95 commits and 1,721 changed files. Across the 38 existing
paths touched by the four fork patches it changes +6,690 / −5,820 lines. Preview2 already includes
the ten intervening upstream commits. The port applies the fork changes to preview2's own modules.

- **Build and documentation.** The old `build.zig` hunk conflicts with the split build. Upstream
  `6cd181d` adds `sushi`, and `-Dno-metallib=true` covers the old `server-only` use. Kept the stock build.
  Moved the local changelog above preview2, merged the changed API sections and registered the integration test
  in the current matrix after the removal of Step-5.
- **Mistral.** Preview2 moved config storage to `OwnConfig.set`, request state to `mistral5_state.zig`
  and forward execution into a separate unit. The parser now propagates the optional byte count and marks
  the shared config. The loader reads `base/consolidated.safetensors.index.json` only for declared packs,
  validates consumed names, dimensions, dtypes and payload bytes, and accounts for the extra arrays in the
  resident plan and catalog bill. The alternate reader prefers `base.` keys and falls back to the parent.
  The model owns one storage arena. Both block tables borrow it. Only differing FAST6-G1 trunk output weights
  and scales belong in the sidecar. Vision, MTP and expert banks stay shared. Mixed groups run in contiguous
  projection runs, then concatenate hidden rows in input order. Kept preview2's `test_seams` diagnostics.
- **Dispatch and prefix state.** The old tagged-union stamp no longer exists. Pass the flag through both
  host and production state vtables, preserving ablation/session stamping. Both slot submit paths set
  cache identity and the native request. Hot lookups and checkpoints compare the complete descriptor.
  The base-only digest marker preserves primary keys. Preview2 added symmetric INT8 (group size 16)
  and its geometry checks. Both manifest parsers share one decoder for `base:off`, `base:affine` and
  `base:sym_i8`, including speculative metadata. Geometry validation ignores identity. Old readers reject
  unfamiliar base schemes and primary manifests remain byte-compatible.
- **HTTP and observability.** Preview2 split HTTP, inference, admin and scheduler units, moved most of
  the stream pump and renamed billing, MCP and adaptive accessors. Retained those boundaries and the registry's
  local I/O binding. A real registered ID wins. Cold lookup probes the index outside the registry lock,
  then rechecks the loaded config for HTTP and WebSocket turns. One resident supplies both model rows.
  Chat, completions, Responses, Anthropic, Gemini, headers, props, board, sessions and logs carry the
  selected ID. Admin and dashboard count the parent once.
- **W568.** Preview2 moved tokenizer and reply access behind `text_chat.zig`, changed the special-token
  accessor and removed part of the old Hy4 assertion. Ported the fix through the public arming path,
  restored the non-bracket guard through the architecture registry and kept preview2's corpus helpers. A generated closing bracket survives
  alone or fused with punctuation in either delivery mode. An absent bracket remains absent.

## Verification on x86-64 Linux / WSL

Used the official Linux Zig 0.17.1 archive, checked against the project SHA-256 and Zig's download index.
Builds and tests ran at niceness 19, pinned to four CPUs with `-j4` for Zig. No model pack was downloaded.
The temporary test roots and build driver were local verification aids and are outside the commits.

| Check | Result |
| --- | --- |
| Direct Zig tests of `build.zig` and `src/disk_format.zig` | 31/31 and 26/26 passed. Build tests include 13 WebUI generator tests. The new cache round-trip failed before the fix and passed afterwards. |
| Request arming and format corpus | All 13 request tests and 101 corpus tests passed via a temporary host root. The focused ReleaseSafe run also passed zero, positive, loop recovery, other tag formats and JSON endings. The shared closer test also passed with Hy4 excluded. |
| Mistral config and synthetic sidecar | All 10 config tests and the sidecar plan test passed. Covered a 64-bit declaration, unmatched names, byte mismatch and a valid overlay. No tensors were executed. |
| Registry and native request smoke tests | Both passed in an isolated Linux harness using an arena-backed registry, a trap for unexpected Apple volume queries and the real host state vtable. The regular load-test root needs Darwin `fstat`, `F_NOCACHE` and `F_PUNCHHOLE`. Its new registry test passed macOS type-checking only. |
| UI and repository checks | Node admin and dashboard-card tests, direct source lint, doc links, local-path guard, suite guard and `git diff --check` passed. |
| Formatting | `zig fmt --check` flagged five files already unformatted at preview2. Verified the differences are outside the patch in `arch/vtable.zig`, `format_corpus_test.zig`, `mistral5/arch.zig`, `mistral5/mistral5_weights.zig` and `scheduler/queue_ops.zig` under `src/`. Kept unrelated formatting unchanged. |
| macOS target | A temporary build driver reusing the preview2 modules passed ReleaseFast semantic analysis for `aarch64-macos.26.2` / `apple_m1` with units off (9/9 steps) and on (45/45). The affected host-core, text, architecture-bills and load test selections also type-checked. |
| Live test | The live script reported SKIP (exit 3) without `MISTRAL5_DUAL_TEST_PACK`, as intended. |

**Limits.** Stock `build.zig` returns on non-macOS hosts before registering server or test steps.
`zig build test-host -Doptimize=ReleaseSafe -j4` and `zig build check -Dtarget=aarch64-macos -Doptimize=ReleaseFast -j4`
therefore report missing steps. The separate checks used Zig's no-output compilation, omitted native library
linking and kept the real module graph and translated headers. No linked server, Metal compilation, GPU inference,
actual sidecar binding, mixed decode, cache reuse across restarts, operational memory fit or live A/B result was
verified here. Those remain Mac checks.

## File-level diff

The numeric columns show insertions and deletions. Source letters mark paths touched by **D** `b7152d20`,
**O** `669e734d`, **J** `5eda9e0c` and **W** `24c32958`. A dash in the source column marks a preview2-specific
adaptation or new test. The port column covers `6be1b1a7..5630fa63`, before this report.

| Path | Source | Upstream 1.11.2 → preview2 | Port |
| --- | --- | ---: | ---: |
| `CHANGELOG.md` | DW | +61 / −0 | +5 / −0 |
| `build.zig` | D | +2423 / −388 | — |
| `docs/server-http-apis.md` | DOJW | +8 / −12 | +21 / −1 |
| `src/anthropic.zig` | D | +67 / −71 | +2 / −2 |
| `src/arch/handle.zig` | D | +374 / −1052 | +2 / −2 |
| `src/arch/prefix_controller.zig` | D | +235 / −31 | +1 / −1 |
| `src/arch/vtable.zig` | — | +618 / −0 | +1 / −1 |
| `src/arch/vtable_builder.zig` | — | +1168 / −0 | +16 / −22 |
| `src/chat_completions.zig` | D | +45 / −53 | +1 / −1 |
| `src/completions.zig` | D | +69 / −52 | +1 / −1 |
| `src/disk_format.zig` | D | +59 / −37 | +40 / −22 |
| `src/format_corpus_test.zig` | J | +78 / −124 | +20 / −0 |
| `src/gemini_api.zig` | D | +20 / −20 | +2 / −2 |
| `src/generation_stream.zig` | D | +176 / −229 | +1 / −0 |
| `src/http_conn.zig` | D | +228 / −41 | +2 / −0 |
| `src/kv_disk_restore.zig` | — | +297 / −199 | +1 / −1 |
| `src/kv_quant_config.zig` | D | +57 / −7 | +8 / −1 |
| `src/mistral5/arch.zig` | D | +305 / −101 | +1 / −0 |
| `src/mistral5/mistral5_config.zig` | D | +36 / −62 | +10 / −0 |
| `src/mistral5/mistral5_forward.zig` | D | +15 / −5 | +18 / −1 |
| `src/mistral5/mistral5_load.zig` | D | +21 / −22 | +40 / −2 |
| `src/mistral5/mistral5_model.zig` | D | +205 / −512 | +8 / −0 |
| `src/mistral5/mistral5_state.zig` | — | +281 / −32 | +1 / −0 |
| `src/mistral5/mistral5_store.zig` | D | +5 / −5 | +17 / −0 |
| `src/mistral5/mistral5_weights.zig` | D | +65 / −2 | +21 / −1 |
| `src/model.zig` | D | +87 / −204 | +1 / −0 |
| `src/model_registry.zig` | DO | +279 / −246 | +31 / −0 |
| `src/model_registry_test.zig` | — | +79 / −79 | +32 / −0 |
| `src/models_api.zig` | DO | +225 / −533 | +20 / −3 |
| `src/prefix_cache_index.zig` | D | +94 / −89 | +1 / −0 |
| `src/request_arm.zig` | W | +27 / −28 | +50 / −9 |
| `src/request_ingress.zig` | O | +47 / −23 | +2 / −1 |
| `src/responses_api.zig` | D | +126 / −118 | +1 / −1 |
| `src/scheduler/control_plane.zig` | O | +123 / −70 | +6 / −1 |
| `src/scheduler/queue_ops.zig` | D | +20 / −25 | +1 / −1 |
| `src/scheduler/slot.zig` | D | +176 / −44 | +15 / −1 |
| `src/server.zig` | DO | +421 / −482 | +21 / −6 |
| `src/slot_admission.zig` | O | +77 / −72 | +1 / −1 |
| `src/slot_outcome.zig` | D | +48 / −37 | +1 / −1 |
| `src/stream_pump.zig` | D | +13 / −844 | +1 / −0 |
| `src/webui/js/admin.js` | O | +148 / −72 | +1 / −0 |
| `src/webui/js/dashboard.js` | O | +208 / −68 | +2 / −1 |
| `tests/AGENTS.md` | O | +19 / −39 | +1 / −0 |
| `tests/test_mistral5_projection_variants.py` | O | — | +87 / −0 |
