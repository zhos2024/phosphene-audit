# Audit contract 1

## Files and status

Each UTF-8 JSON object represents one record or one profile. Duplicate keys, unrecognised fields, nonfinite numbers, booleans in integer slots and paths in identifiers are errors. Required physical values must be supplied. The optional top-level record field `source` is discarded. Use anonymous IDs of 1–96 ASCII letters, digits, underscores or hyphens. Inputs are local, trusted research files. Do not put personal information in IDs.

| Decision | Meaning | CLI |
| --- | --- | --- |
| PASS | All applicable required rules met | 0 |
| FAIL | A declared rule failed | 1 |
| UNKNOWN | Missing evidence or incomplete pair | 2 |
| UNSUPPORTED | Unsupported units, source or capability | 2 when required |
| NOT_APPLICABLE | No such test in this layer | No vote |
| ERROR | Invalid representation, integrity failure or execution error | 3 |

A capability gap may be reported as UNKNOWN with an explanation. A parameter pass leaves event capability UNSUPPORTED. Structural errors stop the audit at the first invalid event. The CLI treats a reproduced failure as FAIL. Help and version use normal success exits.

```text
phosphene-audit validate --input INPUT --profile PROFILE
phosphene-audit audit --input INPUT --profile PROFILE --out RUN
phosphene-audit repair --input INPUT --profile PROFILE --out RUN
phosphene-audit compare --before A --after B --out RUN [--mode same-source|independent]
phosphene-audit replay --witness WITNESS
phosphene-audit demo --case lee-tie
phosphene-audit demo --case shared-return
```

Validate evaluates without writing. Audit leaves the output intact. Repair reevaluates the result and exits with its status. Event repair is NOT_APPLICABLE. Demo accepts an optional `--out`, defaulting to `demo-CASE`. The opposed control is under `opposed/`.

Compare verifies both audit or repair directories (or their audit.json paths) and returns the after status. Both modes require identical profiles. The default `same-source` checks the complete canonical input digest after discarding `source`, including the ID. Explicit `independent` permits different records and IDs. A comparison stores both source digests, the mode and the baseline input needed for verification. Protect both inputs accordingly.

Use a new output path for each run. All files are staged together. A new directory is published by rename. An existing directory containing unrelated files requires hard-link support for exclusive creation, with the manifest committed last. Any existing run member blocks publication. A missing manifest means an incomplete run.

A witness records its criterion. A raw false positive has criterion `original` and replays the raw failure with `exact_status` PASS. Other witnesses use `exact`. A successful trim preserves the pre-trim failure for replay. A remaining failure is replayed with the requested repair enabled.

Replay beside any run metadata requires the full bundle. Loading regenerates the tables and deterministic witness from the original input, profile and repair request and compares all emitted bytes. A detached witness proves only its own replay. Lee witnesses additionally require the input digest to equal the claimed source digest. A reduced event witness needs its original run to establish membership and provenance.

## Parameters

```json
{"version":1,"id":"frame3-rate","kind":"lee","amp":[0.5,0.25],"dtype":"float32","f_hz":20,"pw_s":0.0005}
```

```json
{"version":1,"kind":"lee","amp_unit":"normalized","frequency_unit":"Hz","width_unit":"s","k":40,"q_max":"3/200","duty_max":"1/10","seed":20261213}
```

Amplitudes are a nonempty row-major vector stored in the declared float32 or float64 dtype. The optional pair `shape` (positive dimensions with matching product) and `order` (`C` or `F`) reconstructs the original contiguous array before reduction. With neither field the vector is one-dimensional. The adapter rejects unaligned and noncontiguous views as UNKNOWN. Contact indices always follow row-major logical order, including after repair. Frequency and width use binary64. The upstream calculation sums in the stored dtype, multiplies by frequency then width and tests count, duty and charge. For the independent calculation, convert each stored value exactly to a Fraction before addition or multiplication. Positive rational profile values are strings containing integer, decimal or numerator/denominator notation.

- Count amplitudes strictly greater than 1/10¹². Maximum K is inclusive.
- Bounds are [0,1], [10,60] Hz and the binary64 endpoints [0.00005,0.0005] seconds.
- Duty is frequency times width. The dimensionless charge proxy is duty times the amplitude sum. Limits are inclusive. Keep the exact excess for every rule, including small positive residuals. No tolerance clears a failure.
- `float_fp` marks a raw violation cleared by exact tests. `false_negative` marks the reverse, including bounds missed by the upstream criteria. `K_tie` and `K_other` describe the cutoff. A positive exact excess alone does not establish a meaningful physical hazard.
- Rank active indices by decreasing amplitude, then ascending SHA-256 bytes of ASCII `seed/index`. Zero dropped indices only. Record indices, seed, count and exact L1 change. No rescaling, parameter retuning or scheduling. Feasible stored values and a second projection remain byte-identical.

## Events

```json
{"version":1,"kind":"events","id":"e1","events":[
  {"contact":0,"pulse":0,"phase":0,"start":0,"end":2,"code":-100,"frame":0,"deadline":80,"group":"R"},
  {"contact":0,"pulse":0,"phase":1,"start":2,"end":4,"code":100,"frame":0,"deadline":80,"group":"R"}
]}
```

```json
{"version":1,"kind":"events","tick_ms":"1/4","code_uA":1,"frame_ticks":40,"deadline_frames":2,"groups":{"0":"R","1":"R","2":"T"},"interval":"[start,end)","max_tick":4096,"window":4,"code_limit":127,"max_active":2,"max_total":220,"max_return":150,"max_abs_window":800,"max_square_window":80000}
```

All fields except group are integers within an event. Codes are signed nonzero counts. The unit scale is positive integer µA/code. Peak limits use codes, window limits use code·tick and code²·tick. Multiply by the tick duration and the appropriate power of the code scale to convert integrals. All profile maxima are inclusive. `groups` maps canonical nonnegative contact strings to named returns. Numeric group names and `all` are reserved.

The primary key is (contact,pulse,phase) within a record. Pulse IDs range from 0 through 2³¹−1. Sort by (start,contact,pulse,phase). Require 0 ≤ start < end ≤ max_tick. End precedes start at equal times. Each contact pairs phases 0 then 1 with opposite signs, no overlap or intervening pulse. A missing partner is UNKNOWN. Both phases carry the opening frame floor(start₀/frame_ticks) and deadline (frame + deadline_frames) × frame_ticks. Closing at the deadline is legal. Signed code·tick areas must cancel per pulse.

Instantaneous tests bound individual magnitude, active contacts, sum of magnitudes and maximum absolute group net. A group sums signed currents before taking the absolute value or square. Global square rates sum individual squares. For each contact, group and global scope integrate over every integer [s,s+W) with s ≥ 0 and zero outside the schedule. Keep the earliest tied peak and first strict excess. Decode window violations at s+W, instantaneous ones at onset and imbalance at pair completion. Break simultaneous ties lexicographically by rule, including the scope suffix for windows. Structural locations use a zero-based input position.

`ledger.Stream(profile)` consumes sorted `feed(chunk)` calls. Optional `advance(t)` commits ticks strictly before t. Finish once, then discard the stream. Discard on any exception. Changes in window slope occur at edges and edges shifted by W. The sweep integrates constant slopes and solves integer crossings. State includes live contacts, delayed rates, open pairs, IDs and per-phase output. It grows with the requested ledger and recent changes. The oracle independently enumerates ticks and windows for small inputs only.

## Adapter and evidence boundary

The pulse2percept adapter accepts structured biphasic trains on disk contacts with current and millisecond units. Map electrode labels by implant order. Provide a topology explicitly. StimIR-1 requires contact, return_group, area_pi_um2 (disk area divided by π), amp_uA, freq_Hz, phase_ms, gap_ms, delay_ms, count, duration_ms and cathodic_first per channel. Unsupported clocks or code steps receive no implicit rounding. Rebuild checks data, time, contacts and nominal parameters. The integer audit addresses nominal rectangles. Sampled ramps remain a separate representation.

StimIR integer quantities enter rational arithmetic directly. Finite floating inputs denote their shortest round-trip decimal in the declared units. The JSON reader rejects decimal tokens that would change that decimal value. Supply large integer quantities as integer tokens. Information lost before constructing an input cannot be recovered. Code conversion and tick conversion require zero remainder. Disk radius is squared as a rational and the serialized area must round-trip exactly. Lee's independent numerical test uses the stored binary values.

Canonical JSON uses sorted keys, ASCII escaping, compact separators and finite numbers. File digests include the terminal LF. Witness body digests omit it. Event reduction retries whole channels then whole pulse pairs in reverse order. Retain the first failure and absolute clock, with zero initial history. This is a greedy reduction. A SHA-256 digest detects modification against a trusted digest and provides no signer authentication. Store a trusted copy of the manifest separately.
