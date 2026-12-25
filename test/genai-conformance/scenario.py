# Copyright The OpenTelemetry Authors
# SPDX-License-Identifier: Apache-2.0

"""Runs the agent, and the MCP server if MCP_ENABLED is True, on recorded model answers."""

import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, nullcontext, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"

# The questions and the HTTP status the agent answers with. "ping" has no recorded
# answer, so its model call fails and the run covers error telemetry too.
QUESTIONS = {
    "ping": 500,
    "Show all available products in the store.": 200,
    "What currencies are supported by the Astronomy Shop?": 200,
    "What current promotions are available on binoculars?": 200,
}


class Stub(BaseHTTPRequestHandler):
    """Stands in for the storefront and for the model's API."""

    def do_GET(self):
        # The storefront. The model's next answer is recorded, so any list will do.
        # The ads fail, so the run covers a failing tool call too.
        self.answer(500 if self.path.startswith("/api/data") else 200, [])

    def do_POST(self):
        # The model. Recorded answers are replayed before a request gets here.
        self.rfile.read(int(self.headers["Content-Length"]))
        self.answer(404, {"error": {"message": "no recorded answer in src/agent/fixtures for this request"}})

    def answer(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return server.getsockname()[1]


def listens(port):
    with socket.socket() as client:
        return client.connect_ex(("127.0.0.1", port)) == 0


@contextmanager
def service(name, package, port, env, folder):
    """Runs a service on the files, the Python version and the packages its Dockerfile gives it."""
    app = shutil.copytree(SRC / name, folder / name)
    shutil.copy(SRC / "shared" / "tools.py", app / "src" / package)
    version = re.search(r"python:([\d.]+)", (app / "Dockerfile").read_text())[1]
    python = folder / f"{name}-venv" / "bin" / "python"
    subprocess.run(["uv", "venv", "--quiet", "--python", version, python.parents[1]], check=True)
    install = ["uv", "pip", "install", "--quiet", "--python", python, "--require-hashes", "-r", "requirements.txt"]
    subprocess.run(install, cwd=app, check=True)
    process = subprocess.Popen([python, "run.py"], cwd=app, env=os.environ | env)
    try:
        while not listens(port):
            if process.poll() is not None:
                sys.exit(f"{name} ended before it listened on its port")
            time.sleep(0.2)
        yield
    finally:
        # The SDK exports what it still holds on SIGINT, not on SIGTERM. The MCP
        # server needs a second one to end.
        while process.poll() is None:
            process.send_signal(signal.SIGINT)
            with suppress(subprocess.TimeoutExpired):
                process.wait(5)


def ask(port, question):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    connection.request("POST", "/prompt", json.dumps({"message": question}), {"Content-Type": "application/json"})
    response = connection.getresponse()
    return response.status, response.read().decode()


def main(folder):
    stub = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()

    # The Demo's flags, read from a file. The provider does not accept descriptions.
    flags = json.loads((SRC / "flagd" / "demo.flagd.json").read_text())
    for flag in flags["flags"].values():
        flag.pop("description", None)
    (folder / "flags.json").write_text(json.dumps(flags))

    mcp_port, agent_port = free_port(), free_port()
    env = {
        "APPLICATION_ENDPOINT": f"127.0.0.1:{stub.server_port}",
        "LLM_BASE_URL": f"http://127.0.0.1:{stub.server_port}/v1",
        "FLAGD_RESOLVER": "file",
        "FLAGD_OFFLINE_FLAG_SOURCE_PATH": str(folder / "flags.json"),
        "MCP_ENDPOINT": "127.0.0.1",
        "MCP_PORT": str(mcp_port),
        "AGENT_PORT": str(agent_port),
    }
    use_mcp = os.environ["MCP_ENABLED"] == "True"
    with service("mcp", "mcp_server", mcp_port, env, folder) if use_mcp else nullcontext():
        with service("agent", "agents", agent_port, env, folder):
            for question, expected in QUESTIONS.items():
                status, body = ask(agent_port, question)
                if status != expected:
                    sys.exit(f'"{question}" got HTTP {status} instead of {expected}: {body}')


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        main(Path(temporary))
