import asyncio
import threading
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
import release
from delivery_api import create_app
from delivery_example import example
from delivery_inference import Planner,parse_request
from validator import validate


def client_for_tests():
    return TestClient(TestServer(create_app(access_key="unit-test")),headers={"Authorization":"Bearer unit-test"})


class APITests(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard_read_only(self):
        with patch("delivery_api.Planner") as p:
            async with client_for_tests() as client:
                for path,mime in (("/","text/html"),("/planner.js","text/javascript"),
                                  ("/planner.css","text/css"),("/example.json","application/json")):
                    r=await client.get(path)
                    self.assertEqual((r.status,r.content_type),(200,mime))
                    self.assertIn("default-src 'self'",r.headers["Content-Security-Policy"])
                    await r.read()
                sample=await r.json()
                self.assertEqual(sample["input"],example(70))
                case=parse_request(sample["input"])
                for key,metric in (("initial_routes","initial_distance"),("routes","final_distance")):
                    checked=validate(case,[v["stops"] for v in sample["result"][key]])
                    self.assertTrue(checked.valid)
                    self.assertEqual(checked.distance_tenths/10,sample["result"][metric])
                for path in ("/delivery_api.py","/reports/","/dashboard/"):
                    self.assertEqual((await client.get(path)).status,404)
                p.return_value.plan.assert_not_called()

    async def test_real_inference(self):
        with patch.object(release,"load_frozen_model",wraps=release.load_frozen_model) as load:
            async with client_for_tests() as client:
                health=await client.get("/health")
                self.assertEqual((await health.json())["model"],"adaptive_9802")
                for n in (50,200):
                    data=example(n)
                    response=await client.post("/v1/optimize",json=data)
                    result=await response.json()
                    self.assertEqual(response.status,200,result)
                    self.assertEqual(response.headers["Cache-Control"],"no-store")
                    checked=validate(parse_request(data),[r["stops"] for r in result["routes"]])
                    start=validate(parse_request(data),[r["stops"] for r in result["initial_routes"]])
                    self.assertTrue(start.valid)
                    self.assertEqual(result["initial_distance"],start.distance_tenths/10)
                    self.assertTrue(checked.valid)
                    self.assertEqual(result["final_distance"],checked.distance_tenths/10)
                    self.assertLessEqual(result["final_distance"],result["initial_distance"])
                    self.assertEqual(result["timing_ms"]["search_budget"],120)
                    self.assertFalse(result["fallback_reason"] and "error" in result["fallback_reason"])
                    print("Synthetic",n,result["initial_distance"],result["final_distance"],
                          result["savings_pct"],result["vans"],result["routes"][0]["stops"])
                bad=example()
                bad["capacity"]=1
                failed=await client.post("/v1/optimize",json=bad)
                self.assertEqual(failed.status,422)
                self.assertNotIn("routes",await failed.json())
                with patch("robustness.prepare",return_value=("no_start_found",None)):
                    failed=await client.post("/v1/optimize",json=example())
                    self.assertEqual((await failed.json())["error"],"no_start_found")
                self.assertEqual(load.call_count,1)

    async def test_input_boundary(self):
        with patch("delivery_api.Planner") as p:
            async with client_for_tests() as client:
                path="/v1/optimize"
                for status,data in [(400,b"{"),(400,b'{"a":1,"a":2}'),(413,b"x"*70000)]:
                    r=await client.post(path,data=data,headers={"Content-Type":"application/json"})
                    self.assertEqual(r.status,status)
                self.assertEqual((await client.post(path,data="bad")).status,415)
                bad=example()
                bad["customers"][1]["id"]=1
                for obj in [bad,dict(example(),model="other"),dict(example(),budget_ms=1000),
                            dict(example(),fleet=True),dict(example(),customers=[])]:
                    self.assertEqual((await client.post(path,json=obj)).status,422)
                p.return_value.plan.assert_not_called()

    async def test_busy_and_sanitized_errors(self):
        started,release=threading.Event(),threading.Event()
        def slow(case):
            started.set()
            release.wait(5)
            raise RuntimeError("private details")
        with patch("delivery_api.Planner") as p:
            p.return_value.plan.side_effect=slow
            async with client_for_tests() as client:
                path="/v1/optimize"
                first=asyncio.ensure_future(client.post(path,json=example()))
                try:
                    self.assertTrue(await asyncio.to_thread(started.wait,2))
                    self.assertTrue((await (await client.get("/health")).json())["busy"])
                    self.assertEqual((await client.post(path,json=example())).status,429)
                finally:
                    release.set()
                response=await first
                self.assertEqual(response.status,500)
                self.assertNotIn("private details",await response.text())

    def test_wrong_manifest(self):
        with patch("release.ORIGIN", "other"):
            with self.assertRaises(RuntimeError):
                Planner()
