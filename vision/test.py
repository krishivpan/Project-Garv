from ultralytics import YOLO
from collections import deque
import cv2
import csv
import math

model = YOLO("yolo26n-pose.pt") 
video = "/Users/krishivpanchal/Desktop/Project-Garv/vision/test_footage.mp4"
tracker_cfg = "/Users/krishivpanchal/Desktop/Project-Garv/vision/custom_botsort.yaml"

cap = cv2.VideoCapture(video)
fps = cap.get(cv2.CAP_PROP_FPS)
w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
cap.release()
out = cv2.VideoWriter("/Users/krishivpanchal/Desktop/Project-Garv/vision/results/overlay.mp4", 
                        cv2.VideoWriter_fourcc(*"mp4v"),
                        fps,
                        (w, h))

subject_id = None           # tracker ID we're currently treating as the subject
last_center = None          # subject's last known box centre, normalized (cx, cy) in 0-1
last_five_ids = deque(maxlen=5)  # recent re-acquire candidates; oldest drops off automatically
recent_centers = deque(maxlen=30)

# Create a CSV file
csv_file = open("/Users/krishivpanchal/Desktop/Project-Garv/vision/results/subject_track.csv", "w", newline="")
writer = csv.writer(csv_file)
writer.writerow(["frame", "subject_id", "cx", "cy", "target_x", "target_y", "err_x", "err_y"])

# Default values
direction = 1  # assume direction of moving person is to the right
target_x = 1 / 3
target_y = 1 / 3
error_x, error_y = 0, 0
moving = False
smooth_dx, smooth_dy = 0, 0

for frame, result in enumerate(model.track(video, tracker=tracker_cfg, stream=True, classes=[0])):
    img = result.orig_img
    boxes = result.boxes
    
    # Draw a 3x3 grid for the rule of thirds overlay
    for x in (w // 3, 2 * w // 3):
        cv2.line(img, (x, 0), (x, h), (200, 200, 200), 1, cv2.LINE_AA)
    for y in (h // 3, 2 * h // 3):
        cv2.line(img, (0, y), (w, y), (200, 200, 200), 1, cv2.LINE_AA)

    # No tracked people this frame (e.g. subject is off screen): nothing to update.
    if boxes.id is None:
        out.write(img)
        continue

    ids = boxes.id.int().tolist()          # tracker IDs for each person in this frame
    centers = boxes.xywhn[:, :2].tolist()  # each person's box centre, normalized
    keypoints_xyn = result.keypoints.xyn.cpu().numpy()  # all the normalized keypoint positions on the pose detection of the subject
    keypoints_conf = result.keypoints.conf.cpu().numpy()  # the confidence levels of the keypoints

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
            recent_centers.clear()

        # Confirm before switching: the same candidate must win 5 frames in a row.
        # (set() of the deque has one element only if all 5 IDs are identical.)
        if (len(last_five_ids) == 5 and len(set(last_five_ids)) == 1):
            print(f"subject: {subject_id} -> {ids[i]}")
            subject_id = ids[i]
            recent_centers.clear()
            

    # Still waiting for confirmation (old subject gone, new one not confirmed):
    # skip this frame and keep last_center where the subject was last seen.
    if subject_id not in ids:
        out.write(img)
        continue

    # Subject is visible: throw away old candidates so they can't count toward
    # a future switch.
    last_five_ids.clear()

    # Update the subject's position for this frame.
    last_center = centers[ids.index(subject_id)]
    recent_centers.append(last_center)

    # Get the positions of the nose, eyes and sholders
    subject_index = ids.index(subject_id)

    nose_x, nose_y = keypoints_xyn[subject_index, 0]
    left_eye_x, left_eye_y = keypoints_xyn[subject_index, 1]
    right_eye_x, right_eye_y = keypoints_xyn[subject_index, 2]
    left_sholder_x, left_sholder_y = keypoints_xyn[subject_index, 5]
    right_sholder_x, right_sholder_y = keypoints_xyn[subject_index, 6]

    sholder_midpoint_x = (left_sholder_x + right_sholder_x) / 2

    # Calculate the displacement scalars
    dx = recent_centers[-1][0] - recent_centers[0][0]
    dy = recent_centers[-1][1] - recent_centers[0][1]

    smooth_dx = 0.2 * dx + 0.8 * smooth_dx
    smooth_dy = 0.2 * dy + 0.8 * smooth_dy

    # Make sure the subject doesn't teleport across the screen
    if len(recent_centers) >= 2:
        step = math.hypot(recent_centers[-1][0] - recent_centers[-2][0],
                recent_centers[-1][1] - recent_centers[-2][1])

        if step > 0.1:  # if the distance between the x and y positions more than 100 pixels
            newest_center = recent_centers[-1]
            recent_centers.clear()
            recent_centers.append(newest_center)


    if abs(dx) > 0.05 and len(recent_centers) >= 5: moving = True
    elif abs(dx) < 0.03: moving = False

    # Make sure jitters in movement aren't affecting the arrow
    if moving:
        # Change direction based on dx
        if dx > 0: direction = 1 
        else: direction = -1

        # Predict the length of the arrow based on the person's velocity and a lead factor
        lead_factor = 1.5
        projected_x = recent_centers[-1][0] + smooth_dx * lead_factor
        projected_y = recent_centers[-1][1] + smooth_dy * lead_factor

        # Draw the direction arrow
        cv2.arrowedLine(
            img,
            (int(recent_centers[-1][0] * w), int(recent_centers[-1][1] * h)),  # convert the current positions into pixels
            (int(projected_x * w), int(projected_y * h)),  # convert the projected positions into pixels
            color=(255, 255, 255),
            thickness=2,
            tipLength=0.3,
            line_type=cv2.LINE_AA
        )
    
    # Get the x,y positions of the subjects box
    x1, y1, x2, y2 = boxes.xyxyn[ids.index(subject_id)].tolist()
    subject_x = last_center[0]

    nose_conf = keypoints_conf[subject_index, 0]
    left_sholder_conf = keypoints_conf[subject_index, 5]
    right_sholder_conf = keypoints_conf[subject_index, 6]

    # Calculate the position of the targets head based on the confidence level of the nose keypoint
    if nose_conf > 0.5:
        head_y = nose_y
    else: 
        head_y = y1 + 0.1 * (y2 - y1)  # fall back to estimating the position of the person's head

    # When standing still and confidence levels of keypoints is high enough
    if not moving and nose_conf > 0.5 and left_sholder_conf > 0.5 and right_sholder_conf > 0.5:
        # Calculate the direction using nose position and a fraction of the sholder width
        offset = nose_x - sholder_midpoint_x
        margin = 0.2 * abs(left_sholder_x - right_sholder_x)

        if offset > margin: direction = 1
        elif offset < -margin: direction = -1
        

    # Change the leadroom depending on direction of movement
    if direction > 0: target_x = 1 / 3
    else: target_x = 2 / 3
    target_y = 1 / 3

    error_x = target_x - subject_x
    error_y = target_y - head_y

    # Draw a circle around the target
    cv2.circle(
        img,
        center=(int(target_x * w), int(target_y * h)),      # Center coordinates (x, y) as integers
        radius=50,              # Radius in pixels
        color=(255, 255, 255),  # BGR color (White)
        thickness=2,            # Outline thickness in pixels
        lineType=cv2.LINE_AA    # Optional: smooths the circle edge
    )

    # Draw a dot on the subject's head
    cv2.circle(
        img,
        center=(int(subject_x * w), int(head_y * h)),      # Center coordinates (x, y) as integers
        radius=6,              # Radius in pixels
        color=(255, 255, 255),  # BGR color (White)
        thickness=-1,            # Outline thickness in pixels
        lineType=cv2.LINE_AA    # Optional: smooths the circle edge
    )

    # Draw an arrow from the subject to the target point
    cv2.arrowedLine(
        img,
        (int(subject_x * w), int(head_y * h)), 
        (int(target_x * w), int(target_y * h)), 
        color=(0, 0, 255),
        thickness=2,
        tipLength=0.3,
        line_type=cv2.LINE_AA
    )

    # Display the error values on screen
    cv2.putText(
        img,
        text=f"error: ({error_x:+.2f}, {error_y:+.2f})",             # String to display
        org=(100, 140),              # Bottom-left corner of the text (x, y) as integers
        fontFace=cv2.FONT_HERSHEY_SIMPLEX,
        fontScale=0.7,               # Font size multiplier
        color=(255, 255, 255),       # BGR color (White)
        thickness=2,                 # Stroke thickness in pixels
        lineType=cv2.LINE_AA         # Optional: smooths curved letters
    )

    out.write(img)
    writer.writerow([frame, subject_id, last_center[0], last_center[1], target_x, target_y, error_x, error_y])  # write the results to the CSV
    print(subject_id, last_center)


out.release()
csv_file.close()