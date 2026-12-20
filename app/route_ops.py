"""Request controls. Never persist payloads, results or identifiers."""
from collections import Counter,deque
import os
from pathlib import Path
import secrets
from time import monotonic
from aiohttp import web

HOME=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"RouteMind"
KEYFILE=HOME/"planner.key"
LIMIT=30
PORT=8765


def local_key():
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not KEYFILE.exists():
        try:
            with os.fdopen(os.open(KEYFILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    key=KEYFILE.read_text().strip()
    if len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
        raise RuntimeError("Invalid local key file")
    return key


class Monitor:
    def __init__(self):
        self.started=monotonic()
        self.counts=Counter()
        self.latency=deque(maxlen=100)
        self.attempts=deque()

    def allow(self):
        now=monotonic()
        while self.attempts and now-self.attempts[0]>=60:
            self.attempts.popleft()
        if len(self.attempts)>=LIMIT:
            return False
        self.attempts.append(now)
        return True

    def completed(self,result):
        timing=result["timing_ms"]
        self.latency.append(timing["pipeline"])
        self.counts["plans"]+=1
        self.counts["fallback"]+=int(result["fallback_used"])
        self.counts["search_over"]+=int(timing["search"]>timing["search_budget"])
        self.counts["pipeline_over"]+=int(timing["pipeline"]>timing["search_budget"])

    def snapshot(self):
        values=sorted(self.latency)
        n=len(values)
        return dict(uptime_seconds=int(monotonic()-self.started),
                    **{k:self.counts[k] for k in ("requests","plans","fallback","search_over","pipeline_over",
                                                 "denied","invalid","limited","failed")},
                    sample_count=n,mean_ms=round(sum(values)/n,2) if n else None,
                    p95_ms=values[(95*n-1)//100] if n else None)


def controls(key,monitor,public_origin='',space=False):
    if not key:
        raise ValueError("Access key required")
    def reject(code,message):
        monitor.counts["limited" if code==429 else "denied"]+=1
        return web.json_response(dict(error="rate_limit" if code==429 else "access_denied",
                                      message=message),status=code)

    @web.middleware
    async def guard(request,handler):
        host=request.headers.get("Host","").lower()
        allowed={f"127.0.0.1:{request.transport.get_extra_info('sockname')[1]}",
                 f"localhost:{request.transport.get_extra_info('sockname')[1]}"}
        expected="http://"+host
        if public_origin:
            if request.path!="/health":
                allowed=set()
            allowed.add(public_origin[8:])
            expected=public_origin
        origin=request.headers.get("Origin")
        # Allow visitors to follow a public link. Only Spaces can frame the dashboard.
        navigation=(request.method=="GET" and request.path=="/" and
                    (request.headers.get("Sec-Fetch-Dest")=="document" or
                     (space and request.headers.get("Sec-Fetch-Dest")=="iframe")))
        if (host not in allowed or len(request.headers.getall("Host",[]))!=1
                or (origin is not None and origin!=expected)
                or (request.headers.get("Sec-Fetch-Site") in ("cross-site","same-site") and not navigation)):
            return reject(403,"Unrecognized host or origin.")
        route=request.match_info.route.name
        if route=="metrics":
            auth=request.headers.getall("Authorization",[])
            if (len(auth)!=1 or not secrets.compare_digest(auth[0].encode("utf-8","replace"),
                                                          ("Bearer "+key).encode())):
                return reject(401,"Enter the access key.")
        if route in ("optimize","demo"):
            monitor.counts["requests"]+=1
            if route=="optimize" and not monitor.allow():
                return reject(429,"Planning limit reached. Try again in one minute.")
        response=await handler(request)
        if route in ("optimize","demo") and response.status>=400:
            code=response.status
            monitor.counts["failed" if code>=500 else "limited" if code==429 else "invalid"]+=1
        return response
    return guard


async def headers(request,response):
    response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                             "Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
                             "Cross-Origin-Resource-Policy":"same-origin",
                             "Permissions-Policy":"camera=(), microphone=(), geolocation=()"})
    response.headers.pop("Server",None)
