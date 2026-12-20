from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def check():
    def read(name):
        return (ROOT / name).read_text(encoding="utf-8")

    assert "EXPOSE 8765" in read("Dockerfile")

    app = yaml.safe_load(read("render.yaml"))["services"][0]

    assert app["autoDeployTrigger"] == "checksPass"
    assert app["branch"] == "main"
    assert app["runtime"] == "docker"
    assert app["healthCheckPath"] == "/health"
    assert app["envVars"] == [
        {"key": "ROUTEMIND_KEY", "sync": False}
    ]

    jobs = yaml.safe_load(
        read(".github/workflows/checks.yml")
    )["jobs"]

    assert "verify" in jobs

    print("Deployment checks passed.")


if __name__ == "__main__":
    check()
if __name__=="__main__":
    check()
