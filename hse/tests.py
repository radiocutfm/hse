from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from acp import text_block
from acp.schema import AgentMessageChunk, ToolCallStart
from django.test import SimpleTestCase, TestCase

from .agent import AgentChat
from .models import AtsVersion, SourceFragment, Work


class DemoApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        work = Work.objects.create(code="W-01", task="Traslado", site="D-01")
        AtsVersion.objects.create(work=work, number=1, recorded_by="demo")
        fragment = SourceFragment.objects.create(
            code="F-DESTINO", title="Preparación del destino", revision="DEMO-1",
            lens_ref="pileta#preparacion-del-destino", text="Una comprobación por sitio.",
        )
        fragment.works.add(work)
        SourceFragment.objects.create(code="F-OTRO", title="Referencia ajena")

    def test_work_returns_its_versions_and_sources(self):
        result = self.client.get("/api/work/W-01").json()
        self.assertEqual(result["version"]["number"], 1)
        self.assertEqual([source["code"] for source in result["sources"]], ["F-DESTINO"])

    async def test_agent_reference_must_belong_to_the_work(self):
        ask = AsyncMock(return_value="Revisá el destino [F-DESTINO].")
        with patch("hse.urls.chat", SimpleNamespace(ask=ask)):
            accepted = await self.async_client.post(
                "/api/chat", {"message": "Cambió el destino."}, content_type="application/json",
            )
            self.assertEqual(accepted.status_code, 200)
            self.assertEqual([source["code"] for source in accepted.json()["sources"]], ["F-DESTINO"])
            self.assertNotIn("F-OTRO", ask.call_args.args[0])
            ask.return_value = "Consultá [F-OTRO]."
            rejected = await self.async_client.post(
                "/api/chat", {"message": "Cambió el destino."}, content_type="application/json",
            )
            self.assertEqual(rejected.status_code, 422)


class AgentChatTests(SimpleTestCase):
    async def test_messages_are_separated_across_tool_calls(self):
        chat = AgentChat(Path("."), "http://localhost/mcp")
        chat.session_id = "test"
        await chat.session_update("test", AgentMessageChunk(
            sessionUpdate="agent_message_chunk", content=text_block("Voy a consultar."),
        ))
        await chat.session_update("test", ToolCallStart(
            sessionUpdate="tool_call", toolCallId="read", title="Consultar Lens",
        ))
        for text in ("Revisá el ", "destino."):
            await chat.session_update("test", AgentMessageChunk(
                sessionUpdate="agent_message_chunk", content=text_block(text),
            ))
        self.assertEqual("".join(chat.chunks), "Voy a consultar.\n\nRevisá el destino.")
