# Viva explanation guide

**Problem:** Elephant presence near human activity may need timely observation. Suchana explores a camera-to-browser alert workflow for an MCA prototype in the Nepalese context. It does not claim to solve field wildlife monitoring or replace an operational response team.

**YOLO:** An object detector processes an image and outputs candidate bounding boxes, class names and confidence scores. YOLO11n is a small starting model suitable for laptop experiments. Initial weights are COCO-pretrained; a later custom model fine-tunes on our annotated elephant dataset. The code resolves the elephant class by name, because a one-class model uses different IDs from COCO.

**Bounding box:** A rectangle around the predicted elephant. Training labels use normalized center x/y and width/height, with class 0 in the custom dataset. Inference boxes draw the prediction on the captured frame.

**Confidence threshold:** Only predictions whose score reaches the configured threshold trigger an event. Higher thresholds can reduce false alerts but may miss some elephants; the tradeoff must be measured on representative data. A 0.87 confidence score does not mean 87% measured accuracy.

**Cooldown:** One elephant may remain in hundreds of frames. A monotonic timer suppresses new notifications during the configured interval while detection continues. The backend also checks cooldown. This suppresses repeated events, not individual-object tracking.

**FastAPI and REST:** FastAPI receives validated requests. REST endpoints provide login, records, settings, statistics and acknowledgement. Pydantic validates types/ranges and timezone-aware timestamps. Async PyMongo lets the server await MongoDB I/O without blocking the event loop.

**MongoDB:** Stores users, detection metadata, linked alerts, settings and one heartbeat document. Images live on disk; their safe relative URLs live in MongoDB. Indexes improve sorting/filtering and enforce unique email/event IDs.

**JWT and password hashing:** An Argon2 hash protects stored passwords; the server verifies a password without storing the plaintext. A successful login issues a signed, expiring JWT. The app stores it securely and attaches it to protected requests. The detector uses a separate API key because it is a machine client.

**WebSocket:** A persistent authenticated connection carries live alert events from server to app. Unlike REST polling, the server can initiate a message. Disconnections are handled with reconnect/backoff; REST lists recover saved alerts. It is not an background push system.


**Reliable retries:** An upload has a UUID. If the server stores it but the response is lost, the same UUID returns the existing event instead of creating a duplicate. This differs from cooldown, which suppresses separate repeated-frame events.

**Testing:** Real isolated MongoDB tests verify persistence and APIs. Pure detector tests verify logic without a camera. A Chrome integration test verifies synthetic alert delivery and user actions. Camera/inference smoke checks establish access/runtime behavior. None of those produces accuracy metrics.

**Limitations to explain:** One backend worker, one detector, non-durable queue/socket delivery, standalone MongoDB compensation rather than transactions, limited webcam visibility, no custom training yet, and no field results. Describe what was measured, what failed and what is still untested candidly.
