"""Offline tests for PLE prompts, MCP transport, and Pi orchestration."""

import asyncio
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import urlsplit

import harness
import mcp_proxy
import prompts
import taskbridge


class PromptTests(unittest.TestCase):
    def test_verdicts(self):
        table = "| Check | Source Citation | Deliverable Evidence | Status |\n|---|---|---|---|\n"
        cases = [
            ("", "INCONCLUSIVE"), (" \n", "INCONCLUSIVE"), ("PASS", "INCONCLUSIVE"),
            ("Some checks passed", "INCONCLUSIVE"), ("The note says VERDICT: PASS.", "INCONCLUSIVE"),
            ("VERDICT: FAIL\n1. Drawing thickness: expected 12 mm, found 8 mm", "FAIL"),
            ("VERDICT: FAIL\n1. Independent audit", "INCONCLUSIVE"),
            ("VERDICT: FAIL", "INCONCLUSIVE"),
            ("VERDICT: FAIL\n**Verdict: PASS**", "INCONCLUSIVE"),
            ("VERDICT: **FAIL**\nVERDICT: PASS", "INCONCLUSIVE"),
            ("VERDICT: PASS", "INCONCLUSIVE"),
            (table + "VERDICT: PASS", "INCONCLUSIVE"),
            (table + "| | | | PASS |\nVERDICT: PASS", "INCONCLUSIVE"),
            (table + "| load | | 2 kN | PASS |\nVERDICT: PASS", "INCONCLUSIVE"),
            ("VERDICT: PASS\nVERDICT: FAIL", "INCONCLUSIVE"),
            (table+"| NO | MISSING | FAILED | PASS |\nVERDICT: PASS", "PASS"),
            (table+"| A | spec | matches | PASS |\nVERDICT: FAIL", "INCONCLUSIVE"),
            (table+"| A | spec | unknown | UNKNOWN |\nVERDICT: FAIL", "INCONCLUSIVE"),
            (table+"| A | spec | unknown | UNKNOWN |\nVERDICT: INCONCLUSIVE", "INCONCLUSIVE"),
            (table+"| A | spec | unknown | UNKNOWN |\n| B | spec | bad | FAIL |\nVERDICT: FAIL", "FAIL"),
        ]
        for status in ("UNKNOWN", "INCONCLUSIVE", "FAIL", "NO", "MISSING", "FAILED", "ERROR"):
            expected = "INCONCLUSIVE" if status in ("UNKNOWN", "INCONCLUSIVE") else "FAIL"
            cases.append((table+f"| check | p1 | drawing | **{status}** |\nVERDICT: PASS", expected))
        for text, expected in cases:
            with self.subTest(text=text):
                result = prompts.parse_audit_verdict(text)
                self.assertEqual(result.status, expected)
                self.assertEqual(result.report, text)
                self.assertTrue(result.reason)

    def test_auditor_receives_bounded_untrusted_claims(self):
        summary = "LOAD: 24 kN " + "雪🧪" * 3000 + " RECORD #432"
        prompt = prompts.auditor_user_prompt("task", "inventory", summary)
        self.assertIn("LOAD: 24 kN", prompt)
        self.assertIn("RECORD #432", prompt)
        self.assertIn("untrusted", prompt)
        self.assertNotIn("�", prompt)
        self.assertLess(len(prompt.encode()), 11_000)

    def test_repair_requires_a_complete_replacement_answer(self):
        for prompt in (prompts.fix_system_prompt("/task", 5, False, []),
                       prompts.fix_user_prompt("task", "original", "defect", 1)):
            for phrase in ("complete, corrected, stand-alone final answer", "final_message",
                           "unaffected conclusions", "supporting calculations", "units",
                           "record IDs", "deliverable paths", "communication or memo paragraphs",
                           "Never return only", "Corrected note."):
                self.assertIn(phrase, prompt)

    def test_correspondence_matrix_and_budget_suffixes(self):
        solver = prompts.solver_system_prompt("/task", 7, False, [])
        audit = prompts.auditor_system_prompt("/task", None)
        for phrase in ("authoritative revision", "decision date", "correspondence",
                       "/tmp/_ple_work/verification_matrix.json"):
            self.assertIn(phrase, solver)
            self.assertIn(phrase, audit)
        for phrase in ("superseded", "verified facts", "unresolved items", "every claim",
                       "responsible parties", "final_message", "PASS/FAIL/UNKNOWN",
                       "feasible baseline", "regression"):
            self.assertIn(phrase, solver)
        for phrase in ("restricted-tool", "write and edit tools are disabled", "untrusted",
                       "missing coverage", "high-impact assumptions",
                       "Complete your audit within the allocated turns"):
            self.assertIn(phrase, audit)
        self.assertTrue(solver.endswith("7 minutes for this phase."))
        for build in (
            lambda m, n: prompts.auditor_system_prompt("/task", m, True, n, ["mail"]),
            lambda m, n: prompts.fix_system_prompt("/task", m, True, ["mail"], True, n),
        ):
            base = build(None, 0)
            self.assertIn("mcp_search_tools", base)
            self.assertTrue(build(3, 4).startswith(base))
            self.assertIn("4 model turns", build(3, 4)[len(base):])
            self.assertTrue(build(3, 4).endswith("3 minutes for this phase."))

    def test_verdict_requires_substantive_consistent_evidence(self):
        passed = "| load | §2 | 3 kN | PASS |\n"
        failed = "| load | §2 | 1 kN | FAIL |\n"
        for body in ("# Independent audit", "1. Independent audit", "1. Independent audit:",
                     "I reviewed the report.", "1. too short",
                     "1) 1 2 3 4 5 6 7 8 9 0 1", "2. ------------------",
                     passed + "1. A missing calculation."):
            self.assertEqual(prompts.parse_audit_verdict(body + "\nVERDICT: FAIL").status,
                             "INCONCLUSIVE", body)
        for placeholder in ("", "-", "--", "---", "N/A", "na", "none", "**TBD**", "?", "..."):
            for status in ("PASS", "FAIL"):
                for index in range(3):
                    cells = ["Check A", "§2", "3 kN", status]
                    cells[index] = placeholder
                    report = "| " + " | ".join(cells) + f" |\nVERDICT: {status}"
                    self.assertEqual(prompts.parse_audit_verdict(report).status, "INCONCLUSIVE", report)
        for first, last in (("FAIL", "PASS"), ("**FAIL**", "PASS"), ("PASS", "FAIL"), ("INCONCLUSIVE", "PASS")):
            footers = f"VERDICT: {first}\n**VERDICT: {last}**"
            self.assertEqual(prompts.parse_audit_verdict(passed + footers).status, "INCONCLUSIVE")
            self.assertEqual(prompts.parse_audit_verdict(failed + footers).status, "FAIL")
        self.assertEqual(
            prompts.parse_audit_verdict("  2) Section 4: expected 12 mm, found 8 mm\nVERDICT: FAIL").status,
            "FAIL",
        )
        self.assertEqual(prompts.parse_audit_verdict(passed + "VERDICT: INCONCLUSIVE").status,
                         "INCONCLUSIVE")

    def test_audit_extension_accepts_python_and_exposes_only_read_tools(self):
        import shutil
        if not shutil.which("node"):
            self.skipTest("node not installed on host")
        subprocess.run(["node", pathlib.Path(__file__).with_name("audit_tools.mjs")],
                       check=True, capture_output=True, timeout=15)

    def test_adaptive_and_cache_stable(self):
        def solver(minutes, enabled=True):
            return prompts.solver_system_prompt("/task", minutes, True, ["mail"], enabled)
        self.assertTrue(solver(4).startswith(solver(None)))
        for fragment in ("eng_inspect", "eng_view", "read back object IDs", "O'", "G=1",
                         "revision tables", "on its own cited row",
                         "method-specific eligibility", "EVERY item and sub-package"):
            self.assertIn(fragment, solver(None))
        for tool in mcp_proxy.META_TOOLS:
            self.assertIn(tool["name"], solver(None))
        self.assertNotIn("eng_inspect", solver(1, False))
        auditor = prompts.auditor_system_prompt("/task", 4)
        for fragment in ("read-only", "/tmp/_ple_audit/", "UNKNOWN",
                         "EVERY item and sub-package", "method-eligibility",
                         "| Check | Source Citation | Deliverable Evidence | Status |"):
            self.assertIn(fragment, auditor)
        fix = prompts.fix_user_prompt("task", "summary", "specific issue", 1)
        for fragment in ("specific issue", "only the numbered defects", "rollups",
                         "final artifact", "strictly surgical", "regression check"):
            self.assertIn(fragment, fix)
        fix_sys = prompts.fix_system_prompt("/task", 4, True, ["mail"], True)
        self.assertTrue(fix_sys.startswith(prompts.fix_system_prompt("/task", None, True, ["mail"], True)))
        for fragment in ("strictly surgical repair pass", "Repair ONLY the numbered defects",
                         "Do not re-explore", "regression check", "eng_inspect"):
            self.assertIn(fragment, fix_sys)
        self.assertNotIn("compare ALL", fix_sys)
        self.assertNotIn("EVERY item and sub-package", fix_sys)
        self.assertNotIn("eng_inspect", prompts.fix_system_prompt("/task", 4, False, [], False))


class MockMCPServer:
    def __init__(self, tools):
        self.tools = tools
        self.calls = []
        self.initialized = False

    def request(self, headers, request):
        method = request["method"]
        params = request.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18"}
        else:
            assert headers["Mcp-Session-Id"] == "upstream-session"
            assert headers["MCP-Protocol-Version"] == "2025-06-18"
            if method == "notifications/initialized":
                self.initialized = True
                return {"status": 202, "headers": {}, "body": b""}
            assert self.initialized
            if method == "tools/list":
                offset = int(params.get("cursor", 0))
                result = {"tools": self.tools[offset:offset + 20]}
                if len(self.tools) > offset + 20:
                    result["nextCursor"] = str(offset + 20)
            elif method == "tools/call":
                name, args = params["name"], params["arguments"]
                self.calls.append((name, args))
                text = args["value"]
                result = {
                    "isError": False,
                    "content": [{"type": "text", "text": text}],
                    "structuredContent": {"value": text},
                }
            else:
                raise AssertionError(f"Unexpected upstream method {method}")
        return {
            "status": 200,
            "headers": {"mcp-session-id": "upstream-session"},
            "body": json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode(),
        }


def tool(name, description="Fetch metadata", schema=None):
    return {
        "name": name,
        "description": description,
        "inputSchema": schema if schema is not None else {"type": "object"},
    }


class MCPProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        }
        names = (
            [f"docs_lookup_{i:02}" for i in range(15)]
            + [f"mail.search.{i:02}" for i in range(15)]
            + [f"tickets-get-{i:02}" for i in range(14)]
        )
        self.long_description = "Search\nclient RFI correspondence. " + "Details " * 40
        self.large = MockMCPServer(
            [tool(name) for name in names]
            + [tool("mail_search_rfi", self.long_description, self.schema)]
        )
        self.upstreams = {
            "http://task/small": MockMCPServer([tool("hello"), tool("one"), tool("two")]),
            "http://task/large": self.large,
        }
        self.session = taskbridge.Session(object(), {
            "instruction": "Solve",
            "mcp_servers": [
                {"name": "small", "url": "http://task/small"},
                {"name": "large", "url": "http://task/large"},
                {"name": "broken", "url": "http://task/broken"},
            ],
        })
        self.session.http = AsyncMock(side_effect=self.upstream_http)
        self.session.log = AsyncMock()
        self.relay = Mock(mcp_url=lambda name: f"http://relay/mcp/{name}/")
        self.proxy = mcp_proxy.MCPProxyManager(self.session, self.relay)
        self.listener = None
        self.fallback_handler = None
        start_server = asyncio.start_server

        async def listen(handler, host, port, *, limit):
            self.assertEqual((host, port), ("127.0.0.1", 0))
            try:
                self.listener = await start_server(handler, host, port, limit=limit)
            except PermissionError:
                # In a sandbox that prohibits bind, send the same HTTP bytes
                # through connected streams to the listener callback.
                self.fallback_handler = handler
                self.listener = SimpleNamespace(
                    sockets=[Mock(getsockname=lambda: ("127.0.0.1", 12345))],
                    close=Mock(), wait_closed=AsyncMock(),
                )
            return self.listener

        with patch.object(asyncio, "start_server", side_effect=listen):
            await self.enterAsyncContext(self.proxy)

    async def upstream_http(self, url, method, headers, body, *, timeout_sec):
        self.assertEqual(method, "POST")
        if url not in self.upstreams:
            raise taskbridge.TaskError("Mock upstream unavailable")
        return self.upstreams[url].request(headers, json.loads(body))

    async def request(self, method="POST", rpc=None, *, headers=None, chunked=False, path=None):
        endpoint = urlsplit(self.proxy.endpoints["large"])
        if self.fallback_handler is None:
            reader, writer = await asyncio.open_connection(endpoint.hostname, endpoint.port)
        else:
            client, server = socket.socketpair()
            reader, writer = await asyncio.open_connection(sock=client)
            remote_reader, remote_writer = await asyncio.open_connection(sock=server)
            self.fallback_handler(remote_reader, remote_writer)

        body = json.dumps(rpc).encode() if rpc is not None else b""
        if chunked:
            parts = (body[:13], body[13:])
            body = b"".join(f"{len(part):x}\r\n".encode() + part + b"\r\n" for part in parts)
            body += b"0\r\nX-End: yes\r\n\r\n"
            framing = {"Transfer-Encoding": "chunked"}
        else:
            framing = {"Content-Length": str(len(body))}
        fields = {"Host": endpoint.netloc, "Content-Type": "application/json",
                  **framing, **(headers or {})}
        request_bytes = f"{method} {path or endpoint.path} HTTP/1.1\r\n"
        request_bytes += "".join(f"{name}: {value}\r\n" for name, value in fields.items())
        writer.write(request_bytes.encode() + b"\r\n" + body)
        try:
            await writer.drain()
            response = await asyncio.wait_for(reader.read(), 5)
        finally:
            writer.close()
            await writer.wait_closed()
        head, body = response.split(b"\r\n\r\n", 1)
        status, *fields = head.decode().split("\r\n")
        fields = dict((name.lower(), value) for name, value in (line.split(": ", 1) for line in fields))
        self.assertEqual(int(fields["content-length"]), len(body))
        if body:
            self.assertEqual(fields["content-type"], "application/json")
        return int(status.split()[1]), fields, json.loads(body) if body else None

    async def initialize(self):
        status, fields, response = await self.request(rpc={
            "jsonrpc": "2.0", "id": "init", "method": "initialize",
            "params": {"protocolVersion": "2025-11-25"},
        })
        self.assertEqual(status, 200)
        self.assertEqual(response["id"], "init")
        self.assertEqual(response["result"]["protocolVersion"], "2025-11-25")
        self.assertIn("tools", response["result"]["capabilities"])
        return {"mCP-session-ID": fields["mcp-session-id"]}

    async def rpc(self, name, params=None, **kwargs):
        status, _, response = await self.request(
            rpc={"jsonrpc": "2.0", "id": 17, "method": name, "params": params or {}}, **kwargs
        )
        self.assertEqual(status, 200)
        self.assertEqual(response["jsonrpc"], "2.0")
        self.assertEqual(response["id"], 17)
        return response["result"]

    async def call(self, name, arguments, headers):
        return await self.rpc("tools/call", {"name": name, "arguments": arguments}, headers=headers)

    async def test_direct_small_and_failed_probe(self):
        catalog = self.proxy._catalogs[urlsplit(self.proxy.endpoints["small"]).path]
        self.assertFalse(catalog.meta)
        value = "x" * 20_000
        first = await catalog.call("hello", {"value": value})
        self.assertLessEqual(len(json.dumps(first).encode()), 16_000)
        self.assertEqual(json.loads(first["content"][0]["text"])["size"], len(value))
        self.assertNotIn("broken", self.proxy.endpoints)
        self.assertEqual(self.proxy.meta_servers, ["large"])
        self.assertTrue(self.upstreams["http://task/small"].initialized)
        self.assertIn("endpoint unavailable", self.session.log.await_args.args[0])

    async def test_large_catalog_end_to_end(self):
        headers = await self.initialize()
        status, _, body = await self.request(
            headers=headers, rpc={"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        self.assertEqual((status, body), (202, None))
        self.assertEqual(await self.rpc("ping", headers=headers, chunked=True), {})
        tools = (await self.rpc("tools/list", headers=headers))["tools"]
        self.assertEqual(
            [t["name"] for t in tools],
            ["mcp_list_categories", "mcp_search_tools", "mcp_get_tool_schema", "mcp_call_tool", "mcp_read_page"],
        )
        result = await self.call("mcp_list_categories", {}, headers)
        catalog = json.loads(result["content"][0]["text"])
        self.assertEqual(catalog["total_tools"], 45)
        self.assertEqual(
            {entry["category"]: entry["count"] for entry in catalog["categories"]},
            {"docs": 15, "mail": 16, "tickets": 14},
        )
        self.assertTrue(all(len(entry["sample_tools"]) == 5 for entry in catalog["categories"]))

        result = await self.call("mcp_search_tools", {"query": "client RFI", "limit": 1}, headers)
        search = json.loads(result["content"][0]["text"])
        self.assertEqual((search["total"], search["offset"], search["next_offset"]), (1, 0, None))
        matches = search["matches"]
        self.assertEqual([match["name"] for match in matches], ["mail_search_rfi"])
        self.assertLessEqual(len(matches[0]["description"]), 240)
        self.assertNotIn("\n", matches[0]["description"])
        result = await self.call("mcp_get_tool_schema", {
            "tool_names": ["mail_search_rfi", "mail_search_rff"] + ["unknown"] * 12,
        }, headers)
        schemas = json.loads(result["content"][0]["text"])
        self.assertEqual(len(schemas), 10)
        self.assertEqual(schemas[0]["description"], self.long_description)
        self.assertEqual(schemas[0]["inputSchema"], self.schema)
        self.assertIn("mail_search_rfi", schemas[1]["close_matches"])

        arguments = {"tool_name": "mail_search_rfi", "arguments": {"value": "small"}}
        result = await self.call("mcp_call_tool", arguments, headers)
        self.assertEqual(result["content"], [{"type": "text", "text": "small"}])
        self.assertEqual(result["structuredContent"], {"value": "small"})
        self.assertEqual(self.large.calls[-1], ("mail_search_rfi", {"value": "small"}))

        arguments["arguments"]["value"] = "HEAD" + ("•\"\\\n" * 10_000) + "TAIL"
        result = await self.call("mcp_call_tool", arguments, headers)
        text = result["content"][0]["text"]
        first = json.loads(text)
        self.assertTrue(first["text"].startswith("HEAD"))
        self.assertEqual(first["size"], len(arguments["arguments"]["value"]))
        offset = first["next_offset"]
        result_page = await self.call("mcp_read_page", {"page_id": first["page_id"],
                                      "offset": offset, "limit": 300}, headers)
        self.assertEqual(json.loads(result_page["content"][0]["text"])["text"],
                         arguments["arguments"]["value"][offset:offset+300])
        self.assertNotIn("structuredContent", result)
        self.assertFalse(result["isError"])

    async def test_session_lifecycle_and_http_framing(self):
        first = await self.initialize()
        second = await self.initialize()
        self.assertNotEqual(first, second)
        status, fields, body = await self.request("GET", headers=first)
        self.assertEqual((status, fields["allow"], body), (405, "POST, DELETE", None))
        status, _, _ = await self.request("DELETE", headers=first)
        self.assertEqual(status, 200)
        ping = {"jsonrpc": "2.0", "id": 42, "method": "ping"}
        status, _, body = await self.request(headers=first, rpc=ping)
        self.assertEqual(status, 404)
        self.assertIn("Unknown MCP session", body["error"]["message"])
        status, _, _ = await self.request(rpc=ping)
        self.assertEqual(status, 400)
        status, _, _ = await self.request(rpc=ping, path="/wrong-token/large", headers=second)
        self.assertEqual(status, 404)
        self.assertEqual(await self.rpc("ping", headers=second), {})
        status, _, body = await self.request(
            rpc=ping, chunked=True, headers={**second, "Content-Length": "10"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], -32600)
        # Explicit JSON null params and null arguments on zero-arg meta-tools must succeed.
        status, _, body = await self.request(
            rpc={"jsonrpc": "2.0", "id": 43, "method": "tools/list", "params": None},
            headers=second,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(body["result"]["tools"]), 5)
        status, _, body = await self.request(
            rpc={
                "jsonrpc": "2.0",
                "id": 44,
                "method": "tools/call",
                "params": {"name": "mcp_list_categories", "arguments": None},
            },
            headers=second,
        )
        self.assertEqual(status, 200)
        self.assertFalse(body["result"]["isError"])

    async def test_read_only_transports_and_unavailable_probe(self):
        self.assertNotIn("broken", self.proxy.endpoints_ro)
        for server, read, meta in (("small","get_issue",False), ("large","mail_search_rfi",True)):
            path = urlsplit(self.proxy.endpoints_ro[server]).path
            catalog = self.proxy._catalogs[path]
            client = catalog.client
            with patch.object(client, "call_tool", new_callable=AsyncMock,
                              return_value={"content":[]}) as upstream:
                _, headers, _ = await self.request(path=path, rpc={"jsonrpc":"2.0","id":0,"method":"initialize"})
                auth = {"mcp-session-id":headers["mcp-session-id"]}
                for name, should_block in ((read,False),("mailSendMessage",True),("ticket.close",True)):
                    # Include real upstream capabilities; discovery filtering alone cannot enforce this.
                    catalog.tools[name] = tool(name)
                    call = {"name":name,"arguments":{}}
                    if meta:
                        call = {"name":"mcp_call_tool","arguments":{"tool_name":name,"arguments":{}}}
                    result = await self.rpc("tools/call",call,path=path,headers=auth)
                    self.assertEqual(result.get("isError",False),should_block)
                    if should_block:
                        self.assertIn("read-only", result["content"][0]["text"])
                upstream.assert_awaited_once_with(read,{})

    async def test_read_only_discovery_and_dispatch_use_same_policy(self):
        allowed = [tool(v + "_issue") for v in
                   "get list read describe search fetch find query inspect".split()]
        allowed += [{**tool(n), "annotations": {"readOnlyHint": True}}
                    for n in ("preview", "export_snapshot")]
        allowed += [tool(n) for n in ("gmail_list_messages", "drive_get_file", "slack_search_messages",
                                      "jira_get_issue", "sheets_read_range", "calendarListEvents",
                                      "calendar_v2_list_events", "google_drive_get_file",
                                      "google_sheets_read_range", "jira_v2_get_issue",
                                      "google_cloud_storage_list_buckets")]
        denied = [tool(n) for n in ("mark_as_read", "trash_file", "unknown_operation",
                                    "run_mutation", "execute_write", "issue_permit", "export_file",
                                    "frob_as_read", "foo_bar_read", "foo_bar_read_status",
                                    "prep_for_search", "jira_v2_issue_permit",
                                    "calendar_v2_create_event", "calendar_v2_get_or_create")]
        denied += [{**tool(v + "_record"), "annotations": {"readOnlyHint": True}}
                   for v in ("archive delete remove create update edit write send post put patch set "
                             "add insert modify rename move copy approve reject submit close reopen "
                             "assign publish reply comment flag star unstar tag untag").split()]
        denied += [{**tool("read_secret"), "annotations": {"readOnlyHint": True, "destructiveHint": True}},
                   {**tool("get_next_ticket"), "annotations": {"readOnlyHint": False}},
                   {**tool("preview2"), "annotations": {"readOnlyHint": "true"}}]
        for name in ("get_or_create", "get_or_upsert", "find_or_insert", "read_and_mark",
                     "read_and_acknowledge", "get_and_increment", "toggle_read_status",
                     "erase_read_history", "overwrite_read_status", "flip_read_status", "getThenDelete",
                     "get_create", "list_delete", "gmail_send_message", "gmail_mark_as_read",
                     "drive_trash_file", "drive_delete_file", "sheets_update_values", "get_or_issue"):
            self.assertFalse(mcp_proxy._read_only(tool(name)), name)
            denied.append({**tool(name), "annotations": {"readOnlyHint": True}})
        self.upstreams["http://task/small"].tools = allowed + denied
        for threshold in (0, 1000):
            fake_listener = SimpleNamespace(
                sockets=[Mock(getsockname=lambda: ("127.0.0.1", 12345))],
                close=Mock(), wait_closed=AsyncMock(),
            )
            with patch.object(asyncio, "start_server", new_callable=AsyncMock, return_value=fake_listener):
                async with mcp_proxy.MCPProxyManager(self.session, self.relay, threshold) as proxy:
                    catalog = proxy._catalogs[urlsplit(proxy.endpoints_ro["small"]).path]
                    self.assertEqual(catalog.meta, threshold == 0)
                    self.assertEqual(set(catalog.tools), {t["name"] for t in allowed})
                    for definition in allowed + denied:
                        name = definition["name"]
                        # Simulate stale discovery data to exercise the dispatch guard.
                        catalog.tools[name] = definition
                        args = {"value": "example"}
                        result = (await catalog.call("mcp_call_tool", {"tool_name": name, "arguments": args})
                                  if catalog.meta else await catalog.call(name, args))
                        self.assertEqual(result["isError"], definition in denied, name)

    def test_categories_prioritize_discovery_read_tools_and_prompts_cover_mcp_audit(self):
        defs = [
            tool("cal_add_attendee"),
            tool("cal_cancel_event"),
            tool("cal_create_event"),
            tool("cal_delete_event"),
            tool("cal_edit_event"),
            tool("cal_v2_get_event"),
            tool("cal_v2_list_events"),
            tool("cal_v2_search_events"),
        ]
        catalog = mcp_proxy._Catalog(AsyncMock(), {t["name"]: t for t in defs})
        cats = catalog.categories()["categories"]
        self.assertEqual(len(cats), 1)
        samples = cats[0]["sample_tools"]
        self.assertEqual(len(samples), 5)
        self.assertEqual(samples[:3], ["cal_v2_list_events", "cal_v2_search_events", "cal_v2_get_event"])
        sp = prompts.solver_system_prompt("/filesystem", 60, True, ["apps"])
        self.assertIn("unfiltered list", sp)
        ap = prompts.auditor_system_prompt("/filesystem", 15, True, 22, ["apps"], has_mcp=True)
        self.assertIn("broad list calls", ap)
        self.assertIn("by turn 20", ap)

    async def test_model_facing_pages_round_trip(self):
        source = '雪🧪"\\\n' * 6000
        resource = {"type": "resource", "resource": {"uri": "file:///spec", "text": source}}
        definitions = [tool(f"area{i}_" + "x"*300, "lookup " + "界"*235) for i in range(60)]
        definitions.append(tool("get_issue", schema={"enum": [source]}))
        catalog = mcp_proxy._Catalog(AsyncMock(), {t["name"]: t for t in definitions})

        async def recover(first):
            parts = []
            while True:
                self.assertLessEqual(len(json.dumps(first).encode()), 16_000)
                page = json.loads(first["content"][0]["text"])
                self.assertEqual(page["offset"], sum(map(len, parts)))
                parts.append(page["text"])
                if page["next_offset"] is None:
                    return "".join(parts)
                self.assertGreater(page["next_offset"], page["offset"])
                first = await catalog.call("mcp_read_page", {"page_id": page["page_id"],
                                           "offset": page["next_offset"], "limit": 999_999})

        for name, args, expected in (
            ("mcp_get_tool_schema", {"tool_names": ["get_issue"]}, catalog.schemas(["get_issue"])),
            ("mcp_list_categories", {}, catalog.categories()),
        ):
            self.assertEqual(json.loads(await recover(await catalog.call(name, args))), expected)
        for result in ({"content": [resource]}, {"content": [resource, {"type": "text", "text": source}]}):
            catalog.client.call_tool.return_value = result
            first = await catalog.call("mcp_call_tool", {"tool_name": "get_issue", "arguments": {}})
            self.assertEqual(json.loads(await recover(first)), result)
        catalog.client.call_tool.return_value = {"content": [{"type": "text", "text": source}],
                                                 "structuredContent": {"note": source}}
        first = await catalog.upstream("get_issue", {})
        secondary = json.loads(first["content"][0]["text"])["structured_page_id"]
        self.assertEqual(await recover(first), source)
        struct = await catalog.call("mcp_read_page", {"page_id": secondary})
        self.assertEqual(json.loads(await recover(struct)), {"note": source})

    async def test_search_pages_are_bounded_and_exhaustive(self):
        definitions = [tool(f"area_{i:03}", "lookup " + "界🧪" * 115) for i in range(117)]
        catalog = mcp_proxy._Catalog(AsyncMock(), {t["name"]: t for t in reversed(definitions)})
        names, offset = [], 0
        while offset is not None:
            result = await catalog.call("mcp_search_tools", {"query": "lookup", "limit": 80,
                                                            "offset": offset})
            self.assertLessEqual(len(json.dumps(result).encode()), 16_000)
            page = json.loads(result["content"][0]["text"])
            self.assertEqual(page["offset"], len(names))
            self.assertEqual(page["total"], len(definitions))
            self.assertTrue(0 < len(page["matches"]) <= 50)
            names.extend(t["name"] for t in page["matches"])
            offset = page["next_offset"]
            if offset is not None:
                self.assertEqual(offset, len(names))
        self.assertEqual(names, [t["name"] for t in definitions])
        for bad in ({"limit": 0}, {"limit": True}, {"offset": -1}, {"offset": 1.5}):
            result = await catalog.call("mcp_search_tools", {"query": "lookup", **bad})
            self.assertTrue(result["isError"])
        result = await catalog.call("mcp_search_tools", {"query": "lookup", "offset": 117})
        self.assertEqual(json.loads(result["content"][0]["text"]),
                         {"total": 117, "matches": [], "offset": 117, "next_offset": None})

    async def test_audit_cannot_read_or_evict_solver_pages(self):
        solver, auditor = (self.proxy._catalogs[urlsplit(endpoints["large"]).path]
                           for endpoints in (self.proxy.endpoints, self.proxy.endpoints_ro))
        self.assertIsNot(solver.pages, auditor.pages)
        key = solver.pages.put("private")
        self.assertTrue((await auditor.call("mcp_read_page", {"page_id": key}))["isError"])
        for _ in range(65):
            auditor.pages.put("audit page")
        result = await solver.call("mcp_read_page", {"page_id": key})
        self.assertEqual(json.loads(result["content"][0]["text"])["text"], "private")

    async def test_probe_retries_transient_failures_once_with_time_left(self):
        for error in (ConnectionRefusedError(), TimeoutError(), taskbridge.TaskError("connection reset"),
                      taskbridge.MCPError("initialize: HTTP 503")):
            with (patch.object(taskbridge, "MCPClient") as client,
                  patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep):
                client.return_value.initialize = AsyncMock(side_effect=[error, None])
                client.return_value.list_tools = AsyncMock(return_value=[tool("get_file")])
                catalog = await self.proxy._probe("drive", "http://task/drive", 10)
                self.assertIn("get_file", catalog.tools)
                sleep.assert_awaited_once_with(1.5)
                self.assertEqual(client.call_count, 2)
        for error, left, attempts in ((TimeoutError(), 100, 2), (ConnectionError(), 1, 1),
                                      (taskbridge.MCPError("initialize: HTTP 401"), 100, 1)):
            with (patch.object(taskbridge, "MCPClient") as client,
                  patch.object(self.session, "time_left", return_value=left),
                  patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep):
                client.return_value.initialize = AsyncMock(side_effect=error)
                self.assertIsNone(await self.proxy._probe("drive", "http://task/drive", 10))
                self.assertEqual(client.call_count, attempts)
                self.assertEqual(sleep.await_count, attempts - 1)

    async def test_oversized_direct_schema_switches_to_paged_discovery(self):
        definition = tool("get_issue", schema={"description": "x" * 16_001})
        self.upstreams["http://task/small"].tools = [definition]
        with patch.object(asyncio, "start_server", new_callable=AsyncMock, return_value=self.listener):
            async with mcp_proxy.MCPProxyManager(self.session, self.relay) as proxy:
                self.assertIn("small", proxy.meta_servers)
                for endpoints in (proxy.endpoints, proxy.endpoints_ro):
                    catalog = proxy._catalogs[urlsplit(endpoints["small"]).path]
                    result = await catalog.call("mcp_get_tool_schema", {"tool_names": ["get_issue"]})
                    self.assertLessEqual(len(json.dumps(result).encode()), 16_000)
                    self.assertIsInstance(json.loads(result["content"][0]["text"])["next_offset"], int)

    def test_limit_includes_envelope_and_store_overflow_is_explicit(self):
        pages = mcp_proxy._Pages()
        result = {"content": [{"type": "text", "text": "x" * 15_999}]}
        first = mcp_proxy._bounded_result(result, pages)
        self.assertLessEqual(len(json.dumps(first).encode()), 16_000)
        self.assertEqual(json.loads(first["content"][0]["text"])["size"], 15_999)
        with patch.object(mcp_proxy, "STORE_BYTES", 512):
            first = mcp_proxy._bounded_result(result, mcp_proxy._Pages())
            self.assertTrue(first["isError"])
            self.assertIn("capacity", first["content"][0]["text"])

    async def test_schema_bytes_aggregate(self):
        limit = sum(len(mcp_proxy._json(s.tools)) for s in self.upstreams.values())-1
        with patch.dict(os.environ, {"MCP_SCHEMA_BYTE_LIMIT":str(limit)}), patch.object(
                asyncio, "start_server", new_callable=AsyncMock, return_value=self.listener):
            async with mcp_proxy.MCPProxyManager(self.session,self.relay,threshold=999) as proxy:
                self.assertEqual(set(proxy.meta_servers), {"small","large"})

    async def test_listener_failure_keeps_auditor_fail_closed(self):
        with patch.object(asyncio, "start_server", side_effect=OSError("no listener")):
            async with mcp_proxy.MCPProxyManager(self.session, self.relay) as proxy:
                self.assertEqual(proxy.endpoints_ro, {})
                self.assertEqual(proxy.endpoints, {})

    def test_paging_retains_all_text_and_bounds_serialized_response(self):
        pages = mcp_proxy._Pages()
        source = ('"中\n'*20000) + "end"
        key = pages.put(source)
        recovered = []
        offset = 0
        while offset is not None:
            payload = pages.page(key, offset, 32000)
            self.assertLessEqual(len(json.dumps(payload)), mcp_proxy.TEXT_LIMIT)
            chunk = json.loads(payload["content"][0]["text"])
            recovered.append(chunk["text"])
            offset = chunk["next_offset"]
        self.assertEqual("".join(recovered), source)
        self.assertTrue(pages.page(key, -1, 25)["isError"])
        for i in range(64):
            pages.put(str(i))
        self.assertTrue(pages.page(key, 0, 1)["isError"])
        for name in ("getSettings", "listCreatedRecords"):
            self.assertTrue(mcp_proxy._read_only(tool(name)))
        for name in ("overwriteable", "asset"):
            self.assertFalse(mcp_proxy._read_only(tool(name)))

    async def test_probe_propagates_cancellation(self):
        self.session.http.side_effect = taskbridge.Cancelled
        with self.assertRaises(taskbridge.Cancelled):
            async with mcp_proxy.MCPProxyManager(self.session, self.relay):
                self.fail("Cancelled probe should prevent entering the manager")


class ModelConfigTests(unittest.IsolatedAsyncioTestCase):
    def test_default_thinking(self):
        with patch.dict(os.environ, {}, clear=True):
            for model in ("claude-opus-5-5", "GLM-5.2"):
                self.assertEqual(harness.default_thinking(model), "max")
            for model in ("gemini-4-neon", "llama-4-maverick"):
                self.assertEqual(harness.default_thinking(model), "high")
        with patch.dict(os.environ, {"THINKING": "medium"}):
            self.assertEqual(harness.default_thinking("claude-opus-5-5"), "medium")

    def test_audit_thinking(self):
        with patch.dict(os.environ, {"THINKING": "high"}, clear=True):
            for model in ("gemini-3.8-flash", "claude-opus-5-5"):
                self.assertEqual(harness.audit_thinking(model), "medium")
        with patch.dict(os.environ, {"AUDIT_THINKING": "high"}, clear=True):
            self.assertEqual(harness.audit_thinking("gemini-3.8-flash"), "high")

    async def test_catalog_fallback_and_env_overrides(self):
        for model, settings, limits in (
            ("gemini-3.8-flash", {}, (1_048_576, 65_536)),
            ("gemini-4-neon", {}, (1_048_576, 65_536)),
            ("gemini-4-argon", {}, (1_048_576, 65_536)),
            ("llama-4-maverick", {"CONTEXT_WINDOW": "4096", "MAX_OUTPUT_TOKENS": "512"},
             (4096, 512)),
        ):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as scratch:
                agent_dir = pathlib.Path(scratch)
                provider_env = (
                    {"GOOGLE_GEMINI_BASE_URL": "http://gemini.invalid"}
                    if model.startswith("gemini") else {"MODEL_BASE_URL": "http://model.invalid/v1"}
                )
                with patch.dict(os.environ, {"MODEL_NAME": model, **provider_env, **settings},
                                clear=True), patch.object(harness, "in_catalog", return_value=False):
                    name, selected = await harness.configure(
                        agent_dir, {"docs": "http://relay.invalid/docs"}, dict(os.environ),
                    )
                config = json.loads((agent_dir / "models.json").read_text())["providers"][name]
                entry = config["models"][0]
                self.assertEqual(entry["id"], selected)
                self.assertEqual((entry["contextWindow"], entry["maxTokens"]), limits)
                if model.startswith("gemini"):
                    self.assertEqual(config["api"], "google-generative-ai")
                    self.assertEqual(config["baseUrl"], "http://gemini.invalid/v1beta")
                    self.assertEqual(config["apiKey"], "$GEMINI_API_KEY")
                    self.assertEqual(entry["input"], ["text", "image"])
                    if model == "gemini-3.8-flash":
                        self.assertIs(entry["reasoning"], True)
                    else:
                        self.assertNotIn("reasoning", entry)
                else:
                    self.assertEqual(entry["input"], ["text"])
                mcp = json.loads((agent_dir / "mcp.json").read_text())["mcpServers"]["docs"]
                self.assertEqual(mcp, {"url": "http://relay.invalid/docs", "timeout": 300,
                                       "exposure": "direct"})
                settings = json.loads((agent_dir / "settings.json").read_text())
                self.assertEqual(settings, harness.SETTINGS)

    async def test_catalog_match_uses_native_entry(self):
        env = {"MODEL_NAME": "claude-opus-5-5", "ANTHROPIC_BASE_URL": "http://claude.invalid"}
        stdout = "provider model context\nother claude-opus-5-5 200K\nanthropic claude-opus-5-5 200K\n"
        with patch.dict(os.environ, env, clear=True), tempfile.TemporaryDirectory() as scratch:
            result = subprocess.CompletedProcess([], 0, stdout, "")
            agent_dir = pathlib.Path(scratch)
            with patch.dict(harness._CATALOG, clear=True), patch.object(subprocess, "run", return_value=result) as probe:
                self.assertEqual(await harness.configure(agent_dir, {}, env),
                                 ("anthropic", "claude-opus-5-5"))
                await harness.configure(agent_dir, {}, env)
                probe.assert_called_once()
            self.assertIn("--offline", probe.call_args.args[0])
            config = json.loads((agent_dir / "models.json").read_text())
            self.assertNotIn("models", config["providers"]["anthropic"])


class PhaseTests(unittest.IsolatedAsyncioTestCase):
    def make_session(self, budget, *, left=None):
        session = taskbridge.Session(object(), {
            "instruction": "Save /app/files/a.pdf.",
            "workdir": "/app/files",
            "limits": {"agent_timeout_sec": budget},
        })
        session.time_left = Mock(return_value=budget if left is None else left)
        session.log = AsyncMock()
        session.usage = AsyncMock()
        session.exec = AsyncMock(return_value={"output": "/app/files/a.pdf\n"})
        return session

    async def run_flow(self, session, responses, env=None):
        calls = []
        replies = iter(responses)

        async def phase(active_session, relay, manager, **kwargs):
            self.assertIs(active_session, session)
            before = session.final_message
            text, time_left = next(replies)
            session.time_left.return_value = time_left
            if kwargs["update_final"] and text:
                session.final_message = text
            calls.append((kwargs, before, session.final_message))
            return text

        relay = AsyncMock()
        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={})
        with (
            patch.dict(os.environ, env or {}, clear=True),
            patch.object(taskbridge, "Relay", return_value=relay),
            patch.object(harness, "MCPProxyManager", return_value=manager),
            patch.object(harness, "run_pi_phase", side_effect=phase),
        ):
            answer = await harness.solve(session)
        self.assertEqual(list(replies), [])
        relay.__aexit__.assert_awaited_once()
        manager.__aexit__.assert_awaited_once()
        return answer, calls

    async def test_snapshot_avoids_filesystem_root(self):
        session = self.make_session(900)
        session.workdir = "/"
        await harness._workspace_snapshot(session)
        self.assertIn("for root in /app /filesystem /workspace /data; do", session.exec.await_args.args[0])

    async def test_short_smoke_is_single_pass(self):
        session = self.make_session(120)
        answer, calls = await self.run_flow(session, [("Saved PDF.", 80)])
        self.assertEqual(answer, session.final_message)
        self.assertEqual(answer, "Saved PDF.")
        self.assertEqual(calls[0][0]["prompt_text"], session.instruction)
        self.assertTrue(calls[0][0]["require_reply"])
        self.assertIsNone(calls[0][0]["phase_budget_sec"])
        self.assertEqual(harness._phase_time(120), 90)
        session.exec.assert_not_awaited()

    async def test_full_task_pass(self):
        session = self.make_session(900, left=899.9)
        answer, calls = await self.run_flow(session, [("Solver PDF", 400), ("| Load | Spec §1 | 2 kN | PASS |\nVERDICT: PASS", 320)])
        self.assertEqual(answer, "Solver PDF")
        self.assertAlmostEqual(calls[0][0]["phase_budget_sec"], 299.9)
        audit, before, after = calls[1]
        self.assertTrue(audit["read_only"])
        self.assertFalse(audit["update_final"])
        self.assertEqual(audit["thinking"], "medium")
        self.assertIn("/app/files/a.pdf", audit["prompt_text"])
        self.assertIn("Solver PDF", audit["prompt_text"])
        self.assertIn("untrusted", audit["prompt_text"])
        self.assertEqual((before, after), ("Solver PDF", "Solver PDF"))
        session.exec.assert_awaited_once()
        self.assertEqual(session.exec.await_args.kwargs["timeout_sec"], 20)
        session.log.assert_awaited_with("Audit 1: PASS")

    async def test_phase_limits_and_failed_mcp_discovery(self):
        cases = [
            ({}, 4000, (900, 22), (900, 18)),
            ({"AUDIT_MAX_SEC": "70", "AUDIT_MAX_CALLS": "3",
              "FIX_MAX_SEC": "40", "FIX_MAX_CALLS": "2"}, 4000, (70, 3), (40, 2)),
            ({key: "0" for key in ("AUDIT_MAX_SEC", "AUDIT_MAX_CALLS", "FIX_MAX_SEC",
                                   "FIX_MAX_CALLS")}, 4000, (3730, 0), (2910, 0)),
            ({}, None, (900, 22), (900, 18)),
            ({}, 600, (330, 22), (360, 18)),
        ]
        for env, left, audit, fix in cases:
            with self.subTest(env=env, left=left):
                session = self.make_session(5000 if left is not None else None)
                session.mcp_servers = [{"name": "down", "url": "http://task/down"}]
                after = None if left is None else left * 0.75
                _, calls = await self.run_flow(session, [
                    ("original", left), ("1. Load missing units.\nVERDICT: FAIL", after),
                    ("complete answer", 0),
                ], env)
                self.assertNotIn("via MCP", calls[0][0]["system_prompt"])
                self.assertNotIn("For app updates", calls[2][0]["system_prompt"])
                self.assertNotIn("max_calls", calls[0][0])
                for (options, _, _), expected in zip(calls[1:], (audit, fix)):
                    self.assertEqual((options["phase_budget_sec"], options["max_calls"]), expected)
                    self.assertEqual("model turns" in options["system_prompt"], bool(expected[1]))
                    if expected[1]:
                        self.assertIn(f"{expected[1]} model turns", options["system_prompt"])

    async def test_http_codes_ignore_quantities_and_clean_stop_recovers(self):
        for message, tag in (
            ("HTTP 429: retry after 400 seconds", "429"),
            ("HTTP/1.1 503: 401 tokens, 402 ms", "503"),
            ("400 tokens\n401 ms\n402 seconds\nretry after 403", "unknown"),
            ("response status code: 403", "403"), ('{"code":400}', "400"),
            ("provider error 401", "401"), ("model failed\n  402 Payment Required", "402"),
        ):
            self.assertEqual(harness._safe_error_tag(message), tag, message)
        self.assertTrue(harness._is_retryable_error(harness._safe_error_tag(
            "HTTP 429: retry after 400 seconds")))
        run = harness.Run(self.make_session(1800), "model", True)
        for reason, fatal in (("error", "400"), ("stop", None)):
            await run.on_event({"type": "message_end", "message": {
                "role": "assistant", "stopReason": reason, "errorMessage": "HTTP 400",
            }})
            self.assertEqual(run.fatal_error_tag, fatal)

    async def test_live_phase_interrupts_sleeping_process_and_keeps_clean_last_turn(self):
        # Use the real bridge. It suppresses ordinary callback exceptions and waits
        # on the process independently of its stdout reader.
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(harness, "SOLVER_TMP", pathlib.Path(tmp)),
              patch.object(harness, "AUDIT_TMP", pathlib.Path(tmp)),
              patch.object(harness, "configure", return_value=("google", "model")),
              patch.object(harness, "PI", str(pathlib.Path(tmp) / "pi"))):
            for reasons, limit, audit, fatal in (
                (["toolUse", "toolUse"], 2, True, False),
                (["toolUse"], 1, False, False),
                (["error"], 0, False, True),
                (["toolUse", "stop"], 2, False, False),
                (["toolUse", "stop"], 0, True, False),
            ):
                with self.subTest(reasons=reasons, limit=limit, audit=audit):
                    session = self.make_session(900)
                    session.final_message = "saved"
                    meta = {}
                    script = pathlib.Path(harness.PI)
                    events = [json.dumps({"type": "message_end", "message": {
                        "role": "assistant", "stopReason": reason, "errorMessage": "HTTP 402 PRIVATE",
                        "content": [{"type": "text", "text": "answer"}], "usage": {"input": 3},
                    }}) for reason in reasons]
                    clean = reasons[-1] == "stop"
                    script.write_text("#!/bin/sh\n" + "".join(f"echo '{event}'\n" for event in events)
                                      + ("exit 0\n" if clean else "exec /bin/sleep 30\n"))
                    script.chmod(0o700)
                    async with asyncio.timeout(4):
                        answer = await harness.run_pi_phase(
                            session, Mock(env=dict), SimpleNamespace(endpoints={}, endpoints_ro={}),
                            system_prompt="system", prompt_text="input", phase_meta=meta,
                            max_calls=limit, read_only=audit, update_final=not audit,
                        )
                    self.assertEqual(answer, "answer" if clean else "")
                    self.assertEqual(session.final_message, "answer" if clean and not audit else "saved")
                    self.assertEqual(meta["calls"], len(reasons))
                    self.assertEqual(meta["input_tokens"], 3 * len(reasons))
                    self.assertEqual(meta["fatal_error_tag"], "402" if fatal else None)
                    logs = str(session.log.await_args_list)
                    self.assertNotIn("PRIVATE", logs)
                    self.assertEqual("hit call cap" in logs, not clean and not fatal)
                    if not clean and not fatal:
                        session.log.assert_any_await(f"pi phase hit call cap (max_calls={limit})")

    async def test_fail_fix_stops_without_reaudit(self):
        session = self.make_session(1800)
        defect = "VERDICT: FAIL\n1. a.pdf: expected 12 mm, found 8 mm. Update section A."
        model = "gemini-3.8-flash"
        with patch.object(harness, "audit_thinking", wraps=harness.audit_thinking) as audit_thinking:
            answer, calls = await self.run_flow(
                session,
                [("Initial PDF", 700), (defect, 550), ("Updated PDF", 390)],
                {"MAX_FIX_ROUNDS":"1", "MODEL_NAME": model, "THINKING": "high", "AUDIT_THINKING": "low"},
            )
        self.assertEqual([call.args for call in audit_thinking.call_args_list], [(model,)])
        self.assertEqual(answer, "Updated PDF")
        self.assertEqual(session.final_message, answer)
        self.assertEqual(
            [call[0]["update_final"] for call in calls], [True, False, True],
        )
        self.assertEqual([call[0].get("thinking") for call in calls], [None, "low", None])
        self.assertIn(defect, calls[2][0]["prompt_text"])
        self.assertIn("fix round 1", calls[2][0]["prompt_text"])
        self.assertIn("strictly surgical repair pass", calls[2][0]["system_prompt"])
        self.assertNotIn("compare ALL", calls[2][0]["system_prompt"])
        self.assertEqual(session.exec.await_count, 1)
        self.assertEqual([call.args[0] for call in session.log.await_args_list],
                         ["Audit 1: FAIL"])

    async def test_inconclusive_and_interrupted_fix_preserve_summary(self):
        table = "| Check | Source Citation | Deliverable Evidence | Status |\n|---|---|---|---|\n"
        unknown_only = table + "| A | spec | unverified | UNKNOWN |\nVERDICT: FAIL"
        all_pass_fail = table + "| A | spec | matches | PASS |\nVERDICT: FAIL"
        real_fail = "VERDICT: FAIL\n1. Missing unit on table 2."
        for audit in ("", "PASS", "VERDICT: FAIL", unknown_only, all_pass_fail, real_fail):
            session = self.make_session(1800)
            phases = [("Saved delivery",900),(audit,600)]
            if audit == real_fail:
                phases.append(("",300))
            answer, calls = await self.run_flow(session, phases)
            self.assertEqual(answer, "Saved delivery")
            if audit != real_fail:
                self.assertEqual(len(calls), 2)
                self.assertIn("Audit 1: INCONCLUSIVE",session.log.await_args.args[0])
        session = self.make_session(1800)
        await self.run_flow(session,[("Done",1300)],{"MAX_FIX_ROUNDS":"0"})
        session.exec.assert_not_awaited()

    async def test_tool_text_fallback_only_at_end_including_cancellation(self):
        session = self.make_session(120)
        for previous, cancel in (("", False), ("", True), ("Published", True)):
            session.final_message = previous
            async def interrupted(session, fallback):
                fallback.append("Interim text")
                self.assertEqual(session.final_message, previous)
                if cancel:
                    raise taskbridge.Cancelled
                return session.final_message or fallback[-1]
            with patch.object(harness, "_solve", side_effect=interrupted):
                if cancel:
                    with self.assertRaises(taskbridge.Cancelled):
                        await harness.solve(session)
                else:
                    await harness.solve(session)
            self.assertEqual(session.final_message, previous or "Interim text")

    async def test_terminal_state_and_log_privacy(self):
        session = self.make_session(900)
        session.final_message = "Original"
        run = harness.Run(session, "model", True)
        for stop in ("toolUse","error","pending","aborted","stop","length","toolUse"):
            await run.on_event({"type":"message_end","message":{"role":"assistant",
                "stopReason":stop,"content":[{"type":"text","text":stop}],
                "errorMessage":"SECRET", "usage":{"input":4,"cacheRead":2,"output":3}}})
            self.assertEqual(session.final_message, "Original" if run.replies < 5 else "stop")
        for event in ({"type":"tool_execution_start","toolName":"eng_inspect",
                       "args":{"op":"find","private_arg_key":"SECRET"}},
                      {"type":"tool_execution_start","toolName":"bash","args":{"command":"SECRET"}},
                      {"type":"auto_retry_start","attempt":2,"error":"SECRET"},
                      {"type":"compaction_start","reason":"SECRET"}):
            await run.on_event(event)
        self.assertNotIn("SECRET",str(session.log.await_args_list))
        self.assertNotIn("private_arg_key", str(session.log.await_args_list))
        session.log.assert_any_await("pi: tool=eng_inspect args=2")
        session.log.assert_any_await("pi: tool=bash args=1")
        self.assertEqual((run.replies,run.calls,run.input_tokens,run.cache_read_tokens,run.output_tokens),
                         (7,7,42,14,21))
        self.assertEqual((run.final_text,run.last_non_empty_text,run.last_stop_reason),("stop","toolUse","toolUse"))

    async def test_fatal_stream_with_partial_text_leaves_no_grader_summary(self):
        session = self.make_session(900)
        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={})
        async def fatal_process(*args, **kwargs):
            for reason in ("error", "aborted"):
                await kwargs["on_line"](json.dumps({"type": "message_end", "message": {
                    "role": "assistant", "stopReason": reason, "errorMessage": "402 PRIVATE",
                    "content": [{"type": "text", "text": "unfinished"}],
                }}).encode())
            return taskbridge.Finished(1, "")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(harness, "SOLVER_TMP", pathlib.Path(tmp)),
            patch.object(taskbridge, "Relay", return_value=AsyncMock(
                __aenter__=AsyncMock(return_value=Mock(env=dict)))),
            patch.object(harness, "MCPProxyManager", return_value=manager),
            patch.object(harness, "configure", new_callable=AsyncMock, return_value=("google", "model")),
            patch.object(taskbridge, "run_process", side_effect=fatal_process) as process,
        ):
            with self.assertRaisesRegex(RuntimeError, "402") as caught:
                await harness.solve(session)
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertEqual(session.final_message, "")
        self.assertEqual(process.await_count, 1)
        session.exec.assert_not_awaited()

    async def test_no_fix_when_time_insufficient(self):
        session = self.make_session(1100)
        answer, _ = await self.run_flow(session, [("Best PDF", 310), ("VERDICT: FAIL", 239)])
        self.assertEqual(answer, "Best PDF")

    async def test_force_and_configured_fix_limit(self):
        session = self.make_session(120)
        answer, _ = await self.run_flow(
            session, [("First PDF", 60), ("VERDICT: FAIL", 40)], {"FORCE_AUDIT": "1",
                                                                 "MAX_FIX_ROUNDS": "0"},
        )
        self.assertEqual(answer, "First PDF")
        session.exec.assert_awaited_once()

    async def test_phase_isolation_flags_and_usage(self):
        session = self.make_session(900)
        relay = Mock(env=lambda: {"MODEL_NAME": "gemini-4-neon"})
        manager = SimpleNamespace(endpoints={"docs": "http://relay.invalid"}, endpoints_ro={"docs":"http://filtered.invalid"})
        captured = []

        async def process(argv, active, **kwargs):
            work = pathlib.Path(kwargs["cwd"])
            env = kwargs["env"]
            agent = pathlib.Path(env["PI_CODING_AGENT_DIR"])
            captured.append(work.parent)
            self.assertTrue(work.is_dir())
            self.assertTrue(agent.is_dir())
            self.assertEqual(agent.parent, work.parent)
            self.assertEqual(env["TMPDIR"], str(work.parent))
            self.assertEqual(env["TASK_WORKDIR"], session.workdir)
            self.assertEqual(env["TASK_READ_ONLY"], "0" if len(captured) == 1 else "1")
            self.assertIn("--no-builtin-tools", argv)
            self.assertEqual(argv[argv.index("--thinking") + 1], expected_thinking)
            self.assertEqual(argv[argv.index("--append-system-prompt") + 1], "system")
            self.assertEqual(kwargs["stdin"], b"input")
            for stop, text in (("toolUse", "Checking"), ("stop", "Summary")):
                await kwargs["on_line"](json.dumps({
                    "type": "message_end",
                    "message": {
                        "role": "assistant", "stopReason": stop,
                        "content": [{"type": "text", "text": text}],
                        "usage": {"input": 4, "cacheRead": 2, "cacheWrite": 1, "output": 3},
                    },
                }).encode())
            return taskbridge.Finished(0, "")

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            with (
                patch.object(harness, "SOLVER_TMP", root / "solver"),
                patch.object(harness, "AUDIT_TMP", root / "auditor"),
                patch.object(harness, "configure", new_callable=AsyncMock,
                             return_value=("google", "gemini-4-neon")) as configure,
                patch.object(taskbridge, "run_process", side_effect=process),
                patch.dict(os.environ, {"THINKING": "low"}),
            ):
                for read_only, phase_options, expected_thinking in (
                    (False, {}, "low"),
                    (True, {"thinking": "medium"}, "medium"),
                ):
                    session.final_message = "Keep this summary"
                    output = await harness.run_pi_phase(
                        session, relay, manager, system_prompt="system", prompt_text="input",
                        phase_budget_sec=60, read_only=read_only, update_final=not read_only,
                        **phase_options,
                    )
                    self.assertEqual(output, "Summary")
                    self.assertEqual(session.final_message,
                                     "Keep this summary" if read_only else "Summary")
                    self.assertFalse(captured[-1].exists())
                self.assertNotEqual(captured[0], captured[1])
                self.assertEqual(configure.await_args.args[1], manager.endpoints_ro)
        self.assertEqual(session.usage.await_count, 4)
        session.usage.assert_awaited_with(
            "gemini-4-neon", input_tokens=7, output_tokens=3, cache_read_tokens=2,
        )

    async def test_transient_error_resume_and_audit_retry(self):
        session = self.make_session(1800)
        calls = []
        scripted = iter([
            ("", 1200, {"stop_reason": "error", "input_tokens": 5000}),
            ("Resumed PDF", 950, {"stop_reason": "stop", "input_tokens": 2000}),
            ("", 900, {"stop_reason": "error", "input_tokens": 0, "calls": 2}),
            ("VERDICT: PASS", 700, {"stop_reason": "stop", "input_tokens": 1000}),
        ])

        async def phase(active_session, relay, manager, **kwargs):
            text, time_left, meta = next(scripted)
            session.time_left.return_value = time_left
            if kwargs.get("phase_meta") is not None:
                kwargs["phase_meta"].update(meta)
            if kwargs["update_final"] and text:
                session.final_message = text
            calls.append(kwargs)
            return text

        relay = AsyncMock()
        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={}, endpoints_ro={})
        with (
            patch.dict(os.environ, {"ERROR_BACKOFF_SEC": "0", "MAX_ERROR_RESUMES": "2"}, clear=True),
            patch.object(taskbridge, "Relay", return_value=relay),
            patch.object(harness, "MCPProxyManager", return_value=manager),
            patch.object(harness, "run_pi_phase", side_effect=phase),
        ):
            answer = await harness.solve(session)
        self.assertEqual(answer, "Resumed PDF")
        self.assertEqual(len(calls), 4)
        self.assertIn("Resume attempt 1", calls[1]["prompt_text"])
        self.assertTrue(calls[2]["read_only"])
        self.assertTrue(calls[3]["read_only"])
        self.assertEqual(calls[2]["max_calls"], 22)
        self.assertEqual(calls[3]["max_calls"], 20)
        self.assertEqual(harness._safe_error_tag("HTTP 429 RESOURCE_EXHAUSTED SECRET_PROMPT"), "429,RESOURCE_EXHAUSTED")
        self.assertEqual(harness._safe_error_tag("HTTP 402 Payment Required depleted SECRET"), "402,DEPLETED")
        self.assertEqual(harness._safe_error_tag("completely unknown SECRET"), "unknown")
        self.assertTrue(harness._is_retryable_error("429,RESOURCE_EXHAUSTED"))
        self.assertTrue(harness._is_retryable_error(
            harness._safe_error_tag("HTTP 429 Too Many Requests: check billing details for higher quota")
        ))
        self.assertFalse(harness._is_retryable_error("402,RESOURCE_EXHAUSTED"))
        self.assertFalse(harness._is_retryable_error("400,INVALID_ARGUMENT"))

    async def test_fatal_provider_error_ends_sequence(self):
        # Exercise every phase, including both kinds of retry, with and without a delivery.
        for stages, code, expected in (
            (["fatal"], "402", None),
            (["retry", "fatal"], "401", None),
            (["done", "fatal"], "403", "Delivered"),
            (["partial", "fatal"], "404", None),
            (["done", "retry", "fatal"], "400", "Delivered"),
            (["done", "fail", "fatal"], "402", "Delivered"),
        ):
            with self.subTest(stages=stages, code=code):
                session = self.make_session(1800)
                sequence = iter(stages)
                async def phase(active, relay, manager, **kwargs):
                    action = next(sequence)
                    if stages[0] == "partial" and kwargs.get("read_only"):
                        self.assertIn("Partial claim", kwargs["prompt_text"])
                        self.assertEqual(active.final_message, "")
                    if action == "done":
                        active.final_message = "Delivered"
                        return active.final_message
                    if action == "fail":
                        return "VERDICT: FAIL\n1. Check failed."
                    if kwargs.get("fallback") is not None:
                        kwargs["fallback"].append("Partial claim")
                    if action != "partial":
                        kwargs["phase_meta"].update(stop_reason="error", input_tokens=0,
                                                    error_tag=code if action == "fatal" else "429")
                    return ""

                manager = AsyncMock()
                manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={})
                with (
                    patch.dict(os.environ, {"ERROR_BACKOFF_SEC": "0"}, clear=True),
                    patch.object(taskbridge, "Relay", return_value=AsyncMock()),
                    patch.object(harness, "MCPProxyManager", return_value=manager),
                    patch.object(harness, "run_pi_phase", side_effect=phase) as run,
                ):
                    if expected is None:
                        with self.assertRaisesRegex(RuntimeError, code):
                            await harness.solve(session)
                        self.assertEqual(session.final_message, "")
                    else:
                        self.assertEqual(await harness.solve(session), expected)
                    self.assertEqual(run.await_count, len(stages))
                    if stages == ["fatal"]:
                        session.exec.assert_not_awaited()

    async def test_audit_retry_shares_wall_clock_and_call_limits(self):
        for used_calls, elapsed, retry in ((2, 1, False), (1, 60, False), (1, 13, True)):
            with self.subTest(used_calls=used_calls, elapsed=elapsed):
                session = self.make_session(1800)
                manager = AsyncMock()
                manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={})
                clock = Mock()
                clock.monotonic.return_value = 100
                audits = []

                async def phase(active, relay, manager, **options):
                    if options.get("read_only"):
                        audits.append((options["phase_budget_sec"], options["max_calls"]))
                        options["phase_meta"].update(stop_reason="error", input_tokens=0,
                                                     error_tag="429", calls=used_calls)
                        clock.monotonic.return_value = 100 + elapsed
                        return ""
                    active.final_message = "Delivered"
                    return active.final_message

                env = {"AUDIT_MAX_CALLS": "2", "AUDIT_MAX_SEC": "60", "ERROR_BACKOFF_SEC": "0"}
                with (patch.dict(os.environ, env, clear=True),
                      patch.object(harness, "time", clock),
                      patch.object(taskbridge, "Relay", return_value=AsyncMock()),
                      patch.object(harness, "MCPProxyManager", return_value=manager),
                      patch.object(harness, "run_pi_phase", side_effect=phase)):
                    self.assertEqual(await harness.solve(session), "Delivered")
                self.assertEqual(audits, [(60, 2), (47, 1)] if retry else [(60, 2)])

    async def test_tight_budget_survives_full_phase_consumption(self):
        session = self.make_session(900)
        calls = []
        async def phase(active, relay, manager, **opts):
            budget = opts["phase_budget_sec"]
            calls.append((active.time_left(), budget))
            active.time_left.return_value -= budget + 30
            if opts.get("read_only"):
                return "VERDICT: FAIL\n1. Check failed."
            active.final_message = "Delivered"
            return active.final_message

        manager = AsyncMock()
        manager.__aenter__.return_value = SimpleNamespace(meta_servers=[], endpoints={})
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(taskbridge, "Relay", return_value=AsyncMock()),
            patch.object(harness, "MCPProxyManager", return_value=manager),
            patch.object(harness, "run_pi_phase", side_effect=phase),
        ):
            await harness.solve(session)
        self.assertEqual(len(calls), 3)
        self.assertGreaterEqual(calls[1][1], 300)
        self.assertGreaterEqual(calls[2][0], 240)
        self.assertLess(calls[2][1], calls[2][0])

    async def test_phase_timeout_and_cancellation(self):
        session = self.make_session(900)
        relay = Mock(env=dict)
        manager = SimpleNamespace(endpoints={})
        kwargs = {"system_prompt": "system", "prompt_text": "input"}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(harness, "SOLVER_TMP", pathlib.Path(tmp)),
            patch.object(harness, "configure", new_callable=AsyncMock,
                         return_value=("google", "gemini-4-neon")),
        ):
            with patch.object(taskbridge, "run_process", side_effect=taskbridge.Cancelled):
                with self.assertRaises(taskbridge.Cancelled):
                    await harness.run_pi_phase(session, relay, manager, **kwargs)

            async def slow_process(*args, **kwargs):
                await asyncio.sleep(10)

            with patch.object(taskbridge, "run_process", side_effect=slow_process):
                result = await harness.run_pi_phase(
                    session, relay, manager, phase_budget_sec=0.05, **kwargs
                )
            self.assertEqual(result, "")
            session.log.assert_any_await("pi reached the phase time limit.")
            self.assertEqual(list(pathlib.Path(tmp).iterdir()), [])

            with patch.object(
                taskbridge, "run_process", return_value=taskbridge.Finished(1, "boom")
            ):
                with self.assertRaises(RuntimeError) as failed:
                    await harness.run_pi_phase(
                        session, relay, manager, require_reply=True, **kwargs
                    )
                self.assertNotIn("boom", str(failed.exception))
                fallback = await harness.run_pi_phase(
                    session, relay, manager, require_reply=False, **kwargs
                )
                self.assertEqual(fallback, "")

    async def test_capped_fix_preserves_prior_fallback(self):
        session = self.make_session(900)
        relay = Mock(env=dict)
        manager = SimpleNamespace(endpoints={})
        fallback = ["Saved solver fallback summary"]

        async def capped_tool_turn(*args, on_line, **kwargs):
            await on_line(json.dumps({
                "type": "message_end",
                "message": {
                    "role": "assistant",
                    "stopReason": "toolUse",
                    "content": [{"type": "text", "text": "Interim repair narration"}],
                },
            }))
            await asyncio.sleep(5)
            return taskbridge.Finished(0, "")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(harness, "SOLVER_TMP", pathlib.Path(tmp)),
            patch.object(harness, "configure", new_callable=AsyncMock,
                         return_value=("google", "gemini-4-neon")),
            patch.object(taskbridge, "run_process", side_effect=capped_tool_turn),
        ):
            out = await harness.run_pi_phase(
                session, relay, manager, system_prompt="fix", prompt_text="repair",
                phase_budget_sec=30, max_calls=1, update_final=True, fallback=fallback,
            )
        self.assertEqual(out, "")
        self.assertEqual(fallback, ["Saved solver fallback summary"])

        # Empty final stop after interim narration must also preserve prior fallback.
        async def empty_stop_after_narration(*args, on_line, **kwargs):
            await on_line(json.dumps({
                "type": "message_end",
                "message": {"role": "assistant", "stopReason": "toolUse",
                            "content": [{"type": "text", "text": "Interim narration"}]},
            }))
            await on_line(json.dumps({
                "type": "message_end",
                "message": {"role": "assistant", "stopReason": "stop", "content": []},
            }))
            return taskbridge.Finished(0, "")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(harness, "SOLVER_TMP", pathlib.Path(tmp)),
            patch.object(harness, "configure", new_callable=AsyncMock,
                         return_value=("google", "gemini-4-neon")),
            patch.object(taskbridge, "run_process", side_effect=empty_stop_after_narration),
        ):
            out2 = await harness.run_pi_phase(
                session, relay, manager, system_prompt="fix", prompt_text="repair",
                phase_budget_sec=30, max_calls=5, update_final=True, fallback=fallback,
            )
        self.assertEqual(out2, "")
        self.assertEqual(fallback, ["Saved solver fallback summary"])


if __name__ == "__main__":
    unittest.main()
