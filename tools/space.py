"""Stage only the public runtime. Publishing requires an explicit --publish flag."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import argparse
import json
import os
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]

def stage(dest):
    manifest=json.loads((ROOT/"app/release.json").read_bytes())
    paths=["README.md","Dockerfile",".dockerignore","docs/dashboard.png","docs/mobile.png",
           "app/release.json","app/adaptive_9802.zip"]
    for name,digest in manifest["files"].items():
        if not re.fullmatch(r"([a-z0-9_]+\.py|requirements\.lock|dashboard/(index\.html|planner\.css|planner\.js|example\.json))",name):
            raise ValueError(f"Unexpected release file {name}")
        if sha256((ROOT/"app"/name).read_bytes()).hexdigest()!=digest:
            raise ValueError(f"Release hash mismatch {name}")
        paths.append("app/"+name)
    for name in paths:
        source=ROOT/name
        if not source.resolve().is_relative_to(ROOT) or source.is_symlink():
            raise ValueError("Invalid release path")
        target=dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
    print(f"Staged {len(paths)} public files")
    return paths

def publish(folder,env,client):
    repo=env.get("HF_SPACE_ID","")
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+",repo) or not env.get("HF_TOKEN"):
        raise ValueError("Set HF_SPACE_ID to owner/space and configure the HF_TOKEN secret")
    client(token=env["HF_TOKEN"]).upload_folder(
        folder_path=str(folder),repo_id=repo,repo_type="space",
        commit_message="Deploy RouteMind "+env.get("GITHUB_SHA","local")[:12])

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--publish",action="store_true")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.output:
        if args.publish:
            parser.error("Publishing uses a clean temporary directory")
        args.output.mkdir(parents=True,exist_ok=False)
        stage(args.output)
    else:
        with TemporaryDirectory() as directory:
            stage(Path(directory))
            if args.publish:
                from huggingface_hub import HfApi
                publish(directory,os.environ,HfApi)
