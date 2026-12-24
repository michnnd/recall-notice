"""A small client for a local Meko server (MCP over HTTP), and an in-memory double for the tests.

Meko replies to some failures with a normal result that holds {"error": ...}. Those are raised here,
so an outage can never be read as "nothing found".
"""
import base64, hashlib, json, os, time, urllib.request
from pathlib import Path


class MekoError(RuntimeError):
    pass


class Meko:
    kind = "local Meko"

    def __init__(self, url=None, token=None):
        self.url = url or os.environ.get("MEKO_URL", "http://127.0.0.1:7777/mcp")
        if not self.url.startswith(("http://127.0.0.1", "http://localhost")):
            raise MekoError("this project talks to a local Meko only")
        path = os.environ.get("MEKO_TOKEN_FILE")
        self.token = token or (Path(path).read_text().strip() if path else os.environ.get("MEKO_TOKEN", ""))
        self.calls = 0

    def _rpc(self, method, params=None):
        self.calls += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.calls, "method": method, "params": params or {}}).encode()
        req = urllib.request.Request(self.url, body, {
            "Authorization": f"Bearer {self.token}", "User-Agent": "recall-notice/1.0",
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read())
        if "error" in out:
            raise MekoError(f"{method}: {out['error']}")
        return out["result"]

    def tool(self, name, /, **args):
        res = self._rpc("tools/call", {"name": name, "arguments": {k: v for k, v in args.items() if v is not None}})
        text = "".join(c.get("text", "") for c in res.get("content", []))
        try:
            data = json.loads(text)
        except ValueError:
            data = {"error": text}
        if res.get("isError") or (isinstance(data, dict) and data.get("error")):
            raise MekoError(f"{name}: {text[:300]}")
        return data

    # ---- the calls this project needs ----
    def version(self):
        r = self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "recall-notice", "version": "1"}})
        return r["serverInfo"]["version"]

    def tools(self):
        return sorted(t["name"] for t in self._rpc("tools/list")["tools"])

    def create_datapack(self, name):
        # Meko wants every call tied to a conversation, so the first one lives in the default datapack.
        conv = self.conversation(None, "setup", "Recall Notice setup", f"setup-{name}")
        return self.tool("datapack_create", name=name, conversation_id=conv)["datapack_id"]

    def conversation(self, dp, agent, title, session):
        return self.tool("conversation_create", datapack_id=dp, agent_id=agent, title=title, session_id=session)["id"]

    def add_turn(self, dp, conv, agent, user, output, reasoning=None, metadata=None, seed=None):
        return self.tool("conversation_add_message", datapack_id=dp, conversation_id=conv, agent_id=agent, input=user,
                         output=output, reasoning=reasoning, metadata=json.dumps(metadata or {}), seed=seed)

    def add_memory(self, dp, conv, agent, text, metadata):
        return self.tool("memory_add", datapack_id=dp, conversation_id=conv, agent_id=agent, text=text,
                         metadata=json.dumps(metadata))["results"][0]["id"]

    def delete_memory(self, dp, conv, agent, memory_id):
        return self.tool("memory_delete_by_id", datapack_id=dp, conversation_id=conv, agent_id=agent, memory_id=memory_id)

    def search(self, dp, conv, agent, query, limit):
        """context_search. Returns (memory ids, runbook texts), best first."""
        res = self.tool("context_search", datapack_id=dp, conversation_id=conv, agent_id=agent, query=query, limit=limit)["results"]
        if res.get("memory") is None or res.get("knowledge_base") is None:
            raise MekoError("context_search: a source did not answer")
        hits = lambda b: b["results"] if isinstance(b, dict) and "results" in b else b
        return hits(res["memory"]), hits(res["knowledge_base"])

    def upload(self, dp, conv, agent, path):
        self.tool("knowledgebase_upload_file", datapack_id=dp, conversation_id=conv, agent_id=agent, path=str(path))

    def wait_for_files(self, dp, conv, want, seconds=120):
        end = time.time() + seconds
        while time.time() < end:
            if self.tool("datapack_describe", datapack_id=dp, conversation_id=conv).get("knowledge_chunk_count", 0) >= want:
                return
            time.sleep(1)
        raise MekoError("the runbook was not indexed in time")

    def put(self, dp, conv, agent, filename, data):
        h = self.tool("artifact_put", datapack_id=dp, conversation_id=conv, agent_id=agent, filename=filename,
                      content_type="application/json", content_base64=base64.b64encode(data).decode())["content_hash"]
        if h != hashlib.sha256(data).hexdigest():
            raise MekoError("artifact hash differs from the bytes sent")
        return h

    def get(self, dp, conv, agent, content_hash):
        r = self.tool("artifact_get", datapack_id=dp, conversation_id=conv, agent_id=agent, content_hash=content_hash)
        data = base64.b64decode(r["content_base64"])
        if hashlib.sha256(data).hexdigest() != content_hash:
            raise MekoError("artifact bytes do not match their hash")
        return data


class MemoryDouble:
    """Same interface, plain word-overlap search. For tests only; no recorded run uses it."""
    kind = "in-memory double"

    def __init__(self):
        self.packs, self.calls = {}, 0

    def version(self): return "double"
    def create_datapack(self, name):
        self.packs[name] = dict(mem=[], kb=[], art={}, turns=[]); return name
    def conversation(self, dp, agent, title, session): return session
    def add_turn(self, dp, conv, agent, user, output, reasoning=None, metadata=None, seed=None):
        self.packs[dp]["turns"].append((conv, output))
    def add_memory(self, dp, conv, agent, text, metadata):
        i = f"u{len(self.packs[dp]['mem'])}"; self.packs[dp]["mem"].append(dict(id=i, memory=text, metadata=metadata)); return i
    def delete_memory(self, dp, conv, agent, memory_id):
        self.packs[dp]["mem"] = [m for m in self.packs[dp]["mem"] if m["id"] != memory_id]
    def search(self, dp, conv, agent, query, limit):
        self.calls += 1
        w = lambda s: set(s.lower().replace(".", " ").replace(",", " ").split())
        q = w(query)
        top = lambda rows, key: sorted(rows, key=lambda m: -len(q & w(m[key])))[:limit]
        return top(self.packs[dp]["mem"], "memory"), top(self.packs[dp]["kb"], "chunk_text")
    def upload(self, dp, conv, agent, path): self.packs[dp]["kb"].append(dict(id=str(path), chunk_text=Path(path).read_text()))
    def wait_for_files(self, dp, conv, want, seconds=0): pass
    def put(self, dp, conv, agent, filename, data):
        h = hashlib.sha256(data).hexdigest(); self.packs[dp]["art"][h] = data; return h
    def get(self, dp, conv, agent, content_hash): return self.packs[dp]["art"][content_hash]
