# Model licenses

Every model weight used by MMSS, where it comes from and under which license. Weights are
downloaded at image build time by `scripts/download_weights.py` and verified by SHA-256.
Weights are not committed to the repository.

| Model | Used for | File | SHA-256 | License | Source |
| --- | --- | --- | --- | --- | --- |
| YuNet (`face_detection_yunet_2023mar`) | Finding faces so they can be pixelated. Never stored as detections. | `yunet.onnx` | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | MIT | OpenCV model zoo, `models/face_detection_yunet` |
| RF-DETR Nano (COCO) | `general` detector: people, animals, vehicles, and knife and baseball bat as low-trust candidates | `rf-detr-nano.pth` | `d8d6b9ee57d4d0ed2b1f305163624712a0532cb7bce0c747317984fc5457440d` | Apache-2.0 | Roboflow `rfdetr` package 1.12.0 |
| RF-DETR Small (COCO) | Optional second opinion on candidate crops (`VERIFY_MODEL`). **Not in the Docker image**: when the file is absent the verifier uses the Nano weights. Fetched by the `rfdetr` package into `~/.roboflow/models` when `RFDETRSmall()` is first built, then copied to `backend/models/`. | `rf-detr-small.pth` | `d81979a9213a2109345158ce9232668df4c1ae52e9b8db3f2ec0a8cbad959b33` (hash of the local development copy; `download_weights.py` does not verify or fetch it yet) | Apache-2.0 (core RF-DETR model; not one of the PML 1.0 "plus" models) | Roboflow `rfdetr` package 1.12.0 |

## Notes

- The RF-DETR documentation states that the core models (Nano through Large) and all code are
  released under Apache-2.0. The XLarge and 2XLarge models ship in `rfdetr[plus]` under PML 1.0
  and must not be used. Do not install `rfdetr[plus]`.
- The COCO-trained weights were trained on the COCO dataset, whose images carry various Flickr
  licenses. This is standard practice for pretrained detectors.
- `ultralytics` (AGPL-3.0) is not a dependency. See OD-1 in `documentation/technical/TECH_STACK.md`.
- **Specialist models (weapons, hazards, signs, plates) do not exist yet.** Their adapters are in the
  detector bank and report "weights not installed". No dataset has been audited, and no model has been
  trained or published. When that work happens, record each model and every dataset license here first
  (see the `mmss-specialist-detection` skill). Until then no class from these models is claimed.
- **YuNet** is the only face model. It is used to find where to pixelate and its output is never stored.
- **Vision-language model for verification:** none is bundled. When `VLM_ENABLED=true` the operator
  chooses an OpenAI-compatible endpoint and model, and that model's own license and terms apply.
- **Text model for narratives:** none is bundled. The same applies to `LLM_ENABLED=true`.
- **Python and system dependencies:** see `requirements.txt`; `psycopg` is LGPL-3.0 (used unmodified as a
  library). The other direct dependencies are permissively licensed according to their package pages;
  the licenses of transitive dependencies were not audited one by one. `ultralytics`, `insightface`,
  `face_recognition`, `dlib`, `mediapipe` and `deepface` are not installed (checked in Phase 8 against the
  104 installed packages), and only the core `rfdetr` 1.12.0 is installed, not the `plus` extra.
