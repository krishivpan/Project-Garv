# Vision pipeline speed (MacBook Pro M2)

Clip: `test_footage.mp4`. Warm-up 10 frames skipped. Timing includes reading frames and the model/tracker; drawing is excluded.

| Pipeline | Model | imgsz | Device | FPS | ms/frame | Model alone (ms) | Frames timed |
|---|---|---|---|---|---|---|---|
| detect | yolo26n.pt | 640 | mps | 47.4 | 21.1 | 5.1 | 200 |
| detect | yolo26n.pt | 640 | cpu | 25.7 | 38.9 | 27.7 | 200 |
| detect | yolo26n.pt | 320 | mps | 52.2 | 19.1 | 4.7 | 200 |
| detect | yolo26n.pt | 320 | cpu | 44.3 | 22.6 | 12.2 | 200 |
| detect + track | yolo26n.pt | 640 | mps | 19.7 | 50.8 | 5.3 | 200 |
| detect + track | yolo26n.pt | 640 | cpu | 17.3 | 57.9 | 25.9 | 200 |
| detect + track | yolo26n.pt | 320 | mps | 22.5 | 44.5 | 5.0 | 200 |
| detect + track | yolo26n.pt | 320 | cpu | 23.7 | 42.1 | 11.1 | 200 |
| pose + track | yolo26n-pose.pt | 640 | mps | 19.5 | 51.3 | 5.8 | 200 |
| pose + track | yolo26n-pose.pt | 640 | cpu | 14.5 | 68.9 | 35.0 | 200 |
| pose + track | yolo26n-pose.pt | 320 | mps | 21.9 | 45.6 | 5.6 | 200 |
| pose + track | yolo26n-pose.pt | 320 | cpu | 20.4 | 49.0 | 16.4 | 200 |

Target from the handoff doc: about 10-15 updates per second for pose + track.

## Tracker comparison

Detection + tracking, `yolo26n.pt`, imgsz 640, mps. Same clip and timing method as above.

| Tracker settings | FPS | ms/frame | Model alone (ms) | Frames timed |
|---|---|---|---|---|
| BoT-SORT custom (GMC sparseOptFlow + ReID) | 19.1 | 52.2 | 5.4 | 200 |
| BoT-SORT custom, GMC off | 37.9 | 26.4 | 5.3 | 200 |
| BoT-SORT custom, GMC off, ReID off | 44.8 | 22.3 | 5.2 | 200 |
| ByteTrack (Ultralytics default) | 44.8 | 22.3 | 5.2 | 200 |
