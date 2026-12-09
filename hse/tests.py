from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from acp import text_block
from acp.schema import AgentMessageChunk, ToolCallStart
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from .agent import AgentChat
from .demo import FRAGMENTS, seed
from .models import AtsReference, AtsVersion, SourceFragment, Verification, Work
from .urls import ats_quote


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

    def test_startup_pins_ats_reference_to_current_revision(self):
        original = "# Condiciones previas\n\n# Emergencias\n"
        AtsVersion.objects.create(work_id="W-01", number=2, recorded_by="demo")
        with TemporaryDirectory() as directory, patch("hse.demo.Lens.open") as lens:
            lens.return_value.read.return_value = " ".join(FRAGMENTS)
            path, trailers = Path(directory) / "ats.md", Path(directory) / "traileres.md"
            trailers.write_text("---\ntitle: Tráileres\n---\n# Tráileres\n\n# Clima y suelo\n\nMirar.\n")
            path.write_text("---\ntitle: ATS\n---\n" + original)
            seed(None, reference_path=path, trailers_path=trailers)
            path.write_text("# Otro documento\n")
            seed(None, reference_path=path, trailers_path=trailers)
            path.unlink()
            seed(None, reference_path=path, trailers_path=trailers)
            response = self.client.get("/api/work/W-01/ats-reference")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["markdown"], original)
            self.assertEqual(response.json()["targets"]["condiciones-previas"], "Condiciones previas")
            self.assertEqual(self.client.get("/api/work/W-02").json()["ats_reference"]["targets"], {"clima-y-suelo": "Clima y suelo"})
            self.assertEqual([work["code"] for work in self.client.get("/api/works").json()["works"]], ["W-01", "W-02"])
            self.assertEqual(self.client.get("/api/work/W-01").json()["ats_reference"], response.json())
            self.assertEqual(self.client.get("/api/work/W-01/ats-reference?revision=1").status_code, 404)

    def test_admin_shows_saved_ats_as_read_only(self):
        reference = AtsReference.objects.create(digest="a" * 64, markdown="# ATS de ejemplo")
        AtsVersion.objects.filter(work_id="W-01").update(reference=reference)
        self.client.force_login(get_user_model().objects.create_superuser("admin-demo"))
        self.assertContains(self.client.get("/admin/"), "ATS completos")
        self.assertContains(self.client.get(f"/admin/hse/atsreference/{reference.pk}/change/"), "ATS de ejemplo")
        self.assertEqual(self.client.get("/admin/hse/atsreference/add/").status_code, 403)

    async def test_agent_reference_must_belong_to_the_work(self):
        ask = AsyncMock(return_value="Revisá el destino [F-DESTINO]. [ATS:paso-9]")
        with patch("hse.urls.chat", SimpleNamespace(ask=ask)):
            accepted = await self.async_client.post(
                "/api/chat", {"message": "Cambió el destino."}, content_type="application/json",
            )
            self.assertEqual(accepted.status_code, 200)
            self.assertEqual([source["code"] for source in accepted.json()["sources"]], ["F-DESTINO"])
            self.assertEqual(accepted.json()["ats_target"], "paso-9")
            self.assertEqual(accepted.json()["text"], "Revisá el destino.")
            ask.return_value = "Revisá el documento. [ATS:inexistente]"
            unknown = await self.async_client.post(
                "/api/chat", {"message": "¿Dónde está?"}, content_type="application/json",
            )
            self.assertIsNone(unknown.json()["ats_target"])
            self.assertNotIn("[ATS:", unknown.json()["text"])
            self.assertNotIn("F-OTRO", ask.call_args.args[0])
            ask.return_value = "Consultá [F-OTRO]."
            rejected = await self.async_client.post(
                "/api/chat", {"message": "Cambió el destino."}, content_type="application/json",
            )
            self.assertEqual(rejected.status_code, 422)

    def test_ats_quote_is_literal_text_from_step_nine(self):
        version = AtsVersion.objects.get(work_id="W-01", number=1)
        self.assertIsNone(ats_quote(version))
        row = "| 8\\. Transporte | Choque. | Revisar terreno. |\n| 9\\. Preparar destino | Vuelco. | {} |\n"
        for controls, expected in (
            ("Avisar al llegar. Mirar el terreno. Delimitar.", "Avisar al llegar. Mirar el terreno."),
            ("Delimitar el área.", None),
            ("Mirar el **terreno**.", None),
        ):
            version.reference = AtsReference(pk=1, markdown=row.format(controls))
            self.assertEqual(ats_quote(version), expected)

    async def test_answers_show_the_literal_ats_text(self):
        section, step = "Aislar el área y avisar.", "Cable sin tensión."
        reference = await AtsReference.objects.acreate(digest="b" * 64, markdown=(
            f"| 4\\. Enganche | Cortes. | {step} |\n\n# Emergencias\n\n{section}\n\n# Participantes y validación\n\nFirmas\n"
        ))
        ask = AsyncMock(return_value="Esto dice el ATS: [ATS:emergencias]")
        with patch("hse.urls.chat", SimpleNamespace(ask=ask)):
            async def excerpt():
                response = await self.async_client.post(
                    "/api/chat", {"message": "¿Cómo se hace?"}, content_type="application/json",
                )
                self.assertEqual(response.json()["text"], "Esto dice el ATS:")
                return response.json()["ats_excerpt"]

            self.assertIsNone(await excerpt())
            await AtsVersion.objects.filter(work_id="W-01").aupdate(reference=reference)
            self.assertEqual(await excerpt(), {"title": "Emergencias", "markdown": section})
            ask.return_value = "Esto dice el ATS: [ATS:paso-4]"
            self.assertEqual(await excerpt(), {"title": "4. Enganche", "markdown": f"Cortes.\n\n{step}"})
            ask.return_value = f"Esto dice el ATS: [ATS:paso-4] <cita>{step}</cita><cita>Frase inventada.</cita>"
            self.assertEqual((await excerpt())["markdown"], step)
            ask.return_value = f"Esto dice el ATS: [ATS:emergencias] <cita>{step}</cita>"
            self.assertEqual((await excerpt())["markdown"], section)
        self.assertIn(step, ask.call_args.args[0])

    async def test_proposal_keeps_cited_source_after_it_changes(self):
        base = await AtsVersion.objects.aget(work_id="W-01", number=1)
        base.steps = [{"id": "destino", "title": "Preparar destino", "description": "Revisar D-01"}]
        await base.asave(update_fields=["steps"])
        answer = (
            'Revisá el destino. [F-DESTINO]\n'
            '<propuesta>{"site":"D-02","after":"Revisar terreno y apoyos en D-02.",'
            '"reason":"Cambió el lugar.","source_ids":["F-DESTINO"]}</propuesta>'
        )
        with patch("hse.urls.chat", SimpleNamespace(ask=AsyncMock(return_value=answer))):
            first = await self.async_client.post(
                "/api/chat", {"message": "Nos movieron a D-02"}, content_type="application/json",
            )
            self.assertEqual(first.status_code, 200)
            original = first.json()["proposal"]["sources"]
            await SourceFragment.objects.filter(pk="F-DESTINO").aupdate(
                title="Fundamento actualizado", revision="DEMO-2", text="Texto nuevo.",
            )
            reloaded = (await self.async_client.get("/api/work/W-01")).json()
            self.assertEqual(reloaded["pending_proposals"][0]["sources"], original)
            self.assertEqual(reloaded["sources"][0]["revision"], "DEMO-2")
            second = await self.async_client.post(
                "/api/chat", {"message": "Nos movieron a D-02"}, content_type="application/json",
            )
            self.assertEqual(second.status_code, 200)
            self.assertEqual(second.json()["proposal"]["sources"][0]["text"], "Texto nuevo.")
            self.assertEqual(second.json()["proposal"]["sources"][0]["revision"], "DEMO-2")

    async def test_destination_proposals_are_validated_and_decided_once(self):
        base = await AtsVersion.objects.aget(work_id="W-01", number=1)
        base.steps = [
            {"id": "carga", "title": "Carga", "description": "Conservar"},
            {"id": "destino", "title": "Preparar destino", "description": "Revisar D-01"},
        ]
        markdown = "# ATS completo de la cuadrilla"
        base.reference = await AtsReference.objects.acreate(
            digest=sha256(markdown.encode()).hexdigest(), markdown=markdown,
        )
        await base.asave(update_fields=["steps", "reference"])
        check = await Verification.objects.acreate(
            version=base, step_id="destino", site="D-01",
        )
        answer = (
            'Revisá el destino. [F-DESTINO]\n'
            '<propuesta>{"site":"D-02","after":"Revisar terreno y apoyos en D-02.",'
            '"reason":"Cambió el punto de descarga.","source_ids":["F-DESTINO"]}</propuesta>'
        )
        with patch("hse.urls.chat", SimpleNamespace(ask=AsyncMock())) as chat:
            for invalid in (
                answer.replace('"D-02"', '"D-99"'),
                answer.replace('["F-DESTINO"]', '["F-OTRO"]'),
            ):
                chat.ask.return_value = invalid
                response = await self.async_client.post(
                    "/api/chat", {"message": "Nos movieron a D-02"}, content_type="application/json",
                )
                self.assertEqual(response.status_code, 422)
            chat.ask.return_value = answer
            for message in ("Nos movieron al punto 3", "Nos movieron al punto 20", "Cambió la oficina 2"):
                response = await self.async_client.post(
                    "/api/chat", {"message": message}, content_type="application/json",
                )
                self.assertEqual(response.status_code, 422, message)
            proposals = []
            for destination in ("D-02", "D02", "d 02", "punto 2"):
                response = await self.async_client.post(
                    "/api/chat", {"message": f"Nos movieron a {destination}"}, content_type="application/json",
                )
                self.assertEqual(response.status_code, 200, destination)
                self.assertNotIn("<propuesta>", response.json()["text"])
                self.assertEqual(response.json()["ats_target"], "paso-9")
                proposals.append(response.json()["proposal"])
        first, second, stale, _ = proposals
        reloaded = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual(reloaded["pending_proposals"], proposals[::-1])
        self.assertEqual(second["before"], "Revisar D-01")
        self.assertEqual(second["previous_site"], "D-01")
        self.assertIsNone(second["ats_quote"])
        self.assertEqual(second["sources"][0]["code"], "F-DESTINO")
        url = "/api/work/W-01/decisions"
        rejected = {"proposal_id": first["id"], "decision": "rejected"}
        self.assertEqual((await self.async_client.post(url, rejected, content_type="application/json")).status_code, 200)
        self.assertEqual(await AtsVersion.objects.acount(), 1)
        verification_url = f"/api/work/W-01/verifications/{check.pk}"
        verification = {"state": "verified", "checked_by": "Operadora demo", "evidence": "Terreno y apoyos revisados."}
        invalid = {**verification, "checked_by": " "}
        self.assertEqual((await self.async_client.post(
            verification_url, invalid, content_type="application/json",
        )).status_code, 400)
        self.assertEqual((await self.async_client.post(
            verification_url, {**verification, "state": "failed", "evidence": " "}, content_type="application/json",
        )).status_code, 400)
        for _ in range(2):
            self.assertEqual((await self.async_client.post(
                verification_url, verification, content_type="application/json",
            )).status_code, 200)
        self.assertEqual((await self.async_client.post(
            verification_url, {**verification, "state": "failed"}, content_type="application/json",
        )).status_code, 409)
        current = (await self.async_client.get("/api/work/W-01")).json()["verifications"][0]
        self.assertEqual(current["state"], "verified")
        self.assertEqual(current["checked_by"], "Operadora demo")
        self.assertTrue(current["checked_at"])

        edit = {"proposal_id": second["id"], "decision": "edited", "after": "Inspeccionar D-02"}
        for _ in range(2):
            self.assertEqual((await self.async_client.post(url, edit, content_type="application/json")).status_code, 200)
        self.assertEqual(await AtsVersion.objects.acount(), 2)
        self.assertEqual((await self.async_client.post(
            url, {"proposal_id": stale["id"], "decision": "accepted"}, content_type="application/json",
        )).status_code, 409)
        result = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual(result["pending_proposals"], [])
        self.assertEqual(result["ats_reference"]["markdown"], markdown)
        for number in (1, 2):
            reference = await self.async_client.get(f"/api/work/W-01/ats-reference?revision={number}")
            self.assertEqual(reference.json()["markdown"], markdown)
        self.assertEqual(await AtsReference.objects.acount(), 1)
        self.assertIn(markdown, chat.ask.call_args.args[0])
        self.assertEqual(result["site"], "D-02")
        self.assertEqual(result["version"]["number"], 2)
        self.assertEqual(result["version"]["steps"][0], base.steps[0])
        self.assertEqual(result["version"]["steps"][1]["description"], edit["after"])
        self.assertEqual(result["verifications"][0]["site"], "D-02")
        self.assertEqual(result["verifications"][0]["state"], "pending")
        self.assertEqual(result["verifications"][0]["checked_by"], "")
        self.assertEqual((await self.async_client.post(
            verification_url, {**verification, "state": "failed"}, content_type="application/json",
        )).status_code, 409)
        history = (await self.async_client.get("/api/work/W-01?revision=1")).json()
        self.assertEqual(history["site"], "D-01")
        self.assertEqual(history["verifications"], [current])
        self.assertEqual(history["ats_reference"]["markdown"], markdown)



class AgentChatTests(SimpleTestCase):
    async def test_each_work_keeps_its_own_session(self):
        chat = AgentChat(Path("."), "http://localhost/mcp")
        asked = []

        async def prompt(session_id, prompt):
            asked.append(session_id)
            chat.chunks.append("Listo.")

        chat.connection = SimpleNamespace(
            prompt=prompt, new_session=AsyncMock(side_effect=[SimpleNamespace(session_id=name) for name in "ab"]),
        )
        await chat.new_session()
        for work in ("W-01", "W-02", "W-01", "W-02"):
            await chat.ask("Hola", work)
        self.assertEqual(asked, ["a", "b", "a", "b"])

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
