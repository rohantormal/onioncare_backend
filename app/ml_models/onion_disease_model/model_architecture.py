"""PyTorch MobileNetV2 transfer-learning classifier for 5 onion leaf classes.

PyTorch + MobileNetV2 was chosen over TensorFlow for Python 3.11 Windows
compatibility, smaller runtime memory footprint, and lightweight deployment.
"""

from __future__ import annotations


def create_onion_disease_model(num_classes: int = 5, pretrained: bool = True):
    """Build a MobileNetV2 network with a custom dropout + linear classification head."""
    try:
        import torch.nn as nn
        from torchvision import models
    except ImportError as exc:
        raise RuntimeError("PyTorch and torchvision are required to instantiate the CNN model.") from exc

    weights = models.MobileNet_V2_Weights.DEFAULT if pretrained else None
    model = models.mobilenet_v2(weights=weights)
    in_features = model.classifier[1].in_features
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.3),
        nn.Linear(in_features, num_classes),
    )
    return model
