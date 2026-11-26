# Model card: [MODEL NAME AND VERSION]

> TEMPLATE. Copy to `[model-name].md` and replace every bracketed placeholder. No model has been trained yet. Do not publish a card with placeholders or invented numbers. See DETECTION_PIPELINE.md section 3.2 step 7.

## Summary

| Field | Value |
| --- | --- |
| Intended class group (adapter) | [weapons / hazards / signs / plates] |
| Registry classes | [class_name values, from backend/src/models/registry.py] |
| Base model | [for example RF-DETR Small, with version and license] |
| Weights file | [file name] |
| Weights SHA-256 | [64 hex characters] |
| Download URL | [URL used by backend/scripts/download_weights.py] |
| Input size | [pixels] |
| Date trained | [YYYY-MM-DD] |
| Code version | [git commit of the training script] |
| Training hardware | [GPU] |

## Intended use

[Candidates only. Output is a candidate about an object with a confidence, never a finding about a person. A human reviews every alert.]

## Training data

| Dataset | Link | License | Classes used | Images used | Derived weights may be redistributed |
| --- | --- | --- | --- | --- | --- |
| [name] | [link] | [license and version] | [classes] | [count] | [yes] |

Class mapping from dataset names to registry names: [table or link]. Split method (by source, not random): [description]. Hard negatives used: [list].

## Metrics

Measured on images never seen in training. Produced by `ml/eval/evaluate_detector.py`.

| Class | Confidence threshold | Test images | Precision | Recall | CCTV-like split precision | CCTV-like split recall |
| --- | --- | --- | --- | --- | --- | --- |
| [class] | [value] | [count] | [value] | [value] | [value] | [value] |

False alarms per hour on the team's negative clips: [value] over [hours] hours of [description of clips].

## Known failure modes

- [for example: toys, tools, phones or umbrellas read as a candidate]
- [for example: small objects at CCTV distance are missed]

## Limitations

[Include the fixed statement: Automated detection of this object class is unreliable at this distance. The video does not establish what the object is.]

## Decision

[Enable in detector_bank.json / keep unavailable] because [reason tied to the metrics above].