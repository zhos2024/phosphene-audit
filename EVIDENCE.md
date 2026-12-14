# Frozen evidence ledger

The source is the read-only `phosphene_audit_smoke` tree. Its report verdict was `GO_SCOPED`. Report SHA-256 is `0549a8cab202e28f1d4aca6367d45192dd68a28a8c56c67a52490e2ac1de4cf4`. These historical results have separate denominators from the package test suite.

## Frame and record accounting

Each of 20 shuffled DAVIS training sequences contributes frames 0–15. Each frame contributes a rate and a temporal record. The verifier reads the original compressed JPEGs, repeats preprocessing and both encoders, checks original and fixed parameter bytes, repeats the single-pixel perturbations and compares the four-frame rolling proxy ledger.

| Unit | Development | Independent smoke |
| --- | ---: | ---: |
| Sequences | 4 | 16 |
| Distinct JPEG frames | 64 | 256 |
| Encoder records | 128 | 512 |
| Lee witness files | 33 | 103 |
| Sequences with a K tie | 4 | 7 |
| Frames with a K tie | 9 | 10 |
| Records changed by trimming | 18 | 20 |
| Raw and exact pass, unchanged | 67 | 284 |
| Adjacent legal controls within the previous row | 25 | 108 |

Adjacent means one frame earlier or later for the same video and encoder, next to a tie or floating false positive. A control is counted once. Smoke tie frames are zero-based.

| Sequence | Frames |
| --- | --- |
| bus | 2, 6 |
| color-run | 0 |
| dancing | 9 |
| elephant | 12 |
| sheep | 14, 15 |
| soccerball | 10 |
| train | 5, 11 |

### Original and exact decisions

The following partition comes from the two frame logs. Counts in the columns sum to 128 and 512.

| Raw | Exact | After | Interpretation | Dev | Smoke |
| --- | --- | --- | --- | ---: | ---: |
| PASS | PASS | PASS | Legal control | 67 | 284 |
| FAIL | PASS | PASS | Floating false positive | 20 | 99 |
| FAIL | FAIL | PASS | Trimmed tie | 18 | 20 |
| FAIL | FAIL | FAIL | Persistent violation | 21 | 94 |
| PASS | FAIL | FAIL | Missed by original test | 2 | 15 |

### Corrections and edits

The preregistered target was 38/38 on development and 119/119 on smoke. The 99 smoke corrections preserved amplitude bytes. They span 82 distinct frames. The other 20 target records required actual edits. On bus frame 2, rate activity fell from 41 to 40. The exact proxy fell from approximately 0.014999998303 to 0.014697110407.

### Residual failures

Smoke has 94 + 15 = **109** remaining exact violations. The 15 misses span 10 sequences. Development has 23 remaining. The verifier emits every affected video, frame, encoder, exact excess over 3/200 and missed flag under `residuals`. All these particular residuals are charge-proxy excesses. No excess is silently waived.

## Numerical and integer controls

Appendix A reports temporal/rate active counts 256/39 on X and 40/40 on X′. The original rate reduction on X′ yields 0.015000000596046448 against 0.015. The rational reference gives approximately 0.014999999196371024. An independent 41-way tie leaves 41 active with normalized count excess 0.025.

| Appendix B table | Positive stress rows | Tiny residuals | Larger residuals | Count-step matches | 5.4 peaks |
| --- | ---: | ---: | ---: | ---: | ---: |
| EMNIST | 64 | 22 | 42 | 42 | 8 |
| COCO | 64 | 26 | 38 | 38 | 1 |

The original smoke run exercised 18 paired controls, three waveform contrasts and 1,000 random event records with zero mismatches. Its two core files share SHA-256 `30bea6dc56c8093b55ba36b67223874ca77a91ea35b76e94ba9d42db870ac38f`. The maximum percept-array difference was 0.0. The release suite separately compares 10,000 schedules and exercises persistent stream state.

## Structured upstream contrast

One paired pulse2percept witness brings the total to 137. Both stimuli passed upstream balance and total-current checks with a peak of 200 µA and a limit of 220. A limit of 199 rejected the aligned stimulus. The ideal shared-return assumption gives aligned/opposed peaks of 200/0 codes and four-tick group square integrals of 160000/0 code²·tick. The declared limits are 150 and 80000. The added decisions are FAIL/PASS. These are constructed records.

## Stopped comparison

Development hit rates were 60.9375% for fixed center, 53.125% for frozen first frame, 43.75% for ideal foreground, 42.1875% for time shift, 28.125% for causal gradient and frame difference, 10.9375% for permutation and 7.8125% for both brightness and random pointing. The ideal and causal gaps were −17.1875 and −32.8125 percentage points, below the required +10 and +5. Dynamic discrimination failed. Further comparison was NOT_APPLICABLE.
