"""
Validation script for exported TREE GUARD ONNX MobileNetV3 species classifier.

Usage:
  python ai/training/validate_onnx.py \
    --model ./ai/models/mobilenet_v3_trees.onnx \
    --labels ./ai/models/species_labels.json \
    --val-dir ./dataset/val
"""
import argparse
import json
from pathlib import Path
import time
from ai.inference.classifier import get_model_health, load_species_model, run_tree_assessment


def validate(model_path: Path, labels_path: Path, val_dir: Path) -> None:
    health = load_species_model(str(model_path), str(labels_path))
    if not health["model_loaded"]:
        raise RuntimeError(f"Failed to load ONNX model: {health}")

    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    total = 0
    correct = 0
    inconclusive = 0
    elapsed_ms = []

    for class_dir in sorted(val_dir.iterdir()):
        if not class_dir.is_dir():
            continue
        expected = class_dir.name
        for img_path in sorted(class_dir.glob("*")):
            if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            t0 = time.perf_counter()
            report = run_tree_assessment(img_path, str(model_path), str(labels_path))
            elapsed_ms.append((time.perf_counter() - t0) * 1000.0)
            total += 1
            pred = report["predicted_species"]
            if pred in {"UNKNOWN", "INCONCLUSIVE"}:
                inconclusive += 1
            elif pred == expected:
                correct += 1

    if total == 0:
        raise ValueError(f"No validation images found under {val_dir}")

    acc = correct / total
    avg_ms = sum(elapsed_ms) / len(elapsed_ms)
    print(f"Classes: {len(labels)} | Tested: {total} | Correct: {correct} ({acc:.2%}) | Inconclusive: {inconclusive} | Avg Latency: {avg_ms:.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--val-dir", type=Path, required=True)
    args = parser.parse_args()
    validate(args.model, args.labels, args.val_dir)
