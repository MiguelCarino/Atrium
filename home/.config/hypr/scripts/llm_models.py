#!/usr/bin/env python3
"""The models the desktop's AI features can ask, for the launcher, the LLM
chat window (llm-chat.py) and the rest.

THE ENGINE that runs the local models (engine(); llm.json "engine"):

    llamacpp  llama.cpp's llama-server, THE DEFAULT: one server in router
              mode (llama-server.service, a user unit started at login;
              `llm-limits.py run` is its ExecStart) over a folder of GGUF
              models, ~/.local/share/llama.cpp/models (LLAMA_MODELS: a
              .gguf file, or a folder with one -- its split parts and its
              vision projector, mmproj-*.gguf, next to it). Asked over the
              OpenAI API at http://127.0.0.1:8080 (LLAMA_URL; llm.json
              "llamacpp_url" points at another llama-server instead, such
              as a home server's); GET /models says what is loaded, POST
              /models/load and /models/unload load and unload. Downloads
              are GGUF files straight from Hugging Face (get() below). The
              GGUFs LM Studio downloaded, when ~/.lmstudio/models has any,
              are served too (as presets: presets.ini, written by
              write_presets()), so nothing is downloaded twice.
    lmstudio  LM Studio, an extra kept working for whoever set it up: its
              models from `lms ls --json`, asked over its own server
              (http://localhost:<port>/v1), readied with lms. Used when
              llm.json says "engine": "lmstudio" -- or when it names no
              engine and llama-server is not installed while lms is.

Ollama, vLLM or any other OpenAI-compatible server is the "server" kind
below: an extra next to the engine, never instead of it.

Kinds:

    local    the engine's models (above). ensure_local() readies one first.
    server   one more OpenAI-compatible server (another llama-server,
             Ollama, vLLM, a remote provider): its base URL in llm.json
             "server_url", an optional API key in "server_key"
             ($LLM_SERVER_KEY wins). Its models are what its GET /models
             lists -- asked over the network, so not in this registry:
             a name "server:<id>" stands for one (resolve() makes it).
    claude   Anthropic's, through the Claude Code CLI -- OPTIONAL: offered
             only when `claude` is installed (claude_cli(): on $PATH or in
             ~/.local/bin; $HYPR_CLAUDE_CLI, if set, is the one to use, or
             "none" for none). "default" (no --model: whatever Claude Code
             picks itself), fable, opus, sonnet, haiku (the CLI's aliases
             for the latest of each), or a full id typed as is
             ("claude-opus-5-5"). Without the CLI they are not in
             all_models(), resolve() does not know them, and a setting that
             names one falls back to the first local model (chosen_note()
             says so).

Each local model gets a short alias from its key: the publisher dropped, the
first three dash-separated parts kept ("qwen/qwen3.8-27b" -> "qwen3.8-27b",
"glm-4.7-flash-uncensored-..." -> "glm-4.7-flash"), longer only where two
would clash. resolve() takes an alias, a key, or (local only, 3 letters or
more) the start of one alias when no other starts the same way: "gemma" is
gemma-4-e4b, "qwen3" is nothing while there are two Qwen3s.

The list is kept in ~/.cache/llm-models.json with a stamp of the model
folders' mtimes: local_models() reads that, and is stale() when a model was
added or removed (or the engine changed). refresh() looks again -- never on
a GTK thread; the launcher does it in a thread. With llama.cpp it walks the
folders and reads each GGUF's header (llm-gpu.py's gguf_meta, cached) --
and, while the server is up, takes its ids and what it says of each model;
with LM Studio it runs `lms ls`, a node CLI that may first wake LM Studio's
daemon (~1-9 s). Kept per model: its key, name, size, context,
quantization, whether it was trained for tool use (LM Studio only) and
whether it has vision (Model.vision). Embedding models are kept apart
("embeddings"): they are not chat models (desktop-index.py asks them).

Settings: ~/.local/state/hypr/llm.json, {"default": NAME, "quick": NAME,
"worker": NAME, "context": N, "parallel": N, "server_url": URL,
"server_key": KEY, "engine": "llamacpp" | "lmstudio", "llamacpp_url": URL}
-- the model for "?" asks and the chat window, for the launcher's "??"
quick answers, and for a local worker tool (llm-worker.py, an MCP server a
coding agent calls) ("default", "haiku" and "default" when unset: Claude's
names, so without the claude CLI the first local model); the context
(LOCAL_CONTEXT when unset) and the slots (the engine's own default, 4, when
unset) a model is loaded with, and the extra server -- Settings > AI &
models sets them (`llm_models.py set`). With llama.cpp the context and
slots are the server's (llama-server.service passes them to every model),
so a change restarts it when nothing is loaded, or takes effect at its next
start. $LLM_CHAT_MODEL, if set, overrides "default" in the chat window. The
same file has the engine's limits -- ram_limit_gb, cpu_limit_pct,
llm_low_priority -- which llm-limits.py checks, writes into the engine
unit's drop-in and applies (`llm_models.py set` hands them on).

ensure_local() also makes room the other way: a model that would not fit
next to what is loaded first unloads the idle models smaller than itself
(so a quick-answer model left loaded gives way to the chat's big one).

quick_choice() is what ?? asks with when no model was typed: the "quick"
model, unless that is a local one that would not fit on the card next to
what is loaded now (or gamemode is on): then haiku, and why -- when the
claude CLI is there; without it the local model is used as it is. Falling
back is the cheaper safe choice -- the other, unloading the idle big model
to make room, costs that model half a minute and ~20 GB of RAM to come back
the next time the chat asks it, and two sessions would take turns throwing
each other off the card.

ensure_local(model, status) gets a local model ready before it is asked:
with llama.cpp, llama-server.service started (inside its limits, through
llm-limits.py) when GET /health does not answer, the model found in GET
/models (?reload=1 once, for one downloaded since the server started) and,
unless it is loaded already, POST /models/load and GET /models until it
says "loaded" -- the server's --sleep-idle-seconds (LOCAL_TTL) puts an idle
model to sleep again. With LM Studio: its daemon started inside its limits
(lmstudio.service; one already running outside them is used as it is, and
the status says so), its server up (`lms server start`), the endpoint
checked to really speak the OpenAI API (GET /v1/models), and the model
loaded with llm.json's context -- `lms load KEY -y -c CONTEXT --ttl
LOCAL_TTL [--parallel N]` (local_options()). A load the unit's RAM limit
ended (memory.events' oom_kill went up) says so, and where to raise it.
`status` gets lines to show ("loading gemma-4-e4b… 42%"). Blocking: run it
in a thread.

    llm_models.py                  the models and the settings, listed
    llm_models.py refresh          look at the model folders again first
    llm_models.py set KEY VALUE    a setting: default | quick | worker NAME
                                   (an alias, key, server:ID or Claude name),
                                   context N (tokens), parallel N | auto,
                                   engine llamacpp | lmstudio | auto,
                                   llamacpp_url URL | none,
                                   server_url URL | none, server_key KEY |
                                   none; and ram_limit_gb N, cpu_limit_pct N,
                                   llm_low_priority on|off (llm-limits.py)
    llm_models.py get REPO [VARIANT]
                                   download a Hugging Face GGUF repo (the
                                   variant's weights, and its mmproj when it
                                   has one), progress as a notification (the
                                   launcher's ?get; see get() below)
    llm_models.py select REPO      the same, the variant picked by hand in a
                                   terminal (?get's Shift+Enter)
    llm_models.py downloads        the downloads going (and just ended)
    llm_models.py cancel REPO      stop one; the partial file is removed
    llm_models.py presets          write llama.cpp's presets.ini again

No GTK here: the launcher imports this on every start.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

HOME = os.path.expanduser("~")
NOTIFY = os.path.expanduser("~/.config/hypr/scripts/notify")  # notify-send with the theme's mascot (mascot_notify.py)
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "llm-models.json")
SETTINGS = os.path.join(HOME, ".local", "state", "hypr", "llm.json")
DEFAULTS = {"default": "default", "quick": "haiku", "worker": "default"}
ROLES = ("default", "quick", "worker")
LOCAL_CONTEXT = 32768       # tokens: a chat with tools and a few files in it
CONTEXT_RANGE = (8192, 262144)
PARALLEL_RANGE = (1, 8)
LOCAL_TTL = 1800            # s idle before the engine puts the model away
MIN_PREFIX = 3              # letters before a prefix picks a local model
SERVER_KEYS = ("server_url", "server_key")

# The engines (the module docstring): llama.cpp first, the default.
ENGINES = {"llamacpp": "llama.cpp", "lmstudio": "LM Studio"}
DEFAULT_ENGINE = "llamacpp"
# llama.cpp: its models, the downloads going, where each came from, the
# presets the server is started with, and where it answers.
DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
LLAMA_DIR = os.path.join(DATA_HOME, "llama.cpp")
LLAMA_MODELS = os.path.join(LLAMA_DIR, "models")
LLAMA_PARTIAL = os.path.join(LLAMA_DIR, "downloading")
LLAMA_SOURCES = os.path.join(LLAMA_DIR, "sources.json")
LLAMA_PRESETS = os.path.join(LLAMA_DIR, "presets.ini")
LLAMA_URL = "http://127.0.0.1:8080"     # llama-server's own default port
LLAMA_UNIT = "llama-server.service"
LLAMA_LOAD_S = 900          # s a load may take (a big model from a slow disk)
LLAMA_INSTALL = "sudo dnf install llama-cpp"
# GGUF architectures that are embedding models, not chat ones.
EMBED_ARCHS = {"bert", "nomic-bert", "nomic-bert-moe", "jina-bert-v2", "jina-bert-v3", "modern-bert",
               "neo-bert", "eurobert", "t5encoder"}
# LM Studio, the extra.
LMS = os.path.join(HOME, ".lmstudio", "bin", "lms")
LMS_MODELS = os.path.join(HOME, ".lmstudio", "models")
LMS_UNIT = "lmstudio.service"


class Model:
    """One choice. `name` is what is typed and stored, `label` what is shown,
    `ident` what goes to --model (None: no --model)."""

    def __init__(self, name, label, kind, ident, detail="", path="", vision=None):
        self.name, self.label, self.kind, self.ident, self.detail = name, label, kind, ident, detail
        self.path = path        # local: lms ls's "path" (publisher/repo/file.gguf, or an indexed key)
        self.vision = vision    # local: lms ls's "vision" (True / False); None: not known

    @property
    def local(self):
        return self.kind == "local"

    @property
    def claude(self):
        return self.kind == "claude"

    def __repr__(self):
        return f"Model({self.name!r}, {self.kind}, {self.ident!r})"

    def __eq__(self, other):
        return isinstance(other, Model) and (self.kind, self.ident, self.name) == \
            (other.kind, other.ident, other.name)

    def __hash__(self):
        return hash((self.kind, self.ident, self.name))


CLAUDE = [
    Model("default", "Claude Code's default", "claude", None, "no --model: what claude picks"),
    Model("fable", "Fable", "claude", "fable", "the latest Fable"),
    Model("opus", "Opus", "claude", "opus", "the latest Opus"),
    Model("sonnet", "Sonnet", "claude", "sonnet", "the latest Sonnet"),
    Model("haiku", "Haiku", "claude", "haiku", "the latest Haiku: fast, cheap"),
]
CLAUDE_ID = re.compile(r"claude-[a-z0-9][a-z0-9.\-]*(\[1m\])?$")
SERVER_PREFIX = "server:"


def claude_cli():
    """The `claude` executable, or None when Claude Code is not installed:
    $HYPR_CLAUDE_CLI when set ("none": not installed), else $PATH, else
    ~/.local/bin/claude (a session systemd started need not have
    ~/.local/bin on its PATH)."""
    forced = os.environ.get("HYPR_CLAUDE_CLI")
    if forced is not None:
        forced = forced.strip()
        return forced if forced and forced != "none" and os.access(forced, os.X_OK) else None
    found = shutil.which("claude")
    if found:
        return found
    local = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude")
    return local if os.access(local, os.X_OK) else None


def claude_available():
    return claude_cli() is not None


def server_model(ident):
    """A model of the extra server ("server_url"), by the id its /models gives."""
    ident = str(ident)
    return Model(SERVER_PREFIX + ident, ident, "server", ident, "the OpenAI-compatible server")


# -- the engine ---------------------------------------------------------------------
def llama_server_bin():
    """llama.cpp's llama-server, or None: $LLAMA_SERVER when set, else
    ~/.local/bin/llama-server (a build of your own, for a card Fedora's
    package has no backend for), else $PATH (`sudo dnf install
    llama-cpp`)."""
    forced = os.environ.get("LLAMA_SERVER", "").strip()
    if forced:
        return forced if os.access(forced, os.X_OK) else None
    local = os.path.join(HOME, ".local", "bin", "llama-server")
    if os.access(local, os.X_OK):
        return local
    return shutil.which("llama-server")


def llama_url(data=None):
    """Where llama.cpp's server answers: llm.json "llamacpp_url" (another
    llama-server, a home server's), else LLAMA_URL. No /v1 at the end."""
    data = _raw_settings() if data is None else data
    url = data.get("llamacpp_url")
    url = url.strip().rstrip("/") if isinstance(url, str) else ""
    if url.endswith("/v1"):
        url = url[:-3]
    return url or LLAMA_URL


def llama_is_local(url=None):
    """Is llama.cpp's server this machine's own (llama-server.service, ours
    to start)? Another llama-server's URL is used as it is."""
    from urllib.parse import urlsplit
    parts = urlsplit(url or llama_url())
    return parts.hostname in ("127.0.0.1", "localhost", "::1") and (parts.port or 80) == \
        (urlsplit(LLAMA_URL).port or 80)


def engine(data=None):
    """"llamacpp" (the default) or "lmstudio": $LLM_ENGINE when set (the
    units set it for their own process), else llm.json "engine" when it
    names one, else llama.cpp -- unless llama-server is not installed (and
    no other llama-server is set) while LM Studio's lms is, so a desktop
    set up with LM Studio before keeps working until llama.cpp is there."""
    forced = os.environ.get("LLM_ENGINE", "").strip()
    if forced in ENGINES:
        return forced
    data = _raw_settings() if data is None else data
    chosen_engine = data.get("engine")
    if chosen_engine in ENGINES:
        return chosen_engine
    if llama_server_bin() is None and not data.get("llamacpp_url") and os.access(LMS, os.X_OK):
        return "lmstudio"
    return DEFAULT_ENGINE


def engine_label(name=None):
    return ENGINES.get(name or engine(), "llama.cpp")


def engine_unit(name=None):
    """The user unit the engine runs in (its limits are that unit's)."""
    return LMS_UNIT if (name or engine()) == "lmstudio" else LLAMA_UNIT


def models_root(name=None):
    """The folder the engine's models are downloaded into."""
    return LMS_MODELS if (name or engine()) == "lmstudio" else LLAMA_MODELS


def lms_port():
    """LM Studio's port, from its own config (no node start for this)."""
    try:
        with open(os.path.join(HOME, ".lmstudio", ".internal", "http-server-config.json")) as h:
            return int(json.load(h).get("port") or 1234)
    except (OSError, ValueError, TypeError):
        return 1234


def local_base(name=None):
    """The engine's server, without /v1: http://127.0.0.1:8080 (llama.cpp)
    or http://localhost:<port> (LM Studio). The OpenAI API is under /v1."""
    if (name or engine()) == "lmstudio":
        return f"http://localhost:{lms_port()}"
    return llama_url()


def server_port():
    """The engine's port (local_base()'s)."""
    from urllib.parse import urlsplit
    parts = urlsplit(local_base())
    return parts.port or (443 if parts.scheme == "https" else 80)


def _http(method, path, body=None, timeout=10, base=None):
    """(HTTP status, the JSON answer or None) from llama.cpp's server;
    OSError when it does not answer at all."""
    import urllib.error
    import urllib.request
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request((base or llama_url()) + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw, code = resp.read(), resp.status
    except urllib.error.HTTPError as exc:
        raw, code = exc.read(), exc.code
    try:
        return code, (json.loads(raw) if raw else None)
    except ValueError:
        return code, None


def _http_error(data, code):
    """The server's own words for a failed request."""
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        err = err.get("message")
    return str(err or (data.get("message") if isinstance(data, dict) else "") or f"HTTP {code}")[:300]


def llama_up(timeout=2, base=None):
    """Does llama.cpp's server (`base`: llama_url()'s) answer GET /health
    with {"status": "ok"}?"""
    try:
        code, data = _http("GET", "/health", timeout=timeout, base=base)
    except OSError:
        return False
    return code == 200 and isinstance(data, dict) and data.get("status") == "ok"


def _arg(args, *flags):
    for flag in flags:
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                return args[i + 1]
    return None


def _int(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def parse_router_models(data):
    """llama.cpp's GET /models answer -> [{"id", "state", "failed",
    "exit_code", "model": the weights file, "mmproj", "ctx", "parallel",
    "vision", "embeddings", "max_context"}]. Pure. A single-model llama-server (no router) lists its
    one model with no status: it is "loaded"."""
    rows = data.get("data") if isinstance(data, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        st = r.get("status") if isinstance(r.get("status"), dict) else {}
        args = [str(a) for a in st.get("args") or []]
        mods = (r.get("architecture") or {}).get("input_modalities") or []
        out.append({"id": str(r["id"]), "state": str(st.get("value") or ("" if st else "loaded")),
                    "failed": bool(st.get("failed") or r.get("failed")),
                    "exit_code": st.get("exit_code"), "model": _arg(args, "--model", "-m") or "",
                    "mmproj": _arg(args, "--mmproj", "-mm") or "",
                    "ctx": _int(_arg(args, "--ctx-size", "-c")), "parallel": _int(_arg(args, "--parallel", "-np")),
                    "vision": "image" in mods, "embeddings": "--embeddings" in args or "--embedding" in args,
                    "max_context": _int(r.get("context_length"))})
    return out


def router_models(timeout=5, reload=False):
    """parse_router_models() of llama.cpp's GET /models, None when it does
    not answer. reload: the server looks at its folders again first."""
    try:
        code, data = _http("GET", "/models" + ("?reload=1" if reload else ""), timeout=timeout)
    except OSError:
        return None
    return parse_router_models(data) if code == 200 else None


def engine_installed(name=None):
    """Is the engine there to start (or, llama.cpp at another URL, to ask)?"""
    if (name or engine()) == "lmstudio":
        return os.access(LMS, os.X_OK) or bool(shutil.which("lms"))
    return llama_server_bin() is not None or not llama_is_local()


def engine_running(name=None):
    """Is the engine up? From /proc for LM Studio (asking lms would wake it);
    GET /health for llama.cpp."""
    if (name or engine()) == "lmstudio":
        return _daemon_running()
    return llama_up()


def loaded_models():
    """What the engine has loaded now, as `lms ps --json` gives it:
    [{"modelKey", "identifier", "type" (llm | embedding), "sizeBytes",
    "contextLength", "parallel", "status", "vision"}]; [] when it is not up
    (never started to ask). llama.cpp's "status" is "loaded" or "loading":
    it does not say whether a model is answering (_idle() asks)."""
    if engine() == "lmstudio":
        if not _daemon_running():
            return []
        try:
            rows = _json_out(_lms("ps", "--json").stdout) or []
        except (OSError, subprocess.SubprocessError, ValueError):
            return []
        return [r for r in rows if isinstance(r, dict) and r.get("modelKey")]
    rows = router_models(timeout=3)
    if not rows:
        return []
    cache = _read_cache()
    sizes = {r.get("modelKey"): r.get("sizeBytes") or 0
             for r in (cache.get("models") or []) + (cache.get("embeddings") or [])}
    out = []
    for r in rows:
        if r["state"] not in ("loaded", "loading"):     # unloaded, sleeping: not on the card
            continue
        out.append({"modelKey": r["id"], "identifier": r["id"],
                    "type": "embedding" if r["embeddings"] else "llm",
                    "sizeBytes": sizes.get(r["id"]) or _files_size([r["model"]] if r["model"] else []),
                    "contextLength": r["ctx"], "parallel": r["parallel"], "status": r["state"],
                    "vision": r["vision"]})
    return out


def unload(ident):
    """Unload one model: (True, "") or (False, why)."""
    if engine() == "lmstudio":
        try:
            r = _lms("unload", ident)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"lms unload: {exc}"
        return r.returncode == 0, ("" if r.returncode == 0 else (r.stderr or r.stdout).strip()[-200:])
    try:
        code, data = _http("POST", "/models/unload", {"model": ident}, timeout=60)
    except OSError as exc:
        return False, f"llama.cpp's server does not answer: {exc}"
    return (True, "") if code == 200 else (False, _http_error(data, code))


def _idle(row):
    """Is this loaded model (a loaded_models() row) sitting idle? LM Studio
    says so itself; llama.cpp's slots are asked (?autoload=false: never a
    load for it) -- and a model whose slots cannot be read counts as busy."""
    if engine() == "lmstudio":
        return row.get("status") == "idle" and not row.get("queued")
    if row.get("status") != "loaded":
        return False
    from urllib.parse import quote
    try:
        code, data = _http("GET", f"/slots?model={quote(row['modelKey'])}&autoload=false", timeout=3)
    except OSError:
        return False
    if code != 200 or not isinstance(data, list):
        return False
    return not any(isinstance(slot, dict) and slot.get("is_processing") for slot in data)


def start_server(status=lambda text: None):
    """The engine's server up, no model loaded for it: (True, "") or (False,
    why). Blocking (seconds): a thread."""
    if engine() == "lmstudio":
        if not os.access(LMS, os.X_OK):
            return False, f"LM Studio's lms CLI is not at {LMS}"
        try:
            status("starting LM Studio…")
            try:
                _limits_module().ensure_daemon(status)
            except Exception:       # noqa: BLE001 -- a broken limits script: lms starts it the old way
                pass
            state = _json_out(_lms("server", "status", "--json").stdout) or {}
            if not state.get("running"):
                started = _lms("server", "start", timeout=60)
                if started.returncode:
                    return False, "lms server start failed: " + (started.stderr or started.stdout).strip()[-300:]
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"LM Studio: {exc}"
        return True, ""
    if llama_up():
        return True, ""
    url = llama_url()
    if not llama_is_local(url):
        return False, f"llama.cpp's server at {url} does not answer"
    if llama_server_bin() is None:
        return False, f"llama.cpp is not installed: {LLAMA_INSTALL}"
    status("starting llama.cpp…")
    note = ""
    try:
        note = _limits_module().ensure_daemon(status) or ""
    except Exception as exc:        # noqa: BLE001 -- the reason, below
        note = str(exc)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if llama_up():
            return True, ""
        time.sleep(0.5)
    return False, (f"llama.cpp's server did not come up at {url}" + (f" ({note})" if note else "")
                   + f": journalctl --user -u {LLAMA_UNIT}")


def server_rows(start=False, status=lambda text: None):
    """The engine's models as LM Studio's /api/v0/models gives them, for the
    scripts that pick one by what it can do: [{"id", "type": llm | vlm |
    embeddings, "state": loaded | not-loaded}] -- llama.cpp's from GET
    /models (vision: the router's input_modalities, or a projector on disk;
    embeddings: --embeddings in its preset). The server started first when
    it is down and `start`; None when it does not answer."""
    if engine() == "llamacpp":
        rows = router_models()
        if rows is None and start:
            ok, _why = start_server(status)
            rows = router_models() if ok else None
        if rows is None:
            return None
        cache = _read_cache()
        seeing = {r.get("modelKey") for r in cache.get("models") or [] if r.get("vision")}
        embeds = {r.get("modelKey") for r in cache.get("embeddings") or []}
        return [{"id": r["id"], "state": "loaded" if r["state"] == "loaded" else "not-loaded",
                 "type": "embeddings" if r["embeddings"] or r["id"] in embeds else
                 "vlm" if r["vision"] or r["id"] in seeing else "llm"} for r in rows]
    import urllib.request
    for attempt in range(2):
        try:
            with urllib.request.urlopen(f"{local_base()}/api/v0/models", timeout=5) as resp:
                return json.load(resp).get("data") or []
        except (OSError, ValueError, AttributeError):
            if attempt or not start:
                return None
            ok, _why = start_server(status)
            if not ok:
                return None
    return None


# -- llama.cpp's models: the folder, and LM Studio's GGUFs ---------------------------------
_QUANT = re.compile(r"(?:^|[-_.])((?:UD-)?I?Q\d(?:_[A-Z0-9]{1,2})+|BF16|F16|F32)(?=$|[-_.])", re.I)
_PARAMS = re.compile(r"(?:^|[-_])(\d+x\d+(?:\.\d+)?B|E\d+(?:\.\d+)?B|\d+(?:\.\d+)?[BM])(?=$|[-_])", re.I)
_SPLIT = re.compile(r"-(\d{5})-of-(\d{5})$")


def _split_base(name):
    """A .gguf file's name without .gguf and a split's "-00001-of-00003"."""
    return _SPLIT.sub("", name[:-5] if name.lower().endswith(".gguf") else name)


def _files_size(paths):
    total = 0
    for path in paths:
        try:
            total += os.path.getsize(path)
        except OSError:
            pass
    return total


def _gguf_group(paths):
    """(weights, [every file of it], mmproj or None) for the .gguf files of
    one model folder: the first part of the weights (a split model's
    "-00001-of-"), its other parts, and the vision projector (mmproj*).
    None when the folder has no weights."""
    ggufs = sorted(p for p in paths if p.lower().endswith(".gguf"))
    mmproj = next((p for p in ggufs if os.path.basename(p).lower().startswith("mmproj")), None)
    weights = [p for p in ggufs if not os.path.basename(p).lower().startswith("mmproj")
               and "imatrix" not in os.path.basename(p).lower()]
    if not weights:
        return None
    first = next((p for p in weights if (_SPLIT.search(os.path.basename(p)[:-5]) or [None, "00001"])[1]
                  == "00001"), weights[0])
    base = _split_base(os.path.basename(first))
    parts = [p for p in weights if _split_base(os.path.basename(p)) == base]
    return first, parts + ([mmproj] if mmproj else []), mmproj


def scan_llama(root=None, lms_root=None):
    """[{"id", "name", "weights", "files", "mmproj", "source": "models_dir" |
    "lmstudio", "entry"}] -- what llama.cpp serves from the models folder,
    the id as its router gives it (a file's name, a folder's name, in
    lowercase), then the GGUFs LM Studio downloaded (publisher/repo/*.gguf,
    one entry per model file, served through presets.ini) whose id is not
    taken. Only the folders' listings: no file is read."""
    root = LLAMA_MODELS if root is None else root
    lms_root = LMS_MODELS if lms_root is None else lms_root
    out, seen = [], set()
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except OSError:
        entries = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            try:
                group = _gguf_group([e.path for e in os.scandir(entry.path) if e.is_file()])
            except OSError:
                group = None
            name = entry.name
        elif entry.name.lower().endswith(".gguf") and not entry.name.lower().startswith("mmproj"):
            match = _SPLIT.search(entry.name[:-5])
            if match and match.group(1) != "00001":
                continue
            base = _split_base(entry.name)
            parts = [os.path.join(root, e.name) for e in entries
                     if e.name.lower().endswith(".gguf") and _split_base(e.name) == base]
            group = (entry.path, parts, None)
            name = base if match else entry.name[:-5]
        else:
            continue
        if group is None or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"id": name.lower(), "name": name, "weights": group[0], "files": group[1],
                    "mmproj": group[2], "source": "models_dir", "entry": entry.name})
    try:
        pubs = [e for e in os.scandir(lms_root) if e.is_dir()]
    except OSError:
        pubs = []
    for pub in sorted(pubs, key=lambda e: e.name):
        try:
            repos = sorted((e for e in os.scandir(pub.path) if e.is_dir()), key=lambda e: e.name)
        except OSError:
            continue
        for repo in repos:
            try:
                files = sorted(e.path for e in os.scandir(repo.path) if e.is_file())
            except OSError:
                continue
            mmproj = next((p for p in files if os.path.basename(p).lower().startswith("mmproj")
                           and p.lower().endswith(".gguf")), None)
            bases = sorted({_split_base(os.path.basename(p)) for p in files if p.lower().endswith(".gguf")
                            and p != mmproj and "imatrix" not in os.path.basename(p).lower()})
            for base in bases:
                group = _gguf_group([p for p in files if _split_base(os.path.basename(p)) == base])
                if group is None or base.lower() in seen:
                    continue
                seen.add(base.lower())
                out.append({"id": base.lower(), "name": base, "weights": group[0],
                            "files": group[1] + ([mmproj] if mmproj else []), "mmproj": mmproj,
                            "source": "lmstudio", "entry": f"{pub.name}/{repo.name}"})
    return out


def _is_embedding(name, meta):
    meta = meta or {}
    arch = str(meta.get("general.architecture") or "")
    return arch in EMBED_ARCHS or f"{arch}.pooling_type" in meta or bool(re.search(r"embed", name, re.I))


def llama_row(item, meta=None, served=None):
    """One scan_llama() item as the cache keeps a model (the keys `lms ls`
    gives, so llm-gpu.py and the rest read both engines alike). `meta`: its
    GGUF header (llm-gpu.py's gguf_meta), `served`: the router's row for it."""
    meta, served = meta or {}, served or {}
    arch = str(meta.get("general.architecture") or "")
    quant = _QUANT.findall(item["name"])
    params = _PARAMS.findall(item["name"])
    return {"modelKey": served.get("id") or item["id"], "displayName": item["name"],
            "paramsString": params[-1].upper() if params else "", "sizeBytes": _files_size(item["files"]),
            "maxContextLength": served.get("max_context") or _int(meta.get(f"{arch}.context_length")),
            "trainedForToolUse": None, "vision": bool(item["mmproj"]) or bool(served.get("vision")),
            "path": item["weights"], "quant": quant[-1].upper() if quant else None,
            "source": item["source"], "entry": item["entry"], "mmproj": item["mmproj"]}


def _llama_stamp():
    """The models folder's entries and LM Studio's, with their mtimes."""
    out = []
    for root in (LLAMA_MODELS, LMS_MODELS):
        try:
            for entry in sorted(os.scandir(root), key=lambda e: e.name):
                out.append([os.path.join(root, entry.name), entry.stat().st_mtime])
                if root == LMS_MODELS and entry.is_dir():
                    for sub in sorted(os.scandir(entry.path), key=lambda e: e.name):
                        out.append([sub.path, sub.stat().st_mtime])
        except OSError:
            pass
    return out


def _llama_refresh():
    """The models folder walked into the cache: the chat models, and the
    embedding ones apart. While the server is up, its ids (by the weights
    file) and what it knows (vision, the trained context) win, and a model
    it serves from elsewhere (its Hugging Face cache, `llama-server -hf`)
    is added. presets.ini is written again when it changed. Another
    machine's llama-server (llamacpp_url): only what it lists."""
    stamp = _llama_stamp()
    served = router_models(timeout=2) or []
    by_file = {os.path.realpath(r["model"]): r for r in served if r["model"]}
    local = llama_is_local()
    try:
        gpu = _gpu_module()
    except Exception:       # noqa: BLE001 -- no header reader: the names say what they can
        gpu = None
    models, embeddings, known = [], [], set()
    # Another machine's llama-server serves its own folder, not this one's.
    for item in scan_llama() if local else []:
        meta = None
        if gpu is not None:
            try:
                meta = gpu.meta_for(item["weights"])
            except Exception:       # noqa: BLE001
                meta = None
        row = llama_row(item, meta, by_file.get(os.path.realpath(item["weights"])))
        known.add(row["modelKey"])
        (embeddings if _is_embedding(item["name"], meta) else models).append(row)
    for r in served:
        if r["id"] in known:
            continue
        base, folder = _split_base(os.path.basename(r["model"])), os.path.dirname(r["model"])
        try:        # a split model's other parts, when this machine can see its folder
            parts = [os.path.join(folder, n) for n in os.listdir(folder)
                     if n.lower().endswith(".gguf") and _split_base(n) == base] or [r["model"]]
        except OSError:
            parts = [r["model"]] if r["model"] else []
        item = {"id": r["id"], "name": r["id"], "weights": r["model"], "files": parts + (
                [r["mmproj"]] if r.get("mmproj") else []), "mmproj": r.get("mmproj"), "source": "server",
                "entry": ""}
        (embeddings if r["embeddings"] or _is_embedding(r["id"], None) else models).append(llama_row(item, None, r))
    _write_cache({"engine": "llamacpp", "stamp": stamp, "time": time.time(), "models": models,
                  "embeddings": embeddings})
    if local:
        try:
            write_presets()
        except OSError:
            pass
    return True


def render_presets(rows):
    """presets.ini's text for the cache's rows: a section for each model the
    router does not find in its folder by itself (LM Studio's GGUFs: the
    file, and the projector), and for each embedding model (--embeddings, a
    batch as big as a chunk). Pure."""
    out = ["# llama.cpp's presets for llama-server.service, written by llm_models.py",
           "# (write_presets): edits here are lost the next time the models are listed.", ""]
    for r in rows:
        lines = []
        if r.get("source") == "lmstudio":
            lines.append(f"model = {r['path']}")
            if r.get("mmproj"):
                lines.append(f"mmproj = {r['mmproj']}")
        if r.get("embedding"):
            lines += ["embeddings = true", "batch-size = 2048", "ubatch-size = 2048"]
        if lines:
            out += [f"[{r['modelKey']}]"] + lines + [""]
    return "\n".join(out)


def write_presets():
    """presets.ini from the cache, written only when it changed; True then
    (the server reads it at its start: llm-limits.py run, which passes it
    only when it is there). No model needs a preset: no file at all."""
    cache = _read_cache()
    rows = [dict(r) for r in cache.get("models") or []] + \
        [dict(r, embedding=True) for r in cache.get("embeddings") or []]
    text = render_presets(rows)
    if "\n[" not in text:
        try:
            os.remove(LLAMA_PRESETS)
            return True
        except OSError:
            return False
    try:
        with open(LLAMA_PRESETS) as handle:
            if handle.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(LLAMA_DIR, exist_ok=True)
    tmp = LLAMA_PRESETS + ".tmp"
    with open(tmp, "w") as handle:
        handle.write(text)
    os.replace(tmp, LLAMA_PRESETS)
    return True


def embedding_models():
    """The cache's embedding models (llama.cpp's; LM Studio's own list is
    asked by desktop-index.py itself)."""
    return _read_cache().get("embeddings") or []


# -- the cache ---------------------------------------------------------------------------
def _stamp():
    """LM Studio's model folders and their mtimes: a download or a delete
    changes it."""
    out = []
    try:
        for pub in sorted(os.scandir(LMS_MODELS), key=lambda e: e.name):
            if not pub.is_dir():
                continue
            out.append([pub.name, pub.stat().st_mtime])
            for model in sorted(os.scandir(pub.path), key=lambda e: e.name):
                out.append([pub.name + "/" + model.name, model.stat().st_mtime])
    except OSError:
        pass
    return out


def _read_cache():
    try:
        with open(CACHE) as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(data):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(data, handle)
    os.replace(tmp, CACHE)


def stale():
    """True when the cache does not describe the engine's model folders as
    they are (or was written for the other engine)."""
    cache, name = _read_cache(), engine()
    if (cache.get("engine") or "lmstudio") != name:
        return name == "llamacpp" or os.access(LMS, os.X_OK)
    if name == "llamacpp":
        return cache.get("stamp") != _llama_stamp()
    return os.access(LMS, os.X_OK) and cache.get("stamp") != _stamp()


def _daemon_running():
    """Is LM Studio's daemon (llmster, or the app) up? From /proc: asking
    lms would wake it."""
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/comm") as handle:
                    if handle.read().strip() in ("llmster", "lm-studio", "LM Studio"):
                        return True
            except OSError:
                pass
    return False


def refresh(timeout=40):
    """The engine's models looked at again, into the cache. Blocking: a
    thread. llama.cpp: the folders walked (_llama_refresh). LM Studio: `lms
    ls --json`; lms wakes the daemon to answer, and one that was not up
    before is put back down after (hundreds of MB otherwise left behind by
    a model list)."""
    if engine() == "llamacpp":
        return _llama_refresh()
    stamp = _stamp()
    was_up = _daemon_running()
    try:
        out = subprocess.run([LMS, "ls", "--json"], capture_output=True, text=True,
                             timeout=timeout).stdout
        rows = json.loads(out[out.index("["):])
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    finally:
        if not was_up and _daemon_running():
            try:
                subprocess.run([LMS, "daemon", "down"], capture_output=True, timeout=20)
            except (OSError, subprocess.SubprocessError):
                pass
    keep = [{k: r.get(k) for k in ("modelKey", "displayName", "paramsString", "sizeBytes",
                                   "maxContextLength", "trainedForToolUse", "vision", "path")}
            | {"quant": (r.get("quantization") or {}).get("name")}
            for r in rows if isinstance(r, dict) and r.get("type") == "llm" and r.get("modelKey")]
    _write_cache({"engine": "lmstudio", "stamp": stamp, "time": time.time(), "models": keep})
    return True


def _aliases(keys):
    """key -> short alias: the publisher off, three dash parts, more on a clash."""
    parts = {k: re.sub(r"-gguf$", "", k.split("/")[-1].lower()).split("-") for k in keys}
    out = {}
    for key in keys:
        n = 3
        while True:
            alias = "-".join(parts[key][:n])
            clash = [o for o in keys if o != key and "-".join(parts[o][:n]) == alias]
            if not clash or n >= len(parts[key]):
                break
            n += 1
        out[key] = alias
    return out


def local_models():
    """[Model] from the cache, as it is (refresh() is the caller's to start);
    none from a cache the other engine wrote."""
    cache = _read_cache()
    rows = (cache.get("models") or []) if (cache.get("engine") or "lmstudio") == engine() else []
    aliases = _aliases([r["modelKey"] for r in rows])
    out = []
    for r in rows:
        gb = (r.get("sizeBytes") or 0) / 1e9
        bits = [b for b in (r.get("paramsString"), r.get("quant"), f"{gb:.1f} GB" if gb else "") if b]
        out.append(Model(aliases[r["modelKey"]], r.get("displayName") or r["modelKey"], "local",
                         r["modelKey"], " · ".join(bits), r.get("path") or "", r.get("vision")))
    out.sort(key=lambda m: m.name)
    return out


def all_models():
    """Claude's (only with the claude CLI installed), then the engine's."""
    return (CLAUDE if claude_available() else []) + local_models()


# -- names -> models -----------------------------------------------------------
def resolve(word, models=None, prefix=True):
    """The Model `word` names, or None. Exact alias or key first (any case),
    then a full Claude id, then -- local models only -- an unambiguous start
    of an alias, MIN_PREFIX letters or more."""
    if not word:
        return None
    w = word.strip().lower()
    if w.startswith(SERVER_PREFIX) and len(w) > len(SERVER_PREFIX):
        return server_model(word.strip()[len(SERVER_PREFIX):])
    models = all_models() if models is None else models
    for m in models:
        if w == m.name or (m.ident and w == m.ident.lower()) or \
                (m.local and w == m.ident.lower().split("/")[-1]):
            return m
    if CLAUDE_ID.match(w) and claude_available():
        return Model(w, w, "claude", w, "a full model id")
    if prefix and len(w) >= MIN_PREFIX:
        hits = [m for m in models if m.local and
                (m.name.startswith(w) or m.ident.lower().split("/")[-1].startswith(w))]
        if len(hits) == 1:
            return hits[0]
    return None


def split_model(text, models=None):
    """("opus", "why is my build slow") -> (Model, rest) when the first word
    names a model; (None, text) otherwise. "default" is not taken from a
    prompt ("?default gateway on linux" is a question)."""
    stripped = text.lstrip()
    first, _, rest = stripped.partition(" ")
    if not first or first.lower() == "default":
        return None, text
    model = resolve(first, models)
    return (model, rest.lstrip()) if model else (None, text)


# -- settings -------------------------------------------------------------------
def settings():
    try:
        with open(SETTINGS) as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {**DEFAULTS, **{k: v for k, v in data.items() if isinstance(v, str) and v}}


def _raw_settings():
    try:
        with open(SETTINGS) as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def local_options():
    """(context, parallel) the engine loads models with: llm.json's
    "context" and "parallel", LOCAL_CONTEXT and None (the engine's own
    default) when unset or out of range."""
    data = _raw_settings()
    ctx, par = data.get("context"), data.get("parallel")
    ok_ctx = isinstance(ctx, int) and CONTEXT_RANGE[0] <= ctx <= CONTEXT_RANGE[1]
    ok_par = isinstance(par, int) and PARALLEL_RANGE[0] <= par <= PARALLEL_RANGE[1]
    return (ctx if ok_ctx else LOCAL_CONTEXT), (par if ok_par else None)


def set_option(key, value):
    """`llm_models.py set KEY VALUE`, checked: ValueError says why not."""
    if key in ROLES:
        model = resolve(value, prefix=False)
        if model is None:
            raise ValueError(f"no model {value!r}")
        save_setting(key, model.name)
        return
    if key == "context":
        n = int(value)
        if not CONTEXT_RANGE[0] <= n <= CONTEXT_RANGE[1]:
            raise ValueError(f"context is {CONTEXT_RANGE[0]} to {CONTEXT_RANGE[1]} tokens")
        save_setting(key, n)
        _server_options_changed()
        return
    if key == "engine":
        value = str(value or "").strip().lower().replace(".", "").replace(" ", "")
        if value not in tuple(ENGINES) + ("auto",):
            raise ValueError("engine is llamacpp, lmstudio or auto")
        save_setting(key, None if value == "auto" else value)
        return
    if key == "llamacpp_url":
        value = str(value or "").strip().rstrip("/")
        if value in ("", "none", "off"):
            save_setting(key, None)
            return
        if not re.match(r"https?://[^\s/]+", value):
            raise ValueError("llamacpp_url is an http:// or https:// URL, like http://127.0.0.1:8080")
        save_setting(key, value[:-3] if value.endswith("/v1") else value)
        return
    if key == "server_url":
        value = str(value or "").strip().rstrip("/")
        if value in ("", "none", "off"):
            save_setting(key, None)
            return
        if not re.match(r"https?://[^\s/]+", value):
            raise ValueError("server_url is an http:// or https:// URL, like http://192.168.1.10:8080/v1")
        save_setting(key, value)
        return
    if key == "server_key":
        value = str(value or "").strip()
        save_setting(key, None if value in ("", "none") else value)
        return
    if key == "parallel":
        if value == "auto":
            save_setting(key, None)
            _server_options_changed()
            return
        n = int(value)
        if not PARALLEL_RANGE[0] <= n <= PARALLEL_RANGE[1]:
            raise ValueError(f"parallel is {PARALLEL_RANGE[0]} to {PARALLEL_RANGE[1]} slots, or auto")
        save_setting(key, n)
        _server_options_changed()
        return
    limits = _limits_module()
    if key in limits.KEYS:
        limits.set_limit(key, value)
        return
    raise ValueError(f"no setting {key!r}")


def _server_options_changed():
    """The context or the slots changed: llama.cpp's server takes them at its
    start (llm-limits.py run), so it is restarted now when it runs with
    nothing loaded -- else they hold from its next start."""
    if engine() != "llamacpp" or not llama_is_local():
        return
    try:
        _limits_module().restart_if_idle()
    except Exception:       # noqa: BLE001 -- the setting is saved; the next start has it
        pass


def save_setting(key, name):
    """One key of llm.json written (None removes it); the others, of any
    type, kept as they are."""
    data = _raw_settings()
    if name is None:
        data.pop(key, None)
    else:
        data[key] = name
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(data, handle, indent=2)
    if data.get("server_key"):
        os.chmod(tmp, 0o600)        # an API key in it: yours only
    os.replace(tmp, SETTINGS)


def chosen(key="default", models=None):
    """The Model the setting names -- its fallback when it names none now (a
    local model deleted since), and the first local model when that is a
    Claude one and Claude Code is not installed. None: no model at all."""
    return chosen_note(key, models)[0]


def chosen_note(key="default", models=None):
    """(Model or None, note): chosen(), and why it is not what the setting
    says ("" when it is)."""
    models = all_models() if models is None else models
    name = settings()[key]
    model = resolve(name, models, prefix=False)
    if model is not None:
        return model, ""
    model = resolve(DEFAULTS[key], models)
    if model is not None:
        return model, (f"{name} is not installed any more: {model.name} instead" if name != DEFAULTS[key] else "")
    first = next((m for m in models if m.local), None)
    if first is None:
        return None, f"no model to use for {key}: no local model in {engine_label()}" + (
            "" if claude_available() else ", and Claude Code is not installed")
    claude_named = name in [m.name for m in CLAUDE] or bool(CLAUDE_ID.match(name.lower()))
    why = (f"{name} is a Claude model and Claude Code is not installed: {first.name} (local) instead"
           if claude_named and not claude_available() else f"{name} is not installed: {first.name} instead")
    return first, why


def _gpu_module():
    """scripts/llm-gpu.py (the fit calculator), imported on first use only."""
    import importlib.util
    mod = sys.modules.get("llm_gpu")
    if mod is None:
        spec = importlib.util.spec_from_file_location(
            "llm_gpu", os.path.join(os.path.dirname(os.path.abspath(__file__)), "llm-gpu.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["llm_gpu"] = mod
        spec.loader.exec_module(mod)
    return mod


def _limits_module():
    """scripts/llm-limits.py (lmstudio.service's limits), imported on first
    use only."""
    import importlib.util
    mod = sys.modules.get("llm_limits")
    if mod is None:
        spec = importlib.util.spec_from_file_location(
            "llm_limits", os.path.join(os.path.dirname(os.path.abspath(__file__)), "llm-limits.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["llm_limits"] = mod
        spec.loader.exec_module(mod)
    return mod


def _gamemode_on():
    """lua/gamemode.lua's own test: animations off is gamemode on."""
    try:
        out = subprocess.run(["hyprctl", "getoption", "animations:enabled", "-j"], capture_output=True,
                             text=True, timeout=3).stdout
        answer = json.loads(out)
        return answer.get("bool") is False or answer.get("int") == 0
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def quick_choice(model=None):
    """(Model, why) for a ?? with no model typed: `model` (default: the
    "quick" setting) as it is when it is a Claude one, or a local one that
    fits next to what is on the card now; else haiku, `why` saying so.
    Blocking (the card's memory and /proc, ~50 ms): call it in a thread. The
    reasoning: the module docstring."""
    model = model or chosen("quick")
    if model is None or not model.local:
        return model, ""
    haiku = resolve("haiku")
    if haiku is None:
        return model, ""            # no Claude to give way to: the local one as it is
    if _gamemode_on():
        return haiku, f"gamemode is on: haiku instead of {model.name}"
    try:
        verdict = _gpu_module().fit_now(model)
    except Exception:       # a broken calculator must not cost the answer
        verdict = None
    if verdict and verdict["verdict"] == "won't fit":
        return haiku, f"{model.name} would not fit next to what is loaded: haiku instead"
    return model, ""


# -- the engine's server, and Claude Code's --model ------------------------------------
def launch_spec(model):
    """The extra `claude` argv for a Claude model (["--model", ID], or []
    for Claude Code's own default). Only Claude models run through the
    claude CLI: a local or server model is the chat engine's."""
    if model is None or model.ident is None or not model.claude:
        return []
    return ["--model", model.ident]


def _lms(*args, timeout=30):
    return subprocess.run([LMS, *args], capture_output=True, text=True, timeout=timeout)


def _json_out(text):
    start = min([i for i in (text.find("["), text.find("{")) if i >= 0] or [-1])
    return json.loads(text[start:]) if start >= 0 else None


def ensure_local(model, status=lambda text: None):
    """The engine's server up and `model` loaded: (True, "") or (False, why).
    Blocking for as long as a load takes (a 27B: tens of seconds)."""
    if engine() == "llamacpp":
        return _llama_ensure(model, status)
    return _lms_ensure(model, status)


def _llama_ensure(model, status):
    """ensure_local() with llama.cpp (the module docstring)."""
    name = model.name
    ok, why = start_server(status)
    if not ok:
        return False, why
    rows = router_models()
    if rows is None:
        return False, f"llama.cpp at {llama_url()} does not answer GET /models"
    row = next((r for r in rows if r["id"] == model.ident), None)
    if row is None:         # downloaded since the server started
        row = next((r for r in router_models(reload=True) or [] if r["id"] == model.ident), None)
    if row is None:
        return False, (f"llama.cpp does not list {model.ident}" + (
            f": restart it (systemctl --user restart {LLAMA_UNIT})" if llama_is_local() else ""))
    if row["state"] == "loaded":
        return True, ""
    try:
        limits = _limits_module() if llama_is_local() else None
    except Exception:       # noqa: BLE001 -- a broken limits script must not cost the model
        limits = None
    if row["state"] != "loading":
        _make_room(model, loaded_models(), status)
    return llama_load(model.ident, name, status, limits)


def llama_load(ident, name=None, status=lambda text: None, limits=None):
    """POST /models/load for `ident`, then GET /models until llama.cpp says
    it is loaded: (True, "") or (False, why) -- the RAM limit's word when
    the unit's OOM killer ended it (`limits`: llm-limits.py). Nothing is
    unloaded for it here (ensure_local's _make_room does that)."""
    name = name or ident
    status(f"loading {name}…")
    ooms = limits.oom_kills() if limits is not None else None
    try:
        code, data = _http("POST", "/models/load", {"model": ident}, timeout=60)
    except OSError as exc:
        return False, f"llama.cpp: {exc}"
    refused = "" if code == 200 else _http_error(data, code)
    start, shown, gone = time.monotonic(), -1, None
    while time.monotonic() - start < LLAMA_LOAD_S:
        rows = router_models() or []
        row = next((r for r in rows if r["id"] == ident), None)
        state = row["state"] if row else ""
        if state == "loaded":
            return True, ""
        if state == "loading":
            gone = None
        elif (row is not None and row["failed"]) or refused:
            gone = start - 10       # failed, or the load was refused: no need to wait
        elif gone is None:
            gone = time.monotonic()
        if gone is not None and time.monotonic() - gone > 5:
            why = ""
            if limits is not None:
                why = limits.oom_reason(ooms, limits.oom_kills(), name, limits.limits()["ram_limit_gb"])
            if why:
                return False, why
            code_note = f" (exit {row['exit_code']})" if row and row.get("exit_code") is not None else ""
            return False, (f"llama.cpp could not load {name}{code_note}" + (f": {refused}" if refused else "")
                           + (f" -- journalctl --user -u {LLAMA_UNIT}" if llama_is_local() else ""))
        secs = int(time.monotonic() - start)
        if secs // 5 != shown:
            shown = secs // 5
            status(f"loading {name}… {secs} s" if secs else f"loading {name}…")
        time.sleep(0.5)
    return False, f"llama.cpp took more than {LLAMA_LOAD_S // 60} min to load {name}"


def _lms_ensure(model, status):
    """ensure_local() with LM Studio (the module docstring)."""
    import urllib.error
    import urllib.request
    name = model.name
    context, parallel = local_options()
    if not os.access(LMS, os.X_OK):
        return False, f"LM Studio's lms CLI is not at {LMS}"
    try:
        limits = _limits_module()
    except Exception:       # a broken limits script must not cost the model: the old way
        limits = None
    try:
        status(f"starting LM Studio for {name}…")
        if limits is not None:
            limits.ensure_daemon(status)    # a line of its own when it runs outside the limits
        state = _json_out(_lms("server", "status", "--json").stdout) or {}
        if not state.get("running"):
            started = _lms("server", "start", timeout=60)
            if started.returncode:
                return False, "lms server start failed: " + (started.stderr or started.stdout).strip()[-300:]
        port = lms_port()
        # The OpenAI API's model list: what every caller here speaks.
        try:
            body = urllib.request.urlopen(f"http://localhost:{port}/v1/models", timeout=10).read()
        except urllib.error.HTTPError as exc:
            body = exc.read()
        except OSError as exc:
            return False, f"LM Studio's server on port {port} does not answer: {exc}"
        try:
            ok = isinstance(json.loads(body).get("data"), list)
        except (ValueError, AttributeError):
            ok = False
        if not ok:
            return False, f"LM Studio on port {port} does not answer GET /v1/models (the OpenAI API)"
        loaded = _json_out(_lms("ps", "--json").stdout) or []
        mine = [m for m in loaded if isinstance(m, dict) and m.get("modelKey") == model.ident]
        if any((m.get("contextLength") or 0) >= context for m in mine):
            return True, ""
        for m in mine:      # loaded by hand or JIT, with a context smaller than llm.json's
            status(f"reloading {name} with a {context // 1024}k context…")
            _lms("unload", m.get("identifier") or model.ident)
        _make_room(model, [m for m in loaded if isinstance(m, dict)], status)
        status(f"loading {name}…")
        ooms = limits.oom_kills() if limits is not None else None
        slots = ["--parallel", str(parallel)] if parallel else []
        proc = subprocess.Popen([LMS, "load", model.ident, "-y", "-c", str(context),
                                 "--ttl", str(LOCAL_TTL)] + slots,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        buf, last = b"", None
        while True:
            chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(64)
            if not chunk:
                break
            buf = (buf + chunk)[-4096:]
            pct = re.findall(rb"(\d+)%", chunk)
            if pct and pct[-1] != last:
                last = pct[-1]
                status(f"loading {name}… {int(last)}%")
        code = proc.wait(timeout=30)
        if code:
            if limits is not None:
                why = limits.oom_reason(ooms, limits.oom_kills(), name, limits.limits()["ram_limit_gb"])
                if why:
                    return False, why
            tail = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", buf.decode(errors="replace"))
            tail = tail.replace("\r", "\n").strip().splitlines()
            return False, f"lms load {model.ident} failed: " + (tail[-1] if tail else f"exit {code}")
        return True, ""
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"LM Studio: {exc}"


def _make_room(model, loaded, status):
    """Before `model` is loaded: when it would not fit on the card next to
    what is there, the loaded models that are idle and smaller than it are
    unloaded first -- a quick-answer model left loaded gives way to the
    chat window's big one (it comes back in seconds; the big one would
    otherwise load partly into RAM, and be slow for the whole session).
    A busy model, or a bigger one, is never touched."""
    try:
        verdict = _gpu_module().fit_now(model)
    except Exception:       # the calculator is advice: never a reason not to load
        return
    if not verdict or verdict["verdict"] != "won't fit":
        return
    size = next((r.get("sizeBytes") or 0 for r in _read_cache().get("models") or []
                 if r.get("modelKey") == model.ident), 0)
    for m in loaded:
        if m.get("type", "llm") == "llm" and (m.get("sizeBytes") or 0) < size \
                and m.get("modelKey") != model.ident and _idle(m):
            status(f"unloading the idle {m['modelKey'].split('/')[-1]} to make room…")
            unload(m.get("identifier") or m["modelKey"])


def free_local():
    """Every model unloaded (the GPU's memory back); LM Studio's server
    stopped too (llama.cpp's own process holds next to nothing)."""
    if engine() == "llamacpp":
        for m in loaded_models():
            unload(m["identifier"])
        return
    for args in (("unload", "--all"), ("server", "stop")):
        try:
            _lms(*args)
        except (OSError, subprocess.SubprocessError):
            pass


# -- downloads: the launcher's ?get ---------------------------------------------
# `llm_models.py get REPO [VARIANT]` is what the launcher starts (in a scope
# of its own, so a launcher restart does not end it).
#
# With llama.cpp (_llama_get): the repo's file tree from Hugging Face's API,
# download_plan() picks the files -- the variant's weights (every part of a
# split one; no variant: the first of PREFERRED the repo has) and its vision
# projector -- and each is fetched over HTTPS from huggingface.co/REPO/
# resolve/main/FILE into LLAMA_PARTIAL/<folder>/ (a ".part" a later try
# resumes), then the folder is moved into LLAMA_MODELS whole, so the server
# never sees half a model. The folder is the weights' own name in lowercase
# -- the id llama.cpp's router gives it -- and sources.json remembers the
# repo it came from. $HF_TOKEN, when set, goes to Hugging Face (a gated repo).
#
# With LM Studio: `lms get https://huggingface.co/REPO@VARIANT -y --gguf` --
# the URL form, since a bare "author/repo" is looked up on LM Studio's hub,
# not Hugging Face; "@q4_k_m" picks that file (lms fails at once,
# downloading nothing, on a variant the repo has not got; without one, -y
# takes lms's own pick for this hardware, Q8_0 for a small model). Its
# progress bar is read off the pipe.
#
# Either way the progress is one notification replaced in place, at most
# once a second; then the final one, and the cache refreshed so the model is
# in ?models and the chat window's picker. A lock file per repo under DL_DIR,
# held (flock) for as long as the download runs, keeps a second one of the
# same repo from starting.
DL_DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "llm-downloads")
HF = "https://huggingface.co"
DL_ICON = "folder-download"
DL_KEEP = 3600              # s an ended download stays in downloads()
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[78]")
_PROGRESS = re.compile(r"([\d.]+)%\s*\|\s*([\d.]+ ?[KMGT]?B) / ([\d.]+ ?[KMGT]?B)\s*\|\s*"
                       r"([\d.]+ ?[KMGT]?B/s)\s*\|\s*ETA ([\d:]+)")


def _lock_path(repo):
    return os.path.join(DL_DIR, re.sub(r"[^a-z0-9._-]", "_", repo.lower()) + ".lock")


def downloading(repo):
    """True while a `get` of `repo` holds its lock."""
    import fcntl
    try:
        with open(_lock_path(repo)) as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except OSError:
        return True             # held: EWOULDBLOCK
    return False


def _take_lock(repo):
    """The open lock file (keep it open), or None when another holds it."""
    import fcntl
    os.makedirs(DL_DIR, exist_ok=True)
    handle = open(_lock_path(repo), "a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def _sources():
    """sources.json: {folder in LLAMA_MODELS: {"repo", "variant"}}."""
    try:
        with open(LLAMA_SOURCES) as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_source(folder, repo, variant):
    data = _sources()
    data[folder] = {"repo": repo, "variant": variant, "time": int(time.time())}
    os.makedirs(LLAMA_DIR, exist_ok=True)
    tmp = LLAMA_SOURCES + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(data, handle, indent=1)
    os.replace(tmp, LLAMA_SOURCES)


def _lms_rel(path):
    """A model's path as lms ls gives it ("publisher/repo/file.gguf"): an
    absolute one under LMS_MODELS made relative."""
    if path and os.path.isabs(path):
        root = LMS_MODELS.rstrip("/") + "/"
        return path[len(root):] if path.startswith(root) else ""
    return path or ""


def installed_repos():
    """{"author/repo" lowercased}: the Hugging Face repos on disk -- LM
    Studio's folders (which llama.cpp serves too) and, with llama.cpp, the
    repos sources.json says its folders came from."""
    out = {entry[0].lower() for entry in _stamp() if "/" in entry[0]}
    if engine() == "llamacpp":
        out |= {str(src.get("repo") or "").lower() for folder, src in _sources().items()
                if isinstance(src, dict) and os.path.exists(os.path.join(LLAMA_MODELS, folder))}
        out.discard("")
    return out


def model_for_repo(repo, models=None):
    """The local Model downloaded from Hugging Face's `repo`, or None: a
    llama.cpp folder sources.json says came from it; else by lms ls's path
    ("author/repo/file.gguf"), else -- LM Studio's indexed keys
    ("qwen/qwen3.6-27b" for lmstudio-community/Qwen3.6-27B-GGUF) -- the
    longest key whose last part starts the repo's name."""
    models = [m for m in (local_models() if models is None else models) if m.local]
    low = repo.lower()
    folders = {os.path.join(LLAMA_MODELS, f) for f, src in _sources().items()
               if isinstance(src, dict) and str(src.get("repo") or "").lower() == low}
    for m in models:
        if m.path and os.path.dirname(m.path) in folders:
            return m
    for m in models:
        if _lms_rel(m.path).lower().startswith(low + "/"):
            return m
    base = re.sub(r"-gguf$", "", low.split("/")[-1])
    hits = [m for m in models if "/" in m.path and m.path.count("/") == 1
            and base.startswith(m.ident.lower().split("/")[-1])]
    return max(hits, key=lambda m: len(m.ident), default=None)


def _notify(summary, body, replace=None, value=None, sticky=False, icon=DL_ICON):
    """notify-send, `replace` the id of the one to update; the id back."""
    argv = [NOTIFY, "-a", engine_label(), "-i", icon, "-p"]
    if replace:
        argv += ["-r", str(replace)]
    if value is not None:
        argv += ["-h", f"int:value:{int(value)}"]
    if sticky:
        argv += ["-t", "0", "-u", "low"]
    try:
        out = subprocess.run(argv + [summary, body], capture_output=True, text=True,
                             timeout=5).stdout.strip()
        return int(out.splitlines()[-1]) if out else replace
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return replace


def _clean(raw):
    text = _ANSI.sub("", raw.decode(errors="replace")).replace("\r", "\n")
    return [line.strip(" ⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏") for line in text.splitlines() if line.strip()]


def _status_path(repo):
    return _lock_path(repo)[:-len(".lock")] + ".json"


def _write_status(repo, **fields):
    """The download's state for the chat window's model manager, in DL_DIR
    (a tmpfs: gone at logout): {"repo", "variant", "pid", "state": running |
    done | failed | cancelled, "pct", "done", "total", "speed", "eta",
    "message", "model", "time"}. Written whole, atomically."""
    path = _status_path(repo)
    try:
        with open(path) as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    data.update(fields, repo=repo, time=time.time())
    try:
        os.makedirs(DL_DIR, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as handle:
            json.dump(data, handle)
        os.replace(tmp, path)
    except OSError:
        pass


def downloads(keep=DL_KEEP):
    """[status dict] for the downloads going now and those that ended in
    the last `keep` seconds, oldest first. One whose file still says
    "running" but whose lock is free (its process killed) says "failed"."""
    out = []
    try:
        names = [n for n in os.listdir(DL_DIR) if n.endswith(".json")]
    except OSError:
        return out
    now = time.time()
    for name in names:
        try:
            with open(os.path.join(DL_DIR, name)) as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not data.get("repo"):
            continue
        if data.get("state") == "running" and not downloading(data["repo"]) or \
                data.get("state") == "starting" and now - (data.get("time") or 0) > 30 \
                and not downloading(data["repo"]):
            data.update(state="failed", message="the download stopped")
        if data.get("state") != "running" and now - (data.get("time") or 0) > keep:
            continue
        out.append(data)
    out.sort(key=lambda d: d.get("started") or d.get("time") or 0)
    return out


def forget_download(repo):
    """Take an ended download off the list (a running one stays)."""
    if not downloading(repo):
        try:
            os.remove(_status_path(repo))
        except OSError:
            pass


def cancel(repo):
    """Stop the download of `repo`: SIGTERM to its `llm_models.py get`
    process (from its status file, checked in /proc to really be that),
    which asks lms to stop and to throw the partial file away. True when
    a process was signalled."""
    try:
        with open(_status_path(repo)) as handle:
            pid = int(json.load(handle).get("pid") or 0)
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            argv = handle.read().split(b"\0")
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    if pid <= 1 or not any(a.endswith(b"llm_models.py") for a in argv) or b"get" not in argv \
            or repo.encode() not in argv:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return False
    return True


def spawn_get(repo, variant=""):
    """`llm_models.py get REPO [VARIANT]` detached, in a systemd scope of its
    own (as the launcher's in_scope: uwsm app, else systemd-run), so the
    window that started it can close and the download goes on. False when
    one of this repo is going already."""
    if downloading(repo):
        return False
    argv = [sys.executable, os.path.abspath(__file__), "get", repo] + ([variant] if variant else [])
    if shutil.which("uwsm"):
        argv = ["uwsm", "app", "--"] + argv
    elif shutil.which("systemd-run"):
        argv = ["systemd-run", "--user", "--scope", "--quiet", "--"] + argv
    _write_status(repo, variant=variant, state="starting", pct=0, message="starting…",
                  started=time.time(), pid=0)
    subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


# The variant a plain download takes: the first of these the repo has
# (Q4_K_M: the usual best size for the quality); llm_hub.QUANTS, in order.
PREFERRED = ("Q4_K_M", "Q4_K_S", "IQ4_XS", "Q4_0", "Q5_K_M", "Q5_K_S", "Q6_K", "Q8_0", "Q3_K_L",
             "Q3_K_M", "IQ3_M", "Q2_K", "BF16", "F16")
_VARIANT = re.compile(r"(?:^|[-_.])(I?Q\d(?:_[A-Z0-9]{1,2})+|BF16|F16|F32)(?=$|[-_.])", re.I)
HF_CHUNK = 1 << 20


def _tree_groups(tree):
    """({variant: {"dir/base": [(path, size)]}}, [(mmproj path, size)]) from
    a repo's file tree (HF's /tree/main?recursive)."""
    groups, mmprojs = {}, []
    for f in tree if isinstance(tree, list) else []:
        if not (isinstance(f, dict) and f.get("type") == "file"):
            continue
        path = str(f.get("path") or "")
        base = os.path.basename(path)
        if not base.lower().endswith(".gguf"):
            continue
        size = f.get("size") or (f.get("lfs") or {}).get("size") or 0
        if "mmproj" in base.lower():
            mmprojs.append((path, size))
            continue
        if "imatrix" in base.lower():
            continue
        hits = _VARIANT.findall(_split_base(base))
        if hits:
            key = os.path.dirname(path) + "/" + _split_base(base)
            groups.setdefault(hits[-1].upper(), {}).setdefault(key, []).append((path, size))
    return groups, mmprojs


def plan_variants(tree):
    """[(variant, bytes)] a repo has, smallest first (its weights only)."""
    groups, _ = _tree_groups(tree)
    sizes = {q: max(sum(s for _, s in files) for files in sets.values()) for q, sets in groups.items()}
    return sorted(sizes.items(), key=lambda kv: (kv[1], kv[0]))


def download_plan(tree, variant=""):
    """What get() downloads from a repo's file tree: {"variant", "files":
    [(path in the repo, bytes)], "mmproj": (path, bytes) or None, "folder":
    the model's folder in LLAMA_MODELS}. The variant's weights -- every part
    of a split one; of two sets of it (with / without MTP), the one without,
    else the bigger -- and one vision projector when the repo has any (F16
    first, then Q8, then the smallest). No variant named: the first of
    PREFERRED the repo has, else its smallest. None: the repo has no such
    GGUF. Pure."""
    groups, mmprojs = _tree_groups(tree)
    want = (variant or "").upper()
    if not want:
        want = next((q for q in PREFERRED if q in groups), None) or \
            (plan_variants(tree)[0][0] if groups else None)
    if not want or want not in groups:
        return None
    _key, files = sorted(groups[want].items(),
                         key=lambda kv: ("mtp" in kv[0].lower(), -sum(s for _, s in kv[1]), kv[0]))[0]
    files = sorted(files)

    def rank(m):
        name = os.path.basename(m[0]).lower()
        return (0 if re.search(r"(?<!b)f16", name) else 1 if "q8" in name else 2, m[1], name)
    mmproj = sorted(mmprojs, key=rank)[0] if mmprojs else None
    first = next((p for p, _ in files if re.search(r"-00001-of-\d{5}\.gguf$", p)), files[0][0])
    folder = re.sub(r"[^a-z0-9._-]+", "-", _split_base(os.path.basename(first)).lower()).strip("-.")
    return {"variant": want, "files": files, "mmproj": mmproj, "folder": folder or "model"}


def _local_name(path, mmproj=False):
    """The file's name on disk: its own; a projector's starting "mmproj-"
    (how llama.cpp's router knows it)."""
    base = os.path.basename(path)
    return base if not mmproj or base.lower().startswith("mmproj") else "mmproj-" + base


def _hf_request(url, headers=None):
    import urllib.request
    head = {"User-Agent": "llm_models.py (Atrium desktop)", **(headers or {})}
    token = os.environ.get("HF_TOKEN", "").strip()
    if token and url.startswith(HF + "/"):
        head["Authorization"] = "Bearer " + token
    return urllib.request.Request(url, headers=head)


def _hf_json(url, timeout=15):
    import urllib.request
    with urllib.request.urlopen(_hf_request(url), timeout=timeout) as resp:
        return json.loads(resp.read())


def _human(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def _clock(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60}:{rest % 60:02d}"


class _Stopped(Exception):
    pass


def _fetch(url, part, stopping, progress):
    """One file into `part`, resumed when part of it is there already
    (Range); progress(bytes this file now holds) per chunk. _Stopped when
    `stopping` fills."""
    import urllib.request
    have = os.path.getsize(part) if os.path.exists(part) else 0
    req = _hf_request(url, {"Range": f"bytes={have}-"} if have else None)
    with urllib.request.urlopen(req, timeout=30) as resp:
        mode = "ab" if have and resp.status == 206 else "wb"
        have = have if mode == "ab" else 0
        with open(part, mode) as out:
            while True:
                if stopping:
                    raise _Stopped()
                chunk = resp.read(HF_CHUNK)
                if not chunk:
                    break
                out.write(chunk)
                have += len(chunk)
                progress(have)


def _llama_get(repo, variant, lock):
    """get() with llama.cpp (the comment over DL_DIR). 0 on success."""
    import urllib.error
    from urllib.parse import quote
    name = repo + (f" {variant}" if variant else "")
    stopping = []
    _write_status(repo, variant=variant, state="running", pid=os.getpid(), pct=0, done="", total="",
                  speed="", eta="", message="asking Hugging Face…", model="", started=time.time())
    nid = _notify("Downloading " + name, "asking Hugging Face…", value=0, sticky=True)

    def failed(why):
        _notify("Download failed: " + repo, why[:300], nid, icon="dialog-error")
        _write_status(repo, state="failed", message=why[:300])
        return 1

    old = {sig: signal.signal(sig, lambda *_: stopping.append(True)) for sig in (signal.SIGTERM, signal.SIGINT)}
    part_dir = None
    try:
        try:
            plan = download_plan(_hf_json(f"{HF}/api/models/{repo}/tree/main?recursive=true"), variant)
        except urllib.error.HTTPError as exc:
            return failed(f"Hugging Face: {repo}: HTTP {exc.code}" + (
                " (a gated repo: accept its terms on huggingface.co and set $HF_TOKEN)" if exc.code in (401, 403)
                else ""))
        except (OSError, ValueError) as exc:
            return failed(f"Hugging Face does not answer: {getattr(exc, 'reason', exc)}")
        if plan is None:
            return failed(f"{repo} has no {variant + ' ' if variant else ''}GGUF file")
        folder, files = plan["folder"], [(p, s, _local_name(p)) for p, s in plan["files"]]
        if plan["mmproj"]:
            files.append((plan["mmproj"][0], plan["mmproj"][1], _local_name(plan["mmproj"][0], True)))
        name = repo + " " + plan["variant"]
        dest = os.path.join(LLAMA_MODELS, folder)
        part_dir = os.path.join(LLAMA_PARTIAL, folder)
        todo = [f for f in files if not (os.path.isfile(os.path.join(dest, f[2]))
                                         and (not f[1] or os.path.getsize(os.path.join(dest, f[2])) == f[1]))]
        _write_status(repo, folder=folder, variant=plan["variant"])
        total = sum(f[1] for f in todo) or 1
        done_before, last, t0 = 0, 0.0, time.monotonic()
        os.makedirs(part_dir, exist_ok=True)
        for path, size, local in todo:
            part = os.path.join(part_dir, local + ".part")
            resumed = os.path.getsize(part) if os.path.exists(part) else 0

            def progress(have, base=done_before, resumed=resumed):
                nonlocal last, nid
                if time.monotonic() - last < 1 or stopping:
                    return
                last = time.monotonic()
                got = base + have
                rate = max(1.0, (got - resumed) / max(0.1, last - t0))
                pct = min(100.0, got * 100 / total)
                done_s, total_s, speed, eta = _human(got), _human(total), _human(rate) + "/s", \
                    _clock((total - got) / rate)
                _write_status(repo, pct=pct, done=done_s, total=total_s, speed=speed, eta=eta, message="")
                nid = _notify("Downloading " + name, f"{pct:.0f}%  ·  {done_s} of {total_s}  ·  {speed}"
                              f"  ·  {eta} left", nid, pct, sticky=True)
            _fetch(f"{HF}/{repo}/resolve/main/{quote(path)}", part, stopping, progress)
            os.replace(part, os.path.join(part_dir, local))
            done_before += size
        if stopping:
            raise _Stopped()
        os.makedirs(dest, exist_ok=True)
        for _path, _size, local in todo:
            os.replace(os.path.join(part_dir, local), os.path.join(dest, local))
        shutil.rmtree(part_dir, ignore_errors=True)
        try:
            _save_source(folder, repo, plan["variant"])
        except OSError:
            pass
    except _Stopped:
        if part_dir:
            shutil.rmtree(part_dir, ignore_errors=True)
        _notify("Download cancelled: " + name, "the partial file was removed", nid, icon="dialog-information")
        _write_status(repo, state="cancelled", message="cancelled")
        return 1
    except (OSError, ValueError) as exc:
        return failed(f"{getattr(exc, 'reason', None) or exc}")
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
        lock.close()
    refresh()
    if llama_up():
        router_models(reload=True)      # the server looks at its folder again
    model = next((m for m in local_models() if m.path and os.path.dirname(m.path) == dest), None)
    use = f" -- type ?{model.name} to use it" if model else ""
    _notify(("Already downloaded: " if not todo else "Downloaded ") + name,
            (f"{model.label} · {model.detail}" if model else f"in {dest.replace(HOME, '~')}") + use, nid,
            icon="emblem-default")
    _write_status(repo, state="done", pct=100.0, model=model.name if model else "",
                  message="already downloaded" if not todo else "downloaded")
    return 0


def get(repo, variant=""):
    """The download, start to end (blocking: the launcher and the chat's
    model manager run it as a process of its own). 0 on success.

    SIGTERM (cancel()) or SIGINT stops it. llama.cpp: the file being fetched
    is stopped and the partial folder removed. LM Studio: lms gets a SIGINT,
    which makes it ask "Continue to download in the background? (Y/N)", and
    is told N on its stdin -- it then cancels the job in LM Studio and
    removes the partial file (lms 0.4, checked by hand)."""
    name = repo + (f" {variant}" if variant else "")
    lock = _take_lock(repo)
    if lock is None:
        _notify("Already downloading", f"{repo} is being downloaded already", icon="dialog-information")
        return 1
    if engine() == "llamacpp":
        return _llama_get(repo, variant, lock)
    spec = f"{HF}/{repo}" + (f"@{variant.lower()}" if variant else "")
    _write_status(repo, variant=variant, state="running", pid=os.getpid(), pct=0, done="", total="",
                  speed="", eta="", message="asking LM Studio…", model="", started=time.time())
    nid = _notify("Downloading " + name, "asking LM Studio…", value=0, sticky=True)
    refresh()
    before = {m.ident for m in local_models()}
    tail, last, already, stopping = [], 0.0, False, []
    proc = None

    def stop(_sig, _frame):
        if stopping or proc is None or proc.poll() is not None:
            stopping.append(True)
            return
        stopping.append(True)
        _write_status(repo, message="cancelling…")
        try:
            proc.send_signal(signal.SIGINT)
        except OSError:
            return

        def answer():
            try:
                proc.stdin.write(b"N\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                pass
        threading.Timer(0.8, answer).start()

    old = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        proc = subprocess.Popen([LMS, "get", spec, "-y", "--gguf"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if stopping:            # cancelled before lms was even started
            stopping.clear()
            stop(None, None)
        buf = b""
        while True:
            chunk = proc.stdout.read1(65536)
            if not chunk:
                break
            buf = (buf + chunk)[-8192:]
            lines = _clean(buf)
            tail = lines[-6:]
            already = already or any("already downloaded" in line for line in lines)
            hit = None
            for line in reversed(lines):
                hit = _PROGRESS.search(line)
                if hit:
                    break
            if hit and time.monotonic() - last >= 1:
                last = time.monotonic()
                pct, done, total, speed, eta = hit.groups()
                if not stopping:
                    _write_status(repo, pct=float(pct), done=done, total=total, speed=speed, eta=eta,
                                  message="")
                nid = _notify("Downloading " + name, f"{float(pct):.0f}%  ·  {done} of {total}"
                              f"  ·  {speed}  ·  {eta} left", nid, float(pct), sticky=True)
        code = proc.wait()
    except (OSError, subprocess.SubprocessError) as exc:
        code, tail = 1, [str(exc)]
    finally:
        for s, handler in old.items():
            signal.signal(s, handler)
    if stopping:
        _notify("Download cancelled: " + name, "the partial file was removed", nid, icon="dialog-information")
        _write_status(repo, state="cancelled", message="cancelled")
        refresh()
        lock.close()
        return 1
    if code:
        why = next((t for t in reversed(tail) if t.lower().startswith("error")), tail[-1] if tail else
                   f"lms exited with {code}")
        _notify("Download failed: " + repo, why[:300], nid, icon="dialog-error")
        _write_status(repo, state="failed", message=why[:300])
        lock.close()
        return 1
    refresh()
    after = local_models()
    new = [m for m in after if m.ident not in before]
    model = new[0] if new else model_for_repo(repo, after)
    use = f" -- type ?{model.name} to use it" if model else ""
    _notify(("Already downloaded: " if already and not new else "Downloaded ") + name,
            (f"{model.label} · {model.detail}" if model else "in ~/.lmstudio/models") + use, nid,
            icon="emblem-default")
    _write_status(repo, state="done", pct=100.0, model=model.name if model else "",
                  message="already downloaded" if already and not new else "downloaded")
    lock.close()
    return 0


def _llama_select(repo):
    """select() with llama.cpp: the repo's variants listed, one picked by
    its number (Enter: the default), then get() -- its progress in the
    notification."""
    try:
        tree = _hf_json(f"{HF}/api/models/{repo}/tree/main?recursive=true")
    except (OSError, ValueError) as exc:
        print(f"Hugging Face does not answer: {getattr(exc, 'reason', exc)}")
        return 1
    options = plan_variants(tree)
    if not options:
        print(f"{repo} has no GGUF file")
        return 1
    default = (download_plan(tree) or {}).get("variant")
    for i, (variant, size) in enumerate(options, 1):
        print(f"{i:3}  {variant:10} {_human(size):>9}" + ("  (Enter)" if variant == default else ""))
    try:
        answer = input("which one? ").strip()
    except EOFError:
        return 1
    if answer and not (answer.isdigit() and 1 <= int(answer) <= len(options)):
        print("no such number")
        return 1
    variant = options[int(answer) - 1][0] if answer else default
    print(f"downloading {repo} {variant} into {LLAMA_MODELS} (the progress is in a notification)…", flush=True)
    code = get(repo, variant)
    print("done" if code == 0 else "it did not finish: see the notification")
    return code


def select(repo):
    """`llm_models.py select REPO`, in the launcher's kitty: the variant
    picked by hand (llama.cpp: _llama_select; LM Studio: `lms get --select`,
    its progress on the terminal), then the cache refreshed; the window
    waits for Enter."""
    if engine() == "llamacpp":
        _llama_select(repo)
        try:
            input("press Enter ")
        except EOFError:
            pass
        return
    lock = _take_lock(repo)
    if lock is None:
        print(f"{repo} is being downloaded already")
    else:
        code = subprocess.call([LMS, "get", f"{HF}/{repo}", "--select", "--gguf"])
        if code == 0:
            print("\nlooking for it in lms ls…", flush=True)
            refresh()
            model = model_for_repo(repo)
            if model:
                print(f"{model.label} ({model.detail}) -- type ?{model.name} in the launcher to use it")
        lock.close()
    try:
        input("press Enter ")
    except EOFError:
        pass


if __name__ == "__main__":
    if sys.argv[1:2] == ["get"] and len(sys.argv) > 2:
        sys.exit(get(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""))
    if sys.argv[1:2] == ["select"] and len(sys.argv) > 2:
        sys.exit(select(sys.argv[2]))
    if sys.argv[1:2] == ["set"] and len(sys.argv) == 4:
        try:
            set_option(sys.argv[2], sys.argv[3])
        except ValueError as exc:
            sys.exit(f"llm_models: {exc}")
        sys.exit(0)
    if sys.argv[1:2] == ["downloads"]:
        for d in downloads():
            print(f"{d.get('state', '?'):9} {d.get('pct') or 0:5.1f}%  {d['repo']} {d.get('variant') or ''}"
                  f"  {d.get('message') or ''}")
        sys.exit(0)
    if sys.argv[1:2] == ["cancel"] and len(sys.argv) == 3:
        sys.exit(0 if cancel(sys.argv[2]) else f"llm_models: no download of {sys.argv[2]} going")
    if sys.argv[1:2] == ["presets"]:
        refresh()
        print(LLAMA_PRESETS)
        sys.exit(0)
    if sys.argv[1:2] == ["refresh"]:
        print("ok" if refresh() else "lms ls failed")
    for m in all_models():
        print(f"{m.kind:6} {m.name:24} {m.ident or '-':55} {m.detail}")
    print("engine:", engine_label(), local_base(), "" if engine_installed() else "(not installed)")
    print("claude:", claude_cli() or "not installed (Claude models are not offered)")
    print("settings:", {k: ("…" if k == "server_key" else v) for k, v in settings().items()})
