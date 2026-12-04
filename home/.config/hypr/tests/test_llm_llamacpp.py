"""llama.cpp as the local-model engine (llm_models.py, llm-limits.py, the
chat engine, llm_hub.py): which engine is used, the router's model list
read, the models folder scanned (and LM Studio's GGUFs served through
presets.ini), what a download takes from a repo's file tree and where it
puts it, the unit's command line, and ensure_local / unload against a fake
llama-server (a real HTTP server on a free port, in a thread). No network,
no llama-server, no lms: scratch folders only."""
import http.server
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

import helpers

gpu = helpers.import_script("llm-gpu.py")
llm_models = gpu.llm_models
limits = llm_models._limits_module()
engine_mod = helpers.import_script("llm_chat_engine.py")
import llm_hub  # noqa: E402

# GET /models of a llama-server in router mode (b12949), cut down.
ROUTER = {"data": [
    {"id": "inkling-2-mini-iq4_nl", "object": "model", "owned_by": "llamacpp", "source": "preset",
     "status": {"value": "unloaded", "args": ["/app/llama-server", "--alias", "inkling-2-mini-iq4_nl",
                                              "--ctx-size", "32768", "--model", "/m/inkling/Inkling-IQ4_NL.gguf",
                                              "--mmproj", "/m/inkling/mmproj-Inkling-Q8_0.gguf", "--parallel", "1"]},
     "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
     "context_length": 1048576},
    {"id": "qwen3.8-27b-ud-q6_k", "status": {"value": "loaded", "args": [
        "--ctx-size", "65536", "--model", "/m/qwen3.8-27b-ud-q6_k.gguf"]},
     "architecture": {"input_modalities": ["text"]}, "context_length": 262144},
    {"id": "nomic-embed-text-v1.5.q8_0", "status": {"value": "sleeping", "args": [
        "--embeddings", "--model", "/m/nomic.gguf"]}, "architecture": {"input_modalities": ["text"]}},
    {"id": "broken", "status": {"value": "unloaded", "failed": True, "exit_code": 1, "args": []}},
    "junk"]}

# A repo's file tree (HF's /api/models/REPO/tree/main?recursive=true).
TREE = [
    {"type": "directory", "path": "Q8_0"},
    {"type": "file", "path": "README.md", "size": 10},
    {"type": "file", "path": "Qwen_Qwen3-8B-Q4_K_M.gguf", "size": 5_000},
    {"type": "file", "path": "Qwen_Qwen3-8B-Q4_K_M-MTP.gguf", "size": 5_500},
    {"type": "file", "path": "Qwen_Qwen3-8B-Q6_K.gguf", "size": 7_000},
    {"type": "file", "path": "Q8_0/Qwen_Qwen3-8B-Q8_0-00001-of-00002.gguf", "size": 4_000},
    {"type": "file", "path": "Q8_0/Qwen_Qwen3-8B-Q8_0-00002-of-00002.gguf", "size": 4_500},
    {"type": "file", "path": "mmproj-Qwen_Qwen3-8B-bf16.gguf", "size": 900},
    {"type": "file", "path": "mmproj-Qwen_Qwen3-8B-f16.gguf", "size": 800},
    {"type": "file", "path": "Qwen3-8B.imatrix.gguf", "size": 50},
]


def touch(path, size=16):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"\0" * size)


class Scratch(unittest.TestCase):
    """llama.cpp's folders, LM Studio's, the cache and llm.json in a scratch
    folder of the test's own."""

    def setUp(self):
        self.root = tempfile.mkdtemp(dir=helpers.SCRATCH)
        self.addCleanup(shutil.rmtree, self.root, True)
        llama = os.path.join(self.root, "llama.cpp")
        self.models = os.path.join(llama, "models")
        self.lms = os.path.join(self.root, "lmstudio-models")
        self.settings = os.path.join(self.root, "llm.json")
        for p in (mock.patch.multiple(llm_models, LLAMA_DIR=llama, LLAMA_MODELS=self.models,
                                      LLAMA_PARTIAL=os.path.join(llama, "downloading"),
                                      LLAMA_SOURCES=os.path.join(llama, "sources.json"),
                                      LLAMA_PRESETS=os.path.join(llama, "presets.ini"),
                                      LMS_MODELS=self.lms, CACHE=os.path.join(self.root, "models.json"),
                                      SETTINGS=self.settings, DL_DIR=os.path.join(self.root, "dl")),
                  mock.patch.object(llm_models, "_notify", lambda *a, **k: 1)):
            p.start()
            self.addCleanup(p.stop)

    def write_settings(self, data):
        with open(self.settings, "w") as handle:
            json.dump(data, handle)


class Engine(Scratch):
    def test_llamacpp_is_the_default(self):
        with mock.patch.dict(os.environ, {"LLM_ENGINE": ""}), \
                mock.patch.object(llm_models, "llama_server_bin", lambda: "/usr/bin/llama-server"):
            self.assertEqual(llm_models.engine(), "llamacpp")
            self.assertEqual(llm_models.engine_label(), "llama.cpp")
            self.assertEqual(llm_models.engine_unit(), "llama-server.service")
            self.assertEqual(llm_models.local_base(), "http://127.0.0.1:8080")
            self.assertEqual(llm_models.server_port(), 8080)
            self.assertEqual(llm_models.models_root(), self.models)

    def test_lmstudio_when_chosen_or_alone(self):
        with mock.patch.dict(os.environ, {"LLM_ENGINE": ""}):
            self.write_settings({"engine": "lmstudio"})
            self.assertEqual(llm_models.engine(), "lmstudio")
            self.assertEqual(llm_models.engine_unit(), "lmstudio.service")
            self.write_settings({})
            # Set up with LM Studio before, no llama-server yet: it keeps working.
            with mock.patch.object(llm_models, "llama_server_bin", lambda: None), \
                    mock.patch.object(llm_models.os, "access", lambda path, mode: path == llm_models.LMS):
                self.assertEqual(llm_models.engine(), "lmstudio")
                self.write_settings({"llamacpp_url": "http://beelink:8090"})     # another llama-server
                self.assertEqual(llm_models.engine(), "llamacpp")
        with mock.patch.dict(os.environ, {"LLM_ENGINE": "llamacpp"}):
            self.write_settings({"engine": "lmstudio"})
            self.assertEqual(llm_models.engine(), "llamacpp")      # the unit's own say wins

    def test_settings(self):
        llm_models.set_option("engine", "LM Studio")
        self.assertEqual(llm_models._raw_settings()["engine"], "lmstudio")
        llm_models.set_option("engine", "auto")
        self.assertNotIn("engine", llm_models._raw_settings())
        with self.assertRaises(ValueError):
            llm_models.set_option("engine", "ollama")
        llm_models.set_option("llamacpp_url", "http://192.168.1.10:8090/v1/")
        self.assertEqual(llm_models.llama_url(), "http://192.168.1.10:8090")
        self.assertFalse(llm_models.llama_is_local())
        with self.assertRaises(ValueError):
            llm_models.set_option("llamacpp_url", "beelink")
        llm_models.set_option("llamacpp_url", "none")
        self.assertEqual(llm_models.llama_url(), llm_models.LLAMA_URL)
        self.assertTrue(llm_models.llama_is_local())

    def test_chat_engine_asks_the_engine(self):
        ep = engine_mod.endpoint("local")
        self.assertEqual((ep["base"], ep["label"]), ("http://127.0.0.1:8080/v1", "llama.cpp"))
        self.write_settings({"llamacpp_url": "http://beelink:8090"})
        self.assertEqual(engine_mod.endpoint("local")["base"], "http://beelink:8090/v1")


class Router(unittest.TestCase):
    def test_parse(self):
        rows = {r["id"]: r for r in llm_models.parse_router_models(ROUTER)}
        self.assertEqual(sorted(rows), ["broken", "inkling-2-mini-iq4_nl", "nomic-embed-text-v1.5.q8_0",
                                        "qwen3.8-27b-ud-q6_k"])
        ink = rows["inkling-2-mini-iq4_nl"]
        self.assertEqual((ink["state"], ink["vision"], ink["ctx"], ink["parallel"], ink["max_context"]),
                         ("unloaded", True, 32768, 1, 1048576))
        self.assertEqual(ink["model"], "/m/inkling/Inkling-IQ4_NL.gguf")
        self.assertTrue(rows["nomic-embed-text-v1.5.q8_0"]["embeddings"])
        self.assertTrue(rows["broken"]["failed"])
        self.assertEqual(rows["broken"]["exit_code"], 1)

    def test_a_single_model_server_is_loaded(self):
        rows = llm_models.parse_router_models({"data": [{"id": "model.gguf", "object": "model"}]})
        self.assertEqual(rows[0]["state"], "loaded")
        self.assertEqual(llm_models.parse_router_models({"error": "x"}), [])


class Folders(Scratch):
    def test_scan(self):
        touch(os.path.join(self.models, "Qwen3-8B-Q4_K_M.gguf"))
        touch(os.path.join(self.models, "big-ud-q3_k_xl", "Big-UD-Q3_K_XL-00002-of-00002.gguf"))
        touch(os.path.join(self.models, "big-ud-q3_k_xl", "Big-UD-Q3_K_XL-00001-of-00002.gguf"))
        touch(os.path.join(self.models, "gemma-4-e4b-q4_k_m", "gemma-4-E4B-Q4_K_M.gguf"))
        touch(os.path.join(self.models, "gemma-4-e4b-q4_k_m", "mmproj-F16.gguf"))
        touch(os.path.join(self.models, "Split-Q8_0-00001-of-00002.gguf"))
        touch(os.path.join(self.models, "Split-Q8_0-00002-of-00002.gguf"))
        touch(os.path.join(self.models, "mmproj-lonely.gguf"))
        touch(os.path.join(self.models, "notes.txt"))
        os.makedirs(os.path.join(self.models, "empty"))
        touch(os.path.join(self.lms, "lmstudio-community", "Qwen3-8B-GGUF", "Qwen3-8B-Q4_K_M.gguf"))  # taken
        touch(os.path.join(self.lms, "lmstudio-community", "gemma-3-GGUF", "gemma-3-Q4_K_M.gguf"))
        touch(os.path.join(self.lms, "lmstudio-community", "gemma-3-GGUF", "gemma-3-Q8_0.gguf"))
        touch(os.path.join(self.lms, "lmstudio-community", "gemma-3-GGUF", "mmproj-model-f16.gguf"))
        found = {i["id"]: i for i in llm_models.scan_llama()}
        self.assertEqual(sorted(found), ["big-ud-q3_k_xl", "gemma-3-q4_k_m", "gemma-3-q8_0", "gemma-4-e4b-q4_k_m",
                                         "qwen3-8b-q4_k_m", "split-q8_0"])
        big = found["big-ud-q3_k_xl"]
        self.assertTrue(big["weights"].endswith("-00001-of-00002.gguf"))
        self.assertEqual(len(big["files"]), 2)
        self.assertTrue(found["gemma-4-e4b-q4_k_m"]["mmproj"].endswith("mmproj-F16.gguf"))
        self.assertEqual(len(found["split-q8_0"]["files"]), 2)
        self.assertEqual(found["qwen3-8b-q4_k_m"]["source"], "models_dir")
        lms = found["gemma-3-q8_0"]
        self.assertEqual((lms["source"], lms["entry"]), ("lmstudio", "lmstudio-community/gemma-3-GGUF"))
        self.assertTrue(lms["mmproj"].endswith("mmproj-model-f16.gguf"))

    def test_refresh_lists_chat_models_and_presets_the_rest(self):
        touch(os.path.join(self.models, "gemma-4-e4b-q4_k_m", "gemma-4-E4B-Q4_K_M.gguf"), 1000)
        touch(os.path.join(self.models, "gemma-4-e4b-q4_k_m", "mmproj-F16.gguf"), 200)
        touch(os.path.join(self.models, "nomic-embed-text-v1.5.Q8_0.gguf"), 80)
        touch(os.path.join(self.lms, "bartowski", "Phi-GGUF", "Phi-4-Q6_K.gguf"), 300)
        with mock.patch.object(llm_models, "router_models", lambda **k: None):
            self.assertTrue(llm_models.stale())
            llm_models.refresh()
            self.assertFalse(llm_models.stale())
        rows = {r["modelKey"]: r for r in llm_models._read_cache()["models"]}
        self.assertEqual(sorted(rows), ["gemma-4-e4b-q4_k_m", "phi-4-q6_k"])
        gemma = rows["gemma-4-e4b-q4_k_m"]
        self.assertEqual((gemma["sizeBytes"], gemma["vision"], gemma["quant"], gemma["paramsString"]),
                         (1200, True, "Q4_K_M", "E4B"))
        self.assertEqual([r["modelKey"] for r in llm_models.embedding_models()], ["nomic-embed-text-v1.5.q8_0"])
        models = {m.name: m for m in llm_models.local_models()}
        self.assertIn("gemma-4-e4b", models)
        self.assertTrue(models["gemma-4-e4b"].vision)
        with open(llm_models.LLAMA_PRESETS) as handle:
            ini = handle.read()
        self.assertIn("[phi-4-q6_k]\nmodel = " + os.path.join(self.lms, "bartowski", "Phi-GGUF", "Phi-4-Q6_K.gguf"),
                      ini)
        self.assertIn("[nomic-embed-text-v1.5.q8_0]\nembeddings = true", ini)
        self.assertNotIn("[gemma-4-e4b-q4_k_m]", ini)        # the router finds it by itself
        self.assertFalse(llm_models.write_presets())          # unchanged: not written again
        # The other engine's cache is not this one's.
        with mock.patch.object(llm_models, "engine", lambda data=None: "lmstudio"):
            self.assertEqual(llm_models.local_models(), [])

    def test_the_router_names_win(self):
        weights = os.path.join(self.models, "Odd Name.gguf")
        touch(weights)
        served = [{"id": "odd-name", "state": "loaded", "model": weights, "vision": False, "embeddings": False,
                   "max_context": 4096, "failed": False, "exit_code": None, "ctx": 4096, "parallel": 1},
                  {"id": "from-the-hf-cache", "state": "unloaded", "model": "/cache/x.gguf", "vision": True,
                   "embeddings": False, "max_context": 8192, "failed": False, "exit_code": None,
                   "ctx": None, "parallel": None}]
        with mock.patch.object(llm_models, "router_models", lambda **k: served):
            llm_models.refresh()
        rows = {r["modelKey"]: r for r in llm_models._read_cache()["models"]}
        self.assertEqual(sorted(rows), ["from-the-hf-cache", "odd-name"])
        self.assertEqual(rows["odd-name"]["maxContextLength"], 4096)
        self.assertTrue(rows["from-the-hf-cache"]["vision"])

    def test_hub_on_disk_and_remove(self):
        touch(os.path.join(self.models, "qwen_qwen3-8b-q4_k_m", "Qwen_Qwen3-8B-Q4_K_M.gguf"), 500)
        touch(os.path.join(self.models, "Lone-Q8_0.gguf"), 300)
        touch(os.path.join(self.models, "..", "downloading", "half-q4_k_m", "Half-Q4_K_M.gguf.part"), 100)
        with mock.patch.object(llm_models, "router_models", lambda **k: None):
            llm_models.refresh()
        disk = {e["folder"]: e for e in llm_hub.on_disk()}
        self.assertEqual(sorted(disk), ["Lone-Q8_0.gguf", "downloading/half-q4_k_m", "qwen_qwen3-8b-q4_k_m"])
        self.assertEqual([m.ident for m in disk["qwen_qwen3-8b-q4_k_m"]["models"]], ["qwen_qwen3-8b-q4_k_m"])
        self.assertTrue(disk["downloading/half-q4_k_m"]["partial"])
        with self.assertRaises(ValueError):
            llm_hub.check_removable("qwen_qwen3-8b-q4_k_m", loaded={"qwen_qwen3-8b-q4_k_m"})
        for bad in ("../x", "nope", "downloading/../models"):
            with self.assertRaises(ValueError):
                llm_hub.check_removable(bad)
        with mock.patch.object(llm_models, "router_models", lambda **k: None):
            self.assertEqual(llm_hub.remove("qwen_qwen3-8b-q4_k_m"), 500)
            self.assertEqual(llm_hub.remove("Lone-Q8_0.gguf"), 300)
            self.assertEqual(llm_hub.remove("downloading/half-q4_k_m"), 100)
        self.assertEqual(os.listdir(self.models), [])
        self.assertEqual(llm_models.local_models(), [])


class Downloads(Scratch):
    def test_plan(self):
        plan = llm_models.download_plan(TREE)
        self.assertEqual(plan["variant"], "Q4_K_M")
        self.assertEqual(plan["files"], [("Qwen_Qwen3-8B-Q4_K_M.gguf", 5000)])     # not the MTP one
        self.assertEqual(plan["mmproj"], ("mmproj-Qwen_Qwen3-8B-f16.gguf", 800))    # F16, not BF16
        self.assertEqual(plan["folder"], "qwen_qwen3-8b-q4_k_m")
        split = llm_models.download_plan(TREE, "q8_0")
        self.assertEqual([p for p, _ in split["files"]], ["Q8_0/Qwen_Qwen3-8B-Q8_0-00001-of-00002.gguf",
                                                          "Q8_0/Qwen_Qwen3-8B-Q8_0-00002-of-00002.gguf"])
        self.assertEqual(split["folder"], "qwen_qwen3-8b-q8_0")
        self.assertIsNone(llm_models.download_plan(TREE, "Q2_K"))
        self.assertIsNone(llm_models.download_plan([{"type": "file", "path": "README.md"}]))
        self.assertEqual(llm_models.plan_variants(TREE), [("Q4_K_M", 5500), ("Q6_K", 7000), ("Q8_0", 8500)])
        self.assertEqual(llm_models._local_name("x/proj-f16.gguf", True), "mmproj-proj-f16.gguf")

    def test_get_fetches_into_the_models_folder(self):
        blobs = {"Qwen_Qwen3-8B-Q6_K.gguf": b"w" * 7000, "mmproj-Qwen_Qwen3-8B-f16.gguf": b"p" * 800}
        urls = []

        class Resp(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout=None):
            urls.append(req.full_url)
            return Resp(blobs[req.full_url.rsplit("/", 1)[-1]])
        with mock.patch.object(llm_models, "_hf_json", lambda url, timeout=15: TREE), \
                mock.patch("urllib.request.urlopen", urlopen), \
                mock.patch.object(llm_models, "router_models", lambda **k: None), \
                mock.patch.object(llm_models, "llama_up", lambda timeout=2: False):
            self.assertEqual(llm_models.get("bartowski/Qwen_Qwen3-8B-GGUF", "Q6_K"), 0)
            self.assertEqual(llm_models.get("bartowski/Qwen_Qwen3-8B-GGUF", "Q6_K"), 0)     # already there
        self.assertEqual(urls, ["https://huggingface.co/bartowski/Qwen_Qwen3-8B-GGUF/resolve/main/"
                                "Qwen_Qwen3-8B-Q6_K.gguf",
                                "https://huggingface.co/bartowski/Qwen_Qwen3-8B-GGUF/resolve/main/"
                                "mmproj-Qwen_Qwen3-8B-f16.gguf"])
        folder = os.path.join(self.models, "qwen_qwen3-8b-q6_k")
        self.assertEqual(sorted(os.listdir(folder)), ["Qwen_Qwen3-8B-Q6_K.gguf", "mmproj-Qwen_Qwen3-8B-f16.gguf"])
        self.assertEqual(os.listdir(llm_models.LLAMA_PARTIAL), [])
        self.assertEqual(llm_models.installed_repos(), {"bartowski/qwen_qwen3-8b-gguf"})
        model = llm_models.model_for_repo("bartowski/Qwen_Qwen3-8B-GGUF")
        self.assertEqual(model.ident, "qwen_qwen3-8b-q6_k")
        done = llm_models.downloads()[-1]
        self.assertEqual((done["state"], done["message"], done["folder"]), ("done", "already downloaded",
                                                                            "qwen_qwen3-8b-q6_k"))

    def test_get_says_when_the_repo_has_no_such_file(self):
        with mock.patch.object(llm_models, "_hf_json", lambda url, timeout=15: TREE):
            self.assertEqual(llm_models.get("a/B-GGUF", "Q2_K"), 1)
        self.assertEqual(llm_models.downloads()[-1]["state"], "failed")
        self.assertFalse(os.path.exists(self.models))


class Unit(unittest.TestCase):
    def test_argv(self):
        argv = limits.llama_argv("/usr/bin/llama-server", {}, presets=False)
        self.assertEqual(argv, ["/usr/bin/llama-server", "--host", "127.0.0.1", "--port", "8080", "--models-dir",
                                llm_models.LLAMA_MODELS, "--ctx-size", str(llm_models.LOCAL_CONTEXT),
                                "--sleep-idle-seconds", str(llm_models.LOCAL_TTL)])
        argv = limits.llama_argv("llama-server", {"context": 65536, "parallel": 2,
                                                  "llamacpp_url": "http://beelink:8090"})
        self.assertIn("--models-preset", argv)
        self.assertEqual(argv[argv.index("--ctx-size") + 1], "65536")
        self.assertEqual(argv[argv.index("--parallel") + 1], "2")
        self.assertEqual(argv[argv.index("--port") + 1], "8080")     # another server's URL: ours stays on 8080
        argv = limits.llama_argv("llama-server", {"context": 5, "parallel": 99})
        self.assertEqual(argv[argv.index("--ctx-size") + 1], str(llm_models.LOCAL_CONTEXT))
        self.assertNotIn("--parallel", argv)

    def test_ensure_daemon_starts_the_unit(self):
        calls = []

        def ctl(*args, timeout=20):
            calls.append(args)
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.multiple(limits, ENGINE="llamacpp", UNIT="llama-server.service"), \
                mock.patch.object(limits, "unit_installed", lambda: True), \
                mock.patch.object(limits, "unit_active", lambda: False), \
                mock.patch.object(limits, "write_dropin", lambda *a: False), \
                mock.patch.object(limits, "_systemctl", ctl):
            self.assertEqual(limits.ensure_daemon(), "")
        self.assertEqual(calls, [("start", "llama-server.service")])
        with mock.patch.multiple(limits, ENGINE="llamacpp", UNIT="llama-server.service"), \
                mock.patch.object(limits, "unit_installed", lambda: False):
            self.assertIn("not installed", limits.ensure_daemon())

    def test_unit_file(self):
        path = os.path.join(os.path.dirname(helpers.SCRIPTS), "..", "systemd", "user", "llama-server.service")
        with open(path) as handle:
            text = handle.read()
        self.assertIn("Environment=LLM_ENGINE=llamacpp", text)
        self.assertIn("llm-limits.py run", text)
        self.assertIn("WantedBy=default.target", text)

    @helpers.needs_repo
    def test_installed_and_enabled(self):
        with open(os.path.join(helpers.REPO, "packages", "dnf.txt")) as handle:
            self.assertIn("llama-cpp", [line.split("#")[0].strip() for line in handle])
        with open(os.path.join(helpers.REPO, "packages", "units.txt")) as handle:
            self.assertIn("llama-server.service", handle.read().split())


class FakeServer(http.server.BaseHTTPRequestHandler):
    """llama-server in router mode, as far as llm_models asks it."""
    state = {}

    def log_message(self, *a):
        pass

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        st = self.state
        if self.path == "/health":
            return self.reply(200, {"status": "ok"})
        if self.path.startswith("/models"):
            st["polls"] = st.get("polls", 0) + 1
            if st.get("loading") is not None and st["polls"] > 2:
                st["models"][st["loading"]] = st.get("then", "loaded")
                if st.get("then") == "unloaded":
                    st.setdefault("failed", set()).add(st["loading"])
                st["loading"] = None
            data = [{"id": i, "status": {"value": v, "args": ["--ctx-size", "32768"],
                                         "failed": i in st.get("failed", ())}, "architecture":
                     {"input_modalities": ["text", "image"] if i == "seeing" else ["text"]}}
                    for i, v in st["models"].items()]
            return self.reply(200, {"data": data})
        if self.path.startswith("/slots"):
            return self.reply(200, [{"id": 0, "is_processing": False}])
        self.reply(404, {"error": {"message": "no such page"}})

    def do_POST(self):
        st = self.state
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        st.setdefault("posts", []).append((self.path, body))
        if body["model"] not in st["models"]:
            return self.reply(400, {"error": {"message": f"model {body['model']} not found"}})
        if self.path == "/models/load":
            st["models"][body["model"]] = "loading"
            st["loading"], st["polls"] = body["model"], 0
            return self.reply(200, {"success": True})
        if self.path == "/models/unload":
            st["models"][body["model"]] = "unloaded"
            return self.reply(200, {"success": True})
        self.reply(404, {})


class AgainstAServer(Scratch):
    def setUp(self):
        super().setUp()
        FakeServer.state = {"models": {"small": "loaded", "big": "unloaded", "seeing": "unloaded",
                                       "nomic-embed": "unloaded"}}
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.write_settings({"llamacpp_url": f"http://127.0.0.1:{self.httpd.server_port}"})
        p = mock.patch.object(llm_models.time, "sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def test_ensure_local_loads_and_waits(self):
        said = []
        with mock.patch.object(llm_models, "_make_room", lambda *a: None):
            ok, why = llm_models.ensure_local(llm_models.Model("big", "Big", "local", "big"), said.append)
        self.assertEqual((ok, why), (True, ""))
        self.assertIn(("/models/load", {"model": "big"}), FakeServer.state["posts"])
        self.assertIn("loading big…", said)
        # Loaded already: nothing posted again.
        n = len(FakeServer.state["posts"])
        self.assertEqual(llm_models.ensure_local(llm_models.Model("small", "S", "local", "small")), (True, ""))
        self.assertEqual(len(FakeServer.state["posts"]), n)

    def test_a_failed_load_says_so(self):
        FakeServer.state["then"] = "unloaded"
        with mock.patch.object(llm_models, "_make_room", lambda *a: None):
            ok, why = llm_models.ensure_local(llm_models.Model("big", "Big", "local", "big"))
        self.assertFalse(ok)
        self.assertIn("could not load big", why)
        ok, why = llm_models.ensure_local(llm_models.Model("gone", "Gone", "local", "gone"))
        self.assertFalse(ok)
        self.assertIn("does not list gone", why)

    def test_loaded_unload_and_rows(self):
        self.assertEqual([m["modelKey"] for m in llm_models.loaded_models()], ["small"])
        self.assertTrue(llm_models._idle(llm_models.loaded_models()[0]))
        self.assertEqual(llm_models.unload("small"), (True, ""))
        self.assertEqual(llm_models.loaded_models(), [])
        self.assertFalse(llm_models.unload("gone")[0])
        rows = {r["id"]: r for r in llm_models.server_rows()}
        self.assertEqual(rows["seeing"]["type"], "vlm")
        self.assertEqual(rows["big"]["type"], "llm")
        self.assertTrue(llm_models.engine_running())

    def test_another_machines_server_lists_its_own(self):
        """llamacpp_url names another machine's llama-server: the models are
        what it lists, not this machine's folder, and no presets.ini."""
        touch(os.path.join(self.models, "Mine-Q4_K_M.gguf"))
        llm_models.refresh()
        self.assertEqual(sorted(m.ident for m in llm_models.local_models()), ["big", "seeing", "small"])
        self.assertEqual([r["modelKey"] for r in llm_models.embedding_models()], ["nomic-embed"])
        self.assertTrue(next(m for m in llm_models.local_models() if m.ident == "seeing").vision)
        self.assertFalse(os.path.exists(llm_models.LLAMA_PRESETS))

    def test_down(self):
        self.write_settings({"llamacpp_url": "http://127.0.0.1:9"})         # nothing listens there
        self.assertIsNone(llm_models.router_models(timeout=1))
        self.assertEqual(llm_models.loaded_models(), [])
        self.assertIsNone(llm_models.server_rows())
        ok, why = llm_models.start_server()
        self.assertFalse(ok)
        self.assertIn("does not answer", why)       # another machine's: not ours to start


if __name__ == "__main__":
    unittest.main()
