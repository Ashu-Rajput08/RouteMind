import secrets
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient, TestServer
from serve import configure
from delivery_inference import parse_request
from delivery_example import example

class HostedTests(unittest.IsolatedAsyncioTestCase):
    async def test_demo_boundaries(self):
        env={"ROUTEMIND_KEY":secrets.token_hex(32),"RENDER_EXTERNAL_HOSTNAME":"routes.example.org"}
        headers={"Host":"routes.example.org","Origin":"https://routes.example.org"}
        with patch("delivery_api.Planner") as model:
            model.return_value.plan.return_value={"timing_ms":{"pipeline":1,"search":1,"search_budget":120},"fallback_used":False}
            async with TestClient(TestServer(configure(env))) as client:
                self.assertEqual((await client.get("/health")).status,200)
                self.assertEqual((await client.post("/v1/demo",headers=headers,json={})).status,400)
                self.assertEqual((await client.post("/v1/optimize",headers=headers,json=example())).status,200)
                self.assertEqual((await client.get("/v1/metrics",headers=headers)).status,401)
                self.assertEqual((await client.post("/v1/demo",headers={**headers,"Origin":"https://other.example.org"})).status,403)
                self.assertEqual((await client.post("/v1/demo",headers=headers)).status,200)
                self.assertEqual(model.return_value.plan.call_count,2)
                model.return_value.plan.assert_called_with(parse_request(example(70)))

    def test_reject_missing_secret(self):
        with self.assertRaises(ValueError):
            configure({})

    async def test_space_frame_and_private_routes(self):
        host="routemind-test.hf.space"
        for name in ("HF_SPACE_HOST","SPACE_HOST","RENDER_EXTERNAL_HOSTNAME"):
            env={"ROUTEMIND_KEY":secrets.token_hex(32),name:host}
            if name=="HF_SPACE_HOST":
                env[name]+=",example.org"
            frame={"Host":host,"Sec-Fetch-Site":"cross-site","Sec-Fetch-Dest":"iframe"}
            with patch("delivery_api.Planner"):
                async with TestClient(TestServer(configure(env))) as client:
                    incoming=await client.get("/",headers={**frame,"Sec-Fetch-Dest":"document"})
                    self.assertEqual(incoming.status,200)
                    if name=="RENDER_EXTERNAL_HOSTNAME":
                        self.assertEqual(incoming.headers["X-Frame-Options"],"DENY")
                        self.assertEqual((await client.get("/",headers=frame)).status,403)
                    else:
                        page=await client.get("/",headers=frame)
                        self.assertEqual(page.status,200)
                        self.assertNotIn("X-Frame-Options",page.headers)
                        self.assertIn("frame-ancestors https://huggingface.co;",page.headers["Content-Security-Policy"])
                    self.assertEqual((await client.post("/v1/demo",headers=frame)).status,403)
                    self.assertEqual((await client.post("/v1/optimize",headers={"Host":host},json={})).status,422)
                    self.assertEqual((await client.get("/v1/metrics",headers={"Host":host})).status,401)
                    self.assertEqual((await client.get("/",headers={"Host":"wrong.invalid"})).status,403)
