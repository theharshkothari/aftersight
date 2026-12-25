# Results — 25 December 2026

**Actual camera footage, offline engineering retrieval. Not a semantic or Sarvam benchmark.**

## Initial color-only run

| Metric | Observed |
|---|---:|
| Recordings | 4 (2 traffic/parking, 2 industrial) |
| Total duration | 71.6 seconds |
| Timestamped samples | 73 at approximately 1-second intervals |
| Total indexing time | 10.805 seconds (local executor; four individual uploads) |
| Positive target top-1 / top-5 | 5/6 (83.3% for these small, prespecified color tests) |
| Negative queries returning candidates | 0/2 (explicit threshold of 0.02; not calibrated) |
| Top candidate evidence clips decoded | 6/6 |
| Reported clip duration error | 0 ms in all six cases |
| Preview-to-clip frame RGB mean absolute difference | 0.923–1.460 (scale 0–255) |
| Automated regression suite | 26 passed |

| ID | Query and scope | Top-result camera/time | Expected target | Result |
|---|---|---|---|---|
| C01 | red, motorway | Motorway A40 16 s | 11–16.5 s | target first |
| C02 | white, parking lot | Parking lot 15 s | 14–19.5 s | target first |
| C03 | green, switchgear | Switchgear 3 s | within full switchgear clip | target first |
| C04 | white, valve | Valve 2 s | within full valve clip | target first |
| C05 | red, all recordings | Motorway A40 16 s | 11–16.5 s | target first |
| C06 | white, all recordings | Valve 2 s | Parking lot 14–19.5 s | **target absent from first five** |
| C07 | purple, parking lot, score ≥ 0.02 | none | none | no candidate |
| C08 | red, motorway first 3 s, score ≥ 0.02 | none | none | no candidate |

The broad white query's miss is an expected limitation of image-wide color histograms: metallic equipment and white road vehicles compete with the intended white car. This is **not** calibrated color or event accuracy. Neither negative query establishes event absence in general. Camera scoping is a useful fallback, but the intended natural-language retrieval requires SigLIP 2.

The semantic evaluator was invoked against these actual recordings, and exited before inference with `Semantic dependencies missing: torch, transformers. Install requirements-semantic.txt. No fallback will be used.` The environment has no configured Sarvam credential. No live API calls or semantic accuracy claims are made. Source files were downloaded via public GitHub read access, checksummed, and inspected locally; no GitHub writes or cloud requests containing frames were made.

After reproducing the evaluation locally, see color-report.json for per-query details and evidence/ for actual returned preview/clip files. These generated files and original recordings are excluded from public Git. Source credits and transformations are in ATTRIBUTION.md.

## Foreground iteration

| Metric | Observed |
|---|---:|
| Target rank 1 | 5/5 positive queries |
| Negative probes without candidates | 3/4 |
| Earlier all-camera white-color query | Parking lot, 15 seconds, rank 1 |
| Generic change false candidate | Valve, 2 seconds |
| Latest automated regression suite | 30/30 passed |

The foreground iteration uses the same previously inspected recordings and different query sets. It is not an independent benchmark or semantic accuracy claim. The generic change query returned a false candidate on a mostly static industrial clip; overlay changes and noise may affect the method. Static or persistent foreground, illumination changes, camera movement and small colored objects are additional limitations. See the reproduction guide and foreground manifest. No live Sarvam verification has occurred.
