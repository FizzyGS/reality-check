"""Export the phone model to ONNX (8-bit weights) and copy it into the Android app.

Usage: python bench/export_phone.py <model folder or Hugging Face id> <version> <likely_real edge> <likely_ai edge> <video likely_ai edge>
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForImageClassification

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT.parent / "android/app/src/main/assets"


class Net(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, pixel_values):
        return self.m(pixel_values=pixel_values).logits


src, version = sys.argv[1:3]
lo, hi, video_hi = map(float, sys.argv[3:6])
m = Net(AutoModelForImageClassification.from_pretrained(src, attn_implementation="eager").eval())
x = torch.randn(1, 3, 384, 384)
full = ROOT / "phone_fp32.onnx"
torch.onnx.export(m, (x,), full, input_names=["pixel_values"], output_names=["logit"], opset_version=17, dynamo=False)
ASSETS.mkdir(parents=True, exist_ok=True)
small = ASSETS / "phone_model.onnx"
quantize_dynamic(full, small, weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul"], per_channel=True)
(ASSETS / "phone_model.json").write_text(json.dumps({"version": version, "likely_real": lo, "likely_ai": hi, "video_likely_real": 0.0, "video_likely_ai": video_hi}))
with torch.no_grad():
    a = m(x).item()
b, c = (float(ort.InferenceSession(str(f)).run(None, {"pixel_values": x.numpy()})[0].ravel()[0]) for f in (full, small))
print(f"torch {a:.4f} | onnx {b:.4f} | 8-bit {c:.4f} | {small.stat().st_size / 1e6:.0f} MB")
assert np.isclose(a, b, atol=1e-2)
