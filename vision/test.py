from ultralytics import YOLO
from collections import deque
import csv

model = YOLO("yolo26n.pt") 
video = "/Users/krishivpanchal/Desktop/Project-Garv/vision/test_footage.mp4"
tracker_cfg = "/Users/krishivpanchal/Desktop/Project-Garv/vision/custom_botsort.yaml"

subject_id = None           # tracker ID we're currently treating as the subject
last_center = None          # subject's last known box centre, normalized (cx, cy) in 0-1
last_five_ids = deque(maxlen=5)  # recent re-acquire candidates; oldest drops off automatically

# Create a CSV file
csv_file = open("/Users/krishivpanchal/Desktop/Project-Garv/vision/results/subject_track.csv", "w", newline="")
writer = csv.writer(csv_file)
writer.writerow(["frame", "subject_id", "cx", "cy"])

for frame, result in enumerate(model.track(video, tracker=tracker_cfg, stream=True, save=True, classes=[0])):
    boxes = result.boxes

    # No tracked people this frame (e.g. subject is off screen): nothing to update.
    if boxes.id is None:
        continue

    ids = boxes.id.int().tolist()          # tracker IDs for each person in this frame
    centers = boxes.xywhn[:, :2].tolist()  # each person's box centre, normalized

    # Subject isn't visible: either this is the first lock, or we lost them.
    if subject_id not in ids:
        if last_center is None:
            # First lock: no history yet, so take the biggest person (box width x height).
            i = int((boxes.xywhn[:, 2] * boxes.xywhn[:, 3]).argmax())
        else:
            # Re-acquire: the person closest to where the subject was last seen
            # (squared distance; no square root needed just to compare).
            i = min(range(len(ids)), key=lambda k:
                    (centers[k][0] - last_center[0])**2 + (centers[k][1] - last_center[1])**2)

        # Record this frame's best candidate.
        last_five_ids.append(ids[i])

        # First lock happens immediately; there's no old subject to protect.
        if last_center is None:
            subject_id = ids[i]

        # Confirm before switching: the same candidate must win 5 frames in a row.
        # (set() of the deque has one element only if all 5 IDs are identical.)
        if (len(last_five_ids) == 5 and len(set(last_five_ids)) == 1):
            print(f"subject: {subject_id} -> {ids[i]}")
            subject_id = ids[i]

    # Still waiting for confirmation (old subject gone, new one not confirmed):
    # skip this frame and keep last_center where the subject was last seen.
    if subject_id not in ids:
        continue

    # Subject is visible: throw away old candidates so they can't count toward
    # a future switch.
    last_five_ids.clear()

    # Update the subject's position for this frame.
    last_center = centers[ids.index(subject_id)]

    writer.writerow([frame, subject_id, last_center[0], last_center[1]])  # write the results to the CSV
    print(subject_id, last_center)


csv_file.close()