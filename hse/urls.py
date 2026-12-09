import json
import logging
import re
from mimetypes import guess_type

from asgiref.sync import sync_to_async
from django.contrib import admin
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .agent import ChatBusy
from .demo import WORK_CODE
from .models import AtsVersion, ChangeProposal, Observation, Review, Verification, Work
from .settings import ROOT

logger = logging.getLogger(__name__)
chat = None
source_fields = ("code", "title", "revision", "text")
verification_fields = ("id", "step_id", "site", "question", "state", "checked_by", "checked_at", "evidence")
source_pattern = re.compile(r"\[(F-[A-Z0-9-]+)\]")
mentioned_site_pattern = re.compile(r"\b(?:d[ \t]*-?[ \t]*|punto[ \t]+)([0-9]{1,2})\b", re.IGNORECASE)
ats_target_pattern = re.compile(r"\[ATS:([a-z0-9-]+)\]")
quote_pattern = re.compile(r"<cita>(.*?)</cita>", re.DOTALL)
ats_targets = {
    "condiciones-previas": "Condiciones previas",
    "secuencia-de-carga": "Secuencia de carga",
    "transporte-y-descarga": "Transporte y descarga",
    "paso-9": "9. Preparar destino",
    "criterios-de-detencion": "Criterios de detención",
    "datos-tecnicos-y-recursos": "Datos técnicos y recursos",
    "emergencias": "Emergencias",
    "participantes-y-validacion": "Participantes y validación",
}
ats_step_pattern = re.compile(r"^\|\s*(\d+)\\?\.\s*([^|\n]+?)\s*\|([^|\n]*)\|([^|\n]*)\|", re.MULTILINE)



def asset(name):
    file = ROOT / "web" / "dist" / name
    if not file.is_file():
        raise Http404("Ejecutá npm run build en web/ para preparar la aplicación.")
    return HttpResponse(file.read_bytes(), content_type=guess_type(name)[0])


@ensure_csrf_cookie
@require_GET
def index(request):
    response = asset("index.html")
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'"
    )
    return response


def destination_step(version):
    return next((step for step in version.steps if step["id"] == "destino"), {}) if version else {}


def ats_steps(version):
    """Pasos del ATS guardado: número, título, riesgos y controles."""
    if not version or not version.reference_id:
        return {}
    return {
        f"paso-{number}": (f"{number}. {title}", risks.strip(), controls.strip())
        for number, title, risks, controls in ats_step_pattern.findall(version.reference.markdown)
    }


def ats_sections(version):
    """Secciones y pasos a los que puede apuntar una respuesta."""
    if not version or not version.reference_id:
        return ats_targets
    markdown = version.reference.markdown
    title = re.search(r"\A---\n.*?^title: (.*?)$", markdown, re.MULTILINE | re.DOTALL)
    headings = [heading.strip() for heading in re.findall(r"^# (.+)$", markdown, re.MULTILINE)]
    return {
        slugify(heading): heading for heading in headings if not title or heading != title[1].strip()
    } | {target: step[0] for target, step in ats_steps(version).items()}


def ats_quote(version):
    """Cita textual del paso 9: sus controles hasta la frase que menciona el terreno."""
    controls = ats_steps(version).get("paso-9", ("", "", ""))[2]
    if re.search(r"[*_`\\\[\]]", controls):
        return None
    sentences = re.split(r"(?<=\.)\s+", controls)
    last = next((index for index, sentence in enumerate(sentences) if "terreno" in sentence.casefold()), None)
    return None if last is None else " ".join(sentences[:last + 1])


def plain_text(markdown):
    return " ".join(re.sub(r"[\\*|]", " ", markdown).split())


def ats_prompt(version):
    """ATS guardado, sin el relleno de las tablas."""
    if not version or not version.reference_id:
        return "No disponible."
    markdown = re.sub(r"\A---\n.*?\n---\n", "", version.reference.markdown, count=1, flags=re.DOTALL)
    markdown = re.sub(r"(?:\\?_){3,}", "(sin completar)", markdown)
    return re.sub(r"-{4,}", "---", re.sub(r"[ \t]{2,}", " ", markdown)).strip()


def quoted_excerpt(version, target, quotes):
    """Frases que el agente citó y están textuales en la sección. Si ninguna coincide, la sección entera."""
    excerpt = ats_excerpt(version, target)
    if not excerpt:
        return None
    text = plain_text(excerpt["markdown"])
    found = [quote for quote in (plain_text(item).strip("«»\" ") for item in quotes) if quote and quote in text]
    return {**excerpt, "markdown": "\n\n".join(found)} if found else excerpt


def ats_excerpt(version, target):
    """Texto literal de una sección o un paso del ATS guardado."""
    if step := ats_steps(version).get(target):
        return {"title": step[0], "markdown": "\n\n".join(filter(None, step[1:]))}
    title = ats_sections(version).get(target)
    if not title or not version or not version.reference_id:
        return None
    section = re.search(
        rf"^# {re.escape(title)}[ \t]*\n(.*?)(?=^# |\Z)",
        version.reference.markdown, re.MULTILINE | re.DOTALL,
    )
    return {"title": title, "markdown": section[1].strip()} if section and section[1].strip() else None


def proposal_detail(proposal, version, step, site):
    sources = proposal.cited_evidence
    if sources is None:
        sources = [{field: getattr(source, field) for field in source_fields} for source in proposal.sources.all()]
    return {
        "id": proposal.pk, "version": version.number, "title": step["title"],
        "site": site, "before": proposal.before, "after": proposal.after,
        "reason": proposal.reason,
        "previous_site": step.get("site") or version.verifications.filter(
            step_id=step["id"],
        ).values_list("site", flat=True).first(),
        "ats_quote": ats_quote(version),
        "sources": sources,
    }


def reference_detail(version):
    if not version or not version.reference_id:
        return None
    markdown = re.sub(r"\A---\n.*?\n---\n", "", version.reference.markdown, count=1, flags=re.DOTALL)
    return {"markdown": markdown, "targets": ats_sections(version)}


def selected_revision(request, code):
    versions = AtsVersion.objects.filter(work_id=code).select_related("reference")
    number = request.GET.get("revision")
    if number is None:
        return versions.order_by("-number").first()
    if not re.fullmatch(r"[1-9][0-9]{0,8}", number):
        raise Http404
    return get_object_or_404(versions, number=int(number))


@never_cache
@require_GET
def work_list(request):
    works = []
    for work in Work.objects.order_by("code"):
        version = work.versions.order_by("-number").first()
        check = version and version.verifications.filter(step_id="destino").first()
        works.append({
            "code": work.code, "task": work.task, "scope": work.scope,
            "site": check.site if check else work.site,
            "revision": version.number if version else None,
            "state": check.state if check else None,
        })
    return JsonResponse({"works": works})


@never_cache
@require_GET
def work_detail(request, code):
    work = get_object_or_404(Work, pk=code)
    version = selected_revision(request, code)
    checks = list(version.verifications.values(*verification_fields)) if version else []
    step = destination_step(version)
    pending = ChangeProposal.objects.filter(
        review__base=version, review__observation__isnull=False,
        step_id="destino", decision=ChangeProposal.Decision.PENDING,
    ).select_related("review__observation").prefetch_related("sources").order_by("-pk") if step and "revision" not in request.GET else []
    site = step.get("site") or next((check["site"] for check in checks if check["step_id"] == "destino"), None)
    return JsonResponse({
        "ats_reference": reference_detail(version),
        "pending_proposals": [
            proposal_detail(proposal, version, step, proposal.review.observation.site)
            for proposal in pending
        ],
        "code": work.code,
        "task": work.task,
        "site": site if "revision" in request.GET else site or work.site,
        "scope": work.scope,
        "context": work.context,
        "version": (
            {"number": version.number, "steps": version.steps} if version else None
        ),
        "verifications": checks,
        "observations": list(work.observations.values("kind", "description", "site", "observed_at")),
        "sources": list(work.sources.order_by("code").values(*source_fields)),
    })


@sync_to_async
@transaction.atomic
def save_proposal(work, version, step, data, message, evidence):
    observation = Observation.objects.create(
        work=work, kind=Observation.Kind.REPORTED, site=data["site"],
        description=message, origin="Chat de la cuadrilla", observed_at=timezone.now(),
    )
    review = Review.objects.create(base=version, observation=observation, agent="ACP")
    proposal = ChangeProposal.objects.create(
        review=review, step_id=step["id"], before=step["description"],
        after=data["after"].strip(), reason=data["reason"].strip(), cited_evidence=evidence,
    )
    proposal.sources.set(data["source_ids"])
    return proposal_detail(proposal, version, step, observation.site)


@require_POST
def decide(request, code):
    try:
        payload = json.loads(request.body)
        proposal_id = payload["proposal_id"]
        decision = payload["decision"]
        if type(proposal_id) is not int or decision not in ("accepted", "edited", "rejected"):
            raise ValueError
        after = payload["after"] if decision == "edited" else None
        if decision == "edited" and (not isinstance(after, str) or not 1 <= len(after.strip()) <= 2000):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "La decisión o el texto editado no son válidos."}, status=400)

    with transaction.atomic():
        # Acquire SQLite's writer lock before reading the current revision.
        if not Work.objects.filter(pk=code).update(site=F("site")):
            raise Http404
        proposal = get_object_or_404(
            ChangeProposal.objects.select_related("review__base", "review__observation"),
            pk=proposal_id, review__base__work_id=code,
        )
        base = proposal.review.base
        if proposal.decision != ChangeProposal.Decision.PENDING:
            if proposal.decision == decision and (
                after is None or any(
                    step["id"] == proposal.step_id and step["description"] == after.strip()
                    for step in proposal.result.steps
                )
            ):
                return JsonResponse({"decision": decision, "version": proposal.result.number if proposal.result else None})
            return JsonResponse({"error": "La propuesta ya tiene una decisión."}, status=409)
        if AtsVersion.objects.filter(work_id=code, number__gt=base.number).exists():
            return JsonResponse({"error": "El ATS cambió. Pedí una nueva revisión."}, status=409)
        if decision != "rejected":
            site = proposal.review.observation.site
            steps = [
                {**step, "site": site, "description": after.strip() if after is not None else proposal.after}
                if step["id"] == proposal.step_id else step
                for step in base.steps
            ]
            proposal.result = AtsVersion.objects.create(
                work_id=code, number=base.number + 1, previous=base, reference_id=base.reference_id,
                steps=steps, recorded_by="Supervisor de la demo",
            )
            for verification in base.verifications.exclude(step_id=proposal.step_id):
                verification.pk = None
                verification.version = proposal.result
                verification.save()
            Verification.objects.create(
                version=proposal.result, step_id=proposal.step_id, site=site,
                question="¿La cuadrilla verificó terreno y apoyos en este sitio?",
            )
            Work.objects.filter(pk=code).update(site=site)
        proposal.decision = decision
        proposal.decided_by = "Supervisor de la demo"
        proposal.decided_at = timezone.now()
        proposal.save(update_fields=["decision", "decided_by", "decided_at", "result"])
    return JsonResponse({"decision": decision, "version": proposal.result.number if proposal.result else None})


@require_POST
def record_verification(request, code, pk):
    try:
        payload = json.loads(request.body)
        state, author, note = payload["state"], payload["checked_by"], payload.get("evidence", "")
        if state not in (Verification.State.VERIFIED, Verification.State.FAILED):
            raise ValueError
        if not isinstance(author, str) or not 1 <= len(author.strip()) <= 120:
            raise ValueError
        if not isinstance(note, str) or len(note.strip()) > 2000:
            raise ValueError
        if state == Verification.State.FAILED and not note.strip():
            return JsonResponse({"error": "Contá qué encontraron para registrar un desvío."}, status=400)
    except (AttributeError, KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá un resultado, quién lo registró y una nota de hasta 2000 caracteres."}, status=400)

    with transaction.atomic():
        # Serialize result entry with changes to the current revision.
        if not Work.objects.filter(pk=code).update(site=F("site")):
            raise Http404
        check = get_object_or_404(
            Verification.objects.select_related("version"), pk=pk, version__work_id=code,
        )
        result = (state, author.strip(), note.strip())
        if check.state != Verification.State.PENDING:
            if (check.state, check.checked_by, check.evidence) == result:
                return JsonResponse({"state": check.state})
            return JsonResponse({"error": "Esta verificación ya tiene un resultado."}, status=409)
        if AtsVersion.objects.filter(work_id=code, number__gt=check.version.number).exists():
            return JsonResponse({"error": "El ATS cambió. Registrá el resultado en la revisión actual."}, status=409)
        check.state, check.checked_by, check.evidence = result
        check.checked_at = timezone.now()
        check.save(update_fields=["state", "checked_by", "checked_at", "evidence"])
    return JsonResponse({"state": check.state})


@never_cache
@require_GET
def ats_reference(request):
    reference = reference_detail(selected_revision(request, WORK_CODE))
    if reference is None:
        raise Http404("El ATS de referencia no está disponible para esa revisión.")
    return JsonResponse(reference)


@require_POST
async def conversation(request):
    try:
        payload = json.loads(request.body)
        message = payload["message"]
        if not isinstance(message, str) or not (1 <= len(message.strip()) <= 4000):
            raise ValueError
        work_code = payload.get("work", WORK_CODE)
        if not isinstance(work_code, str):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá un mensaje de 1 a 4000 caracteres."}, status=400)
    if chat is None:
        return JsonResponse({"error": "Iniciá el servidor con un agente ACP desde la CLI."}, status=503)
    work = await Work.objects.filter(pk=work_code).afirst()
    if work is None:
        return JsonResponse({"error": "Ese trabajo no está cargado."}, status=503)
    version = await work.versions.select_related("reference").order_by("-number").afirst()
    steps = json.dumps(version.steps if version else [], ensure_ascii=False)
    sections = ats_sections(version)
    step = destination_step(version)
    current_site = step.get("site", work.site)
    references = [source async for source in work.sources.values(*source_fields, "lens_ref")]
    catalog = "\n".join(f"{ref['code']}: {ref['lens_ref']}" for ref in references)
    change_rules = (
        "Solo si el mensaje de este turno confirma un cambio a un destino D-XX distinto "
        "del actual, agregá al final un único bloque <propuesta> con JSON y cerralo con </propuesta>. "
        "Normalizá D02, d 02 y punto 2 a D-02. "
        "Si informan que cambió la descarga sin decir a qué punto, preguntá a qué punto. "
        "Si la respuesta siguiente indica el nuevo punto, usá ese dato para la propuesta. "
        'Campos: {"site":"D-XX","after":"texto propuesto del paso Preparar destino",'
        '"reason":"motivo","source_ids":["F-DESTINO"]}. '
        "Dejá pendiente la comprobación en el nuevo destino. "
        "Con una propuesta, respondé solo «Cambia un paso del ATS: Preparar destino. ¿Lo actualizo así?». "
        "Escribí after como «Queda por verificar terreno y apoyos en D-XX.» y reason como «Cambió la descarga.», "
        "salvo que la cuadrilla haya dado otro detalle que corresponda incluir. "
    ) if step else (
        "Este trabajo es solo de consulta: si informan un cambio, aclará en una frase que desde acá no se puede guardar, sin ofrecer registrarlo. "
    )
    prompt = (
        f"Asistís con el ATS simulado {work.code}. Respondé en español, con brevedad. "
        "Cuando uses una referencia de hse-kb, citá su ID como [F-DESTINO]. "
        "Si falta información, pedí una aclaración. Las verificaciones las realiza la cuadrilla. "
        "Mantené como pendiente lo que todavía requiera verificación. "
        f"{change_rules}"
        "Para consultas y cambios administrativos omití el bloque de propuesta. "
        "Ante cualquier pregunta sobre el trabajo, empezá siempre con una frase propia, directa y breve, que la conteste "
        "(por ejemplo «No, no se puede entrar.») solo con lo que dice el ATS de abajo, "
        "sin consultar hse-kb y sin sumar indicaciones propias. Si el ATS no lo dice o el dato está sin completar, aclaralo. "
        "Agregá una sola marca [ATS:id] de la sección o el paso más específico y después una o más frases completas "
        "de esa parte, copiadas textuales, cada una en <cita>…</cita>. La app muestra las citas debajo: no las repitas. "
        "Al pedir una aclaración o responder sobre un cambio informado, omití la marca y las citas. "
        f"Secciones y pasos (id: título): {json.dumps(sections, ensure_ascii=False)}. "
        f"Trabajo: {work.task}. Sitio del borrador: {current_site or 'sin definir'}. Pasos: {steps}.\n"
        f"Referencias de este trabajo:\n{catalog}\n\nATS:\n{ats_prompt(version)}\n\nMensaje de la cuadrilla:\n{message.strip()}"
    )
    try:
        text = await chat.ask(prompt, work.code)
    except ChatBusy:
        return JsonResponse({"error": "Ya hay una consulta en curso."}, status=409)
    except TimeoutError:
        return JsonResponse({"error": "Se agotó el tiempo de respuesta del agente."}, status=504)
    except Exception:
        logger.exception("Falló el turno ACP")
        return JsonResponse({"error": "El agente ACP no pudo completar el turno."}, status=502)
    text, marker, raw_proposal = text.partition("<propuesta>")
    target = next((value for value in ats_target_pattern.findall(text) if value in sections), None)
    quotes = quote_pattern.findall(text)
    text = quote_pattern.sub("", ats_target_pattern.sub("", text))
    cited = set(source_pattern.findall(text))
    allowed = {source["code"]: source for source in references}
    proposal = None
    if cited - allowed.keys():
        return JsonResponse({"error": "La respuesta citó una fuente ajena al caso. Volvé a consultar."}, status=422)
    if marker:
        try:
            raw, closing, trailing = raw_proposal.partition("</propuesta>")
            if not closing or trailing.strip():
                raise ValueError
            data = json.loads(raw)
            site, after, reason, source_ids = (data[key] for key in ("site", "after", "reason", "source_ids"))
            mentioned_sites = {f"D-{int(number):02d}" for number in mentioned_site_pattern.findall(message)}
            if (
                not step
                or not isinstance(site, str) or not re.fullmatch(r"D-[0-9]{2}", site)
                or site == current_site or site not in mentioned_sites
                or not all(isinstance(value, str) and 1 <= len(value.strip()) <= 2000 for value in (after, reason))
                or not isinstance(source_ids, list) or not all(isinstance(code, str) and code in allowed for code in source_ids)
                or "F-DESTINO" not in source_ids
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return JsonResponse({"error": "El agente devolvió una propuesta inválida. Volvé a consultar."}, status=422)
        evidence = [{field: allowed[code][field] for field in source_fields} for code in dict.fromkeys(source_ids)]
        proposal = await save_proposal(work, version, step, data, message.strip(), evidence)
        cited.update(source_ids)
    sources = [{field: ref[field] for field in source_fields} for ref in references if ref["code"] in cited]
    # La interfaz muestra las fuentes por su nombre.
    text = re.sub(r"[ \t]*" + source_pattern.pattern, "", text)
    return JsonResponse({
        "text": text.strip() or "Esto dice el ATS:", "sources": sources, "proposal": proposal,
        "ats_target": "paso-9" if proposal else target,
        "ats_excerpt": None if proposal else quoted_excerpt(version, target, quotes),
    })


urlpatterns = [
    path("", index),
    path("app.js", lambda request: asset("app.js")),
    path("app.css", lambda request: asset("app.css")),
    path("admin/", admin.site.urls),
    path("api/works", work_list),
    path("api/work/<slug:code>", work_detail),
    path("api/chat", conversation),
    path("api/work/W-01/ats-reference", ats_reference),
    path("api/work/<slug:code>/decisions", decide),
    path("api/work/<slug:code>/verifications/<int:pk>", record_verification),
]
