"""Windows local lifecycle commands. Only 'key' prints the private access key."""
import argparse
import asyncio
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from route_ops import HOME, PORT, local_key

ROOT=Path(__file__).resolve().parent
URL=f"http://127.0.0.1:{PORT}"
CONTROL=HOME/"instance-v2"
SERVICE="routemind-local-17"


def request(path,auth=False,body=None):
    conn=HTTPConnection("127.0.0.1",PORT,timeout=5)
    headers={"Authorization":"Bearer "+local_key()} if auth else {}
    if body is not None:
        headers["Content-Type"]="application/json"
    try:
        conn.request("GET" if body is None else "POST",path,body=body,headers=headers)
        response=conn.getresponse()
        if response.status!=200:
            raise RuntimeError(f"Local service returned HTTP {response.status}")
        return json.loads(response.read())
    finally:
        conn.close()


def status():
    try:
        health=request("/health")
    except ConnectionRefusedError:
        return None
    if health.get("service")!=SERVICE or health.get("version")!="v2":
        raise RuntimeError("Another service occupies the local port")
    return health


async def serve(marker):
    from aiohttp import web
    from delivery_api import create_app
    runner=web.AppRunner(create_app(),access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner,"127.0.0.1",PORT).start()
        while marker is None or running(marker):
            await asyncio.sleep(1)
    finally:
        await runner.cleanup()

def running(marker):
    try:
        return CONTROL.read_text()==marker
    except FileNotFoundError:
        return False


def supervise(marker):
    # One worker, bounded recovery. An intentional stop removes the run marker.
    try:
        for delay in (0,1,2,4):
            if delay:
                time.sleep(delay)
            if not running(marker):
                return
            code=subprocess.call([sys.executable,"-B",str(ROOT/"manage.py"),"worker",marker],cwd=ROOT)
            if not code or not running(marker):
                return
        raise RuntimeError("Recovery limit reached")
    finally:
        if running(marker):
            CONTROL.unlink()


def start():
    if status():
        print("Already running",URL)
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",PORT))
    from release import verify
    verify()
    local_key()
    marker=secrets.token_hex(16)
    with CONTROL.open("x") as f:
        f.write(marker)
    proc=subprocess.Popen([sys.executable,"-B",str(ROOT/"manage.py"),"supervise",marker],
        cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError("Startup failed. Run manage.py serve in a terminal for diagnostics.")
        if status():
            print("Ready",URL)
            return
        time.sleep(.5)
    raise RuntimeError("Startup timeout. Check manage.py status before restarting.")


def stop():
    if not CONTROL.exists():
        if not status():
            print("Already stopped")
            return
        raise RuntimeError("Unmanaged server. Stop it from its own terminal.")
    CONTROL.unlink()
    for _ in range(60):
        if not status():
            print("Stopped")
            return
        time.sleep(.25)
    raise RuntimeError("Service did not stop. No process was killed.")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["start","stop","restart","serve","status","key","metrics","check","smoke","worker","supervise"])
    parser.add_argument("marker",nargs="?")
    args=parser.parse_args()
    cmd=args.command
    if cmd=="key":
        print(local_key())
    elif cmd=="check":
        from release import verify
        verify()
        print("V2 package and frozen policy verified")
    elif cmd=="status":
        print(status() or "Stopped")
    elif cmd=="serve":
        asyncio.run(serve(None))
    elif cmd in ("worker","supervise"):
        if not args.marker or not running(args.marker):
            raise RuntimeError("No active run marker")
        if cmd=="worker":
            asyncio.run(serve(args.marker))
        else:
            supervise(args.marker)
    elif cmd in ("stop","start","restart"):
        if cmd!="start":
            stop()
        if cmd!="stop":
            start()
    else:
        if not status():
            raise RuntimeError("Service is stopped")
        if cmd=="metrics":
            print(json.dumps(request("/v1/metrics",True),indent=2))
        else:
            from delivery_example import example
            from delivery_inference import parse_request
            from validator import validate
            payload=example(70)
            result=request("/v1/optimize",True,json.dumps(payload))
            for k,cost in (("initial_routes","initial_distance"),("routes","final_distance")):
                checked=validate(parse_request(payload),[r["stops"] for r in result[k]])
                if not checked.valid or checked.distance_tenths/10!=result[cost]:
                    raise RuntimeError("Smoke check failed")
            print("Synthetic check passed",result["model"],result["customers"],result["savings_pct"])


if __name__=="__main__":
    main()
