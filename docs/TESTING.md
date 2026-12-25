# Local test evidence and next validation gates

## Status — 25 December 2026

**30/30 automated unittest cases passed.** JavaScript syntax also passed. The tests cover deterministic synthetic color fixtures, frame timestamps, indexing and storage, playable evidence clips, filtering, upload authorization and bounds, cleanup, incompatible embeddings, browser-style WebM without duration metadata, manifest constraints, foreground change ranking and mock Sarvam request contracts.

The six Sarvam provider adapters have mock transport/request contract tests. **These do not establish live endpoint availability, entitlement, successful model responses or multilingual quality.** The real semantic evaluator was invoked but stopped before inference because torch, transformers and model weights were unavailable. No working Sarvam credential was configured; no actual Sarvam call was completed.

## Real-camera footage (offline engineering modes)

Four licensed recordings totaling 71.6 seconds were downloaded, checksummed and manually reviewed. They produced 73 timestamped samples during one-second sampling. The local color-only engine returned the premarked target first for 5/6 positive queries. Both negative probes returned no candidate at the specified engineering threshold. All six top evidence clips decoded with measured duration matching the requested interval. This establishes the media pipeline, not object recognition.

The optional fixed-camera foreground engine was subsequently evaluated on the same previously inspected footage. It returned the expected target first on 5/5 target queries including the earlier cross-camera white-color miss; 3/4 negative probes returned no candidates. It returned one false generic change candidate on industrial footage. The two experiments have different query sets, and the foreground work is a development iteration, not an independent holdout benchmark.

See [results](../backend/evaluation/internet-footage/RESULTS.md), [reproduction commands and manifests](../backend/evaluation/internet-footage/README.md) and [attribution](../backend/evaluation/internet-footage/ATTRIBUTION.md). The public source commit includes the manifests and summarized results; raw videos, output clips, and machine-generated reports remain local. Source paths, checksums and licensing are documented; users can obtain the exact test inputs from the credited source mirrors.

## Next validation gates

1. Install the pretrained model and run blinded object, action and negative queries on consent-cleared recordings.
2. Configure a Sarvam server key securely; verify actual calls for each planned product, including per-language samples and spoken outputs.
3. Measure candidate recall, timestamp/evidence alignment, inference latency and memory on the target device. Distinguish retrieved candidates, model-supported decisions and human-reviewed matches.
4. Test actual browser-camera capture and playback on the target device. The current webcam control creates finite recordings; this does not mean live RTSP or continuous monitoring is implemented.
5. Review privacy, retention and deployment security before network exposure. Do not treat any score as a calibrated confidence or non-retrieval as proof of no event.

This is an engineering milestone, not a validated real-world natural-language video understanding benchmark.
