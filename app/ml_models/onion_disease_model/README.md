# OnionCare AI – Local Onion Leaf Disease CNN Module

## Honest Status Notice
- **Local CNN checkpoint (`saved_model/onion_disease_model.pt`)**: **Not trained yet** because no local verified onion leaf dataset exists in this workspace.
- **Active Production Provider (Phase 5 default)**: `AI_PROVIDER=gemini` using Google Gemini Vision (`GEMINI_MODEL=gemini-3.8-flash` with fallbacks `gemini-3.5-flash`, `gemini-3.1-flash-lite`) via `app/services/gemini_vision_service.py`.
- We **never** fabricate fake datasets, synthetic images, fake metrics, or random fallback predictions. When `AI_PROVIDER=local_model` is enabled without a trained checkpoint, the API explicitly returns HTTP `503` (`MODEL_NOT_AVAILABLE`).

## Supported Target Classes (`class_labels.json`)
1. `Healthy`
2. `Purple Blotch`
3. `Downy Mildew`
4. `Stemphylium Blight`
5. `Botrytis Blight`

## Training Pipeline Architecture
- **Backbone**: PyTorch `MobileNetV2` transfer learning (`224x224` RGB input, ImageNet normalization, `Dropout(0.3)` + 5-class linear head).
- **Rationale**: Lightweight memory footprint, clean Python 3.11 Windows support, and fast CPU/GPU inference.
- **Data Hygiene (`dataset_loader.py`)**:
  - Verifies readability with Pillow (`img.verify()` + RGB decode) and skips corrupted images.
  - Computes SHA-256 hashes across all files to prevent duplicate leakage between train and validation splits.
  - Uses deterministic `seed=42` stratified split and applies random flip/rotation/color-jitter **only** to training samples.
  - Computes inverse-frequency class weights for `CrossEntropyLoss` to address class imbalance.

## How to Train Locally Once You Have Verified Images
1. Place license-verified onion leaf photos under:
   ```text
   datasets/raw/
     Healthy/
     Purple Blotch/
     Downy Mildew/
     Stemphylium Blight/
     Botrytis Blight/
   ```
2. Install PyTorch & torchvision in `venv` and run:
   ```cmd
   .\venv\Scripts\python.exe -m app.ml_models.onion_disease_model.train --dataset-dir datasets\raw --epochs 15 --seed 42
   ```
3. Set `AI_PROVIDER=local_model` in `.env`.
