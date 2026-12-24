"""A small client for a local Meko server (MCP, and REST where MCP has no tool), and an in-memory double for the tests.

Meko replies to some failures with a normal result that holds {"error": ...}. Those are raised here,
so an outage can never be read as "nothing found".
"""
import base64, copy, hashlib, json, os, time, urllib.error, urllib.request
from pathlib import Path

HELP = "See 'Run it on your own Meko' in README.md."


class MekoError(RuntimeError):
    pass


class Meko:
    kind = "local Meko"

    def __init__(self, url=None, token=None):
        self.url = url or os.environ.get("MEKO_URL", "http://127.0.0.1:7777/mcp")
        if not self.url.startswith(("http://127.0.0.1", "http://localhost")):
            raise MekoError("This project talks to a local Meko only.")
        path = os.environ.get("MEKO_TOKEN_FILE")
        self.token = token or (Path(path).read_text().strip() if path and Path(path).exists() else os.environ.get("MEKO_TOKEN", ""))
        if not self.token:
            raise MekoError(f"No Meko token. Set MEKO_TOKEN to the output of `meko token`. {HELP}")
        self.calls, self._tools = 0, None

    def _http(self, method, url, body=None):
        self.calls += 1
        req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, {
            "Authorization": f"Bearer {self.token}", "User-Agent": "recall-notice/1.0",
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise MekoError(f"Meko refused the token. Set MEKO_TOKEN to the output of `meko token`. {HELP}") from None
            raise MekoError(f"{method} {url.split('/api/v1')[-1]}: {e.code} {e.read().decode()[:300]}") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            raise MekoError(f"No Meko answers at {self.url} ({getattr(e, 'reason', e)}). Start it with `meko start`. {HELP}") from None

    def _rpc(self, method, params=None):
        out = self._http("POST", self.url, {"jsonrpc": "2.0", "id": self.calls, "method": method, "params": params or {}})
        if "error" in out:
            raise MekoError(f"{method}: {out['error']}")
        return out["result"]

    def rest(self, method, path, body=None):
        return self._http(method, self.url.removesuffix("/mcp") + "/api/v1" + path, body)["data"]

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

    # ---- set-up ----
    def version(self):
        r = self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "recall-notice", "version": "1"}})
        return r["serverInfo"]["version"]

    def tools(self):
        if self._tools is None:
            self._tools = sorted(t["name"] for t in self._rpc("tools/list")["tools"])
        return self._tools

    def datapacks(self):
        return {d["datapack_name"]: d["datapack_id"] for d in self.rest("GET", "/datapacks")}

    def create_datapack(self, name):
        # Meko wants every call tied to a conversation, so the first one lives in the default datapack.
        conv = self.conversation(None, "setup", "Recall Notice setup", f"setup-{name}")
        return self.tool("datapack_create", name=name, conversation_id=conv)["datapack_id"]

    def upload(self, dp, conv, agent, path):
        self.tool("knowledgebase_upload_file", datapack_id=dp, conversation_id=conv, agent_id=agent, path=str(path))

    def wait_for_files(self, dp, conv, want, seconds=120):
        end = time.time() + seconds
        while time.time() < end:
            if self.tool("datapack_describe", datapack_id=dp, conversation_id=conv).get("knowledge_chunk_count", 0) >= want:
                return
            time.sleep(1)
        raise MekoError("The reference pages were not indexed in time.")

    # ---- conversations and their traces ----
    def conversation(self, dp, agent, title, session):
        return self.tool("conversation_create", datapack_id=dp, agent_id=agent, title=title, session_id=session)["id"]

    def add_turn(self, dp, conv, agent, user, output, reasoning=None, plan=None, metadata=None, seed=None, usage=None):
        r = self.tool("conversation_add_message", datapack_id=dp, conversation_id=conv, agent_id=agent, input=user, output=output,
                      reasoning=reasoning, plan=plan, metadata=json.dumps(metadata or {}, ensure_ascii=False), seed=seed)
        # Meko Cloud has a tool for token counts. The local version has none, so there the counts stay in the turn's metadata.
        if usage and "track_token_usage" in self.tools():
            self.tool("track_token_usage", datapack_id=dp, conversation_id=conv, message_id=r["message_id"], name="model call", model=usage["model"],
                      input_tokens=usage["tokens_in"], output_tokens=usage["tokens_out"], total_tokens=usage["tokens_in"] + usage["tokens_out"])
        return r

    def conversations(self, dp, agent):
        """[(id, title)] of one agent, oldest first."""
        out, offset = [], 0
        while True:
            page = self.tool("conversation_list", datapack_id=dp, agent_id=agent, limit=100, offset=offset)
            out += [(c["id"], c["title"], c["created_at"]) for c in page["conversations"] if c["agent_id"] == agent]
            offset += 100
            if not page["has_more"]:
                return [(i, t) for i, t, _ in sorted(out, key=lambda c: c[2])]

    def turns(self, dp, conv, agent):
        got = self.tool("conversation_get", datapack_id=dp, conversation_id=conv, agent_id=agent, include_messages=True, limit=500)
        return sorted(got["messages"] if got["message_count"] else [], key=lambda m: m["created_at"])

    def searches(self, dp, conv):
        """Meko's own log of the look-ups in a conversation: what it returned, whatever the agent says it got."""
        out = []
        for turn in self.rest("GET", f"/datapacks/{dp}/conversations/{conv}")["conversation"]["thread"]:
            for c in turn["calls"]:
                if c["tool"] == "context_search" and c["ok"]:
                    out.append(dict(call=c["id"], at=c["at"], agent=c["agent_id"], pages_and_collective=c["kb_n"],
                                    memories=[i for s in c["steps"] if s["step"] == "memory_search" for i in s.get("ids", [])]))
        return out

    # ---- memory ----
    def add_memory(self, dp, conv, agent, text, metadata):
        return self.tool("memory_add", datapack_id=dp, conversation_id=conv, agent_id=agent, text=text,
                         metadata=json.dumps(metadata))["results"][0]["id"]

    def delete_memory(self, dp, conv, agent, memory_id):
        return self.tool("memory_delete_by_id", datapack_id=dp, conversation_id=conv, agent_id=agent, memory_id=memory_id)

    def promote(self, dp, conv, agent, memory_id):
        r = self.tool("memory_promote", datapack_id=dp, conversation_id=conv, agent_id=agent, memory_ids=[memory_id])
        if r["inserted_ids"] != [memory_id]:
            raise MekoError(f"memory_promote: {r}")

    def collective(self, dp):
        return {m["id"]: m["data"] for m in self.rest("GET", f"/promoted-memories?datapack_id={dp}")["promoted_memories"]}

    def withdraw_collective(self, dp, memory_id):
        """No MCP tool can do this, and a promoted memory cannot be edited: it is withdrawn, and a corrected one promoted."""
        self.rest("DELETE", f"/promoted-memories/{memory_id}?datapack_id={dp}")

    def search(self, dp, conv, agent, query, limit):
        """context_search, sorted into collective memory, the agents' own memory, and reference pages; best first."""
        res = self.tool("context_search", datapack_id=dp, conversation_id=conv, agent_id=agent, query=query, limit=limit)["results"]
        if res.get("memory") is None or res.get("knowledge_base") is None:
            raise MekoError("context_search: a source did not answer")
        hits = lambda b: b["results"] if isinstance(b, dict) and "results" in b else b
        kb = hits(res["knowledge_base"])
        shared = [h["metadata_filters"]["memory_id"] for h in kb if h["metadata_filters"].get("source") == "memory"]
        return dict(collective=shared, memories=[h["id"] for h in hits(res["memory"])], pages=[h["chunk_text"] for h in kb if h["metadata_filters"].get("source") != "memory"])

    # ---- what Meko could not answer (Context Gaps, the local form of self-learning) ----
    def ask_memory(self, dp, conv, agent, question):
        """memory_search. Meko judges its own reply and keeps the question if it found nothing relevant."""
        return self.tool("memory_search", datapack_id=dp, conversation_id=conv, agent_id=agent, query=question, limit=5)["results"]

    def gaps(self, dp):
        return {q["query"]: dict(quality=q["quality"], key=q["key"], state=q["state"]) for q in self.rest("GET", f"/datapacks/{dp}/questions?state=all")["questions"]}

    def teach(self, dp, key, text):
        """Answer a gap. Meko saves the text as a memory and marks the question taught."""
        return self.rest("POST", f"/datapacks/{dp}/questions/teach", dict(key=key, text=text))["taught"]["memory_id"]

    # ---- files ----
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
    def tools(self): return []
    def datapacks(self): return {n: n for n in self.packs}

    def create_datapack(self, name):
        self.packs[name] = dict(mem=[], shared=[], pages=[], art={}, conv={}, gaps={})
        return name

    def upload(self, dp, conv, agent, path): self.packs[dp]["pages"].append(Path(path).read_text())
    def wait_for_files(self, dp, conv, want, seconds=0): pass

    def conversation(self, dp, agent, title, session):
        self.packs[dp]["conv"].setdefault(session, dict(agent=agent, title=title, turns=[], searches=[]))
        return session

    def add_turn(self, dp, conv, agent, user, output, reasoning=None, plan=None, metadata=None, seed=None, usage=None):
        turns = self.packs[dp]["conv"][conv]["turns"]
        if seed is None or seed not in [t["seed"] for t in turns]:
            turns.append(dict(input=user, output=output, reasoning=reasoning, plan=plan or [], metadata=json.loads(json.dumps(metadata or {})), seed=seed))

    def conversations(self, dp, agent): return [(i, c["title"]) for i, c in self.packs[dp]["conv"].items() if c["agent"] == agent]
    def turns(self, dp, conv, agent): return copy.deepcopy(self.packs[dp]["conv"][conv]["turns"])
    def searches(self, dp, conv): return self.packs[dp]["conv"][conv]["searches"]

    def add_memory(self, dp, conv, agent, text, metadata):
        self.n = getattr(self, "n", 0) + 1
        self.packs[dp]["mem"].append(dict(id=f"u{self.n}", memory=text, metadata=metadata))
        return f"u{self.n}"

    def delete_memory(self, dp, conv, agent, memory_id):
        self.packs[dp]["mem"] = [m for m in self.packs[dp]["mem"] if m["id"] != memory_id]

    def promote(self, dp, conv, agent, memory_id):
        p = self.packs[dp]
        p["shared"] += [m for m in p["mem"] if m["id"] == memory_id]
        self.delete_memory(dp, conv, agent, memory_id)

    def collective(self, dp): return {m["id"]: m["memory"] for m in self.packs[dp]["shared"]}
    def withdraw_collective(self, dp, memory_id): self.packs[dp]["shared"] = [m for m in self.packs[dp]["shared"] if m["id"] != memory_id]

    @staticmethod
    def _rank(query, rows, text=lambda r: r["memory"]):
        w = lambda s: set(s.lower().replace(".", " ").replace(",", " ").split())
        return sorted((r for r in rows if len(w(query) & w(text(r))) > 1), key=lambda r: -len(w(query) & w(text(r))))

    def search(self, dp, conv, agent, query, limit):
        self.calls += 1
        p = self.packs[dp]
        mem = [m["id"] for m in self._rank(query, p["mem"])[:limit]]
        out = dict(collective=[m["id"] for m in self._rank(query, p["shared"])[:3]], memories=mem, pages=self._rank(query, p["pages"], str)[:2])
        p["conv"][conv]["searches"].append(dict(call=self.calls, at="", agent=agent, pages_and_collective=len(out["collective"]) + len(out["pages"]), memories=mem))
        return out

    def ask_memory(self, dp, conv, agent, question):
        got = self._rank(question, self.packs[dp]["mem"])
        if not got:
            self.packs[dp]["gaps"].setdefault(question, dict(quality="empty", key=question.lower(), state="open"))
        return got

    def gaps(self, dp): return self.packs[dp]["gaps"]

    def teach(self, dp, key, text):
        for q in self.packs[dp]["gaps"].values():
            if q["key"] == key:
                q["state"] = "taught"
        return self.add_memory(dp, None, "meko_web_ui", text, {})

    def put(self, dp, conv, agent, filename, data):
        h = hashlib.sha256(data).hexdigest(); self.packs[dp]["art"][h] = data; return h
    def get(self, dp, conv, agent, content_hash): return self.packs[dp]["art"][content_hash]
