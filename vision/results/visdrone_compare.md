# Pretrained vs fine-tuned: people in drone-view images

100 VisDrone validation images (random, seed 0). imgsz 640, conf 0.25, match at IoU >= 0.5. People = VisDrone 'pedestrian' + 'people'. Small = box under 32x32 px.

| Model | People found (recall) | Small people found | Precision | Real people | Small | Detections |
|---|---|---|---|---|---|---|
| pretrained (COCO) | 6.1% | 3.0% | 83.8% | 2552 | 2294 | 185 |
| fine-tuned (VisDrone) | 28.5% | 24.7% | 69.2% | 2552 | 2294 | 1051 |
