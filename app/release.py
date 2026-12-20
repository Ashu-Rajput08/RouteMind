"""V2 serves the pinned V1 policy. It needs no training or evaluation folders."""
from hashlib import sha256
from pathlib import Path
import json
import io
import platform
from importlib.metadata import version

ROOT=Path(__file__).resolve().parent
ORIGIN="fceaae042346ab1c18924e5e2517d3c5cab506ce0a0c4a159e609a82c30a3ecf"
WEIGHT="daa84781aae1c93c4e9ecafd894a9010281c7aae477f2b53dc1480e14dabc1b4"


def verify():
    manifest=json.loads((ROOT/"release.json").read_text())
    if manifest["origin"]!=ORIGIN or manifest["python"]!=platform.python_version():
        raise RuntimeError("Release environment mismatch")
    for package,pin in manifest["dependencies"].items():
        if version(package) not in ({pin,pin+"+cpu"} if package=="torch" else {pin}):
            raise RuntimeError("Dependency mismatch: "+package)
    for name,digest in manifest["files"].items():
        if sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
            raise RuntimeError("Release mismatch: "+name)
    raw=(ROOT/"adaptive_9802.zip").read_bytes()
    if sha256(raw).hexdigest()!=WEIGHT:
        raise RuntimeError("Model mismatch")
    return raw


def load_frozen_model():
    raw=verify()
    import torch
    from sb3_contrib import MaskablePPO
    torch.set_num_threads(1)
    return MaskablePPO.load(io.BytesIO(raw),device="cpu")
