"""Exercise the optional stdio bridge with an isolated local model double."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from freefall import mcp as bridge

ROOT = Path(__file__).resolve().parents[1]
PNG = base64.b64encode((ROOT / "benchmark" / "desktop.png").read_bytes()).decode()


class BridgeTests(unittest.TestCase):
    def test_bad_inputs_do_not_call_a_model(self):
        with patch.object(bridge.model, "chat") as chat:
            for data in ("file:///etc/passwd", PNG[:32], "A" * 64, "A" * (bridge.MAX_BASE64 + 1)):
                with self.assertRaises(bridge.model.ModelError):
                    bridge.point("target", data)
            chat.assert_not_called()

    def test_decline_has_no_side_effects(self):
        with patch("freefall.native.Session") as session, patch.object(
                bridge, "approve", return_value=False) as approve:
            with self.assertRaises(bridge.model.ModelError):
                bridge.draft("bad\u202e text")
            approve.assert_not_called()
            self.assertEqual(bridge.draft("hello"), {"created": False})
            approve.assert_called_once_with("hello")
            session.assert_not_called()

    def test_fresh_pad_only(self):
        with patch("freefall.native.Session") as session, patch.object(
                bridge, "approve", return_value=True) as approve:
            run = session.return_value.run
            run.side_effect = [{"id": "new"}, {"text": "occupied"}]
            with self.assertRaises(bridge.model.ModelError):
                bridge.draft("hello")
            self.assertEqual(run.call_count, 2)
            run.reset_mock()
            run.side_effect = [{"id": "new"}, {"text": "", "frame": "abc"},
                               {"after": "hello", "token": "token"}, {"verified": True}]
            self.assertEqual(bridge.draft("hello"), dict(created=True, verified=True, saved=False))
            self.assertEqual(approve.call_count, 2)
            self.assertEqual([c.args for c in run.call_args_list], [
                ("scratch", {}), ("observe", {"id": "new"}),
                ("plan", dict(frame="abc", action="append", mode="direct", text="hello")),
                ("apply", dict(token="token", confirm=True)),
            ])


class MockModel(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.calls.append((self.path, self.headers.get("Authorization")))
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps({"choices": [{"message": {"content": '{"x":500,"y":350}'}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Install optional SDK per docs/MCP.md")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_with_official_client(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with HTTPServer(("127.0.0.1", 0), MockModel) as model:
            model.calls = []
            threading.Thread(target=model.serve_forever, daemon=True).start()
            params = StdioServerParameters(
                command=sys.executable, args=["-I", str(ROOT / "freefall" / "mcp.py")],
                cwd=str(ROOT.parent),
                env={"FREEFALL_LOCAL_URL": f"http://127.0.0.1:{model.server_port}/v1",
                     "OPENROUTER_API_KEY": "test-do-not-transmit"},
            )
            try:
                async with stdio_client(params) as streams, ClientSession(*streams) as client:
                    self.assertEqual((await client.initialize()).serverInfo.name, "freefall")
                    names = {tool.name for tool in (await client.list_tools()).tools}
                    self.assertEqual(names, {"freefall_point", "freefall_test_point", "freefall_hardware"})
                    check = await client.call_tool("freefall_hardware", {})
                    self.assertFalse(check.isError, check.content)
                    self.assertIn("memory", check.structuredContent)
                    self.assertTrue(check.structuredContent["recommendation"])
                    for name, args in [
                        ("freefall_draft", {"text": "test", "confirm": True}),
                        ("freefall_point", {"task": "test", "path": "secret.png"}),
                        ("freefall_point", {"task": "test", "png_base64": "A" * 44, "mode": "cloud"}),
                        ("freefall_test_point", {"approve": True}),
                    ]:
                        self.assertTrue((await client.call_tool(name, args)).isError)
                    self.assertEqual(model.calls, [])
                    result = await client.call_tool("freefall_test_point", {})
                    self.assertFalse(result.isError, result.content)
                    self.assertTrue(result.structuredContent["hit"])
                    result = await client.call_tool("freefall_point", {"task": "test", "png_base64": PNG})
                    self.assertFalse(result.isError, result.content)
                    point = result.structuredContent
                    self.assertEqual((point["x"], point["y"], point["clicked"]), (600, 238, False))
                    self.assertEqual(model.calls, [("/v1/chat/completions", None)] * 2)
            finally:
                model.shutdown()

    @unittest.skipUnless(os.name == "nt", "Windows-only scratchpad")
    async def test_no_client_confirmation_field(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=sys.executable,
            args=["-I", str(ROOT / "freefall" / "mcp.py"), "--allow-drafts"])
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            schema = tools["freefall_draft"].inputSchema
            self.assertEqual(list(schema["properties"]), ["text"])
            self.assertFalse(schema["additionalProperties"])
            result = await client.call_tool("freefall_draft", {"text": "hello", "approve": True})
            self.assertTrue(result.isError)
