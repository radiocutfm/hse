import json
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from acp import text_block
from acp.schema import AgentMessageChunk, ToolCallStart
from django.contrib.auth import get_user_model
from django.test import AsyncClient, Client, SimpleTestCase, TestCase

from .accounts import seed_accounts
from .agent import AgentChat
from .demo import FRAGMENTS, seed
from .models import AtsReference, AtsRole, AtsVersion, ChangeProposal, Observation, Operation, SourceFragment, Verification, Work
from .urls import weather
from .weather import RAIN_SOURCE


class DemoApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_accounts()
        cls.field = get_user_model().objects.get(username=AtsRole.FIELD)
        cls.responsible = get_user_model().objects.get(username=AtsRole.RESPONSIBLE)
        work = Work.objects.create(code="W-01", task="Traslado", site="D-01")
        AtsVersion.objects.create(work=work, number=1, recorded_by="demo")
        fragment = SourceFragment.objects.create(
            code="F-DESTINO", title="Preparación del destino", revision="DEMO-1",
            lens_ref="pileta#preparacion-del-destino", text="Una comprobación por sitio.",
        )
        fragment.works.add(work)
        SourceFragment.objects.create(code="F-OTRO", title="Referencia ajena")

    def setUp(self):
        self.client.force_login(self.field)
        self.async_client.force_login(self.field)
        self.responsible_client = AsyncClient()
        self.responsible_client.force_login(self.responsible)

    def test_login_requires_credentials_of_an_ats_member(self):
        self.field.set_password("campo-demo-test")
        self.field.save(update_fields=["password"])
        visitor = Client()
        self.assertEqual(visitor.get("/api/work/W-01").status_code, 401)
        self.assertEqual(visitor.post("/api/session", {"username": "campo", "password": "incorrecta"},
                                      content_type="application/json").status_code, 401)
        response = visitor.post("/api/session", {"username": "campo", "password": "campo-demo-test"},
                                content_type="application/json")
        self.assertEqual(response.json(), {"user": {"username": "campo", "role": "campo"}})
        self.assertEqual(visitor.get("/api/work/W-01").status_code, 200)
        visitor.post("/api/session/logout")
        self.assertEqual(visitor.get("/api/work/W-01").status_code, 401)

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
        reference = await AtsReference.objects.acreate(digest="d" * 64, markdown="| 9\\. Destino | Vuelco. | Mirar. |\n")
        await AtsVersion.objects.filter(work_id="W-01").aupdate(reference=reference)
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

    async def prepare_change(self):
        reference = await AtsReference.objects.acreate(digest="c" * 64, markdown=(
            "| 4\\. Enganche | Cortes. | Cable sin tensión. Usar puntos aptos. |\n"
            "| 9\\. Preparar destino | Vuelco. | Confirmar terreno. Delimitar. |\n\n"
            "# Criterios de detención\n\nSuspender por **viento**.\n"
        ))
        base = await AtsVersion.objects.aget(work_id="W-01", number=1)
        base.reference, base.steps = reference, [{"id": "paso-9", "description": "Revisado en D-01."}]
        await base.asave()
        return await Verification.objects.acreate(version=base, step_id="paso-9", site="D-01", question="¿Firme?")

    def change(self, step="paso-9", quote="Confirmar terreno.", **extra):
        return {"step": step, "after": f"Queda por verificar {step}.", "check": "¿Está bien?", "quote": quote, **extra}

    async def report(self, message, changes, site=None, reason="Cambió algo.", sources=()):
        block = json.dumps({"site": site, "reason": reason, "changes": changes, "sources": sources})
        ask = AsyncMock(return_value=f"¿Lo actualizo? <propuesta>{block}</propuesta>")
        with patch("hse.urls.chat", SimpleNamespace(ask=ask)):
            return await self.async_client.post("/api/chat", {"message": message}, content_type="application/json")

    async def send(self, path, **payload):
        client = self.responsible_client if path == "decisions" else self.async_client
        return await client.post(f"/api/work/W-01/{path}", payload, content_type="application/json")

    async def test_both_users_share_the_chat_with_distinct_permissions(self):
        await self.prepare_change()
        report = await self.report("Cambia a D-02", [self.change()], "D-02")
        proposal = report.json()["proposal"]
        with patch("hse.urls.chat", SimpleNamespace(ask=AsyncMock(return_value="El ATS está en revisión 1."))) as agent:
            response = await self.responsible_client.post(
                "/api/chat", {"message": "¿Qué revisión tiene el ATS?"}, content_type="application/json",
            )
            self.assertEqual(response.status_code, 200)
            agent.ask.assert_awaited_once()
            self.assertEqual(agent.ask.call_args.args[1], "W-01")
            self.assertIn("Escribe responsable (Responsable)", agent.ask.call_args.args[0])
            agent.ask.return_value = '<propuesta>{"changes":[]}</propuesta>'
            response = await self.responsible_client.post(
                "/api/chat", {"message": "Cambió el equipo"}, content_type="application/json",
            )
            self.assertIn("Operación en campo", response.json()["text"])

        path = "/api/work/W-01"
        field_decision = await self.async_client.post(
            f"{path}/decisions", {"proposal_id": proposal["id"], "decision": "accepted"},
            content_type="application/json",
        )
        self.assertEqual(field_decision.status_code, 403)
        self.assertEqual((await self.send("decisions", proposal_id=proposal["id"], decision="accepted")).status_code, 200)
        work = (await self.responsible_client.get(path)).json()
        self.assertIsNone(work["operation"])
        check_id = work["verifications"][0]["id"]
        verification_path = f"verifications/{check_id}"
        result = {"state": "verified", "evidence": "Revisado.", "checked_by": "Nombre ajeno"}
        self.assertEqual((await self.responsible_client.post(
            f"{path}/{verification_path}", result, content_type="application/json",
        )).status_code, 403)
        self.assertEqual((await self.send(verification_path, **result)).status_code, 409)
        left = (await self.async_client.get(path)).json()
        right = (await self.responsible_client.get(path)).json()
        self.assertEqual(left, right)
        self.assertEqual([(item["author"], item["role"]) for item in left["chat"]],
                         [("campo", "campo"), ("responsable", "responsable"), ("responsable", "responsable")])
        self.assertEqual(left["chat"][1]["reply"]["text"], "El ATS está en revisión 1.")
        decision = left["chat"][0]["reply"]["proposal"]
        self.assertEqual((decision["result_version"], decision["decided_by"]), (2, "responsable"))
        self.assertEqual((await Observation.objects.aget()).origin, "campo")

    async def test_operation_requires_sequential_checks_and_closes_in_the_chat(self):
        await self.prepare_change()
        path = "/api/work/W-01"
        start = {"work": "W-01", "message": "Arrancamos ahora con la descarga."}
        response = await self.responsible_client.post(
            "/api/chat", {**start, "action": "start_operation"}, content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        with patch("hse.urls.chat", SimpleNamespace(ask=AsyncMock(return_value="<operacion>iniciar</operacion>"))):
            response = await self.async_client.post("/api/chat", start, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        operation_id = response.json()["operation_started"]
        work = (await self.responsible_client.get(path)).json()
        operation = work["operation"]
        self.assertEqual(operation["id"], operation_id)
        first, last = operation["checks"]
        self.assertEqual([first["step_id"], last["step_id"]], ["paso-4", "paso-9"])
        self.assertEqual((first["state"], last["state"]), ("pending", "pending"))

        await self.async_client.post("/api/chat", {**start, "action": "start_operation"}, content_type="application/json")
        self.assertEqual(await Operation.objects.acount(), 1)
        comments = f"operations/{operation_id}/comments"
        self.assertEqual((await self.send(comments, comments="Anticipado")).status_code, 409)
        self.assertEqual((await self.send(f"verifications/{last['id']}", state="verified")).status_code, 409)
        result = {"state": "verified", "evidence": "Revisado.", "checked_by": "Nombre ajeno"}
        self.assertEqual((await self.responsible_client.post(
            f"{path}/verifications/{first['id']}", result, content_type="application/json",
        )).status_code, 403)
        self.assertEqual((await self.send(f"verifications/{first['id']}", **result)).status_code, 200)
        for _ in range(2):
            self.assertEqual((await self.send(f"verifications/{last['id']}", state="verified")).status_code, 200)

        work = (await self.responsible_client.get(path)).json()
        self.assertEqual(work["operation"]["phase"], "comments")
        self.assertEqual(work["operation"]["checks"][0]["checked_by"], "campo")
        requests = [turn for turn in work["chat"] if turn["reply"].get("operation_closing") == operation_id]
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["message"], "")
        self.assertIn("observaciones o comentarios", requests[0]["reply"]["text"])
        self.assertEqual((await self.responsible_client.post(
            f"{path}/{comments}", {"comments": "Ajeno"}, content_type="application/json",
        )).status_code, 403)
        for _ in range(2):
            self.assertEqual((await self.send(comments, comments="Se registró polvo en el acceso.")).status_code, 200)
        saved = (await self.async_client.get(path)).json()
        self.assertEqual(saved["operation"]["phase"], "closed")
        self.assertEqual(saved["chat"][-1]["message"], "Se registró polvo en el acceso.")
        self.assertEqual((await Operation.objects.aget(pk=operation_id)).closed_by, "campo")

    async def test_changes_are_checked_against_the_ats_and_the_message(self):
        await self.prepare_change()
        for changes, site, message in (
            ([self.change("paso-7")], None, "Cambió el malacate"),
            ([self.change(quote="Frase inventada.")], None, "Cambió el malacate"),
            ([self.change(), self.change()], None, "Cambió el malacate"),
            ([], None, "Cambió el malacate"),
            ([self.change(after="")], None, "Cambió el malacate"),
            ([self.change()], "D-99", "Nos movieron a D-02"),
            ([self.change()], "D-02", "Nos movieron al punto 20"),
            ([self.change()], "D-02", "Cambió la oficina 2"),
            ([self.change()], "Playa norte", "Nos movieron a la playa sur"),
        ):
            self.assertEqual((await self.report(message, changes, site)).status_code, 422, (changes, site, message))
        for site, place in (
            ("D-02", "D-02"), ("D-02", "D02"), ("D-02", "d 02"), ("D-02", "punto 2"), ("Playa norte", "la playa norte"),
        ):
            response = await self.report(f"Nos movieron a {place}", [self.change()], site)
            self.assertEqual(response.status_code, 200, place)
            self.assertEqual(response.json()["proposal"]["site"], site)
        self.assertEqual(response.json()["ats_target"], "paso-9")

    async def test_a_change_can_touch_a_section(self):
        await self.prepare_change()
        response = (await self.report("Hay viento", [self.change("criterios-de-detencion", "Suspender por viento.")])).json()
        self.assertEqual(response["text"], "Cambia 1 parte del ATS. ¿La actualizo así?")
        self.assertEqual(response["proposal"]["changes"][0]["title"], "Criterios de detención")

    async def test_proposal_persists_the_cited_procedure_revision(self):
        await self.prepare_change()
        evidence = {"code": "TP-P01-S3", "title": "Terreno y apoyos", "revision": "0.1", "text": "Revalidar tras lluvia."}
        source = await SourceFragment.objects.acreate(**evidence, lens_ref="transpile/procedimientos/01-terreno-apoyos")
        await source.works.aadd("W-01")
        invalid = await self.report("Cambió a D-02", [self.change()], "D-02", sources=["TP-P01-S3@0.2"])
        self.assertEqual(invalid.status_code, 422)
        valid = await self.report("Cambió a D-02", [self.change()], "D-02", sources=["TP-P01-S3@0.1"])
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()["sources"], [evidence])
        self.assertEqual((await ChangeProposal.objects.aget()).cited_evidence, [evidence])

    async def test_explicit_lens_question_uses_retrieved_sections_even_without_agent_citations(self):
        refs = {
            "TP-P01-S3": ("01-terreno", ["terreno", "apoyos", "destino", "lluvia"]),
            "TP-P11-S3": ("11-apoyo", ["apoyo-final"]),
            "TP-P17-S3": ("17-clima", ["lluvia", "viento"]),
        }
        documents, entries = {}, {}
        for code, (name, tags) in refs.items():
            path = f"transpile/procedimientos/{name}"
            location = f"{path}#{code.lower()}"
            documents[path] = SimpleNamespace(metadata={"id": code.removesuffix("-S3"), "tags": json.dumps(tags), "revision": "0.1"})
            entries[code] = SimpleNamespace(entry=SimpleNamespace(document=path, title=f"{code} — Prueba", location=location))
            source = await SourceFragment.objects.acreate(
                code=code, title=f"{code} — Prueba", revision="0.1", lens_ref=location, text="Copia inicial",
            )
            await source.works.aadd("W-01")
        lens = SimpleNamespace(
            documents=documents,
            locate=lambda query, **kwargs: [entries[query]],
            read=lambda location: f"Fragmento recuperado de {location}",
        )
        ask = AsyncMock(return_value="Volvé a verificar las condiciones del suelo y los apoyos.")
        with patch("hse.knowledge.Lens.open", return_value=lens), patch("hse.urls.chat", SimpleNamespace(ask=ask)):
            response = await self.async_client.post(
                "/api/chat", {"message": "¿Qué verificar en el terreno y los apoyos del destino después de la lluvia? Consultá la KB con Lens."},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        reply = response.json()
        self.assertEqual([source["code"] for source in reply["sources"]], ["TP-P01-S3", "TP-P17-S3"])
        self.assertIn("Fragmentos recuperados con Lens", ask.call_args.args[0])
        self.assertTrue(all(source["text"].startswith("Fragmento recuperado") for source in reply["sources"]))

    async def test_rainfall_source_and_follow_up_review(self):
        await self.prepare_change()
        result = {"site": None, "reason": "Lluvia reciente.", "changes": [self.change()]}
        replies = iter((f"[{RAIN_SOURCE}]", f"<propuesta>{json.dumps(result)}</propuesta>"))

        async def ask(prompt, code):
            with self.assertRaises(ValueError):
                await weather.lluvia_ayer("W-02")
            self.assertEqual(await weather.lluvia_ayer(code), {
                "trabajo": "W-01", "ubicacion": "D-01", "fecha": "2026-12-08",
                "precipitacion_mm": 18, "simulado": True, "fuente": RAIN_SOURCE,
            })
            return next(replies)

        with patch("hse.urls.chat", SimpleNamespace(ask=ask)), patch("hse.weather.timezone.localdate", return_value=date(2026, 12, 9)):
            weather_reply = await self.responsible_client.post(
                "/api/chat", {"message": "¿Novedades del clima?"}, content_type="application/json",
            )
            self.assertEqual(weather_reply.status_code, 200)
            report = weather_reply.json()
            self.assertIn("18 mm de lluvia en D-01 (dato simulado)", report["text"])
            self.assertIsNone(report["proposal"])
            self.assertEqual(report["sources"][0]["revision"], "2026-12-08")
            review = await self.async_client.post(
                "/api/chat", {"message": "Revisemos el ATS por esa lluvia."}, content_type="application/json",
            )
            self.assertEqual(review.status_code, 200)
        proposal = review.json()["proposal"]
        self.assertEqual(proposal["changes"][0]["step"], "paso-9")
        self.assertEqual((await ChangeProposal.objects.aget()).cited_evidence, report["sources"])
        self.assertEqual(await AtsVersion.objects.acount(), 1)
        decision = await self.send("decisions", proposal_id=proposal["id"], decision="accepted")
        self.assertEqual(decision.json()["version"], 2)
        saved = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual(saved["chat"][0]["reply"]["sources"], report["sources"])
        self.assertEqual((saved["site"], saved["state"]), ("D-01", "pending"))

    async def test_weather_citation_requires_a_lookup_in_this_turn(self):
        agent = SimpleNamespace(ask=AsyncMock(return_value=f"Se registraron 42 mm [{RAIN_SOURCE}]."))
        with patch("hse.urls.chat", agent):
            response = await self.async_client.post(
                "/api/chat", {"message": "¿Cuánto llovió?"}, content_type="application/json",
            )
        self.assertEqual(response.status_code, 422)

    async def test_a_change_can_touch_several_steps_and_is_decided_once(self):
        await self.prepare_change()
        changes = [self.change("paso-4", "Usar puntos aptos."), self.change(quote="Delimitar. Frase inventada."), self.change("criterios-de-detencion", "Inventada.")]
        proposals = [(await self.report("Cambió el malacate", changes)).json()["proposal"] for _ in range(3)]
        first, second, stale = proposals
        self.assertEqual([item["quote"] for item in second["changes"]], ["Usar puntos aptos.", "Delimitar."])
        self.assertEqual([item["before"] for item in second["changes"]], ["", "Revisado en D-01."])
        reloaded = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual(reloaded["pending_proposals"], proposals[::-1])
        for _ in range(2):
            self.assertEqual((await self.send("decisions", proposal_id=first["id"], decision="rejected")).status_code, 200)
        self.assertEqual(await AtsVersion.objects.acount(), 1)
        for edits in ({"paso-1": "Otro paso"}, {"paso-4": " "}, "texto"):
            response = await self.send("decisions", proposal_id=second["id"], decision="edited", after=edits)
            self.assertEqual(response.status_code, 400)
        for _ in range(2):
            response = await self.send(
                "decisions", proposal_id=second["id"], decision="edited", after={"paso-4": "Mirar el malacate."},
            )
            self.assertEqual(response.json(), {"decision": "edited", "version": 2})
        self.assertEqual((await self.send("decisions", proposal_id=second["id"], decision="rejected")).status_code, 409)
        self.assertEqual((await self.send("decisions", proposal_id=stale["id"], decision="accepted")).status_code, 409)
        result = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual(result["version"]["steps"], [
            {"id": "paso-4", "description": "Mirar el malacate."},
            {"id": "paso-9", "description": "Queda por verificar paso-9."},
        ])
        self.assertEqual([check["step_id"] for check in result["verifications"]], ["paso-4", "paso-9"])
        self.assertEqual((result["site"], result["state"], result["pending_proposals"]), ("D-01", "pending", []))

    async def test_results_belong_to_the_place_where_they_were_checked(self):
        check = await self.prepare_change()
        path, result = f"verifications/{check.pk}", {"state": "verified", "evidence": "Firme."}
        self.assertEqual((await self.send(path, **{**result, "state": "pendiente"})).status_code, 400)
        self.assertEqual((await self.send(path, **{**result, "state": "failed", "evidence": " "})).status_code, 400)
        self.assertEqual((await self.send(path, **result)).status_code, 409)
        await self.async_client.post("/api/chat", {
            "message": "Iniciamos la operación.", "action": "start_operation",
        }, content_type="application/json")
        first, last = (await self.async_client.get("/api/work/W-01")).json()["operation"]["checks"]
        self.assertEqual((await self.send(f"verifications/{first['id']}", **result)).status_code, 200)
        path = f"verifications/{last['id']}"
        for _ in range(2):
            self.assertEqual((await self.send(path, **result)).status_code, 200)
        self.assertEqual((await self.send(path, **{**result, "state": "failed"})).status_code, 409)
        # Un cambio de equipo conserva lo revisado en el mismo lugar.
        equipment = (await self.report("Cambió el malacate", [self.change("paso-4", "Cable sin tensión.")])).json()["proposal"]
        await self.send("decisions", proposal_id=equipment["id"], decision="accepted")
        states = {item["step_id"]: item["state"] for item in (await self.async_client.get("/api/work/W-01")).json()["verifications"]}
        self.assertEqual(states, {"paso-9": "verified", "paso-4": "pending"})
        # Un cambio de lugar no, aunque la propuesta no nombre ese paso.
        moved = (await self.report("Vamos a D-02", [self.change("paso-4", "Cable sin tensión.")], "D-02")).json()["proposal"]
        self.assertEqual(moved["previous_site"], "D-01")
        await self.send("decisions", proposal_id=moved["id"], decision="accepted")
        current = (await self.async_client.get("/api/work/W-01")).json()
        self.assertEqual({(item["site"], item["state"], item["checked_by"]) for item in current["verifications"]}, {("D-02", "pending", "")})
        self.assertEqual((await self.send(path, **{**result, "state": "failed"})).status_code, 409)
        history = (await self.async_client.get("/api/work/W-01?revision=1")).json()
        self.assertEqual((history["site"], history["state"]), ("D-01", "verified"))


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


class SpokenSiteTests(SimpleTestCase):
    def test_dictated_sites_count_as_mentioned(self):
        from .urls import mentioned_sites

        self.assertEqual(mentioned_sites("cambiaron la zona de descarga a de seis"), {"D-06"})
        self.assertEqual(mentioned_sites("nos movieron a D-02"), {"D-02"})
        self.assertEqual(mentioned_sites("al punto dos"), {"D-02"})
        self.assertEqual(mentioned_sites("a de 6"), {"D-06"})
        self.assertEqual(mentioned_sites("llovió anoche"), set())


@patch("hse.voice.KEY_FILE", Path("/nonexistent/elevenlabs.key"))
class VoiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_accounts()
        cls.field = get_user_model().objects.get(username=AtsRole.FIELD)

    def setUp(self):
        self.client.force_login(self.field)
        self.async_client.force_login(self.field)

    def test_status_depends_on_key(self):
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": ""}):
            self.assertEqual(self.client.get("/api/voice").json(), {"enabled": False})
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": "clave"}):
            self.assertEqual(self.client.get("/api/voice").json(), {"enabled": True})

    def test_requires_login(self):
        self.assertEqual(Client().get("/api/voice").status_code, 401)

    async def test_transcribes_audio_with_key_kept_on_server(self):
        response = SimpleNamespace(status_code=200, json=lambda: {"text": " Nos movieron la descarga a D-02. "})
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": "clave"}), \
                patch("httpx.AsyncClient.post", new=AsyncMock(return_value=response)) as sent:
            result = await self.async_client.post(
                "/api/voice/transcribe", data=b"x" * 2000, content_type="audio/webm",
            )
        self.assertEqual(result.json(), {"text": "Nos movieron la descarga a D-02."})
        self.assertEqual(sent.call_args.kwargs["headers"], {"xi-api-key": "clave"})
        self.assertEqual(sent.call_args.kwargs["data"]["language_code"], "spa")

    async def test_rejects_without_key_or_wrong_format(self):
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": ""}):
            result = await self.async_client.post("/api/voice/transcribe", data=b"x", content_type="audio/webm")
        self.assertEqual(result.status_code, 503)
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": "clave"}):
            result = await self.async_client.post("/api/voice/transcribe", data=b"x", content_type="text/plain")
        self.assertEqual(result.status_code, 400)

    async def test_speaks_reply_without_marks(self):
        response = SimpleNamespace(status_code=200, content=b"mp3")
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": "clave"}), \
                patch("httpx.AsyncClient.post", new=AsyncMock(return_value=response)) as sent:
            result = await self.async_client.post(
                "/api/voice/speak", data={"text": "**Paso 9** [ATS:paso-9]: revisá «el terreno»."},
                content_type="application/json",
            )
        self.assertEqual((result.status_code, result["Content-Type"], result.content), (200, "audio/mpeg", b"mp3"))
        self.assertEqual(sent.call_args.kwargs["json"]["text"], "Paso 9: revisá el terreno.")
