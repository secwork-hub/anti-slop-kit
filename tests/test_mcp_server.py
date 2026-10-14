#!/usr/bin/env python3
"""Tests for the MCP stdio server. Standard library only."""

import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "aslint" / "mcp_server.py"

SLOP_TEXT = (
    "This document utilizes seamless solutions to facilitate robust "
    "outcomes. We leverage cutting-edge technologies to empower users."
)
CLEAN_TEXT = "The proxy restarts after a config change."


def run_server(messages, timeout=180):
    """Feed messages (dicts or raw strings) to the server, close stdin,
    return (proc, replies). Replies are decoded JSON objects/arrays."""
    lines = [m if isinstance(m, str) else json.dumps(m) for m in messages]
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="\n".join(lines) + "\n",
        capture_output=True, text=True, cwd=str(ROOT), timeout=timeout)
    replies = [json.loads(line) for line in proc.stdout.splitlines()
               if line.strip()]
    return proc, replies


def by_id(replies, mid):
    for reply in replies:
        if isinstance(reply, dict) and reply.get("id") == mid:
            return reply
    raise AssertionError("no reply with id %r in %r" % (mid, replies))


def tool_payload(reply):
    """Decode the JSON text payload of a tools/call result."""
    return json.loads(reply["result"]["content"][0]["text"])


class TestProtocol(unittest.TestCase):

    def test_initialize_echoes_supported_protocol(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05"}},
        ])
        result = by_id(replies, 1)["result"]
        self.assertEqual(result["protocolVersion"], "2024-11-05")
        self.assertEqual(result["serverInfo"]["name"], "anti-slop-kit")
        self.assertIn("tools", result["capabilities"])

    def test_initialize_falls_back_for_unknown_protocol(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "1999-01-01"}},
        ])
        result = by_id(replies, 1)["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")

    def test_tools_list(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        ])
        tools = by_id(replies, 1)["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"slop_lint_text", "slop_lint_file",
                                 "slop_validate_rewrite",
                                 "slop_transmit_check"})
        for tool in tools:
            self.assertIn("inputSchema", tool)

    def test_unknown_method(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "bogus/method"},
        ])
        self.assertEqual(by_id(replies, 1)["error"]["code"], -32601)

    def test_unknown_tool(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "nope", "arguments": {}}},
        ])
        self.assertEqual(by_id(replies, 1)["error"]["code"], -32602)

    def test_bad_tool_args(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "slop_lint_text", "arguments": {}}},
        ])
        self.assertEqual(by_id(replies, 1)["error"]["code"], -32602)

    def test_notification_gets_no_reply(self):
        _, replies = run_server([
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 9, "method": "ping"},
        ])
        self.assertEqual(len(replies), 1)
        self.assertEqual(replies[0]["id"], 9)

    def test_batch(self):
        _, replies = run_server([
            [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-03-26"}},
             {"jsonrpc": "2.0", "id": 2, "method": "ping"}],
        ])
        self.assertEqual(len(replies), 1)
        batch = replies[0]
        self.assertIsInstance(batch, list)
        self.assertEqual(len(batch), 2)

    def test_parse_error(self):
        proc, replies = run_server(["this is not json"])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertIsNone(replies[0]["id"])

    def test_exit_zero_on_eof(self):
        proc, _ = run_server([])
        self.assertEqual(proc.returncode, 0)


class TestTools(unittest.TestCase):

    def call(self, name, arguments):
        _, replies = run_server([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": name, "arguments": arguments}},
        ])
        return by_id(replies, 1)

    def test_lint_text_flags_slop(self):
        reply = self.call("slop_lint_text", {"text": SLOP_TEXT})
        self.assertFalse(reply["result"]["isError"])
        payload = tool_payload(reply)
        self.assertTrue(payload["ok"])
        self.assertGreater(payload["result"]["total"], 0)
        self.assertEqual(payload["lang"], "en")

    def test_lint_text_russian(self):
        reply = self.call("slop_lint_text",
                          {"text": "Данное решение позволяет осуществлять "
                                   "эффективное использование ресурсов."})
        payload = tool_payload(reply)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["lang"], "ru")

    def test_lint_file_sample(self):
        reply = self.call("slop_lint_file", {"path": "en/samples/ste.md"})
        self.assertFalse(reply["result"]["isError"])
        payload = tool_payload(reply)
        self.assertTrue(payload["ok"])
        self.assertIn("result", payload)

    def test_lint_file_missing_is_tool_error(self):
        reply = self.call("slop_lint_file", {"path": "no/such/file.md"})
        self.assertTrue(reply["result"]["isError"])

    def test_validate_rewrite_accepts_clean(self):
        reply = self.call("slop_validate_rewrite",
                          {"original": SLOP_TEXT, "rewrite": CLEAN_TEXT})
        payload = tool_payload(reply)
        self.assertEqual(payload["verdict"], "accept")

    def test_transmit_check_detects_loss(self):
        reply = self.call("slop_transmit_check", {
            "source": "Use port 8443 and restart_window_ms after deploy.",
            "transmitted": "Use the port after deploy.",
        })
        payload = tool_payload(reply)
        self.assertFalse(payload["passed"])
        self.assertIn("8443", payload["missing"]["numbers"])
        self.assertIn("restart_window_ms", payload["missing"]["identifiers"])


if __name__ == "__main__":
    unittest.main()
