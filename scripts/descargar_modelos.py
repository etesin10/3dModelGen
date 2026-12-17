"""Descarga (o completa) los modelos que necesita el pipeline, con varias conexiones en paralelo.

  python descargar_modelos.py            # descarga lo que falte
  python descargar_modelos.py --comprobar  # solo dice que falta
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import os
import sys
from pathlib import Path

import requests

MODELS = Path(os.environ.get("COMFY_MODELS", r"C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Shared\models"))
HF = "https://huggingface.co/"
FILES = {
    "diffusion_models/trellis_2_int8_convrot.safetensors": "Comfy-Org/TRELLIS.2/resolve/main/diffusion_models/trellis_2_int8_convrot.safetensors",
    "vae/trellis_2_shape_vae_bf16.safetensors": "Comfy-Org/TRELLIS.2/resolve/main/vae/trellis_2_shape_vae_bf16.safetensors",
    "vae/trellis_2_texture_vae_bf16.safetensors": "Comfy-Org/TRELLIS.2/resolve/main/vae/trellis_2_texture_vae_bf16.safetensors",
    "clip_vision/dino_v3_L_naf_fp32.safetensors": "Comfy-Org/Pixal3D/resolve/main/clip_vision/dino_v3_L_naf_fp32.safetensors",
    "background_removal/birefnet.safetensors": "Comfy-Org/BiRefNet/resolve/main/background_removal/birefnet.safetensors",
}
CHUNK = 64 * 1024 * 1024


def remote_size(url: str) -> int:
    r = requests.head(url, allow_redirects=True, timeout=60)
    r.raise_for_status()
    return int(r.headers.get("x-linked-size") or r.headers["content-length"])


def fetch_range(url: str, path: Path, start: int, end: int) -> None:
    for attempt in range(5):
        try:
            with requests.get(url, headers={"Range": f"bytes={start}-{end}"}, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(path, "r+b") as f:
                    f.seek(start)
                    pos = start
                    for block in r.iter_content(1024 * 1024):
                        f.write(block)
                        pos += len(block)
                if pos == end + 1:
                    return
        except requests.RequestException:
            pass
    raise RuntimeError(f"fallo el rango {start}-{end} de {path.name}")


def download(rel: str, repo_path: str, workers: int) -> None:
    dst = MODELS / rel
    url = HF + repo_path
    size = remote_size(url)
    if dst.exists() and dst.stat().st_size == size:
        print(f"OK   {rel}")
        return
    part = dst.with_suffix(dst.suffix + ".part")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(part, "wb") as f:
        f.truncate(size)
    ranges = [(s, min(s + CHUNK, size) - 1) for s in range(0, size, CHUNK)]
    print(f"DESC {rel} ({size / 1e9:.2f} GB, {len(ranges)} trozos)")
    with cf.ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda r: fetch_range(url, part, *r), ranges))
    if dst.exists():
        dst.unlink()
    part.rename(dst)
    print(f"OK   {rel}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--comprobar", action="store_true")
    ap.add_argument("--conexiones", type=int, default=16)
    a = ap.parse_args()
    missing = 0
    for rel, rp in FILES.items():
        if a.comprobar:
            ok = (MODELS / rel).exists() and (MODELS / rel).stat().st_size == remote_size(HF + rp)
            print(("OK   " if ok else "FALTA ") + rel)
            missing += not ok
        else:
            download(rel, rp, a.conexiones)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
