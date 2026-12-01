# Viva questions & answers
1. **Why YOLOv8n?** Single-stage, real-time, small (≈6 MB) so it runs on a laptop CPU; trade-off: lower accuracy on tiny aerial people than larger models.
2. **How is a person detected?** Frame → resized → CNN predicts boxes, class scores, objectness; NMS removes duplicates; we keep only class `person` above the threshold.
3. **What is the confidence %?** Model score × 100 for *one* box. It is not accuracy. Accuracy-type metrics (precision, recall, mAP) come from `evaluate.py` on a labelled dataset.
4. **Precision vs recall?** Precision = TP/(TP+FP) (few false alarms); recall = TP/(TP+FN) (few missed people). In rescue, recall matters most, so thresholds are tunable.
5. **What is mAP@50 / @50:95?** Mean average precision at IoU 0.5 / averaged over 0.5–0.95.
6. **Why tracking?** Without it one person in 30 fps video would trigger hundreds of alerts. ByteTrack gives a temporary ID; we alert once per confirmed track.
7. **How are duplicate alerts prevented?** Consecutive-frame confirmation, per-track cooldown (60 s), overlap check against recently alerted boxes, optional re-alert.
8. **Is tracking ID = identity?** No; it's a short-lived label. No face recognition is used (privacy).
9. **Is the GPS the person's location?** No. A laptop/phone/drone fix is the *camera/drone* position. Person position needs drone GPS + altitude + yaw + camera pitch + FOV (+ terrain); we offer a flat-terrain estimate and label it "Estimated".
10. **How would you improve location accuracy?** Calibrate the lens, use a DEM for terrain height, sync telemetry per frame, add RTK GPS.
11. **How do alerts work?** A background queue sends via Twilio so video is never blocked; failures retry with back-off; statuses come from provider callbacks.
12. **Why is "delivered" separate from "sent"?** Twilio accepting a request doesn't mean the phone received it; only the status webhook can confirm.
13. **How is the operator number changeable?** Stored in the `operators` table; `.env` only seeds the first record. Admin-only API validates E.164.
14. **Demo vs live?** Demo simulates messages and labels fake GPS; live requires credentials, opt-in and enabled alerts and never invents coordinates.
15. **Security measures?** Admin auth (PBKDF2 + signed tokens), role checks, secrets only in `.env`, upload validation, signed expiring image links, masked phone numbers, retention policy.
16. **How to improve small-object detection?** Higher input size, tiled inference, fine-tuning on VisDrone/HERIDAL, more aerial augmentation.
17. **Limitations?** COCO weights unverified for aerial SAR; night/thermal not covered; internet needed for alerts/maps; needs human verification.
18. **Why SQLite?** Zero-setup, file-based, adequate for a single-node prototype; migrations table allows schema evolution.
