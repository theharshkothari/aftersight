# AfterSight real-footage evaluation

Four licensed, silent camera recordings are included in the private test bundle but are intentionally excluded from the public repository (see [ATTRIBUTION.md](ATTRIBUTION.md)). To reproduce from the public checkout, download the credited exact excerpts from their source mirrors into `recordings/`; the manifests verify their SHA-256 hashes before indexing. All data remains local. No generated frames or placeholder embeddings are used for this evaluation.

## Reproduce

From the backend directory, after installing requirements and FFmpeg:

```bash
python scripts/evaluate_live.py --manifest evaluation/internet-footage/color-ground-truth.json --output evaluation/internet-footage/color-report.json --evidence-dir evaluation/internet-footage/evidence --local-only --engine color --interval 1 --top-k 5
```

The report measures camera/time ranking, query latency, top-result evidence decoding, duration error and mean absolute RGB difference between the indexed preview and the frame extracted from the evidence clip at the claimed offset. This measures pipeline consistency, not exact identity or semantic understanding. Ground truth includes manually observed event ranges. The color baseline does not understand words such as car, person, truck or bicycle.

## Semantic evaluation (pending)

```bash
python -m pip install -r requirements-semantic.txt
python scripts/evaluate_live.py --manifest evaluation/internet-footage/semantic-ground-truth.json --output evaluation/internet-footage/semantic-report.json --local-only --interval 1
```

The environment in which the baseline was run on 2026-12-25 did not have torch, transformers, model weights or a Sarvam key. The actual semantic invocation failed explicitly before any inference; no semantic results were fabricated. For live multilingual evaluation, use consent-cleared recordings and a manifest with explicit cloud authorization. The provided multilingual manifest intentionally sets cloud_allowed to false. It defines Hindi and Gujarati test queries but does not imply approval to transmit the footage. Set a valid Sarvam API key securely using the terminal or `--prompt-key` only after reviewing authorization.

## Evidence

Locally generated evidence files are named by query order. After running the evaluator, read color-report.json to identify the source, score, timestamp and expected range for each. Candidate 06 is a deliberately documented retrieval miss: machinery was returned for an unfiltered white-color query targeting the white car. These clips are derived excerpts of the licensed videos; retain attribution with any sharing. Do not present them as semantic or live verification outputs.

## Optional fixed-camera foreground retrieval (2026-12-25)

```bash
python scripts/evaluate_live.py --manifest evaluation/internet-footage/foreground-ground-truth.json --output evaluation/internet-footage/foreground-report.json --local-only --engine foreground --interval 1 --top-k 5
```

The new engine uses a temporal median background and scores color only where pixels differ. It is optional; SigLIP 2 remains the default and still requires real dependencies and weights. The foreground engine accepts a single color or `change`, not natural-language object queries. Existing indexes must be rebuilt for the new engine (vectors are deliberately namespaced by model ID). It is designed for fixed cameras with mostly stable backgrounds; camera movement, lighting, on-screen timestamps, persistent foreground and short clips can undermine it. It skips frames with more than 40% changed pixels as ambiguous. The interface uses a low threshold of .002 for color and foreground candidate search; scores are not calibrated.

Same previously inspected footage, not an independent validation set: all five target queries ranked the target first; three of four negative probes returned no candidates. Unscoped white query C06 improved from a missed target to rank 1, parking lot at 15s. Generic change query F10 falsely returned the valve scene at 2s. Changing overlays/noise may create false foreground. No event absence or recognition claims. See the JSON report for details. Full automated regression suite: 30/30 passed.
