# Diagrams (Mermaid — render in GitHub, VS Code "Markdown Preview Mermaid", or mermaid.live)

## 1. System architecture
```mermaid
flowchart LR
  subgraph Inputs
    W[Webcam] --- VS
    S[RTSP/HTTP drone stream] --- VS
    U[Uploaded image/video]
    G[Browser GPS / NMEA / Drone telemetry]
  end
  VS[VideoSource thread<br/>auto-reconnect] --> D[YOLOv8 Detector<br/>person only + ByteTrack]
  U --> D
  D --> GATE[EventGate<br/>min frames, cooldown, dedup]
  GATE --> EV[EventService<br/>capture images, DB rows]
  G --> LOC[LocationService<br/>typed locations]
  LOC --> EV
  EV --> DB[(SQLite)]
  EV --> Q[Alert queue + worker<br/>geocode, retry]
  Q --> TW[Twilio WhatsApp / SMS]
  TW -- delivery callback --> API
  EV --> BUS[Event bus]
  subgraph FastAPI
    API[REST + MJPEG + WebSocket]
  end
  DB --- API
  BUS --> API
  API <--> UI[React dashboard<br/>Leaflet + OpenStreetMap]
  OP((Rescue operator phone)) <-- alert --- TW
```

## 2. UML use-case diagram
```mermaid
flowchart LR
  A([Administrator]) --> UC1(Manage operators & settings)
  A --> UC2(Send test alert)
  A --> UC3(Switch demo/live mode)
  O([Rescue operator]) --> UC4(Monitor live detection)
  O --> UC5(Review detection history)
  O --> UC6(View rescue map)
  O --> UC7(Verify / update rescue status)
  O --> UC8(Upload image or video)
  O --> UC9(Export CSV / download images)
  SYS([Messaging provider]) --> UC10(Deliver WhatsApp/SMS alert)
  UC4 -. include .-> UC11(Detect & track persons)
  UC11 -. include .-> UC12(Capture image & location)
  UC12 -. include .-> UC13(Send automatic alert)
  UC13 -. extend .-> UC14(Retry on failure)
```

## 3. Data-flow diagram (level 1)
```mermaid
flowchart TD
  E1[Camera / media / telemetry] -->|frames, GPS| P1((1 Acquire))
  P1 -->|frame| P2((2 Detect & track))
  P2 -->|tracked boxes, conf| P3((3 Confirm event))
  P3 -->|event| P4((4 Capture & locate))
  P4 -->|images| D1[(storage/detections)]
  P4 -->|event, person, GPS rows| D2[(SQLite)]
  P4 -->|event id| P5((5 Notify))
  P5 -->|message + signed image link| E2[Twilio] -->|alert| E3[Operator]
  E2 -->|delivery status| P5 -->|status| D2
  D2 --> P6((6 Present)) --> E4[Dashboard / map / CSV]
  E3b[Admin] -->|operators, settings| D2
```

## 4. Database ER diagram
```mermaid
erDiagram
  users { int id PK  string username  string password_hash  string role }
  operators { int id PK  string name  string phone  bool whatsapp_enabled  bool sms_enabled  bool opt_in  bool active }
  detection_events { int id PK  string detection_id  int track_id  int person_count  float confidence_pct  string image_path  float latitude  float longitude  float location_accuracy  string location_source  string location_type  string location_name  string maps_link  string detected_at  string camera_source  string alert_status  string verification_status }
  detected_persons { int id PK  int event_id FK  int track_id  float confidence_pct  float x1  float y1  float x2  float y2 }
  captured_images { int id PK  int event_id FK  string kind  string path }
  gps_locations { int id PK  int event_id FK  float latitude  float longitude  float accuracy  string source  string location_type }
  notification_logs { int id PK  int event_id FK  int operator_id FK  string channel  string recipient_masked  string status  string provider_sid  int attempts  string error }
  rescue_verification { int id PK  int event_id FK  string status  string changed_by  string note }
  app_settings { string key PK  string value }
  detection_events ||--o{ detected_persons : has
  detection_events ||--o{ captured_images : has
  detection_events ||--o{ gps_locations : located_by
  detection_events ||--o{ notification_logs : alerted_by
  detection_events ||--o{ rescue_verification : verified_by
  operators ||--o{ notification_logs : receives
```
