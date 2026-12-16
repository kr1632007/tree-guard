"""
Training Script for TREE GUARD MobileNetV3 Tree Species Classifier (Kanniyakumari Species).

Dataset layout expected:
  dataset/
    train/
      Tectona_grandis_Teak/
      Cocos_nucifera_Coconut/
      Artocarpus_heterophyllus_Jackfruit/
      Mangifera_indica_Mango/
      Swietenia_mahagoni_Mahogany/
      Dalbergia_latifolia_Rosewood/
      Azadirachta_indica_Neem/
    val/
      ... (same class folders)

Usage:
  pip install torch torchvision onnx
  python ai/training/train_mobilenet.py --data-dir ./dataset --epochs 15 --out-dir ./ai/models
"""
import argparse
import json
from pathlib import Path


def train(data_dir: Path, epochs: int, out_dir: Path, batch_size: int = 32, lr: float = 3e-4) -> None:
    try:
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader
        from torchvision import datasets, models, transforms
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch and torchvision are required only for offline model training: "
            "pip install torch torchvision onnx"
        ) from exc

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(224),
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(brightness=0.2, contrast=0.2),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    val_tf = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    train_ds = datasets.ImageFolder(data_dir / "train", transform=train_tf)
    val_ds = datasets.ImageFolder(data_dir / "val", transform=val_tf)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=2)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=2)

    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(train_ds.classes))
    model.to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr)

    best_acc = 0.0
    out_dir.mkdir(parents=True, exist_ok=True)
    labels_file = out_dir / "species_labels.json"
    labels_file.write_text(json.dumps(train_ds.classes, indent=2), encoding="utf-8")

    for epoch in range(1, epochs + 1):
        model.train()
        for images, targets in train_loader:
            images, targets = images.to(device), targets.to(device)
            optimizer.zero_grad()
            loss = criterion(model(images), targets)
            loss.backward()
            optimizer.step()

        model.eval()
        correct = 0
        total = 0
        with torch.no_grad():
            for images, targets in val_loader:
                images, targets = images.to(device), targets.to(device)
                preds = model(images).argmax(dim=1)
                correct += int((preds == targets).sum().item())
                total += targets.size(0)
        acc = correct / max(total, 1)
        print(f"Epoch {epoch}/{epochs} - Val Accuracy: {acc:.4f}")
        if acc >= best_acc:
            best_acc = acc
            torch.save(model.state_dict(), out_dir / "mobilenet_v3_trees.pt")
            dummy = torch.randn(1, 3, 224, 224, device=device)
            torch.onnx.export(
                model,
                dummy,
                str(out_dir / "mobilenet_v3_trees.onnx"),
                input_names=["input"],
                output_names=["logits"],
                opset_version=13,
            )

    print(f"Training complete. Best Val Accuracy: {best_acc:.4f}. Saved to {out_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train TREE GUARD MobileNetV3 Species Classifier")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--out-dir", type=Path, default=Path("ai/models"))
    args = parser.parse_args()
    train(args.data_dir, args.epochs, args.out_dir)
