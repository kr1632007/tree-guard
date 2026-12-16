# TREE GUARD AI Models Directory

## Current Status
No pretrained proprietary or fabricated weights are bundled in this repository. Without trained ONNX weights, `ai/inference/classifier.py` strictly returns `UNKNOWN` for species classification while still computing real OpenCV image quality, EXIF GPS metadata, Excess Green canopy index, and stress indicators.

## Openly Licensed Datasets for Training
You can build a multi-species dataset from these open-access botanical collections covering South Indian / tropical timber and homestead tree species:
1. **Pl@ntNet-300K** (`CC-BY-4.0`, Zenodo / Kaggle) — botanical bark, leaf, and whole-tree photographs.
2. **iNaturalist Open Research-Grade Dataset** (`CC0` / `CC-BY` filtered exports via GBIF) — search Kanniyakumari target species:
   - `Tectona grandis` (Teak)
   - `Cocos nucifera` (Coconut)
   - `Artocarpus heterophyllus` (Jackfruit)
   - `Mangifera indica` (Mango)
   - `Swietenia mahagoni` (Mahogany)
   - `Dalbergia latifolia` (Rosewood)
   - `Azadirachta indica` (Neem)
   - `Tamarindus indica` (Tamarind)
3. **LeafSnap Dataset** (MIT / public research release).

## Reproducible Training & Export
```bash
pip install torch torchvision onnx onnxruntime
python ai/training/train_mobilenet.py --data-dir ./dataset --epochs 20 --out-dir ./ai/models
python ai/training/validate_onnx.py --model ./ai/models/mobilenet_v3_trees.onnx --labels ./ai/models/species_labels.json --val-dir ./dataset/val
```
Then set `AI_MODEL_PATH=./ai/models/mobilenet_v3_trees.onnx` and `AI_LABELS_PATH=./ai/models/species_labels.json` in `backend/.env`.
