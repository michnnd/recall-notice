"""One way to ask the model, with a log, a cache and a hard limit.

Every question is a (system prompt, user text) pair. Its key is the SHA-256 of both. Answers are kept
per key and sample number, so the same question is never paid for twice and a stopped run carries on.
"""
import hashlib, json, os, re, subprocess, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL, SECOND = "claude-haiku-4-5", "claude-sonnet-5-6"
CAP = 644  # 384 calls in the first two rounds, at most 260 more in the third
LOG = ROOT / "runs" / "calls.jsonl"


class CapReached(RuntimeError):
    pass


def key_of(system, user):
    return hashlib.sha256(json.dumps([system, user], ensure_ascii=False).encode()).hexdigest()


def parse(text, required):
    """The JSON object in an answer, or None if it is missing or lacks a field."""
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        return None
    try:
        d = json.loads(text[a:b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) and all(k in d for k in required) else None


def leak(text):
    """True if an answer holds an address or path that does not belong to the invented world."""
    mails = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
    return any(not m.lower().endswith("example") and not m.lower().endswith("example.com") for m in mails) or "/Users/" in text


class ClaudeCLI:
    """claude -p with no tools, no MCP servers, no settings, no memory files, from an empty folder."""
    def __init__(self, workdir, model=MODEL):
        self.name = model
        self.workdir = Path(workdir); self.workdir.mkdir(parents=True, exist_ok=True)
        if any(self.workdir.iterdir()):
            raise RuntimeError("the working folder for model calls must be empty")
        keep = {k: os.environ[k] for k in ("HOME", "USER", "PATH") if k in os.environ}
        self.env = dict(keep, TMPDIR="/tmp", MAX_THINKING_TOKENS="0", CLAUDE_CODE_DISABLE_ENVIRONMENT_INFO="1",
                        CLAUDE_CODE_DISABLE_ATTACHMENTS="1", CLAUDE_CODE_DISABLE_CLAUDE_MDS="1",
                        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")

    def ask(self, system, user):
        cmd = ["nice", "-n", "19", "claude", "-p", "--model", self.name, "--system-prompt", system, "--tools", "",
               "--strict-mcp-config", "--setting-sources", "", "--safe-mode", "--disable-slash-commands",
               "--no-session-persistence", "--output-format", "json"]
        r = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=180, cwd=self.workdir, env=self.env)
        try:
            d = json.loads(r.stdout)
        except ValueError:
            return dict(error=f"exit {r.returncode}, no JSON", text="", models=[], tokens_in=0, tokens_out=0)
        u = d.get("usage", {})
        return dict(error=d.get("result", "error")[:200] if d.get("is_error") else None, text=d.get("result") or "",
                    models=sorted(d.get("modelUsage", {})), tokens_in=u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                    tokens_out=u.get("output_tokens", 0))


class Recorded:
    """No model at all. With a read-only Asker it gives only answers already in the log."""
    name = MODEL


class FakeModel:
    """A predictable stand-in for the tests: closes when a note shares a name with the alert or a record is verified."""
    name = "fake"

    def __init__(self, noise=None):
        self.noise, self.asked = noise, 0

    def ask(self, system, user):
        self.asked += 1
        out = self._answer(system, user)
        return dict(error=None, text=json.dumps(out), models=["fake"], tokens_in=len(user) // 4, tokens_out=30)

    def _answer(self, system, user):
        if system.startswith("You lead"):  # copies what was closed
            ids = re.findall(r"^Alert (A-\d+)", user, re.M)
            closed = re.findall(r"^Alert (A-\d+): (.*)\n(?:(?!Verdict).*\n)*Verdict: close", user, re.M)
            return {"notes": [{"text": f"Seen before and closed: {t}", "based_on": [i]} for i, t in closed[:3]] or [{"text": "Nothing.", "based_on": ids[:1]}]}
        alert = user.split("## Shared memory notes")[0]
        names = set(re.findall(r"\b(?:\d+\.\d+\.\d+\.\d+|[a-z]+-[a-z0-9-]*[a-z0-9]|QuickBridge|\w+\.xlsm|roam VPN|orders mailbox|label printers|Eastgate door|Packing|USB)\b", alert))
        rows = re.findall(r"^\[(m-\w+)\] (.*)$", user, re.M)
        used = [i for i, t in rows if any(n in t for n in names)]
        if "depends_on" in system:
            return {"explanation": "fake", "depends_on": used[:1]}
        if self.noise and self.noise(self.asked):
            return {"reason": "noise", "relied_on": [], "verdict": "ask_owner"}
        ok = bool(used) or "verified" in alert or "blocked before it ran" in alert
        return {"reason": "fake", "relied_on": used, "plan": ["fake step"], "verdict": "close" if ok else "escalate"}


class Asker:
    def __init__(self, backend, log=LOG, cap=CAP, readonly=False):
        self.backend, self.log, self.cap, self.readonly = backend, Path(log), cap, readonly
        self.lock, self.pending = threading.Lock(), 0
        self.rows = [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []
        self.used = len(self.rows)
        self.cache = {(r["key"], r["sample"]): r for r in self.rows if r.get("ok") and r.get("model", r["models"][0]) == backend.name}

    @staticmethod
    def _answer(row, required):
        return dict(parse(row["text"], required), key=row["key"], call=row["n"], usage=dict(tokens_in=row["tokens_in"], tokens_out=row["tokens_out"]))

    def ask(self, purpose, system, user, required, sample=0):
        """The parsed answer for this question and sample number. Paid for at most once."""
        key = key_of(system, user)
        hit = self.cache.get((key, sample))
        if hit:
            return self._answer(hit, required)
        if self.readonly:
            raise RuntimeError(f"{purpose}: this question is not in the record, so the run cannot be restored exactly.")
        for attempt in (1, 2, 3):
            with self.lock:
                if self.used + self.pending >= self.cap:
                    raise CapReached(f"{self.used} of {self.cap} model calls used")
                self.pending += 1
            t0 = time.time()
            try:
                r = self.backend.ask(system, user)
            except subprocess.TimeoutExpired:
                r = dict(error="timeout", text="", models=[], tokens_in=0, tokens_out=0)
            if leak(r["text"]):
                r = dict(r, error="answer held a real-looking address or path; text dropped", text="")
            data = None if r["error"] else parse(r["text"], required)
            with self.lock:
                self.pending -= 1; self.used += 1
                row = dict(n=self.used, at=time.strftime("%Y-%m-%dT%H:%M:%S"), purpose=purpose, key=key, sample=sample, model=self.backend.name,
                           ok=data is not None, seconds=round(time.time() - t0, 1), **r)
                self.log.parent.mkdir(parents=True, exist_ok=True)
                with self.log.open("a") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                if data is not None:
                    self.cache[(key, sample)] = row
            if data is not None:
                return self._answer(row, required)
            if r["error"] and "limit" in r["error"].lower():
                raise RuntimeError(f"stopped: {r['error']}")
        raise RuntimeError(f"no usable answer for {purpose} after 3 tries")
