# NorgesGruppen Data

Competition-oriented object detection pipeline for dense grocery shelf images.

## Recommended Baseline

The default recommendation is a single strong detector-classifier:

- Model: `YOLOv8l`
- Training: staged fine-tuning at `1024 -> 1280`
- Inference: full-image prediction plus overlapping tile inference merged with NMS

Why this is the mainline:

- It is materially stronger than a minimal baseline without adding major submit risk.
- It keeps the whole pipeline inside `ultralytics==8.1.0`, which matches the sandbox.
- It is fast enough for the 300s limit and small enough to package safely.
- It preserves the 30% classification component because the detector is trained on all product IDs directly.

Recommended next improvement after the baseline is stable:

- Keep YOLOv8l as the detector.
- Add a second-stage reclassifier for low-confidence or ambiguous detections using train crops plus mapped product reference images.

RT-DETR is a valid alternative, but it is a higher-risk path here: slower iteration, heavier inference, and a larger chance of version/runtime friction for a modest expected gain.

## Layout

```text
NorgesGruppen Data/
├── configs/                   # Training configs for the recommended stages
├── data/                      # Created by scripts, not checked in
├── inference/                 # Local inference helpers using the submit pipeline
├── ngd/                       # Shared project code
├── scripts/                   # Dataset prep and packaging helpers
├── submission/                # Submit-ready inference entrypoint
├── training/                  # Training and evaluation entrypoints
├── README.md
└── requirements-train.txt
```

## First Run

1. Prepare data and folds:

```powershell
python ".\scripts\prepare_dataset.py"
```

2. Train stage 1:

```powershell
python ".\training\train_yolov8.py" --config ".\configs\yolov8l_stage1.json" --fold 0
```

3. Fine-tune stage 2 from the best stage 1 checkpoint:

```powershell
python ".\training\train_yolov8.py" --config ".\configs\yolov8l_stage2.json" --fold 0 --weights ".\runs\detect\ngd_yolov8l_stage1_fold0\weights\best.pt"
```

4. Run local validation predictions with the submit pipeline:

```powershell
python ".\inference\predict_split.py" --config ".\submission\config.json" --images-file ".\data\splits\fold_0\val.txt" --output ".\outputs\fold0_val_predictions.json"
```

5. Evaluate the competition-like score:

```powershell
python ".\training\evaluate_submission.py" --predictions ".\outputs\fold0_val_predictions.json" --image-list ".\data\splits\fold_0\val.txt"
```

6. Build the upload zip:

```powershell
python ".\scripts\build_submission_zip.py" --weights ".\runs\detect\ngd_yolov8l_stage2_fold0\weights\best.pt"
```

## Practical Notes

- The actual COCO zip in `Downloads` contains standard COCO fields only. It does not include `product_code` in annotations.
- Product reference images can still be linked to most categories by normalized product name. The prep script writes this mapping to `data/processed/metadata/reference_matches.json`.
- Dense shelves matter more than raw model size. Tiled inference is part of the baseline because it improves recall for small products without requiring an ensemble.
- The first objective is a stable detector with strong recall and sensible class predictions. Add the second-stage reclassifier only after the base pipeline is reproducible.

## High-Value TODOs

- Train across all folds and select the strongest checkpoint by competition-like validation score, not just YOLO metrics.
- Add rare-class oversampling by duplicating image paths that contain tail categories in the training manifest.
- Build a crop classifier or embedding re-ranker from training boxes plus mapped reference images.
- Add limited test-time augmentation only if measured gain survives the runtime budget.
