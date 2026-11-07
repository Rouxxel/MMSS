# MMSS - Multi Model Security System

## An Agentic Video Intelligence and Incident Investigation Platform

**Hackathon:** Kiroween 2026\
**Category:** Frankenstein\
**Working name:** MMSS\
**Tagline:** From seeing objects to understanding situations.\
**Project type:** Computer Vision · Multi-Agent AI · Video Simulation ·
Situational Awareness

------------------------------------------------------------------------

## 1. Project overview

MMSS is an AI-powered video intelligence platform that
transforms ordinary prerecorded video into structured observations,
contextual alerts, and explainable incident reports.

The system combines a computer vision pipeline with a team of
specialized AI agents. Computer vision models detect and track objects
in video, while event-processing logic converts detections into
meaningful events. Specialized agents then analyze those events, reason
about sequences of activity, assess whether a situation requires
attention, and assemble an evidence-backed incident report for a human
operator.

**MMSS will initially operate as a video-based simulator.** A
user uploads a video file through the application, configures a
simulated camera and security environment, and starts an analysis
session. The platform processes the video, displays detections and
events, and shows the agents' investigation workflow.

The first version does not require a connection to physical CCTV
cameras, RTSP streams, or an installed camera network. This keeps the
project achievable within the hackathon period while preserving an
architecture that could support live camera integrations in a future
version.

The goal is not to determine a person's intentions or make autonomous
security decisions. The goal is to identify observable events, connect
relevant evidence, explain uncertainty, and help a human operator decide
what deserves review.

### The central idea

Traditional video analytics often answers:

-   What objects are visible?
-   Where are they?
-   How many people are present?

MMSS aims to answer a more contextual set of questions:

-   What happened over time?
-   Which events are related?
-   Did a sequence of events meet a predefined safety condition?
-   Why was an alert generated?
-   What video evidence supports the alert?
-   What should a human operator review?

The central innovation is the combination of **video-based computer
vision, temporal event reasoning, and collaborative AI agents**.

------------------------------------------------------------------------

## 2. Problem statement

Traditional surveillance systems can generate large quantities of
footage and basic detection events. Human operators may still need to
watch recordings, correlate events across time, locate relevant footage,
and manually prepare incident reports.

Basic object detection alone does not explain the context of a
situation. A person entering a restricted area may be authorized,
accidental, or potentially unsafe. The meaning of an observation depends
on its context, the sequence of events, the configured site rules, and
the available evidence.

MMSS aims to reduce the manual effort involved in reviewing
video by turning detections into structured events and using specialized
agents to investigate relevant sequences.

### Intended environments

The concept could eventually support:

-   University campuses.
-   Warehouses and industrial facilities.
-   Construction sites.
-   Commercial buildings.
-   Event venues.
-   Public infrastructure.

The hackathon demonstration will use simulated environments and
prerecorded sample footage.

------------------------------------------------------------------------

## 3. Product experience: the video simulator

The simulator is the main user-facing entry point and the foundation of
the hackathon MVP.

A user should be able to upload a video, configure the analysis
scenario, run the pipeline, and inspect the results in one application.

### 3.1 User workflow

1.  The user opens the MMSS dashboard.
2.  The user creates a new simulation session.
3.  The user uploads a supported video file.
4.  The user enters basic metadata, such as a simulated camera name and
    location.
5.  The user configures a restricted area or selects a predefined
    scenario.
6.  The user starts video analysis.
7.  The video player displays the footage with detection boxes and
    tracking identifiers.
8.  The vision pipeline emits structured events with timestamps.
9.  The event-processing layer groups related observations into
    candidate incidents.
10. Specialized agents analyze the relevant event sequences.
11. The system displays alerts, agent findings, and supporting video
    evidence.
12. The Incident Investigator generates a structured incident report.
13. A human operator reviews, acknowledges, dismisses, or annotates the
    incident.

### 3.2 Simulator capabilities

The MVP simulator should support:

-   Video upload using a common format such as MP4.
-   Video metadata and simulated camera configuration.
-   Video playback with play, pause, and seek controls.
-   Frame-by-frame or sampled-frame analysis.
-   Detection overlays for supported object classes.
-   Anonymous object tracking within a video.
-   Configurable restricted zones, where feasible.
-   A chronological event feed.
-   A simulation progress indicator.
-   Incident and evidence review.
-   Repeatable runs using the same input video and configuration.

### 3.3 Simulation versus real-time operation

The initial system analyzes uploaded video. It may process the video
faster or slower than real time depending on hardware and
implementation.

The interface can present events using their original video timestamps.
It should not imply that the system is monitoring a live physical
camera.

A future version could add RTSP or WebRTC camera sources behind the same
video-ingestion interface. This is an extension, not an MVP requirement.

------------------------------------------------------------------------

## 4. Core system capabilities

### 4.1 Video ingestion and processing

-   Accept uploaded video files.
-   Validate file type, size, and basic metadata.
-   Extract frames using OpenCV.
-   Preserve the relationship between processed frames and original
    video timestamps.
-   Allow configurable frame sampling to control processing cost.
-   Handle unsupported or corrupted files gracefully.

### 4.2 Object detection

Detect supported visual categories, depending on the selected model:

-   People.
-   Vehicles.
-   Animals.
-   Common objects.

The MVP should prioritize reliable person detection and a small number
of useful object classes rather than attempting to recognize every
possible threat.

### 4.3 Anonymous object tracking

-   Assign temporary tracking identifiers within a video.
-   Maintain track information across nearby frames.
-   Estimate movement direction where feasible.
-   Calculate approximate time spent in a configured region.
-   Count people within defined areas.

Tracking identifiers are technical labels, not identities. The MVP must
not perform facial recognition or identify individuals.

### 4.4 Restricted-area monitoring

-   Let users define a polygonal region on a video frame, if feasible.
-   Detect when a tracked person enters or exits that region.
-   Record the event timestamp and tracking identifier.
-   Support configurable rules such as restricted-area entry or
    prolonged presence.

### 4.5 Temporal event analysis

Analyze sequences of structured events rather than treating every frame
as an independent decision.

Example:

-   A person appears in the video.
-   The person enters a configured restricted zone.
-   The same anonymous track remains in the zone for longer than a
    configured threshold.
-   The system creates a candidate incident for review.

These are observable conditions. They do not establish malicious intent.

### 4.6 Incident investigation

-   Group related events into an incident.
-   Retrieve relevant timestamps and supporting frames.
-   Summarize the sequence of observed events.
-   Explain which configured rules were triggered.
-   Distinguish model observations from agent-generated interpretations.
-   Record uncertainty and missing evidence.
-   Generate a structured report for human review.

### 4.7 Monitoring dashboard

The dashboard should provide:

-   Video upload and simulation controls.
-   Video player with detection overlays.
-   Processing status and progress.
-   Detection and tracking information.
-   Chronological event timeline.
-   Incident list with review priority.
-   Incident detail and evidence viewer.
-   Agent findings and reasoning summaries.
-   Report generation and export, if time permits.

------------------------------------------------------------------------

## 5. Multi-agent architecture

MMSS uses specialized runtime agents coordinated by an
orchestrator.

The agents should have distinct responsibilities, clearly defined inputs
and outputs, and access only to the information they need.

**Important architectural principle:** Computer vision models and
deterministic event rules should do the continuous, frame-level work.
LLM-based agents should analyze selected structured events and evidence.
Do not send every video frame to an LLM.

### Agent 1 --- Vision Analysis Agent

**Purpose:** Interpret the structured output of the computer vision
pipeline.

Responsibilities:

-   Consume object detections and tracking information.
-   Review observations from selected frames.
-   Normalize visual observations into structured events.
-   Identify missing or inconsistent data.
-   Provide concise observations to downstream components.

Possible technologies:

-   YOLO-family object detection model.
-   OpenCV.
-   ByteTrack or another multi-object tracker.
-   Python event-processing modules.

The detection pipeline should remain usable without an LLM.

### Agent 2 --- Behavior Analysis Agent

**Purpose:** Analyze sequences of events over time.

Responsibilities:

-   Receive chronological structured events.
-   Identify configured patterns and combinations of observations.
-   Evaluate duration, order, and proximity conditions where supported.
-   Identify potentially unusual sequences for review.
-   Explain which observations contributed to its conclusion.
-   Avoid claiming intent or criminal behavior.

Example:

A tracked person enters a configured restricted area and remains there
longer than the site's configured threshold. The agent identifies this
sequence as requiring review.

### Agent 3 --- Safety and Risk Assessment Agent

**Purpose:** Evaluate candidate incidents against configured safety
policies.

Responsibilities:

-   Combine relevant event and behavior findings.
-   Apply explicit, configurable safety rules.
-   Assign a review priority using documented criteria.
-   Identify conflicting or insufficient evidence.
-   Recommend whether human attention is warranted.
-   Explain the basis of the recommendation.

The agent must not make an autonomous determination that a person is
dangerous. Its output is a review recommendation, not a definitive
judgment.

### Agent 4 --- Incident Investigator Agent

**Purpose:** Reconstruct and document a candidate incident.

Responsibilities:

-   Retrieve relevant events and timestamps.
-   Select supporting video frames.
-   Build a chronological incident timeline.
-   Summarize observed facts.
-   Include agent findings and uncertainty.
-   Explain why the incident was raised for review.
-   Generate a structured incident report.

Example report:

-   **21:43:12** --- Anonymous track #17 detected.
-   **21:44:03** --- Track #17 crossed into the configured restricted
    zone.
-   **21:45:03** --- Track #17 remained in the zone beyond the
    configured threshold.
-   **Review priority:** Human review recommended.
-   **Evidence:** Relevant timestamps and supporting frames.
-   **Explanation:** The configured restricted-zone and duration
    conditions were met.

### Agent 5 --- Orchestrator

The orchestrator is a coordination component, not necessarily an LLM
agent.

Responsibilities:

1.  Receive structured events from the processing pipeline.
2.  Validate event schemas.
3.  Group related events into candidate incidents.
4.  Trigger the relevant specialist agents.
5.  Pass each agent only the required context.
6.  Validate agent outputs.
7.  Combine findings into an incident record.
8.  Prevent duplicate incident creation where feasible.
9.  Store the results.
10. Notify the frontend that new information is available.

A deterministic Python orchestrator is acceptable for the MVP. LangGraph
can be introduced if its state and workflow capabilities provide a real
benefit.

------------------------------------------------------------------------

## 6. Example end-to-end scenario

### Scenario: Prolonged presence in a restricted equipment area

The user uploads a prerecorded warehouse video and configures a polygon
representing a restricted equipment area.

The system processes the video and produces the following sequence:

  Video timestamp   Observation
  ----------------- -------------------------------------------------
  00:12             Person detected; anonymous track #17 created
  00:19             Track #17 enters the configured restricted area
  00:49             Track #17 remains in the restricted area
  01:02             Track #17 exits the area

The event processor evaluates the configured rules. If the duration
condition is met, it creates a candidate incident.

The agents then contribute:

1.  **Vision Analysis Agent:** Confirms the available detections and
    tracking observations.
2.  **Behavior Analysis Agent:** Identifies the sequence of
    restricted-area entry and prolonged presence.
3.  **Safety and Risk Assessment Agent:** Applies the configured policy
    and recommends human review.
4.  **Incident Investigator Agent:** Retrieves relevant frames and
    creates a chronological report.
5.  **Orchestrator:** Stores the incident and updates the dashboard.

The dashboard displays the video, event sequence, incident explanation,
and evidence.

The same video can be processed again with a different zone or duration
threshold to demonstrate how configuration changes the outcome.

------------------------------------------------------------------------

## 7. Technical architecture

### 7.1 Proposed stack

  -----------------------------------------------------------------------
  Layer                   Technology              Purpose
  ----------------------- ----------------------- -----------------------
  Frontend                Next.js + React         Dashboard and simulator

  UI styling              Tailwind CSS or         Interface styling
                          equivalent              

  Video playback          Browser video player    Uploaded video playback

  Backend                 Python + FastAPI        API and application
                                                  logic

  Video processing        OpenCV                  Frame extraction and
                                                  video metadata

  Object detection        YOLO-family model       Object detection

  Tracking                ByteTrack or equivalent Anonymous within-video
                                                  tracking

  Zone geometry           Python geometry         Restricted-zone checks
                          utilities               

  Agent orchestration     Custom Python workflow  Agent coordination
                          or LangGraph            

  LLM                     Configurable model API  Event interpretation
                                                  and report generation

  Database                PostgreSQL              Sessions, events,
                                                  incidents, reports

  File storage            Local storage for MVP   Uploaded videos and
                                                  evidence frames

  Realtime updates        WebSockets or polling   Processing progress and
                                                  new events

  Packaging               Docker Compose          Reproducible local
                                                  deployment
  -----------------------------------------------------------------------

### 7.2 Architecture flow

``` text
                         USER
                          |
                          v
              MMSS FRONTEND
                          |
             Upload video / Configure session
                          |
                          v
                  FASTAPI BACKEND
                          |
                          v
                 VIDEO INGESTION
                          |
                          v
              OPENCV FRAME EXTRACTION
                          |
                          v
              COMPUTER VISION PIPELINE
                 /                \
                v                  v
          Object Detection      Tracking
                \                  /
                 v                v
                 STRUCTURED EVENTS
                          |
                          v
                 EVENT PROCESSOR
                          |
               Candidate incident creation
                          |
                          v
                    ORCHESTRATOR
                          |
          +---------------+----------------+
          |               |                |
          v               v                v
      Vision Agent   Behavior Agent   Safety/Risk Agent
          |               |                |
          +---------------+----------------+
                          |
                          v
               INCIDENT INVESTIGATOR
                          |
             Evidence retrieval and report
                          |
                          v
                  DATABASE / STORAGE
                          |
                          v
                 DASHBOARD UPDATES
                          |
                          v
                  HUMAN OPERATOR
```

### 7.3 Processing strategy

The system should use a staged pipeline:

1.  Validate the uploaded file.
2.  Extract video metadata.
3.  Sample frames at a configurable interval.
4.  Run object detection on selected frames.
5.  Associate detections with tracks.
6.  Evaluate spatial and temporal rules.
7.  Emit structured events.
8.  Create candidate incidents.
9.  Trigger agents only for relevant event sequences.
10. Store findings and evidence.
11. Update the user interface.

Frame sampling should be configurable. Processing every frame is not
necessary for the first MVP and may make the system unnecessarily slow.

------------------------------------------------------------------------

## 8. Data contracts and example schemas

All pipeline components and agents should exchange structured data. This
makes the application easier to test, debug, and extend.

### 8.1 Simulation session

``` json
{
  "session_id": "session-001",
  "name": "Warehouse simulation",
  "video_filename": "warehouse_sample.mp4",
  "camera_id": "SIM-CAM-01",
  "location": "Warehouse equipment area",
  "status": "processing",
  "created_at": "2026-11-10T10:00:00Z"
}
```

### 8.2 Detection

``` json
{
  "detection_id": "det-001",
  "session_id": "session-001",
  "frame_number": 120,
  "video_timestamp_seconds": 4.0,
  "class_name": "person",
  "confidence": 0.94,
  "bounding_box": {
    "x1": 120,
    "y1": 80,
    "x2": 260,
    "y2": 420
  },
  "track_id": 17
}
```

### 8.3 Event

``` json
{
  "event_id": "event-001",
  "session_id": "session-001",
  "camera_id": "SIM-CAM-01",
  "video_timestamp_seconds": 19.0,
  "event_type": "restricted_area_entry",
  "track_id": 17,
  "object_type": "person",
  "zone_id": "zone-equipment",
  "confidence": 0.94,
  "evidence_frame_ids": ["frame-120"]
}
```

### 8.4 Incident

``` json
{
  "incident_id": "incident-001",
  "session_id": "session-001",
  "title": "Prolonged presence in restricted area",
  "review_priority": "medium",
  "status": "awaiting_human_review",
  "event_ids": ["event-001", "event-002"],
  "summary": "An anonymous track entered the configured restricted area and remained there beyond the configured duration threshold.",
  "uncertainties": [
    "The video does not establish whether the person was authorized."
  ],
  "evidence_frame_ids": ["frame-120", "frame-180"]
}
```

These are illustrative contracts. The implementation should define
formal Pydantic models, validation rules, enumerations, and versioning.

### 8.5 Agent output contract

Each agent should return structured output containing:

-   Agent name and version.
-   Input event identifiers.
-   Observations.
-   Findings.
-   Confidence or uncertainty, where meaningful.
-   Evidence references.
-   Recommended next step.
-   Processing status.

Agent-generated interpretations must never be silently presented as
direct visual observations.

------------------------------------------------------------------------

## 9. Frontend design

The interface should look and feel like a professional video
intelligence and incident investigation platform.

### Main navigation

-   Overview.
-   Simulations.
-   Incident Center.
-   Event Timeline.
-   Settings.

### 9.1 Overview dashboard

Display:

-   Total simulation sessions.
-   Videos processed.
-   Events detected.
-   Incidents requiring review.
-   Recent activity.
-   Processing status.

### 9.2 Simulation workspace

This is the most important screen.

Suggested layout:

-   Video upload and session configuration.
-   Main video player.
-   Detection bounding boxes and tracking IDs.
-   Playback controls and analysis progress.
-   Event timeline below or beside the player.
-   Restricted-zone configuration.
-   Start, pause, and reset analysis controls.

### 9.3 Incident center

Display incidents in a filterable list with:

-   Incident title.
-   Review priority.
-   Video timestamp.
-   Simulated camera.
-   Incident status.
-   Short explanation.

### 9.4 Incident investigation view

Display:

-   Incident summary.
-   Chronological timeline.
-   Supporting video frames.
-   Relevant event records.
-   Agent findings.
-   Uncertainties and missing evidence.
-   Human review controls.
-   Generated report.

### 9.5 Visual direction

Use a polished dark monitoring interface with:

-   Clear typography.
-   High-contrast event status indicators.
-   Restrained use of warning colors.
-   Video-first layout.
-   Readable timelines.
-   Consistent spacing.
-   Clear separation between observations, AI interpretations, and human
    decisions.

Avoid excessive decorative animations or a generic chatbot interface.
The application should feel like an operational investigation tool.

------------------------------------------------------------------------

## 10. Scope: MVP versus future development

The most important project constraint is time. The hackathon MVP must
demonstrate the central idea without attempting to build a full
enterprise surveillance platform.

### 10.1 Must-have MVP

-   [ ] Upload a prerecorded video.
-   [ ] Create a simulation session.
-   [ ] Display video metadata and playback.
-   [ ] Extract frames with OpenCV.
-   [ ] Run person detection.
-   [ ] Implement anonymous within-video tracking.
-   [ ] Display detection overlays.
-   [ ] Configure at least one restricted zone, if feasible.
-   [ ] Generate structured events.
-   [ ] Detect a temporal sequence using deterministic rules.
-   [ ] Trigger specialized agent analysis.
-   [ ] Create an incident record.
-   [ ] Retrieve timestamped evidence frames.
-   [ ] Generate an incident report.
-   [ ] Display the results in a dashboard.
-   [ ] Include human review controls.

### 10.2 Stretch goals

-   [ ] Vehicle detection.
-   [ ] Animal detection.
-   [ ] Multiple restricted zones.
-   [ ] Abandoned-object detection.
-   [ ] Multiple predefined simulation scenarios.
-   [ ] Configurable detection thresholds.
-   [ ] Exportable incident reports.
-   [ ] Comparison between multiple simulation runs.
-   [ ] Basic smoke/fire model integration, if reliable.
-   [ ] RTSP ingestion as an optional extension.

### 10.3 Explicitly out of scope for the hackathon MVP

-   Physical CCTV installation.
-   Production-grade RTSP camera management.
-   Cross-camera identity association.
-   Facial recognition or identity matching.
-   Automated determination of malicious intent.
-   Autonomous emergency response.
-   Definitive weapon or threat classification.
-   Enterprise-scale video retention.
-   High-availability distributed infrastructure.

Do not sacrifice a complete, reliable video-to-incident workflow to
implement these features.

------------------------------------------------------------------------

## 11. Safety, privacy, and reliability

MMSS is a decision-support tool. It does not replace trained
security personnel.

### 11.1 Human-in-the-loop operation

-   All consequential alerts require human review.
-   The platform must not automatically accuse or classify a person as
    malicious.
-   A review priority is not a determination of intent.
-   Operators should be able to acknowledge, dismiss, and annotate
    incidents.

### 11.2 Anonymous tracking

-   Use temporary tracking identifiers within the video.
-   Do not identify individuals.
-   Do not implement facial recognition.
-   Do not attempt to associate a person with a real-world identity.

### 11.3 Evidence and explainability

Every incident should provide:

-   Original video timestamp.
-   Relevant detection and event records.
-   Supporting frames.
-   Configured rules that were triggered.
-   Agent findings.
-   Uncertainties and limitations.

### 11.4 Privacy and data handling

-   Process only video the user is authorized to use.
-   Clearly explain where uploaded files are stored.
-   Provide a way to delete simulation sessions and their associated
    files.
-   Avoid retaining video longer than necessary.
-   Do not expose uploaded footage publicly.
-   Use synthetic, licensed, or appropriately authorized sample videos
    for the demonstration.

### 11.5 Reliability

-   Validate model confidence thresholds.
-   Handle missing detections and tracking interruptions.
-   Avoid treating an LLM response as ground truth.
-   Validate all agent outputs against schemas.
-   Keep deterministic rules separate from probabilistic
    interpretations.
-   Record processing errors and incomplete investigations.

------------------------------------------------------------------------

## 12. Kiro development strategy

Kiro should be an integral part of the development process, not merely
an autocomplete tool.

The project should demonstrate how spec-driven development, steering,
custom agents, hooks, and other Kiro capabilities help coordinate a
multi-component application.

Only document Kiro features that are actually used and can be
demonstrated in the repository or development workflow.

### 12.1 Spec-driven development

Create a Kiro spec for MMSS covering:

-   Product requirements.
-   System architecture.
-   Data contracts.
-   Video processing workflow.
-   Agent responsibilities.
-   API requirements.
-   Frontend requirements.
-   Testing strategy.
-   Privacy and safety constraints.

Break implementation into independently testable tasks.

Recommended spec priority:

1.  Video upload and simulation session.
2.  Frame extraction and detection.
3.  Tracking and event generation.
4.  Incident rules and orchestration.
5.  Agent workflows.
6.  Incident investigation and evidence.
7.  Dashboard integration.

### 12.2 Steering documents

Suggested steering files:

-   `product.md` --- Product goals, target users, MVP boundaries.
-   `architecture.md` --- System components, boundaries, and data flow.
-   `coding-standards.md` --- Naming, typing, formatting, and testing
    rules.
-   `ai-safety.md` --- Human review, uncertainty, privacy, and evidence
    requirements.
-   `event-contracts.md` --- Shared event and incident schema
    conventions.

Steering should explicitly prohibit:

-   Introducing facial recognition.
-   Presenting inferred intent as an observed fact.
-   Allowing LLM agents to invent timestamps or evidence.
-   Passing unvalidated data between services.
-   Expanding MVP scope without updating the spec.

### 12.3 Custom development agents

Potential Kiro development agents:

  -----------------------------------------------------------------------
  Development agent                   Responsibility
  ----------------------------------- -----------------------------------
  Architect                           Architecture, interfaces, and
                                      integration decisions

  Vision Engineer                     Video processing, detection, and
                                      tracking

  Backend Engineer                    FastAPI, database, event
                                      processing, orchestration

  Frontend Engineer                   Simulator, dashboard, timelines,
                                      and evidence viewer

  QA Engineer                         Unit tests, integration tests, and
                                      scenario validation
  -----------------------------------------------------------------------

These are development-time agents used to build MMSS. They
are distinct from the runtime agents inside the application.

### 12.4 Hooks

Useful automation hooks may include:

-   Run backend tests after relevant backend changes.
-   Run frontend linting and type checking after frontend changes.
-   Validate shared event schemas when they change.
-   Run formatting or static checks on relevant files.

Hooks should automate genuine repetitive work rather than exist only for
demonstration.

### 12.5 MCP and Kiro Crew

If useful and available in the development environment:

-   Use MCP to provide access to relevant documentation or development
    tools.
-   Use Kiro Crew to delegate independent implementation tasks.
-   Keep shared API contracts and file ownership clear.
-   Require integration and testing before merging agent-produced work.

The exact features used should be recorded during development for the
final Devpost Kiro write-up.

------------------------------------------------------------------------

## 13. Proposed repository structure

``` text
sentinel-vision/
│
├── .kiro/
│   ├── specs/
│   │   └── sentinel-vision/
│   │       ├── requirements.md
│   │       ├── design.md
│   │       └── tasks.md
│   │
│   ├── steering/
│   │   ├── product.md
│   │   ├── architecture.md
│   │   ├── coding-standards.md
│   │   ├── ai-safety.md
│   │   └── event-contracts.md
│   │
│   ├── hooks/
│   │   ├── backend-tests.kiro.hook
│   │   ├── frontend-validation.kiro.hook
│   │   └── schema-validation.kiro.hook
│   │
│   └── agents/
│       ├── architect.md
│       ├── vision-engineer.md
│       ├── backend-engineer.md
│       ├── frontend-engineer.md
│       └── qa-engineer.md
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── features/
│   ├── hooks/
│   └── services/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── video/
│   │   ├── detection/
│   │   ├── tracking/
│   │   ├── events/
│   │   ├── agents/
│   │   ├── orchestration/
│   │   └── investigation/
│   │
│   └── tests/
│
├── sample-videos/
│   └── README.md
│
├── docs/
│   ├── architecture.md
│   ├── demo-scenarios.md
│   └── api.md
│
├── docker-compose.yml
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

This is a proposed structure. Adapt it to the actual implementation and
Kiro's supported configuration formats. Do not commit private videos,
secrets, or large model weights unless licensing and repository
constraints permit it.

------------------------------------------------------------------------

## 14. API outline

The following endpoints are an initial design proposal. Their exact
contracts should be defined in the Kiro spec.

  Method   Endpoint                         Purpose
  -------- -------------------------------- -----------------------------
  POST     `/api/sessions`                  Create a simulation session
  GET      `/api/sessions`                  List sessions
  GET      `/api/sessions/{id}`             Retrieve session details
  POST     `/api/sessions/{id}/video`       Upload a video
  POST     `/api/sessions/{id}/zones`       Configure restricted zones
  POST     `/api/sessions/{id}/analyze`     Start video analysis
  GET      `/api/sessions/{id}/status`      Get processing status
  GET      `/api/sessions/{id}/events`      Retrieve generated events
  GET      `/api/sessions/{id}/incidents`   Retrieve incidents
  GET      `/api/incidents/{id}`            Retrieve incident details
  POST     `/api/incidents/{id}/review`     Record human review
  GET      `/api/incidents/{id}/report`     Retrieve incident report

Use background processing for video analysis so that long-running jobs
do not block ordinary API requests.

------------------------------------------------------------------------

## 15. Testing strategy

The simulator makes testing especially valuable because the same input
footage and configuration can be reused.

### Unit tests

-   Video metadata extraction.
-   Frame timestamp calculations.
-   Detection schema validation.
-   Zone-entry calculations.
-   Duration-threshold evaluation.
-   Event grouping.
-   Incident creation.
-   Agent output validation.

### Integration tests

-   Upload video and create a session.
-   Process a short sample video.
-   Generate detections and events.
-   Trigger a candidate incident.
-   Run the agent workflow.
-   Retrieve evidence frames.
-   Display the incident in the API.

### Scenario tests

Prepare a small collection of authorized sample videos or synthetic
clips representing:

1.  Person walking through an ordinary area.
2.  Person entering a configured restricted zone.
3.  Person entering and remaining in the zone beyond a configured
    threshold.
4.  Person entering and quickly leaving the zone.
5.  Animal appearing in the scene, if animal detection is included.

The expected result for each scenario should be documented. Test both
positive and negative cases to expose false positives.

Property-based testing may be useful for geometry, timestamp ordering,
event grouping, and duration thresholds.

------------------------------------------------------------------------

## 16. Hackathon demonstration plan

The demo should show a complete working workflow, not just a collection
of model outputs.

### Recommended demonstration scenario

**A simulated warehouse with a restricted equipment area.**

1.  Open MMSS.
2.  Create a new simulation.
3.  Upload a prerecorded warehouse video.
4.  Show the video and configure a restricted zone.
5.  Start analysis.
6.  Show the person detection and anonymous tracking overlay.
7.  Show structured events appearing on the timeline.
8.  Show the behavior agent identifying a sequence that meets the
    configured conditions.
9.  Show the safety assessment and its uncertainty.
10. Open the incident investigation view.
11. Show supporting frames and timestamps.
12. Generate and review the incident report.

### Three-minute demo video structure

  -----------------------------------------------------------------------
  Time                                Demonstration
  ----------------------------------- -----------------------------------
  0:00--0:20                          Introduce the surveillance review
                                      problem

  0:20--0:45                          Upload video and configure the
                                      simulation

  0:45--1:15                          Show computer vision and tracking

  1:15--1:45                          Show event generation and agent
                                      collaboration

  1:45--2:25                          Show incident investigation and
                                      evidence

  2:25--2:45                          Show the generated report and human
                                      review

  2:45--3:00                          Explain the Frankenstein technology
                                      combination and Kiro's role
  -----------------------------------------------------------------------

The demonstration should use a tested scenario that works reliably. Do
not depend on a live model download, unstable external service, or
untested video source during recording.

------------------------------------------------------------------------

## 17. Development roadmap

The hackathon submission deadline is December 4, 2026, at 2:00 PM
Pacific Time.

The following roadmap is a suggested schedule, not a reason to delay
integration until the end.

### Phase 1 --- Foundation (November 7--11)

-   Initialize the GitHub repository.
-   Add the open-source license.
-   Configure the `.kiro` directory.
-   Write product requirements and architecture specs.
-   Define event and incident contracts.
-   Set up FastAPI and Next.js.
-   Create the first dashboard shell.
-   Implement simulation session creation.

**Milestone:** The application starts and a user can create a simulation
session.

### Phase 2 --- Video processing (November 12--17)

-   Implement video upload.
-   Extract video metadata and frames.
-   Integrate person detection.
-   Add anonymous tracking.
-   Display detections on video frames.
-   Implement restricted-zone geometry.
-   Generate structured events.

**Milestone:** A user can upload a video and see detections, tracks, and
events.

### Phase 3 --- Event intelligence (November 18--23)

-   Implement temporal event rules.
-   Build candidate incident creation.
-   Implement the orchestrator.
-   Add the Behavior Analysis Agent.
-   Add the Safety and Risk Assessment Agent.
-   Add the Incident Investigator Agent.
-   Retrieve supporting frames.
-   Persist incidents and agent findings.

**Milestone:** A complete video-to-incident workflow works end to end.

### Phase 4 --- Product experience (November 24--29)

-   Finish the simulation workspace.
-   Add event timeline.
-   Add incident center.
-   Add investigation view.
-   Display agent findings and uncertainty.
-   Add human review controls.
-   Improve error handling and visual design.
-   Test repeatable scenarios.

**Milestone:** A polished, demonstrable application is available.

### Phase 5 --- Finalization (November 30--December 4)

-   Fix critical bugs.
-   Test the complete demo workflow.
-   Prepare Docker deployment.
-   Verify public repository and license.
-   Verify `.kiro` files are committed.
-   Write setup and testing instructions.
-   Complete the Kiro development write-up.
-   Record the public YouTube demo.
-   Submit to Devpost before the deadline.

**Milestone:** Submission-ready project.

------------------------------------------------------------------------

## 18. Future vision

The video simulator is the first step, not a limitation of the long-term
concept.

The architecture should separate video ingestion from analysis. This
means future input sources could use the same downstream processing and
event contracts.

Potential future extensions:

-   RTSP camera ingestion.
-   Live camera monitoring.
-   Multiple simultaneous video sources.
-   Cross-camera event correlation.
-   Configurable site and facility policies.
-   More specialized environmental detection models.
-   Improved evidence retrieval.
-   Role-based access control.
-   Retention policies and enterprise deployment.
-   Integration with existing security operations systems.

These capabilities should be considered future work unless the MVP is
already stable.

------------------------------------------------------------------------

## 19. Product differentiation

MMSS is not intended to compete on the number of object
classes it can detect.

Its differentiation is the transformation of low-level visual detections
into explainable, evidence-backed incident investigations.

  -----------------------------------------------------------------------
  Traditional video analytics         MMSS
  ----------------------------------- -----------------------------------
  Detects objects in frames           Converts detections into events

  Shows bounding boxes                Tracks anonymous objects over time

  Generates isolated alerts           Correlates sequences of events

  Requires manual footage review      Retrieves relevant timestamps and
                                      frames

  Provides limited context            Produces contextual analysis

  Requires manual report writing      Generates structured incident
                                      reports

  Often hides uncertainty             Separates observations,
                                      interpretations, and uncertainty
  -----------------------------------------------------------------------

The central selling point is **agentic situational awareness built on
top of a structured computer vision pipeline**.

------------------------------------------------------------------------

## 20. Final project positioning

### Short description

MMSS is an agentic video intelligence platform that
transforms prerecorded surveillance footage into contextual, explainable
incident investigations. Combining computer vision, anonymous object
tracking, temporal event analysis, and specialized AI agents, it
identifies sequences that may require attention, retrieves supporting
evidence, and generates reports for human review.

### Elevator pitch

Traditional surveillance systems can show you what happened in front of
a camera, but understanding the context often requires someone to review
hours of footage.

MMSS combines computer vision with a team of specialized AI
agents to connect visual observations, identify relevant sequences,
reconstruct incidents, and explain why they deserve human attention.

Upload a video, run a simulated surveillance session, and watch an AI
investigation team connect the dots.

### Final principle

**MMSS should not simply recognize what is visible. It should
help explain what happened, what evidence supports that explanation, and
what a human operator should review.**

The hackathon MVP will prove this through a repeatable video simulator
and a complete end-to-end incident investigation workflow.
