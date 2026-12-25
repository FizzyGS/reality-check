"""Our own picture models, each looking in three places, with an answer for each tile of the picture.

Each model gives one probability for the whole view and one for each of 24 x 24 tiles. The tiles show how much of a
picture looks AI-made, which is how "Mixed" (a real photo with an AI background, for example) is told apart.
"""
import numpy as np
import torch
from PIL import Image

from phone_view import RESIZE, SIZE, to_tensor

GRID = 24


def places(img):
    """Views at the start, middle and end of the longer side."""
    s = RESIZE / min(img.size)
    img = img.resize((max(SIZE, round(img.width * s)), max(SIZE, round(img.height * s))), Image.BILINEAR)
    w, h = img.size
    cx, cy = (w - SIZE) // 2, (h - SIZE) // 2
    at = [(0, cy), (cx, cy), (w - SIZE, cy)] if w >= h else [(cx, 0), (cx, cy), (cx, h - SIZE)]
    return [img.crop((x, y, x + SIZE, y + SIZE)) for x, y in at]


def ai_part(tiles):
    """Share of the picture that looks AI-made, and the share that looks real, in blocks of 4 x 4 tiles."""
    t = np.asarray(tiles, np.float32).reshape(3, 6, 4, 6, 4).mean((2, 4))
    return float((t > 0.7).mean()), float((t < 0.3).mean())


class OurScan(torch.nn.Module):
    """Two models we trained on the same pictures: a small one (also on the phone) and a larger one, DINOv3 ViT-B/16 by Meta."""

    def __init__(self, folder, device):
        super().__init__()
        import timm
        from transformers import AutoModelForImageClassification

        self.m = AutoModelForImageClassification.from_pretrained(folder)
        self.tile = torch.nn.Linear(self.m.config.hidden_size, 1)
        self.tile.load_state_dict(torch.load(folder / "tile.pt", map_location="cpu"))
        self.vit = timm.create_model("vit_base_patch16_dinov3.lvd1689m", pretrained=False, num_classes=0, img_size=SIZE)
        wide = self.vit.num_features
        self.big_head, self.big_tile = torch.nn.Linear(2 * wide, 1), torch.nn.Linear(wide, 1)
        w = torch.load(folder / "big.pt", map_location="cpu")
        for part, name in ((self.vit, "vit."), (self.big_head, "head."), (self.big_tile, "tile.")):
            part.load_state_dict({k[len(name):]: v for k, v in w.items() if k.startswith(name)})
        self.device = device
        self.to(device).eval()

    @torch.no_grad()
    def forward(self, images):
        """Per picture: three view logits of the small and of the larger model, and the larger one's tile probabilities (3, 24, 24)."""
        x = torch.stack([to_tensor(v) for img in images for v in places(img)]).to(self.device)
        with torch.autocast(self.device, torch.bfloat16):
            small = self.m(pixel_values=x).logits[:, 0]
            z = self.vit.forward_features(x)
            tiles = z[:, self.vit.num_prefix_tokens :]
            big = self.big_head(torch.cat([z[:, 0], tiles.mean(1)], 1))[:, 0]
            t = self.big_tile(tiles)[..., 0]
        out = lambda v: v.float().view(-1, 3).cpu().numpy()
        return out(small), out(big), torch.sigmoid(t.float()).view(-1, 3, GRID, GRID).cpu().numpy()
