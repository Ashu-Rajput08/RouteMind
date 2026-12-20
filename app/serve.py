"""Container entry point. Supply a separate secret for each deployment."""
import os
import re
from aiohttp import web
from delivery_api import create_app

def configure(env):
    key=env.get("ROUTEMIND_KEY","")
    if not re.fullmatch("[0-9a-f]{64}",key):
        raise ValueError("Set ROUTEMIND_KEY to a random 64-character lowercase hex string")
    origin=env.get("PUBLIC_ORIGIN","").strip().lower()
    space=env.get("HF_SPACE_HOST") or env.get("SPACE_HOST")
    if not origin and space:
        origin="https://"+space.split(",")[0].strip().lower()
    if not origin and env.get("RENDER_EXTERNAL_HOSTNAME"):
        origin="https://"+env["RENDER_EXTERNAL_HOSTNAME"].lower()
    if origin and not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]{1,5})?",origin):
        raise ValueError("PUBLIC_ORIGIN must be an HTTPS origin without a path")
    return create_app(access_key=key, public_origin=origin, space=bool(space))

if __name__=="__main__":
    web.run_app(configure(os.environ),host="0.0.0.0",port=int(os.environ.get("PORT","8765")),access_log=None)
