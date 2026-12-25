# AfterSight backend — local development preview

This is a local-development Python video-retrieval engine using separately installed libraries and an optional pretrained model. **The public source preview is not a hosted deployment. Live semantic and Sarvam verification remain pending.**

## Prerequisites

Python 3.11 or 3.12, FFmpeg and ffprobe installed and on PATH. Verify:

```sh
python --version
ffmpeg -version
ffprobe -version
```

## Option A: offline engineering baseline

This is a real pixel-color feature extractor, limited to single-color queries. It is intentionally not described as object/action recognition.

On Windows PowerShell, from the project root:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:AFTERSIGHT_ENGINE="color"
python scripts/make_fixtures.py --output examples
python -m uvicorn aftersight.api:make_app --factory --host 127.0.0.1 --port 8000
```

On Linux/macOS:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export AFTERSIGHT_ENGINE=color
python scripts/make_fixtures.py --output examples
python -m uvicorn aftersight.api:make_app --factory --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Upload the three generated examples with camera labels `Entrance`, `Reception`, and `Corridor`, confirm input authorization, and search a supported color:

| File | 0–3 s | 3–6 s |
| --- | --- | --- |
| entrance.mp4 | red | blue |
| reception.mp4 | green | yellow |
| corridor.mp4 | black | white |

Each result is a ranked **candidate**, not definitive event confirmation. The preview can generate and play an actual segment from its source recording.

## Option B: real semantic retrieval

For actual object/scene text queries, install the semantic dependencies in the same environment. The first inference downloads the model weights from Hugging Face; subsequent inference uses local weights. A CPU-only laptop can try this, but throughput and RAM use need measuring. We have not tested this mode in the current executor because it lacks PyTorch, Transformers and cached weights.

```sh
python -m pip install -r requirements-semantic.txt
```

Windows:
```powershell
$env:AFTERSIGHT_ENGINE="siglip2"
$env:AFTERSIGHT_DATA="./data-semantic"
python -m uvicorn aftersight.api:make_app --factory --host 127.0.0.1 --port 8000
```

Linux/macOS:
```sh
export AFTERSIGHT_ENGINE=siglip2
export AFTERSIGHT_DATA=./data-semantic
python -m uvicorn aftersight.api:make_app --factory --host 127.0.0.1 --port 8000
```

The index filters by the embedding model identifier and dimensions, so do not expect color-baseline recordings to be searchable in semantic mode. Reindex footage for each model. The default model is `google/siglip2-base-patch16-224` ([model card](https://huggingface.co/google/siglip2-base-patch16-224), Apache 2.0).

## Sarvam integrations

Set `SARVAM_API_KEY` as a **server-side environment variable** using a secure method. Never put a real key into `.env.example`, Git, frontend JavaScript, screenshots, or a shared file.

All six planned products have adapters:

| Product | Request | Mode |
| --- | --- | --- |
| Saaras v4 | `POST /speech-to-text` | Microphone transcription |
| Sarvam Translate | `POST /translate` | English normalization and localized evidence description |
| Sarvam Prism | `POST /v2/systemone` | Text-only visual query classification |
| Sarvam 105B | `POST /v2/chat/completions` | Search phrase normalization |
| Token Factory | `POST /v2/systemone` and `POST /v2/chat/completions` | Clef decision model and Gemma 4 evidence description |
| Bulbul v3 | `POST /text-to-speech` | Spoken response with documented shared speaker |

Bulbul v3 is the initial adapter choice; v4 Flash can be added after language-specific persona validation. The 23 language codes and 11 speech-output codes are configured from the documented model capability lists, but live quality remains unverified.

Official references: [Saaras](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api), [Translate](https://docs.sarvam.ai/api/api-guides-tutorials/models/sarvam-translate), [Decisions](https://docs.sarvam.ai/api/token-factory/decisions-api), [Clef](https://docs.sarvam.ai/api/token-factory/models/clef), [Gemma 4](https://docs.sarvam.ai/api/token-factory/models/gemma-4-31b), [Chat API](https://docs.sarvam.ai/api/token-factory/chat-completions), [TTS](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api).

The UI asks separately for permission to send query/microphone content and selected candidate frames. The whole video remains local. Verification sends at most three neighboring sampled JPEG frames per candidate and at most three candidate groups per request. The Clef decision cutoff is an unvalidated heuristic. The server provides timestamps independently from the model. Use the original clip to verify the result. **No real Sarvam request was sent during local testing.**

## API overview

Local Swagger documentation: `http://127.0.0.1:8000/docs`.

- POST `/api/recordings`: multipart file, camera label, authorization checkbox; extracts and indexes actual frames.
- GET `/api/recordings`: indexed recording catalog.
- POST `/api/search`: query, optional camera, recording ID and time window in milliseconds, top K, optional minimum similarity. Returns evidence candidates and clip URLs.
- GET `/api/frames/{id}`: actual sampled JPEG.
- GET `/api/recordings/{id}/clip?start_ms=0&end_ms=3000`: bounded locally rendered MP4.
- POST `/api/verify`: selected frame IDs and explicit cloud consent.
- POST `/api/transcribe`: multipart audio, language code and cloud consent.
- POST `/api/speak`: text, language code and cloud consent.
- DELETE `/api/recordings/{id}`: remove original, sampled data, index and cached clips.

Example search in color mode:

```json
{"query":"red","camera":"Entrance","top_k":5,"min_score":0.35}
```

## Camera path

The local UI includes a **15-second browser camera recording** using MediaRecorder. The recording is uploaded through the same ingestion engine, not a separate pipeline. The browser must ask for camera access; the app also requires authorization. This is a captured clip, **not** continuous live camera/RTSP monitoring. Live retrieval, physical webcam testing and distributed camera followers are future work.

## Tests

```sh
python -m unittest discover -s tests -v
node --check aftersight/static/app.js
```

Optional real browser check (install Playwright and Chromium on your development machine). Start the backend in color mode on port 8877 using an empty temporary data directory, then run:

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/check_browser.py
```

The browser check uses its synthetic webcam device, not a physical camera. It requires Chrome/Chromium support for capture and H.264 playback. The provided local executor lacked the Chromium binary, so browser automation was blocked at launch.

## Security and operational limits

- Bind only to localhost. The prototype contains no authentication or multi-user access control and is not suitable for public network exposure.
- Input limit: 250 MiB / 10 minutes / up to 4K resolution; local recording limit: 50. FFmpeg work is bounded by a timeout; only local MP4, MOV, WebM, MKV demuxing is accepted, no playlists or network URLs.
- Use authorized footage and current patched FFmpeg. A local file decoder is **not** a hardened sandbox; do not feed untrusted media. Deployment requires a sandbox, authentication, storage limits, and a security review.
- No face recognition, identity tracking, automated security judgments or live surveillance alerts.
- Coarse sampled frames can miss brief actions or small objects. Actual timestamps are sampled from decoded PTS, relative to the first video frame. File playback time accuracy needs checking on variable-frame-rate real recordings.
- A successful color-baseline test is not a measure of natural-language object-retrieval accuracy.

## Run the real-footage evaluation (no fallback, no mocked APIs)

1. Record your own short controlled clips or obtain explicitly licensed footage. Use only recordings you have permission to process, and separately authorize cloud frame verification. The MEVA project publishes CC BY 4.0 research data, subject to attribution and any applicable privacy obligations: https://mevadata.org/. Avoid using random surveillance clips involving nonconsenting people.
2. Copy `scripts/ground-truth-template.json` to a private manifest, update file paths and camera labels, and replace the illustrative timestamps and queries with independently labeled ground truth. Mark `authorized` and `cloud_allowed` true only when accurate. Do not publish this manifest if it contains private recordings or queries.
3. Install semantic model dependencies from your own Internet-enabled development machine: `python -m pip install -r requirements-semantic.txt`. The model downloads on first indexing. The executor here does not have these dependencies or weights.
4. For a small live Sarvam smoke test, run:

```sh
python scripts/evaluate_live.py --manifest path/to/your-manifest.json --allow-cloud --prompt-key --limit 1 --output real-evaluation.json
```

The key prompt is hidden and the key is kept in the current process environment only. If already configured, omit `--prompt-key`. The script uses real SigLIP embeddings and live Sarvam API endpoints, refuses synthetic fallback, and stops if dependencies, permissions or credentials are missing. `--allow-cloud` authorizes actual service calls and may consume credits. Add `--check-speech` to verify Bulbul response bytes for supported languages. For local English-only semantic retrieval without any Sarvam calls, use `--local-only` instead of `--allow-cloud`. The script stores a local report with retrieval recall, camera/time matches, candidate and verification latency, and explicitly labeled negative-query results. Human review of the original footage, model descriptions and audio is still necessary.

Actual camera testing is pending; the ingestion code now also supports non-seekable MediaRecorder-style WebM recordings without header duration metadata, by performing a bounded video packet timestamp scan.

### Internet-footage evaluation

See [the real-footage evaluation](evaluation/internet-footage/README.md) for separate color and semantic manifests, source licensing, and reproducibility instructions. The private local bundle contains four licensed videos (not automatically tracked in Git). The semantic evaluation remains pending until the real model and its dependencies are installed.

For an optional low-resource fixed-camera mode, set `AFTERSIGHT_ENGINE=foreground` and use a fresh data directory, then index recordings. This ranks changed pixels by color or searches `change`; it does not understand objects, actions, or intent. It is not a substitute for semantic retrieval. See the internet-footage evaluation for limitations and reproducible results.
