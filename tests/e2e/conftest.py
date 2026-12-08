import socket
import threading
import time

import pytest
import uvicorn

FAKE_PYWEBVIEW = "window.__hidden = 0; window.pywebview = { api: { hide() { window.__hidden++ }, set_size() {} } };"


@pytest.fixture(scope="session")
def nebula_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("nebula_e2e")
    mp = pytest.MonkeyPatch()
    from assistant import database, memory
    mp.setattr(database, "DATABASE_FILE", tmp / "t.db")
    mp.setattr(database, "MEMORY_FILE", tmp / "memory.json")
    mp.setattr(memory, "MEMORY_FILE", tmp / "memory.json")
    mp.setitem(memory._CACHE, "text", None)
    mp.setattr(memory, "_KV", None)
    for flag in ("_db_ready", "_db_ready_for", "_kv_ready", "_kv_ready_for"):
        mp.setattr(database, flag, None, raising=False)
    for key in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        mp.delenv(key, raising=False)

    import api                                   # imported only after the paths are patched
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="warning",
                                           timeout_graceful_shutdown=1))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "test server did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)
    mp.undo()


@pytest.fixture(scope="session")
def base_url(nebula_url):
    return nebula_url


@pytest.fixture
def app(page, base_url):
    page.add_init_script(FAKE_PYWEBVIEW)         # lets tests observe hide() calls like the desktop window would
    page.goto("/")
    page.wait_for_function("document.getElementById('status').textContent === 'Connected'")
    return page