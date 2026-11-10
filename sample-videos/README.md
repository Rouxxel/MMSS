# Sample videos

Videos used to test and demonstrate MMSS. **No video is committed to this repository.** Each entry
records where a clip comes from, under which license it may be used, and who agreed to be in it
(rules: `documentation/quality/SAFETY_AND_PRIVACY.md` section 6).

## Rules

- Use footage the team recorded with the informed consent of everyone visible, in a place the team
  is allowed to film, or footage whose license explicitly allows this use.
- Do not use footage of real security incidents, minors, or people who did not consent.
- Prefer simulated scenarios (team members acting out the scenario) over real surveillance footage.
- Do not commit a video unless its license allows redistribution. Otherwise give download instructions here.
- A clip is not ready for the demo until its row below has a source, a license, and a consent note.

## Clips

| File | Used for | Source | License | Consent | Ready for the demo |
| --- | --- | --- | --- | --- | --- |
| `people-walking.mp4` (1920x1080, 25 fps, 13.6 s, SHA-256 `822671fb20ed13ef9ead91d1f3678863b5aa078dd3b2ed45953fda39a61c979d`) | Development tests only: crowd scenario, the 10-run determinism check, performance numbers, the `slow` real-footage tests (`MMSS_TEST_CLIP`) | **Not recorded.** It was downloaded during development and its origin was not written down. | **To confirm** | A top-down crowd of members of the public. **No consent on record.** | **No.** Confirm source and license, or replace it with a clip the team recorded, before it appears in the demo or the Devpost video. |
| `demo.mp4` (planned) | The warehouse demo of `documentation/product/DEMO_SCENARIOS.md` | Recorded by the team | Team-owned | Everyone visible agrees, written down here | Not recorded yet |

Open item for the team: fill in the first row, or retire that clip.

## Using a clip

- Upload: any `.mp4` (H.264) up to 500 MB and 10 minutes.
- Real-footage tests: `MMSS_TEST_CLIP=path/to/people-walking.mp4 python -m pytest -m slow tests/integration/test_phase8_real_footage.py`.
  The golden values belong to the clip with the SHA-256 above; any other clip skips the comparison.
- Live simulator: `RTSP_SIM_CLIP_DIR=./sample-videos RTSP_SIM_CLIP=demo.mp4 docker compose --profile rtsp-sim up -d rtsp-sim rtsp-sim-feed`.
- Keep clips out of git: `*.mp4` is ignored under this folder by the repository `.gitignore`.
