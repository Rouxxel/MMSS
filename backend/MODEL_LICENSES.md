# Model licenses

Every model weight used by MMSS, where it comes from and under which license. Weights are
downloaded at image build time by `scripts/download_weights.py` and verified by SHA-256.
Weights are not committed to the repository.

| Model | Used for | File | SHA-256 | License | Source |
| --- | --- | --- | --- | --- | --- |
| YuNet (`face_detection_yunet_2023mar`) | Finding faces so they can be pixelated. Never stored as detections. | `yunet.onnx` | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | MIT | OpenCV model zoo, `models/face_detection_yunet` |
| RF-DETR Nano (COCO) | `general` detector: people, animals, vehicles, and knife and baseball bat as low-trust candidates | `rf-detr-nano.pth` | `d8d6b9ee57d4d0ed2b1f305163624712a0532cb7bce0c747317984fc5457440d` | Apache-2.0 | Roboflow `rfdetr` package 1.12.0 |

## Notes

- The RF-DETR documentation states that the core models (Nano through Large) and all code are
  released under Apache-2.0. The XLarge and 2XLarge models ship in `rfdetr[plus]` under PML 1.0
  and must not be used. Do not install `rfdetr[plus]`.
- The COCO-trained weights were trained on the COCO dataset, whose images carry various Flickr
  licenses. This is standard practice for pretrained detectors.
- `ultralytics` (AGPL-3.0) is not a dependency. See OD-1 in `documentation/technical/TECH_STACK.md`.
- Specialist models (weapons, hazards, signs) are added in later phases. Record each one here
  with its dataset licenses (see the `mmss-specialist-detection` skill).
