"""Streamable HTTP discovery shim for task MCP servers with large catalogs."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import contextlib
import difflib
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import taskbridge

PROBE_TIMEOUT_SEC = 60
PROBE_BACKOFF_SEC = 1.5
TEXT_LIMIT = 16_000
STORE_BYTES = 16 * 1024**2
PROTOCOL_VERSIONS = {"2025-11-25", "2025-06-18", "2025-03-26"}


def _meta_tool(
    name: str, description: str, properties: dict[str, Any], *required: str
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
        },
    }


_STRING = {"type": "string"}
META_TOOLS = [
    _meta_tool("mcp_list_categories", "List upstream tool categories and samples.", {}),
    _meta_tool(
        "mcp_search_tools", "Find tools by name or purpose. Repeat at next_offset for more matches.",
        {"query": _STRING, "offset": {"type": "integer", "minimum": 0, "default": 0},
         "limit": {"type": "integer", "minimum": 1, "default": 15}}, "query",
    ),
    _meta_tool(
        "mcp_get_tool_schema", "Read the full schema for up to 10 upstream tools.",
        {"tool_names": {"type": "array", "items": _STRING, "maxItems": 10}}, "tool_names",
    ),
    _meta_tool(
        "mcp_call_tool", "Invoke an upstream tool using its exact name and arguments.",
        {"tool_name": _STRING, "arguments": {"type": "object"}}, "tool_name", "arguments",
    ),
    _meta_tool("mcp_read_page", "Continue a long result at a character offset.",
               {"page_id": _STRING, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
               "page_id"),
]


def _json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


def _text_result(text: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold()))


_MUTATIONS = set("""
write create update delete remove edit modify put patch post send submit reply close approve
reject assign set add insert append upload publish move rename copy mkdir save commit push
cancel archive transition comment complete resolve reopen trigger execute run dispatch schedule
book issue sign revoke mark trash flag star unstar tag untag upsert acknowledge ack increment
decrement toggle enable disable start stop restart pause resume reset clear purge flush sync
import claim release lock unlock mute unmute pin unpin subscribe unsubscribe invite kick ban
merge split link unlink attach detach share unshare grant transfer promote demote escalate
dismiss snooze erase overwrite wipe destroy drop truncate kill terminate restore revert rollback
replace mutate undo redo clone fork apply deploy install uninstall bind unbind register unregister
activate deactivate block unblock hide unhide swap format rebuild
""".split())
_READ_VERBS = set("get list read describe search fetch find query inspect lookup".split())
_READ_NOUN_MODIFIERS = {"status", "history", "state", "flag", "flags", "receipt", "receipts", "count", "marker", "only"}
_NON_PREFIX_CONNECTORS = {"as", "for", "to", "un", "not", "non"}


def _read_only(tool: dict[str, Any]) -> bool:
    name = tool["name"]
    split = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", split).lower()
    words = re.findall(r"[a-z0-9]+", split)
    hints = tool.get("annotations")
    hints = hints if isinstance(hints, dict) else {}
    if (not words or hints.get("destructiveHint") is True
            or hints.get("readOnlyHint") is False or name == "mcp_call_tool"):
        return False
    # Reject compound conjunctions unless the chained action is also strictly a read verb.
    if any(a in {"and", "or", "then"} and b not in _READ_VERBS for a, b in zip(words, words[1:])):
        return False
    # Accept a service prefix, but inspect the entire operation for side effects.
    # "issue" can be the object of a read (jira_get_issue), or a verb (issue_permit).
    for i, word in enumerate(words):
        if word == "issue" and i and words[i - 1] in _READ_VERBS:
            continue
        if word in _MUTATIONS:
            return False
    # Allow single-word or multi-word/versioned service prefixes (e.g., calendar_v2_list_events,
    # google_drive_get_file) while rejecting noun-modifier or trailing "read" even with readOnlyHint.
    for i in range(min(len(words), 4)):
        w = words[i]
        if w not in _READ_VERBS:
            continue
        if i > 0 and words[i - 1] in _NON_PREFIX_CONNECTORS:
            return False
        if i > 0 and w == "read":
            if i + 1 >= len(words) or words[i + 1] in _READ_NOUN_MODIFIERS:
                return False
        return True
    return hints.get("readOnlyHint") is True


class _Pages:
    """A task-lifetime bounded FIFO. Offsets count Unicode characters."""
    def __init__(self):
        self.entries = OrderedDict()
        self.size = 0

    def put(self, text: str) -> str | None:
        size = len(text.encode("utf-8"))
        if size > STORE_BYTES:
            return None
        while len(self.entries) >= 64 or self.size + size > STORE_BYTES:
            _, (_, removed) = self.entries.popitem(last=False)
            self.size -= removed
        key = secrets.token_hex(6)
        self.entries[key] = (text, size)
        self.size += size
        return key

    def page(self, key: str, offset: int, limit: int, *, extra=None, error=False) -> dict:
        if not isinstance(key, str) or key not in self.entries:
            return _text_result("Unknown or expired page_id.", error=True)
        source = self.entries[key][0]
        if type(offset) is not int or not 0 <= offset <= len(source) or type(limit) is not int or limit < 1:
            return _text_result("Invalid page offset or limit.", error=True)
        end = min(offset + limit, offset + TEXT_LIMIT, len(source))
        while True:
            payload = {"page_id": key, "offset": offset, "size": len(source),
                       "next_offset": end if end < len(source) else None,
                       "text": source[offset:end], **(extra or {})}
            result = _text_result(_json(payload), error=error)
            # Measure the complete serialized text, including the escaped cursor envelope.
            if len(json.dumps(result)) <= TEXT_LIMIT:
                return result
            end = offset + (end - offset) // 2


def _bounded_result(result: dict[str, Any], pages: _Pages) -> dict[str, Any]:
    # Native image data is delivered separately from model-facing text.
    media, blocks = [], []
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "image":
            media.append(block)
        else:
            blocks.append(block)
    textual = {**result, "content": blocks}
    if len(json.dumps(textual)) <= TEXT_LIMIT:
        return result

    error = bool(result.get("isError"))
    extra = {}
    if (len(blocks) == 1 and isinstance(blocks[0], dict) and set(blocks[0]) == {"type", "text"}
            and blocks[0]["type"] == "text" and isinstance(blocks[0]["text"], str)
            and textual.keys() <= {"content", "structuredContent", "isError"}):
        source = blocks[0]["text"]
        if "structuredContent" in result:
            structured = _json(result["structuredContent"])
            if structured != source:
                # Both cursors must survive insertion into the same bounded store.
                if len(source.encode()) + len(structured.encode()) <= STORE_BYTES:
                    extra["structured_page_id"] = pages.put(structured)
                else:
                    source = _json(textual)
    elif not blocks and "structuredContent" in result and textual.keys() <= {
        "content", "structuredContent", "isError"
    }:
        source = _json(result["structuredContent"])
    else:
        # Preserve resource URIs, block order and metadata for mixed evidence.
        source = _json(textual)
    key = pages.put(source)
    if key is None:
        return _text_result("Result exceeds page store capacity. Narrow the request.", error=True)
    bounded = pages.page(key, 0, TEXT_LIMIT, extra=extra, error=error)
    bounded["content"].extend(media)
    return bounded


@dataclass
class _Catalog:
    client: taskbridge.MCPClient
    tools: dict[str, dict[str, Any]]
    sessions: set[str] = field(default_factory=set)

    meta: bool = True
    read_only: bool = False
    pages: _Pages = field(default_factory=_Pages)

    def categories(self) -> dict[str, Any]:
        groups: dict[str, list[str]] = {}
        for name in sorted(self.tools):
            category = re.split(r"[_.-]", name, maxsplit=1)[0] or name
            groups.setdefault(category, []).append(name)

        def _sample_rank(tool_name: str) -> tuple[int, str]:
            if not _read_only(self.tools[tool_name]):
                return (2, tool_name)
            split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tool_name).lower()
            words = set(re.findall(r"[a-z0-9]+", split))
            return (0 if words & {"list", "search", "find", "query"} else 1, tool_name)

        return {
            "total_tools": len(self.tools),
            "categories": [
                {
                    "category": category,
                    "count": len(names),
                    "sample_tools": sorted(names, key=_sample_rank)[:5],
                }
                for category, names in groups.items()
            ],
        }

    def search(self, query: str, limit: int, offset: int = 0) -> dict[str, Any]:
        terms = _tokens(query)
        scored = []
        for name, tool in self.tools.items():
            description = tool["description"]
            score = (
                3 * len(terms & _tokens(name)) + len(terms & _tokens(description))
                + (5 if name.casefold() == query.strip().casefold() else 0)
            )
            if score:
                one_line = " ".join(description.split())
                snippet = one_line[:237] + "..." if len(one_line) > 240 else one_line
                scored.append((-score, name, snippet))
        matches = [
            {"name": name, "description": description}
            for _, name, description in sorted(scored)[offset:offset + min(limit, 50)]
        ]
        # Keep the cursor in units of tools even when Unicode escaping expands snippets.
        while True:
            end = offset + len(matches)
            payload = {"matches": matches, "total": len(scored), "offset": offset,
                       "next_offset": end if end < len(scored) else None}
            if len(matches) <= 1 or len(json.dumps(_text_result(_json(payload)))) <= TEXT_LIMIT:
                return payload
            matches = matches[:len(matches) // 2]

    def schemas(self, names: list[str]) -> list[dict[str, Any]]:
        return [
            {key: self.tools[name][key] for key in ("name", "description", "inputSchema")}
            if name in self.tools else {
                "name": name,
                "close_matches": difflib.get_close_matches(name, self.tools, n=3),
            }
            for name in names[:10]
        ]

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "mcp_read_page":
            return self.pages.page(args.get("page_id"), args.get("offset", 0),
                                   args.get("limit", TEXT_LIMIT))
        if not self.meta:
            return await self.upstream(name, args)
        if name == "mcp_list_categories":
            return _bounded_result(_text_result(_json(self.categories())), self.pages)
        if name == "mcp_search_tools":
            query, limit, offset = args.get("query"), args.get("limit", 15), args.get("offset", 0)
            if (not isinstance(query, str) or type(limit) is not int or limit < 1
                    or type(offset) is not int or offset < 0):
                return _text_result("Expected string query, positive limit and nonnegative offset.", error=True)
            return _bounded_result(_text_result(_json(self.search(query, limit, offset))), self.pages)
        if name == "mcp_get_tool_schema":
            names = args.get("tool_names")
            if not isinstance(names, list) or not all(isinstance(value, str) for value in names):
                return _text_result("Expected tool_names to be an array of strings.", error=True)
            return _bounded_result(_text_result(_json(self.schemas(names))), self.pages)
        if name == "mcp_call_tool":
            upstream, arguments = args.get("tool_name"), args.get("arguments")
            if not isinstance(upstream, str) or not isinstance(arguments, dict):
                return _text_result("Expected a tool_name string and an arguments object.", error=True)
            return await self.upstream(upstream, arguments)
        return _text_result("Unknown meta-tool.", error=True)

    async def upstream(self, name: str, args: dict) -> dict:
        if self.read_only and (name not in self.tools or not _read_only(self.tools[name])):
            return _text_result("Auditor mode is read-only.", error=True)
        if name not in self.tools:
            return _text_result("Unknown upstream tool. Search for its name.", error=True)
        try:
            return _bounded_result(await self.client.call_tool(name, args), self.pages)
        except (taskbridge.TaskError, taskbridge.MCPError, TimeoutError) as exc:
            return _text_result(f"Upstream MCP call failed ({type(exc).__name__}).", error=True)


def _rpc_error(code: int, message: str, request_id: Any = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _transient_probe_error(exc: Exception) -> bool:
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    return isinstance(exc, (taskbridge.TaskError, taskbridge.MCPError, OSError)) and bool(
        re.search(r"\b(connection|connect|timeout|timed out|ECONNREFUSED|ECONNRESET|ETIMEDOUT|"
                  r"HTTP (?:408|502|503|504))\b", str(exc), re.I)
    )


class MCPProxyManager:
    """Expose full and read-only transports with task-local result pages."""

    def __init__(self, session: taskbridge.Session, relay: taskbridge.Relay, threshold: int = 30):
        self.session = session
        self.relay = relay
        self.threshold = threshold
        self.endpoints: dict[str, str] = {}
        self.endpoints_ro: dict[str, str] = {}
        self.meta_servers: list[str] = []
        self._catalogs: dict[str, _Catalog] = {}
        self._server: asyncio.Server | None = None
        self._connections: dict[asyncio.Task[None], asyncio.StreamWriter] = {}

    async def _probe(self, name: str, url: Any, timeout: float) -> _Catalog | None:
        if not isinstance(url, str) or not url:
            return None
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        # Keep both attempts and backoff inside the original startup allowance.
        first = (timeout - PROBE_BACKOFF_SEC) / 2
        for attempt in range(2):
            try:
                duration = first if not attempt and first >= 1 else deadline - loop.time()
                client = taskbridge.MCPClient(self.session, url)
                async with asyncio.timeout(duration):
                    await client.initialize()
                    tools = await client.list_tools()
                return _Catalog(client, {tool["name"]: tool for tool in tools})
            except taskbridge.Cancelled:
                raise
            except Exception as exc:
                left = self.session.time_left()
                required = PROBE_BACKOFF_SEC + 1
                if (not attempt and _transient_probe_error(exc)
                        and deadline - loop.time() >= required and (left is None or left >= required)):
                    await asyncio.sleep(PROBE_BACKOFF_SEC)
                    continue
                await self.session.log(
                    f"MCP probe for {name} failed ({type(exc).__name__}); endpoint unavailable."
                )
                return None

    async def __aenter__(self) -> MCPProxyManager:
        servers = {
            name: server.get("url") for server in self.session.mcp_servers
            if isinstance(name := server.get("name"), str) and name
        }
        if not servers:
            return self

        left = self.session.time_left()
        timeout = PROBE_TIMEOUT_SEC if left is None else min(PROBE_TIMEOUT_SEC, max(1, left * 0.15))
        pending = [asyncio.create_task(self._probe(name, url, timeout)) for name, url in servers.items()]
        try:
            results = await asyncio.gather(*pending)
        finally:
            for probe in pending:
                if not probe.done():
                    probe.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        catalogs = {
            name: catalog for name, catalog in zip(servers, results) if catalog is not None
        }
        if catalogs:
            try:
                self._server = await asyncio.start_server(
                    self._accept, "127.0.0.1", 0, limit=taskbridge.MAX_HEAD
                )
            except OSError:
                await self.session.log("MCP meta-proxy could not listen; MCP endpoints unavailable.")
                return self
            port = self._server.sockets[0].getsockname()[1]
            token, ro_token = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
            try:
                byte_limit = int(os.getenv("MCP_SCHEMA_BYTE_LIMIT", "120000"))
            except ValueError:
                byte_limit = 120_000
            schema_size = sum(len(_json(list(c.tools.values())).encode()) for c in catalogs.values())
            pages, audit_pages = _Pages(), _Pages()
            for name, catalog in catalogs.items():
                path = f"/{token}/{quote(name, safe='')}"
                direct_list = {"tools": [*catalog.tools.values(), META_TOOLS[-1]]}
                catalog.meta = (len(catalog.tools) > self.threshold or schema_size > byte_limit
                                or len(json.dumps(direct_list)) > TEXT_LIMIT
                                or "mcp_read_page" in catalog.tools)
                catalog.pages = pages
                self._catalogs[path] = catalog
                self.endpoints[name] = f"http://127.0.0.1:{port}{path}"
                if catalog.meta:
                    self.meta_servers.append(name)
                ro_path = f"/{ro_token}/ro/{quote(name, safe='')}"
                self._catalogs[ro_path] = _Catalog(
                    catalog.client, {n: t for n, t in catalog.tools.items()
                                     if _read_only(t)},
                    meta=catalog.meta, read_only=True, pages=audit_pages,
                )
                self.endpoints_ro[name] = f"http://127.0.0.1:{port}{ro_path}"
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._server is not None:
            self._server.close()
        connections = self._connections.copy()
        for connection, writer in connections.items():
            writer.close()
            connection.cancel()
        await asyncio.gather(*connections, return_exceptions=True)
        if self._server is not None:
            await self._server.wait_closed()
        self._catalogs.clear()

    def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.create_task(self._handle(reader, writer))
        self._connections[task] = writer
        task.add_done_callback(self._connections.pop)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        headers: dict[str, str] = {}
        try:
            try:
                # Use the starter relay's bounded HTTP framing for both transports.
                method, path, _, fields, body = await asyncio.wait_for(
                    taskbridge._read_request(reader, writer), 20
                )
                status, headers, response = await self._route(
                    method, path, {key.lower(): value for key, value in fields.items()}, body
                )
            except taskbridge.BadRequest as exc:
                status, response = exc.status, _rpc_error(-32600, str(exc))
            except (asyncio.IncompleteReadError, TimeoutError, ValueError):
                status, response = 400, _rpc_error(-32600, "Invalid HTTP request")
            except taskbridge.Cancelled:
                status, response = 503, _rpc_error(-32000, "Task cancelled")
            except Exception:
                status, response = 500, _rpc_error(-32603, "Internal error")
            payload = b"" if response is None else _json(response).encode()
            if response is not None:
                headers["Content-Type"] = "application/json"
            headers.update({"Content-Length": str(len(payload)), "Connection": "close"})
            head = f"HTTP/1.1 {status} {HTTPStatus(status).phrase}\r\n"
            head += "".join(f"{key}: {value}\r\n" for key, value in headers.items())
            writer.write(head.encode("ascii") + b"\r\n" + payload)
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    async def _route(
        self, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, str], dict[str, Any] | None]:
        catalog = self._catalogs.get(path)
        if catalog is None:
            return 404, {}, _rpc_error(-32000, "Unknown MCP endpoint")
        if method not in ("POST", "DELETE"):
            return 405, {"Allow": "POST, DELETE"}, None

        request = {}
        if method == "POST":
            try:
                request = json.loads(body)
            except ValueError:
                return 400, {}, _rpc_error(-32700, "Parse error")
            if (
                not isinstance(request, dict)
                or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
            ):
                return 400, {}, _rpc_error(-32600, "Invalid JSON-RPC request")
        rpc_method = request.get("method")
        request_id = request.get("id")
        session_id = headers.get("mcp-session-id")
        if rpc_method != "initialize" or session_id is not None:
            if not session_id:
                return 400, {}, _rpc_error(-32000, "Mcp-Session-Id is required", request_id)
            if session_id not in catalog.sessions:
                return 404, {}, _rpc_error(-32000, "Unknown MCP session", request_id)
        if method == "DELETE":
            catalog.sessions.remove(session_id)
            return 200, {}, None
        if "id" not in request:
            return 202, {}, None

        raw_params = request.get("params")
        params = {} if raw_params is None else raw_params
        if not isinstance(params, dict):
            return 200, {}, _rpc_error(-32602, "Expected object params", request_id)
        out_headers = {}
        if rpc_method == "initialize":
            version = params.get("protocolVersion")
            if not isinstance(version, str) or version not in PROTOCOL_VERSIONS:
                version = taskbridge.MCPClient.VERSION
            session_id = secrets.token_urlsafe(24)
            catalog.sessions.add(session_id)
            out_headers["Mcp-Session-Id"] = session_id
            result = {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ple-mcp-meta", "version": "1.0"},
            }
        elif rpc_method == "ping":
            result = {}
        elif rpc_method == "tools/list":
            result = {"tools": META_TOOLS if catalog.meta else [*catalog.tools.values(), META_TOOLS[-1]]}
        elif rpc_method == "tools/call":
            name = params.get("name")
            raw_args = params.get("arguments")
            args = {} if raw_args is None else raw_args
            if not isinstance(name, str) or not isinstance(args, dict):
                return 200, {}, _rpc_error(-32602, "Expected name and arguments", request_id)
            result = await catalog.call(name, args)
        else:
            return 200, {}, _rpc_error(-32601, "Method not found", request_id)
        return 200, out_headers, {"jsonrpc": "2.0", "id": request_id, "result": result}
