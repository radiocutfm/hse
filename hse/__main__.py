import argparse
import asyncio
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import webbrowser
from contextlib import asynccontextmanager, suppress

import httpx
import uvicorn
from acp import spawn_agent_process
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.core.asgi import get_asgi_application
from django.core.management import call_command

from .agent import AgentChat
from .settings import LOCAL, ROOT

LOOPBACK = "127.0.0.1"
INDEX = ROOT / "knowledge" / "_build" / "lens" / "index.sqlite"


def compile_knowledge():
    subprocess.run(
        [sys.executable, "-m", "sphinx", "-W", "-b", "lens", ROOT / "knowledge", INDEX.parent],
        check=True,
    )


@asynccontextmanager
async def lens_server():
    with socket.socket() as listener:
        listener.bind((LOOPBACK, 0))
        port = listener.getsockname()[1]
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "sphinx_lens", "--mcp", "--index", INDEX,
        "--host", LOOPBACK, "--port", str(port),
        "--instructions", ROOT / "knowledge" / "LENS.md",
    )
    url = f"http://{LOOPBACK}:{port}/mcp"
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=1) as client:
            async with asyncio.timeout(10):
                while True:
                    if process.returncode is not None:
                        raise RuntimeError("Sphinx Lens terminó durante el arranque.")
                    try:
                        await client.get(url)
                        break
                    except httpx.TransportError:
                        await asyncio.sleep(0.1)
        yield url
    finally:
        with suppress(ProcessLookupError):
            process.terminate()
        await process.wait()


async def launch(app, command, port, open_browser):
    from . import urls

    weather = urls.weather
    base_url = f"http://{LOOPBACK}:{port}"
    server = uvicorn.Server(uvicorn.Config(weather.mount(app), host=LOOPBACK, port=port, lifespan="off"))
    with tempfile.TemporaryDirectory(prefix="hse-acp-") as cwd:
        async with lens_server() as lens_url, weather.server.session_manager.run():
            running = asyncio.create_task(server.serve())
            try:
                while not server.started and not running.done():
                    await asyncio.sleep(0.05)
                if running.done():
                    return
                agent = AgentChat(cwd, lens_url, weather.connection(base_url))
                async with spawn_agent_process(agent, *command, cwd=cwd) as (connection, _):
                    await agent.connect(connection)
                    urls.chat = agent
                    if open_browser:
                        await asyncio.to_thread(webbrowser.open, base_url)
                    await running
            finally:
                urls.chat = None
                server.should_exit = True
                await running


def main():
    parser = argparse.ArgumentParser(prog="hse")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("compile-kb", help="Compilar Markdown seleccionado a un índice Sphinx Lens.")
    chat = commands.add_parser("chat", help="Abrir la app local con el ejecutable ACP indicado.")
    chat.add_argument("--port", type=int, default=8765)
    chat.add_argument("--no-browser", action="store_true")
    chat.add_argument("--agent", required=True, nargs=argparse.REMAINDER, metavar="COMMAND")
    args = parser.parse_args()
    if args.command == "compile-kb":
        compile_knowledge()
        return
    if not args.agent or not (executable := shutil.which(args.agent[0])):
        parser.error("Indicá un ejecutable ACP instalado después de --agent.")
    if not (1 <= args.port <= 65535):
        parser.error("El puerto debe estar entre 1 y 65535.")
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        parser.error("Prepará el frontend con npm --prefix web ci y npm --prefix web run build.")
    if not INDEX.is_file():
        compile_knowledge()
    LOCAL.mkdir(exist_ok=True)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hse.settings")
    app = ASGIStaticFilesHandler(get_asgi_application())
    call_command("migrate", interactive=False, verbosity=0)
    from .demo import seed
    from .models import ChatTurn

    seed(INDEX)
    ChatTurn.objects.filter(reply__isnull=True).update(reply={"error": "El servidor se reinició durante este turno."})
    try:
        asyncio.run(launch(app, [os.path.abspath(executable), *args.agent[1:]], args.port, not args.no_browser))
    except (RuntimeError, OSError, TimeoutError) as error:
        parser.exit(1, f"No se pudo iniciar el chat: {error or type(error).__name__}\n")


if __name__ == "__main__":
    main()
