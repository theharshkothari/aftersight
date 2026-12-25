# Third-party notices

Copyright 2026 Harsh Kothari. AfterSight's original software source is licensed under [Apache-2.0](LICENSE). Third-party software, models and recording assets retain their own terms. The project branding and concept trailer are not part of the software license grant; no trademark rights are granted.

## Software and models

The following are external dependencies, not copies of their packages bundled into this repository. The licenses of the installed versions and their transitive dependencies remain applicable. If distributing a packaged executable, wheel bundle, container or model weights, review its complete dependency inventory and supply the relevant notices and license texts.

| Component | Upstream license / notice |
| --- | --- |
| FastAPI | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) |
| Uvicorn | [BSD-3-Clause](https://github.com/encode/uvicorn/blob/main/LICENSE.md) |
| NumPy | [BSD-3-Clause and bundled dependency notices](https://github.com/numpy/numpy/blob/main/LICENSE.txt) |
| Pillow | [Pillow license (MIT-CMU for the tested release)](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| HTTPX | [BSD-3-Clause](https://github.com/encode/httpx/blob/master/LICENSE.md) |
| python-multipart | [Apache-2.0](https://github.com/Kludex/python-multipart/blob/master/LICENSE.txt) |
| PyTorch (optional semantic mode) | [Upstream license and third-party notices](https://github.com/pytorch/pytorch/blob/main/LICENSE) |
| Transformers (optional semantic mode) | [Apache-2.0](https://github.com/huggingface/transformers/blob/main/LICENSE) |
| Safetensors (optional semantic mode) | [Apache-2.0](https://github.com/huggingface/safetensors/blob/main/LICENSE) |
| SentencePiece (optional semantic mode) | [Apache-2.0](https://github.com/google/sentencepiece/blob/master/LICENSE) |
| Google SigLIP 2 (optional model download) | [Apache-2.0, model card](https://huggingface.co/google/siglip2-base-patch16-224) |
| FFmpeg / ffprobe (external executables) | [LGPL or GPL depending on build and enabled components](https://ffmpeg.org/legal.html) |
| SQLite (Python standard-library binding) | [Public domain / upstream notices](https://www.sqlite.org/copyright.html) |

The Sarvam adapters invoke externally hosted services with user-provided credentials and explicit processing consent. Their availability, usage terms, and data policies are governed by the provider; the adapters do not distribute Sarvam's services or model weights. See [Sarvam documentation](https://docs.sarvam.ai/). The implementations are not an indication of a partnership or verified service availability.

## Recording credits

Third-party evaluation recordings and derived evidence clips are not bundled in this public source commit. For provenance, license links, attribution, transformations and checksums of the exact local test inputs, see [the recording attribution file](backend/evaluation/internet-footage/ATTRIBUTION.md). These licenses do not transfer to the original AfterSight application code.

- Sounds of Changes — Motorway A40, CC BY 3.0.
- Intel Corporation — person-bicycle-car-detection, CC BY 4.0.
- TetraBOT — InspecSafe-V1, CC BY 4.0.

Appropriate notices must accompany any redistributed third-party materials. Any newly incorporated, adapted or vendored third-party code must be reviewed and credited according to its own license.
