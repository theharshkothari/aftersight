<p align="center">
  <img src="assets/aftersight-banner.svg" alt="AfterSight — Search what your cameras saw." width="100%">
</p>

<p align="center">
  <strong>Turn hours of surveillance footage into seconds of searchable visual intelligence.</strong>
</p>

<p align="center">
  <img alt="Project status: in development" src="https://img.shields.io/badge/status-in%20development-0e9f8a?style=flat-square">
  <img alt="Language support target: 23" src="https://img.shields.io/badge/languages-23%20planned-167b86?style=flat-square">
  <img alt="Architecture: local-first" src="https://img.shields.io/badge/architecture-local--first-233d52?style=flat-square">
  <img alt="Sarvam Year-End Hackathon 2026" src="https://img.shields.io/badge/Sarvam-Year--End%20Hackathon%202026-136b79?style=flat-square">
</p>

<p align="center">
  <a href="#the-experience">Experience</a> ·
  <a href="#under-the-lens">Architecture</a> ·
  <a href="#six-sarvam-integrations">Sarvam AI</a> ·
  <a href="#one-engine-23-languages">Languages</a> ·
  <a href="#trust-is-a-feature">Privacy</a> ·
  <a href="#build-log">Build log</a>
</p>

---

## Cameras record everything. Finding anything is the hard part.

A camera may capture hours of activity, yet a simple question can turn into a tedious search through a timeline. Scrubbing through recordings isn't an intelligent interface.

**AfterSight is a multilingual video retrieval system designed to let users search authorized CCTV footage the way they search the web.**

Instead of returning a plausible answer without context, AfterSight is designed to return the camera, recording timestamp, relevant clip and the visual evidence supporting its answer.

> **Our principle:** a useful answer must lead back to the original footage. No evidence, no invented certainty.

## The experience

<details open>
<summary><strong>01 — Ask naturally, in your own language</strong></summary>

<br>

| Language | Example query |
| :--- | :--- |
| English | When was a parcel placed on the counter? |
| हिन्दी | लाल बैग काउंटर के पास कब दिखाई दिया? |
| ગુજરાતી | લાલ બેગ છેલ્લે ક્યારે જોવા મળી હતી? |

Speak or type a question. The system will normalize multilingual queries, identify relevant time ranges and camera filters, then search the local video index.

</details>

<details open>
<summary><strong>02 — Retrieve, then verify</strong></summary>

<br>

The search engine will find candidate clips using image–text embeddings. A vision decision model will evaluate the strongest candidates against the question. Ordered frames can help verify simple actions, subject to actual evaluation.

```text
QUERY   "When was a parcel placed on the counter?"

RESULT  AI-confirmed match
        Camera: Counter / CAM-02
        Clip:   10:42:15 — 10:42:25
        Evidence: parcel visible on the counter in selected frames
        [ Play original clip ]   [ Inspect evidence ]
```

*Illustrative result, not a captured recording or measured model output.*

</details>

<details open>
<summary><strong>03 — See the limitations, not just the hits</strong></summary>

<br>

The interface will distinguish an AI-confirmed match, a possible match, no matching event retrieved, and insufficient recording coverage.

If a camera disconnects, or a query extends outside the recordings we actually indexed, AfterSight will disclose that gap. Not finding a match is **not** proof that something never happened.

</details>

## Under the lens

AfterSight is planned as a local-first video RAG system. Original recordings and embeddings remain on the local server; explicitly authorized, selected frames may be sent to Sarvam for visual verification.

```mermaid
flowchart TD
    A["RTSP cameras / webcams / uploads"] --> B["FFmpeg capture and segment"]
    B --> C["Local recording storage"]
    B --> D["Frame sampling + SigLIP 2"]
    D --> E["SQLite + NumPy index"]
    F["Typed or spoken query"] --> G["Saaras / Sarvam Translate"]
    G --> N["English-normalized intent: 105B / Prism"]
    N --> H["Local semantic retrieval"]
    E --> H
    H --> I["Candidate clips and timestamps"]
    I --> J["Clef visual verification"]
    J --> K["Gemma 4 evidence description"]
    K --> L["Grounded answer + original playback"]
    C --> L
    L --> O["Sarvam Translate: localized written answer"]
    O --> M["Bulbul voice response when supported"]
```

### A deliberately lean stack

| Layer | Planned implementation |
| --- | --- |
| Interface | React, TypeScript, Vite, Tailwind CSS |
| API | Python, FastAPI, server-sent events |
| Video pipeline | FFmpeg, OpenCV, timestamped MP4 clips |
| Embeddings | SigLIP 2, local image–text retrieval |
| Index | SQLite metadata + NumPy similarity search |
| Verification | Clef visual decisions + Gemma 4 descriptions |
| Language experience | Sarvam 105B, Saaras, Sarvam Translate, Bulbul |
| Storage | Local files; no dedicated vector database required for the MVP |

The retrieval pipeline will be evaluated against a caption-based baseline. We plan to test on CPU-first hardware and choose sampling rates based on measured throughput.

## Six Sarvam integrations

Sarvam is central to the planned multilingual and evidence verification workflow, not an ornamental voice interface.

| Product | Role | Planned model |
| --- | --- | --- |
| [Saaras](https://docs.sarvam.ai/) | Understand spoken queries | `saaras:v4` |
| [Mayura / Sarvam Translate](https://docs.sarvam.ai/api/api-guides-tutorials/models/sarvam-translate) | Normalize queries to English and localize written responses across all 22 scheduled Indian languages plus English | `sarvam-translate:v1` |
| [Sarvam 105B](https://docs.sarvam.ai/) | Parse intent and time constraints | `sarvam-105b` |
| [Sarvam Prism](https://docs.sarvam.ai/api/token-factory/models/sarvam-prism) | Classify text queries and decide structured retrieval routes | `sarvam-prism` |
| [Token Factory](https://docs.sarvam.ai/api/token-factory) | Visual verification and evidence descriptions | `clef`, `gemma4` |
| [Bulbul](https://docs.sarvam.ai/) | Speak grounded answers in Indian languages | `bulbul:v4-flash` |

Each of these six integrations is planned and will be validated with real API calls during development. Token Factory also provides the visual models independently of the 105B and Prism calls. Not every query requires every model. These are the intended hackathon integrations, not an assertion that the six products have already been used.

## One engine, 23 languages

> **23 voice-input and text-interaction languages · 11 spoken-response languages** — implementation targets, not verified features.

| Capability | Target coverage | Sarvam product |
| --- | ---: | --- |
| Spoken search query | 23 languages | [Saaras v4](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/specify-language-codes) |
| Typed search query and written answer | 23 languages | [Sarvam Translate](https://docs.sarvam.ai/api/api-guides-tutorials/models/sarvam-translate) |
| Full spoken interaction | 11 languages | [Bulbul v4 Flash / v3](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/how-to/set-the-language) |

**Voice input + localized text + spoken answer (11):** English, Hindi, Gujarati, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi and Odia.

**Voice input + localized text (12 additional):** Assamese, Urdu, Nepali, Konkani, Kashmiri, Sindhi, Sanskrit, Santali, Manipuri, Bodo, Maithili and Dogri.

A shared pipeline normalizes queries to English before search, avoiding the need to train a separate retrieval model for every language. Once the answer has been grounded in the footage, Sarvam Translate renders the textual response in the requested language. Bulbul speaks that answer where the target language is supported. For the 12 additional languages, the localized written answer is the default instead of unsupported speech synthesis. Camera identifiers and timestamps remain unchanged across translation.

The language counts reflect the official documented model capabilities. AfterSight will test representative voice and typed queries in each language and record integration results before claiming support. API availability and actual translation, transcription and retrieval quality remain to be validated.

## Trust is a feature

AfterSight is designed for authorized footage and consent-based recording. Our intended security boundaries are explicit:

- **Local-first:** raw footage stays on the local server by default.
- **Evidence transparency:** answers reference the actual recording, not generated timestamps.
- **Cloud consent:** selective frame verification is opt-in; API calls and frame counts are logged.
- **Private by default:** no facial recognition, identity tracking or public live-camera access.
- **Secure ingestion:** restrict camera URLs, validate uploads, isolate media processing and keep API credentials server-side.

These safeguards are design goals; they will be verified during implementation, not represented as completed security guarantees.

## Proof, not promises

We will evaluate retrieval, not just demo a few handpicked successes.

| Evaluation | Target |
| --- | --- |
| Concurrent sources | 2 cameras |
| Labeled evaluation queries | 50 |
| Demo languages | English, Hindi, Gujarati |
| Language coverage | 23 voice-input and text languages; 11 spoken-output languages (pending tests) |
| Retrieval Recall@5 | 85% on the controlled test set |
| Local search latency | Under 3 seconds |
| Verified answer latency | Under 10 seconds |

**All figures are targets, not measured results.** Evaluation will include negative queries, visual distractors, time filters, recording gaps and difficult action queries. Results will be published here after testing.

## Concept trailer

[**Watch the 36-second AfterSight concept trailer →**](assets/AfterSight-Concept-Trailer.mp4)

An animated product preview showing a Gujarati voice query, time-linked CCTV search results and the planned language coverage. The camera imagery and search interface are illustrative, not a recording of a functioning prototype.

## The live demonstration

A camera records an unseen event. A user asks about it in Gujarati. AfterSight retrieves the matching clip, highlights the time and responds with grounded speech. A second, negative query demonstrates how the system handles missing or inconclusive evidence.

We will publish the working demo and setup instructions after the corresponding implementation has been tested.

## Build log

**Status: In development · Sarvam Year-End Hackathon 2026**

- [x] Public repository and product identity established
- [x] Architecture and evaluation plan defined
- [x] Concept trailer published
- [ ] Video ingestion and local search
- [ ] Multi-camera live monitoring and playback
- [ ] Visual evidence verification and coverage-aware answers
- [ ] Multilingual voice interaction (23 input/text languages, 11 spoken-response languages)
- [ ] Per-language test matrix and integration verification
- [ ] Benchmarks, setup instructions and live demo

## Project credits

Third-party libraries, models and any reused code will be credited as required by their respective licenses when incorporated.

Built by [Harsh Kothari](https://github.com/theharshkothari) for the [Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon).

---

<p align="center">
  <img src="assets/aftersight-mark.svg" alt="AfterSight optical lens logo" width="54">
  <br>
  <strong>Every frame has a story. Find the one that matters.</strong>
</p>

