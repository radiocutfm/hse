import asyncio
from pathlib import Path

from acp import PROTOCOL_VERSION, Client, text_block
from acp.schema import (
    AgentMessageChunk, DeniedOutcome, HttpMcpServer, RequestPermissionResponse,
    TextContentBlock, ToolCallStart,
)


class ChatBusy(Exception):
    pass


class AgentChat(Client):
    def __init__(self, cwd: Path, lens_url: str, *mcp_servers: HttpMcpServer):
        self.cwd = cwd
        self.mcp_servers = [HttpMcpServer(name="hse-kb", url=lens_url, headers=[], type="http"), *mcp_servers]
        self.connection = None
        self.session_id = None
        self.sessions = {}
        self.lock = asyncio.Lock()
        self.chunks = []
        self.last_message_id = None
        self.message_boundary = False

    async def request_permission(self, **kwargs):
        return RequestPermissionResponse(outcome=DeniedOutcome(outcome="cancelled"))

    async def session_update(self, session_id, update, **kwargs):
        if session_id != self.session_id:
            return
        if isinstance(update, ToolCallStart):
            self.message_boundary = True
        if not isinstance(update, AgentMessageChunk) or not isinstance(update.content, TextContentBlock):
            return
        message_id = update.message_id
        if message_id and self.last_message_id:
            new_message = message_id != self.last_message_id
        else:
            new_message = self.message_boundary
        if new_message and self.chunks:
            self.chunks.append("\n\n")
        self.last_message_id = message_id
        self.message_boundary = False
        self.chunks.append(update.content.text)

    async def connect(self, connection):
        response = await asyncio.wait_for(
            connection.initialize(protocol_version=PROTOCOL_VERSION), timeout=15,
        )
        if response.protocol_version != PROTOCOL_VERSION:
            raise RuntimeError(f"Versión ACP incompatible: {response.protocol_version}")
        self.connection = connection
        await self.new_session()

    async def new_session(self):
        response = await asyncio.wait_for(
            self.connection.new_session(cwd=str(self.cwd), mcp_servers=self.mcp_servers), timeout=25,
        )
        self.session_id = response.session_id

    async def ask(self, prompt, conversation=None):
        if self.lock.locked():
            raise ChatBusy
        async with self.lock:
            # Una sesión por trabajo. La primera usa la que se abrió al conectar.
            if conversation in self.sessions:
                self.session_id = self.sessions[conversation]
            elif self.sessions or self.session_id is None:
                await self.new_session()
            self.sessions[conversation] = self.session_id
            self.chunks = []
            self.last_message_id = None
            self.message_boundary = False
            try:
                result = await asyncio.wait_for(
                    self.connection.prompt(session_id=self.session_id, prompt=[text_block(prompt)]),
                    timeout=75,
                )
            except (TimeoutError, asyncio.CancelledError):
                session_id, self.session_id = self.session_id, None
                del self.sessions[conversation]
                try:
                    await asyncio.wait_for(self.connection.cancel(session_id=session_id), timeout=2)
                except Exception:
                    pass
                raise
            text = "".join(self.chunks).strip()
            if not text:
                raise RuntimeError(f"El agente terminó sin texto ({result.stop_reason}).")
            return text
