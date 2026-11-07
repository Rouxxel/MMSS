# MMSS Demo Scenarios

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md) section 6, [PRD.md](PRD.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md) section 6 |

---

## 1. Primary demo: restricted equipment area

### 1.1 Footage

- About 75 seconds, 1080p, constant 30 fps, H.264 MP4.
- A warehouse-like space (storage room, garage, or lab) with a clearly visible floor area that will be the restricted zone.
- Fixed camera, mounted high, looking down at about 30 to 45 degrees. Good, even lighting.
- One team member, with consent, acting out the scenario. A second person may walk through without entering the zone, to show that ordinary activity creates no incident.
- Transcode to constant frame rate before use: `ffmpeg -i raw.mov -vf fps=30 -c:v libx264 -pix_fmt yuv420p -movflags +faststart warehouse_demo.mp4`.

### 1.2 Script (what happens in the video)

| Video time | Action |
| --- | --- |
| 00:00 to 00:10 | Empty scene. |
| 00:05 to 00:12 | Person B walks across the background, away from the zone. |
| 00:12 | Person A enters the frame. |
| 00:19 | Person A steps into the marked equipment area. |
| 00:19 to 01:02 | Person A stays in the area, moving around within it. |
| 01:02 | Person A leaves the area. |
| 01:10 | Person A leaves the frame. |

### 1.3 Configuration

Stored as the preset `scenarios/warehouse-demo.json`:

```json
{
  "scenario_id": "warehouse-demo",
  "name": "Warehouse: restricted equipment area",
  "description": "Prolonged presence in a restricted equipment area.",
  "zones": [
    {
      "name": "Restricted equipment area",
      "polygon": [[0.52, 0.41], [0.88, 0.40], [0.93, 0.95], [0.49, 0.97]],
      "rules": { "alert_on_entry": false, "dwell_threshold_seconds": 30.0 }
    }
  ]
}
```

The polygon coordinates are placeholders. Set them from the real footage.

### 1.4 Expected outcome

| Video time | Event |
| --- | --- |
| about 00:05 | `track_started` (Person B) |
| about 00:12 | `track_ended` (Person B), `track_started` (Person A, for example #17) |
| 00:19 | `zone_entry` #17 |
| 00:49 | `zone_dwell_threshold_exceeded` #17 (30 s) |
| 01:02 | `zone_exit` #17 (`left_zone`, dwell about 43 s) |
| about 01:10 | `track_ended` #17 |

One incident: "Prolonged presence in Restricted equipment area", priority `medium` under policy P-2, status `awaiting_human_review`, with entry, threshold, and exit evidence frames.

### 1.5 Re-run variations (shows that configuration drives the outcome)

| Variation | Expected |
| --- | --- |
| Threshold 60 s | No incident. Entry and exit events still appear. |
| Threshold 20 s | One incident, priority `high` (43 s is at least 2 x 20 s). |
| `alert_on_entry` on, threshold off | One incident, `restricted_entry`, priority `low`. |

## 2. Supporting scenarios

These match the scenario tests and are useful for development and for a longer walkthrough.

| ID | Footage | Purpose |
| --- | --- | --- |
| S-1 | Person walks through, never near the zone | Negative case: no incident |
| S-2 | Person steps into the zone for about 5 s | Negative case: short stay creates no incident |
| S-5 | Person stands on the zone line | Debounce prevents event spam |
| S-6 | Person passes behind an obstacle while in the zone | Shows uncertainty reporting for tracking gaps |
| S-7 | Clip ends while the person is still in the zone | Shows "actual exit time unknown" |

## 3. Demo walkthrough

| Step | Screen | What to show |
| --- | --- | --- |
| 1 | Overview | Totals and recent activity, with one earlier session already present. |
| 2 | Simulations > New | Create "Warehouse simulation", camera `SIM-CAM-01`, location "Warehouse equipment area". |
| 3 | Workspace | Upload `warehouse_demo.mp4`; metadata appears. Note the "stored locally" message. |
| 4 | Workspace | Pause on a frame and draw the zone (or apply the preset). Set the 30 s threshold. |
| 5 | Workspace | Start analysis. Progress bar moves. |
| 6 | Workspace | Play the video: boxes and anonymous track IDs follow both people. |
| 7 | Workspace | Events appear in the timeline. Click the entry event to seek. |
| 8 | Workspace | Incident appears: "Analyzing", then agent steps complete one by one. |
| 9 | Investigation | Summary, timeline, evidence frames, rules triggered, each agent's findings with provenance labels, uncertainties. |
| 10 | Investigation | Point out the priority disclaimer and the authorization uncertainty. |
| 11 | Investigation | Acknowledge with a note. The decision appears as "Human decision". |
| 12 | Workspace | Re-run with a 60 s threshold: no incident. |

## 4. Three-minute video plan

| Time | Content |
| --- | --- |
| 0:00 to 0:20 | The problem: hours of footage, isolated detections, manual reports. |
| 0:20 to 0:45 | Create a session, upload, draw the zone. |
| 0:45 to 1:15 | Detection and anonymous tracking overlays during playback. |
| 1:15 to 1:45 | Events streaming into the timeline; the incident opening; agents completing in sequence. |
| 1:45 to 2:25 | Investigation view: evidence frames, timeline, findings, uncertainties, provenance labels. |
| 2:25 to 2:45 | Report and human review. Quick re-run with a higher threshold showing no incident. |
| 2:45 to 3:00 | The Frankenstein combination (vision + deterministic rules + agents) and how Kiro specs, steering, and hooks were used. |

## 5. Demo reliability checklist

- [ ] Demo clip processed successfully 10 times in a row on the recording machine.
- [ ] Docker images built in advance; model weights inside the image; no downloads during recording.
- [ ] A backup recording of the demo clip's processing exists in case live processing is slow.
- [ ] Demo runs with `LLM_ENABLED=false` as a fallback; the template text has been reviewed.
- [ ] If the LLM is used, its output for the demo incident has been reviewed for tone and grounding.
- [ ] Browser zoom, window size, and dark theme checked for readable recording.
- [ ] Sample video consent and license recorded in `sample-videos/README.md`.

## 6. Expanded demo (only after the expansion phases pass)

The primary demo in sections 1 to 5 stays the guaranteed one. Expanded scenarios are added only for features that have measured metrics and have run reliably. Each one has a scripted fallback so the video can be recorded even if the real model is weak.

### 6.1 Privacy first

Add 15 seconds to the main demo: play the clip and show that faces and plates are blurred in the overlay, in the evidence frames, and in the report. Show the "Privacy filter on" badge and the redaction counts on the run.

### 6.2 Scenarios

| ID | What to show | Footage | Fallback | Expected |
| --- | --- | --- | --- | --- |
| D-2 | Animal in a zone | Licensed clip or a team pet, with consent of the owner | Scripted detections | `animal_presence` incident, priority Low |
| D-3 | Hazard label on a drum or box | Print a hazard pictogram and stick it on a box or drum in a space the team controls | Scripted detections | `hazard_label` incident with "attached to: drum" (or box), priority Medium for radioactive or biohazard |
| D-4 | Smoke-like region | Licensed clip. Do not make smoke or fire for the demo. | Scripted detections | `fire_or_smoke` incident, priority Medium or High depending on the verdict |
| D-5 | Weapon-like object candidate | An obviously inert prop (foam, toy, or a harmless tool) held by a consenting team member in a private, controlled space | Scripted detections | `weapon_candidate` incident. Show the verification card with alternatives. Show the alert. Show the operator acknowledging it. |
| D-6 | Live camera | A team-owned camera, a phone streaming RTSP, or the local RTSP simulator | Local RTSP simulator looping the main demo clip | Live view with blurred frames, events and an alert in real time, then stop |

Rules for D-5: never film in a public place, never use anything that could alarm bystanders, and tell everyone present what is being recorded. Say in the video that the output is a candidate and that a person decides.

### 6.3 Expanded walkthrough (after step 12 of section 3)

| Step | Screen | What to show |
| --- | --- | --- |
| 13 | Workspace | Switch the class legend on: people, animals, hazards, candidates. Each class has a label and a color. |
| 14 | Alerts banner | An alert appears. Read it aloud: "Review recommended... Automated check: inconclusive." |
| 15 | Investigation | Verification card: second-opinion result, optional model description, alternative explanations. |
| 16 | Investigation | Acknowledge the alert and the incident. Show both as Human decision. |
| 17 | Sources | Add a camera (or the simulator), show the authorization checkbox, run the connection test, show the blurred preview. |
| 18 | Live workspace | Start the live run. Show frames per second, source health, and a live event. Stop the run. |

### 6.4 Extra checklist for the expanded demo

- [ ] Every class shown has measured metrics in the README, or is clearly marked as scripted.
- [ ] The vision-language model is off, or a local model is used, and the video says which.
- [ ] No unblurred face or plate appears anywhere in the recording (check frame by frame in the editor).
- [ ] The camera used in the live scene belongs to the team and everyone visible has agreed.
- [ ] The script says "possible", "candidate", and "review recommended". It never says "armed", "threat", or "suspect".
