import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
from delivery_api import create_app
from delivery_example import example
from route_ops import Monitor,LIMIT


class OpsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        mock=patch("delivery_api.Planner")
        self.addCleanup(mock.stop)
        self.model=mock.start().return_value
        self.client=TestClient(TestServer(create_app(access_key="test-key")))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.headers={"Authorization":"Bearer test-key"}

    async def stats(self):
        r=await self.client.get("/v1/metrics",headers=self.headers)
        self.assertEqual(r.status,200)
        return await r.json()

    async def test_denial_before_inference(self):
        for path in ("/v1/metrics",):
            method="GET" if path.endswith("metrics") else "POST"
            for auth in ({},{"Authorization":"Bearer wrong"}):
                r=await self.client.request(method,path,headers=auth)
                self.assertEqual(r.status,401)
                self.assertEqual(r.headers["Cache-Control"],"no-store")
        for headers in ({"Origin":"https://untrusted.invalid"},{"Host":"untrusted.invalid"},
                        {"Sec-Fetch-Site":"cross-site"}):
            r=await self.client.post("/v1/optimize",json=example(),headers={**self.headers,**headers})
            self.assertEqual(r.status,403)
        self.model.plan.assert_not_called()
        self.assertEqual((await self.stats())["denied"],5)

    async def test_bounded_rate(self):
        for _ in range(LIMIT):
            r=await self.client.post("/v1/optimize",json={})
            self.assertEqual(r.status,422)
        r=await self.client.post("/v1/optimize",json=example())
        self.assertEqual(r.status,429)
        self.assertEqual((await self.stats())["limited"],1)
        self.model.plan.assert_not_called()

    async def test_no_recorded_input(self):
        self.model.plan.return_value=dict(routes=["private-marker"],fallback_used=True,
                                        timing_ms=dict(pipeline=144,search=110,search_budget=120))
        r=await self.client.post("/v1/optimize",json=example())
        self.assertEqual(r.status,200)
        data=await self.stats()
        self.assertEqual(data["requests"],1)
        self.assertEqual(data["plans"],1)
        self.assertEqual(data["fallback"],1)
        self.assertEqual(data["pipeline_over"],1)
        self.assertEqual(data["search_over"],0)
        self.assertNotIn("private-marker",str(data))
        self.assertNotIn("test-key",str(data))
        self.assertNotIn("customers",str(data))

    def test_rolling_window(self):
        m=Monitor()
        for i in range(102):
            m.completed(dict(timing_ms=dict(pipeline=i,search=1,search_budget=120),fallback_used=False))
        self.assertEqual(m.snapshot()["sample_count"],100)
        self.assertEqual(m.snapshot()["p95_ms"],96)
        with patch("route_ops.monotonic",return_value=1):
            for _ in range(LIMIT):
                self.assertTrue(m.allow())
            self.assertFalse(m.allow())
        with patch("route_ops.monotonic",return_value=61):
            self.assertTrue(m.allow())
