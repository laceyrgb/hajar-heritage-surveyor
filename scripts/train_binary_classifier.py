"""
Binary Patch Classifier for Hajar Heritage Surveyor
====================================================
Trains a lightweight ResNet18 classifier on 256px satellite patches
to answer: "does this terrain contain archaeological features?"

Uses all chips from the training dataset — each chip gets a binary label:
  1 = contains at least one known archaeological site
  0 = background terrain (no known sites)

This approach needs 10x less data than YOLO object detection and directly
answers the practical question for field survey prioritisation.

Usage:
  python scripts/train_binary_classifier.py
  python scripts/train_binary_classifier.py --epochs 30 --lr 0.0005
"""

import argparse, os, json, sys
import numpy as np
from pathlib import Path
from PIL import Image
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms, models
from sklearn.metrics import classification_report, roc_auc_score


class PatchDataset(Dataset):
    """Loads 256px chips and assigns binary labels based on site presence."""
    
    def __init__(self, chips_dir, labels_dir, transform=None):
        self.chips_dir = Path(chips_dir)
        self.labels_dir = Path(labels_dir)
        self.transform = transform
        self.samples = []
        
        for img_path in sorted(self.chips_dir.glob("*.png")):
            label_path = self.labels_dir / f"{img_path.stem}.txt"
            has_sites = 0
            if label_path.exists() and label_path.stat().st_size > 0:
                has_sites = 1
            self.samples.append((img_path, has_sites))
    
    def __len__(self):
        return len(self.samples)
    
    def __getitem__(self, idx):
        img_path, label = self.samples[idx]
        img = Image.open(img_path).convert("RGB")
        if self.transform:
            img = self.transform(img)
        return img, torch.tensor(label, dtype=torch.float32)


def create_model(num_classes=1):
    """ResNet18 pretrained on ImageNet, fine-tuned for binary classification."""
    model = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
    # Replace final FC layer
    model.fc = nn.Sequential(
        nn.Dropout(0.3),
        nn.Linear(512, 128),
        nn.ReLU(),
        nn.Dropout(0.2),
        nn.Linear(128, num_classes),
    )
    return model


def train_epoch(model, loader, optimizer, criterion, device):
    model.train()
    total_loss, correct, total = 0, 0, 0
    for imgs, labels in loader:
        imgs, labels = imgs.to(device), labels.to(device).unsqueeze(1)
        optimizer.zero_grad()
        outputs = model(imgs)
        loss = criterion(outputs, labels)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
        preds = (torch.sigmoid(outputs) > 0.5).float()
        correct += (preds == labels).sum().item()
        total += labels.size(0)
    return total_loss / len(loader), correct / total


@torch.no_grad()
def validate(model, loader, criterion, device):
    model.eval()
    total_loss, correct, total = 0, 0, 0
    all_labels, all_preds, all_probs = [], [], []
    for imgs, labels in loader:
        imgs, labels = imgs.to(device), labels.to(device).unsqueeze(1)
        outputs = model(imgs)
        loss = criterion(outputs, labels)
        total_loss += loss.item()
        probs = torch.sigmoid(outputs)
        preds = (probs > 0.5).float()
        correct += (preds == labels).sum().item()
        total += labels.size(0)
        all_labels.extend(labels.cpu().numpy().flatten())
        all_preds.extend(preds.cpu().numpy().flatten())
        all_probs.extend(probs.cpu().numpy().flatten())
    
    acc = correct / total
    auc = roc_auc_score(all_labels, all_probs) if len(set(all_labels)) > 1 else 0.5
    return total_loss / len(loader), acc, auc, all_labels, all_preds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="ops/cycles/cycle-002/dataset/yolo_dataset_v1")
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--output", default="runs/classifier")
    args = parser.parse_args()
    
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"Device: {device}")
    
    # Build datasets
    transform_train = transforms.Compose([
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.1),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    transform_val = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    
    base = Path(args.dataset)
    train_ds = PatchDataset(base / "train/images", base / "train/labels", transform_train)
    val_ds = PatchDataset(base / "val/images", base / "val/labels", transform_val)
    
    print(f"Train: {len(train_ds)} chips ({sum(1 for _,l in train_ds.samples if l)} with sites)")
    print(f"Val:   {len(val_ds)} chips ({sum(1 for _,l in val_ds.samples if l)} with sites)")
    
    # Weighted sampler to handle class imbalance
    pos_count = sum(l for _, l in train_ds.samples)
    neg_count = len(train_ds) - pos_count
    pos_weight = neg_count / max(pos_count, 1)
    weights = [pos_weight if l else 1.0 for _, l in train_ds.samples]
    sampler = torch.utils.data.WeightedRandomSampler(weights, len(weights), replacement=True)
    
    train_loader = DataLoader(train_ds, batch_size=args.batch, sampler=sampler)
    val_loader = DataLoader(val_ds, batch_size=args.batch, shuffle=False)
    
    # Model
    model = create_model().to(device)
    criterion = nn.BCEWithLogitsLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    
    # Train
    best_auc = 0
    os.makedirs(args.output, exist_ok=True)
    
    for epoch in range(args.epochs):
        train_loss, train_acc = train_epoch(model, train_loader, optimizer, criterion, device)
        val_loss, val_acc, val_auc, labels, preds = validate(model, val_loader, criterion, device)
        scheduler.step()
        
        pos_pred = sum(preds)
        pos_actual = sum(labels)
        print(f"Epoch {epoch+1:2d}: train_loss={train_loss:.3f} train_acc={train_acc:.3f} "
              f"val_loss={val_loss:.3f} val_acc={val_acc:.3f} val_auc={val_auc:.3f} "
              f"pred_pos={int(pos_pred)}/{len(preds)} actual={int(pos_actual)}")
        
        if val_auc > best_auc:
            best_auc = val_auc
            torch.save(model.state_dict(), os.path.join(args.output, "best.pt"))
            print(f"  → saved best (auc={val_auc:.4f})")
    
    print(f"\nBest val AUC: {best_auc:.4f}")
    print(f"Model saved to: {args.output}/best.pt")
    
    # Final evaluation
    model.load_state_dict(torch.load(os.path.join(args.output, "best.pt")))
    _, _, _, labels, preds = validate(model, val_loader, criterion, device)
    print(f"\nClassification Report:")
    print(classification_report(labels, preds, target_names=['background', 'archaeology']))


if __name__ == "__main__":
    main()
