"""Fetch a few test clips without downloading whole archives: AI videos (Veo 3, Sora 2) and real/face-swapped videos."""
import zipfile
from pathlib import Path

from huggingface_hub import HfFileSystem, hf_hub_download, snapshot_download

OUT = Path(__file__).resolve().parent / "data/video"
fs = HfFileSystem()
for name in ("veo3", "sora2"):
    with fs.open(f"datasets/34data/gen-videos-{name}/data_001.zip", block_size=2**20) as f:
        z = zipfile.ZipFile(f)
        vids = [i for i in z.infolist() if i.filename.lower().endswith((".mp4", ".webm", ".mov"))]
        print(name, len(vids), "videos", vids[0].filename, flush=True)
        step = max(1, len(vids) // 12)
        for k, i in enumerate(sorted(vids[::step], key=lambda i: i.file_size)[:10]):
            (OUT / f"ai_{name}_{k}{Path(i.filename).suffix}").write_bytes(z.read(i))
p = Path(snapshot_download("UniDataPro/deepfake-videos-dataset", repo_type="dataset"))
for kind, sub in (("swap", "deepfake"), ("real", "video")):
    for f in sorted((p / sub).iterdir()):
        (OUT / f"{kind}_unidata_{f.stem}{f.suffix.lower()}").write_bytes(f.read_bytes())
print(sorted(x.name for x in OUT.iterdir()), flush=True)
