"""Refresh reviewed source hashes only. The trained model digest stays pinned separately."""
from pathlib import Path
from hashlib import sha256
import json

base=Path(__file__).resolve().parents[1]/"app"
path=base/"release.json"
manifest=json.loads(path.read_bytes())
files=[*base.glob("*.py"),base/"requirements.lock",*base.joinpath("dashboard").glob("*")]
manifest["files"]={p.relative_to(base).as_posix():sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
path.write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
