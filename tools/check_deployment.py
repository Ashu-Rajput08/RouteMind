"""Offline checks for deployment manifests and safe Space staging."""
import tempfile
from pathlib import Path
from unittest.mock import Mock
import yaml
from space import ROOT, stage, publish

def check():
    def read(name):
        return (ROOT/name).read_text(encoding="utf-8")
    meta=yaml.safe_load(read("README.md").split("---",2)[1])
    assert meta["sdk"]=="docker" and meta["app_port"]==8765
    assert "EXPOSE 8765" in read("Dockerfile")
    app=yaml.safe_load(read("render.yaml"))["services"][0]
    assert app["autoDeployTrigger"]=="checksPass" and app["branch"]=="main"
    assert app["runtime"]=="docker" and app["healthCheckPath"]=="/health"
    assert app["envVars"]==[{"key":"ROUTEMIND_KEY","sync":False}]
    jobs=yaml.safe_load(read(".github/workflows/checks.yml"))["jobs"]
    deploy=jobs["publish-space"]
    assert deploy["needs"]=="verify" and "refs/heads/main" in deploy["if"]
    assert "HF_TOKEN" not in str(jobs["verify"])
    with tempfile.TemporaryDirectory() as tmp:
        paths=stage(Path(tmp))
        assert "app/adaptive_9802.zip" in paths and "app/serve.py" in paths
        assert all(not p.startswith((".git","tests/","research/","tools/")) for p in paths)
        client=Mock()
        try:
            publish(tmp,{},client)
        except ValueError:
            pass
        else:
            raise AssertionError("Missing credentials accepted")
        client.assert_not_called()
        publish(tmp,{"HF_SPACE_ID":"sample/RouteMind","HF_TOKEN":"mock"},client)
        args=client.return_value.upload_folder.call_args.kwargs
        assert args["repo_type"]=="space" and args["repo_id"]=="sample/RouteMind"
        assert args["folder_path"]==tmp
    print("Deployment checks passed. No network calls made.")

if __name__=="__main__":
    check()
