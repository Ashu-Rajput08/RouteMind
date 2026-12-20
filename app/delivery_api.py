"""Local HTTP entry point. One bounded worker, no request storage."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from aiohttp import web
from delivery_inference import Planner, parse_request, InputError, MODEL, BUDGET
from route_ops import local_key, Monitor, controls, headers, PORT

MAX_BYTES=65536


def unique(pairs):
    obj=dict(pairs)
    if len(pairs)!=len(obj):
        raise ValueError("Duplicate JSON key")
    return obj


def reply(data,status=200):
    return web.json_response(data,status=status,headers={"Cache-Control":"no-store"})


def error(status,code,message):
    return reply(dict(error=code,message=message),status)


def create_app(*,access_key=None,public_origin='',space=False):
    monitor=Monitor()
    demo_limit=Monitor()
    guard=controls(local_key() if access_key is None else access_key,monitor,public_origin,space)
    executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="planner")
    pending=None
    planner=None

    async def lifecycle(app):
        nonlocal planner
        try:
            planner=await asyncio.get_running_loop().run_in_executor(executor,Planner)
            yield
        finally:
            executor.shutdown(wait=True,cancel_futures=True)

    async def health(request):
        return reply(dict(status="ready",model=MODEL,version="v2",service="routemind-local-17",search_budget_ms=BUDGET,
                          busy=pending is not None and not pending.done()))

    async def metrics(request):
        return reply(monitor.snapshot())

    async def demo(request):
        if request.can_read_body or request.headers.get("Transfer-Encoding"):
            return error(400,"unexpected_body","The demo accepts no input.")
        if not demo_limit.allow():
            return error(429,"rate_limit","The demo is busy. Try again in a minute.")
        from delivery_example import example
        return await plan_request(example(70))

    async def optimize(request):
        if request.content_type!="application/json" or request.headers.get("Content-Encoding"):
            return error(415,"content_type","Send uncompressed application/json.")
        if request.content_length is None:
            return error(411,"length_required","Content-Length is required.")
        if request.content_length>MAX_BYTES:
            return error(413,"too_large","Maximum request size is 64 KiB.")
        try:
            raw=await asyncio.wait_for(request.read(),timeout=5)
            body=json.loads(raw.decode("utf-8"),object_pairs_hook=unique)
        except asyncio.TimeoutError:
            return error(408,"timeout","Request body timed out.")
        except web.HTTPRequestEntityTooLarge:
            return error(413,"too_large","Maximum request size is 64 KiB.")
        except (ValueError,RecursionError):
            return error(400,"invalid_json","Expected UTF-8 JSON with unique field names.")
        return await plan_request(body)

    async def plan_request(body):
        nonlocal pending
        try:
            case=parse_request(body)
            if pending is not None and not pending.done():
                return error(429,"busy","One plan is running. Retry shortly.")
            # Do not release the slot on a client disconnect until the worker exits.
            task=asyncio.get_running_loop().run_in_executor(executor,planner.plan,case)
            pending=task
            def release(done):
                nonlocal pending
                if pending is done:
                    pending=None
                if not done.cancelled():
                    done.exception()
            task.add_done_callback(release)
            result=await asyncio.shield(task)
            monitor.completed(result)
            return reply(result)
        except InputError as exc:
            return error(422,exc.code,str(exc))
        except Exception:
            return error(500,"planning_failed","Could not produce a verified response.")

    async def dashboard(request):
        # Serve only these four public assets, never the project directory.
        assets={"/":"index.html","/planner.js":"planner.js",
                "/planner.css":"planner.css","/example.json":"example.json"}
        path=Path(__file__).resolve().parent/"dashboard"/assets[request.path]
        mime={".html":"text/html",".js":"text/javascript",".css":"text/css",".json":"application/json"}
        return web.FileResponse(path,headers={"Content-Type":mime[path.suffix]+"; charset=utf-8",
            "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
            "Referrer-Policy":"no-referrer",
            "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})

    app=web.Application(client_max_size=MAX_BYTES+1,handler_args={"auto_decompress":False},
                        middlewares=[guard])
    app.on_response_prepare.append(headers)
    if space:
        async def space_frame(request,response):
            if request.path=="/" and response.status==200 and "Content-Security-Policy" in response.headers:
                response.headers.pop("X-Frame-Options",None)
                response.headers.pop("Cross-Origin-Resource-Policy",None)
                response.headers["Content-Security-Policy"]=response.headers["Content-Security-Policy"].replace(
                    "frame-ancestors 'none'", "frame-ancestors https://huggingface.co")
        app.on_response_prepare.append(space_frame)
    app.cleanup_ctx.append(lifecycle)
    for path in ("/","/planner.js","/planner.css","/example.json"):
        app.router.add_get(path,dashboard)
    app.router.add_get("/health",health)
    app.router.add_post("/v1/demo",demo,name="demo")
    app.router.add_get("/v1/metrics",metrics,name="metrics")
    app.router.add_post("/v1/optimize",optimize,name="optimize")
    return app


if __name__=="__main__":
    web.run_app(create_app(),host="127.0.0.1",port=PORT,access_log=None,print=print)
