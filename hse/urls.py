import asyncio
import json
import logging
import re
from mimetypes import guess_type

from asgiref.sync import sync_to_async
from django.contrib import admin
from django.db import transaction
from django.db.models import F, Prefetch
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .accounts import ats_access, end_session, session
from .agent import ChatBusy
from .voice import speak, transcribe, voice_status
from .demo import WORK_CODE
from .knowledge import kb_request, lookup_transpile
from .models import AtsRole, AtsVersion, ChangeProposal, ChatTurn, Observation, Operation, Review, Verification, Work
from .settings import ROOT
from .weather import RAIN_SOURCE, WeatherSource

logger = logging.getLogger(__name__)
chat = None
weather = WeatherSource()
turn_lock = asyncio.Lock()
source_fields = ("code", "title", "revision", "text")
verification_fields = ("id", "step_id", "site", "question", "state", "checked_by", "checked_at", "evidence")
source_pattern = re.compile(r"\[((?:F|TP|AR|INT)-[A-Z0-9-]+(?:@\d+(?:\.\d+)*)?)\]")
mentioned_site_pattern = re.compile(r"\b(?:d[ \t]*-?[ \t]*|de[ \t]+|punto[ \t]+)([0-9]{1,2})\b", re.IGNORECASE)
# El dictado escribe «de seis» o «D dos» en vez de «D-06»: se aceptan los números en palabras.
spoken_numbers = {
    "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
}
spoken_site_pattern = re.compile(
    r"\b(?:d|de|dé|punto)[ \t]*-?[ \t]*(?:cero[ \t]+)?(" + "|".join(spoken_numbers) + r")\b", re.IGNORECASE,
)


def mentioned_sites(message):
    """Lugares D-XX que el mensaje nombra, con cifras o, si vino del dictado, en palabras."""
    sites = {f"D-{int(number):02d}" for number in mentioned_site_pattern.findall(message)}
    sites |= {f"D-{spoken_numbers[word.casefold()]:02d}" for word in spoken_site_pattern.findall(message)}
    return sites
ats_target_pattern = re.compile(r"\[ATS:([a-z0-9-]+)\]")
quote_pattern = re.compile(r"<cita>(.*?)</cita>", re.DOTALL)
MAX_CHANGES = 4
ats_step_pattern = re.compile(r"^\|\s*(\d+)\\?\.\s*([^|\n]+?)\s*\|([^|\n]*)\|([^|\n]*)\|", re.MULTILINE)



def asset(name):
    file = ROOT / "web" / "dist" / name
    if not file.is_file():
        raise Http404("Ejecutá npm run build en web/ para preparar la aplicación.")
    return HttpResponse(file.read_bytes(), content_type=guess_type(name)[0])


SLIDES = ROOT / "slides"
SLIDE_FILES = {"slides.js", "antes.png", "ahora.png"}


@require_GET
def slides(request, name="index.html"):
    """Presentación del pitch, servida tal cual desde slides/."""
    if name != "index.html" and name not in SLIDE_FILES:
        raise Http404("Ese archivo no es parte de la presentación.")
    response = HttpResponse((SLIDES / name).read_bytes(), content_type=guess_type(name)[0])
    if name == "index.html":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; img-src 'self'; object-src 'none'; frame-ancestors 'none'"
        )
    return response


@ensure_csrf_cookie
@require_GET
def index(request):
    response = asset("index.html")
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; font-src 'self' data:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'"
    )
    return response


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
        return {}
    markdown = version.reference.markdown
    title = re.search(r"\A---\n.*?^title: (.*?)$", markdown, re.MULTILINE | re.DOTALL)
    headings = [heading.strip() for heading in re.findall(r"^# (.+)$", markdown, re.MULTILINE)]
    return {
        slugify(heading): heading for heading in headings if not title or heading != title[1].strip()
    } | {target: step[0] for target, step in ats_steps(version).items()}


def plain_text(markdown):
    return " ".join(re.sub(r"[\\*]", "", markdown).replace("|", " ").split())


def ats_prompt(version):
    """ATS guardado, sin el relleno de las tablas."""
    if not version or not version.reference_id:
        return "No disponible."
    markdown = re.sub(r"\A---\n.*?\n---\n", "", version.reference.markdown, count=1, flags=re.DOTALL)
    markdown = re.sub(r"(?:\\?_){3,}", "(sin completar)", markdown)
    return re.sub(r"-{4,}", "---", re.sub(r"[ \t]{2,}", " ", markdown)).strip()


def literal_quote(quote, markdown):
    """La cita, si está textual en ese fragmento del ATS. Si junta frases salteadas, la primera que esté."""
    quote, text = plain_text(quote).strip("«»\" "), plain_text(markdown)
    return next((part for part in (quote, *re.split(r"(?<=\.)\s+", quote)) if part and part in text), "")


def quoted_excerpt(version, target, quotes):
    """Frases que el agente citó y están textuales en la sección. Si ninguna coincide, la sección entera."""
    excerpt = ats_excerpt(version, target)
    if not excerpt:
        return None
    found = list(filter(None, (literal_quote(quote, excerpt["markdown"]) for quote in quotes)))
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


def review_detail(review, work):
    """Una propuesta reúne todas las partes del ATS que toca un cambio informado."""
    titles = ats_sections(review.base)
    changes = list(review.proposals.order_by("pk"))
    return {
        "id": review.pk, "version": review.base.number, "reason": changes[0].reason,
        **decision_detail(changes[0]),
        "site": review.observation.site, "previous_site": work.site,
        "changes": [{
            "step": change.step_id, "title": titles.get(change.step_id, change.step_id),
            "before": change.before, "after": change.after, "quote": change.quote,
        } for change in changes],
    }


def decision_detail(change):
    return {"decision": change.decision, "decided_by": change.decided_by,
            "result_version": change.result.number if change.result_id else None}


def chat_history(work):
    proposals = ChangeProposal.objects.select_related("result").order_by("pk")
    turns = work.chat_turns.select_related("author", "review").prefetch_related(
        Prefetch("review__proposals", queryset=proposals),
    ).order_by("pk")
    history = []
    for turn in turns:
        reply = turn.reply
        if turn.review_id:
            change = next(iter(turn.review.proposals.all()))
            reply = {**reply, "proposal": {**reply["proposal"], **decision_detail(change)}}
        history.append({"id": turn.pk, "author": turn.author.get_username(), "role": turn.role,
                        "message": turn.message, "reply": reply})
    return history


def overall_state(states):
    """Un desvío o algo sin verificar define el estado del trabajo."""
    return next((state for state in ("failed", "pending", "verified") if state in states), None)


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


def latest_operation(version):
    return version.operations.order_by("-pk").first() if version else None


def operation_detail(operation, version):
    checks = list(operation.checks.order_by("pk").values(*verification_fields))
    titles = ats_sections(version)
    for check in checks:
        check["title"] = titles.get(check["step_id"], check["step_id"])
    phase = "checking" if any(check["state"] == Verification.State.PENDING for check in checks) else "comments"
    return {
        "id": operation.pk, "revision": version.number, "site": operation.site, "started_by": operation.started_by,
        "phase": "closed" if operation.closed_at else phase, "checks": checks,
    }


@never_cache
@require_GET
@ats_access()
def work_list(request):
    works = []
    for work in Work.objects.order_by("code"):
        version = work.versions.order_by("-number").first()
        operation = latest_operation(version)
        states = set(version.verifications.filter(operation=operation).values_list("state", flat=True)) if version else set()
        works.append({
            "code": work.code, "task": work.task, "scope": work.scope, "site": work.site,
            "revision": version.number if version else None,
            "state": overall_state(states),
        })
    return JsonResponse({"works": works})


@never_cache
@require_GET
@ats_access()
@transaction.atomic
def work_detail(request, code):
    work = get_object_or_404(Work, pk=code)
    version = selected_revision(request, code)
    checks = list(version.verifications.filter(operation__isnull=True).values(*verification_fields)) if version else []
    operation = latest_operation(version)
    execution = operation_detail(operation, version) if operation else None
    history = "revision" in request.GET
    pending = [] if history or not version else Review.objects.filter(
        base=version, observation__isnull=False, proposals__decision=ChangeProposal.Decision.PENDING,
    ).select_related("base__reference", "observation").distinct().order_by("-pk")
    checked_site = next((check["site"] for check in checks if check["site"]), None)
    return JsonResponse({
        "ats_reference": reference_detail(version),
        "chat": [] if history else chat_history(work),
        "operation": execution,
        "pending_proposals": [
            review_detail(review, work) for review in pending
        ],
        "code": work.code,
        "task": work.task,
        "site": (operation.site if operation else checked_site) if history else work.site,
        "state": overall_state({check["state"] for check in (execution["checks"] if execution else checks)}),
        "scope": work.scope,
        "context": work.context,
        "version": (
            {"number": version.number, "steps": version.steps} if version else None
        ),
        "verifications": checks,
        "observations": list(work.observations.values("kind", "description", "site", "observed_at")),
        "sources": list(work.sources.exclude(lens_ref__startswith="transpile/").order_by("code").values(*source_fields)),
    })


@sync_to_async
@transaction.atomic
def save_review(turn, work, version, data, reply):
    # La decisión sobre otra propuesta pudo avanzar el ATS durante la consulta ACP.
    Work.objects.filter(pk=work.pk).update(site=F("site"))
    if AtsVersion.objects.filter(work=work, number__gt=version.number).exists():
        return None
    observation = Observation.objects.create(
        work=work, kind=Observation.Kind.REPORTED, site=data["site"],
        description=turn.message, origin=turn.author.get_username(), observed_at=timezone.now(),
    )
    review = Review.objects.create(base=version, observation=observation, agent="ACP")
    notes = {note["id"]: note["description"] for note in version.steps}
    for change in data["changes"]:
        ChangeProposal.objects.create(
            review=review, step_id=change["step"], before=notes.get(change["step"], ""), after=change["after"],
            reason=data["reason"], quote=change["quote"], question=change["check"], cited_evidence=reply["sources"],
        )
    turn.review = review
    turn.reply = {**reply, "proposal": review_detail(review, work)}
    turn.save(update_fields=["review", "reply"])
    return turn.reply


@sync_to_async
@transaction.atomic
def start_operation(turn):
    Work.objects.filter(pk=turn.work_id).update(site=F("site"))
    version = AtsVersion.objects.filter(work_id=turn.work_id).select_related("reference", "work").order_by("-number").first()
    steps = ats_steps(version)
    if not steps:
        return {"error": "Cargá un ATS con pasos antes de iniciar la operación."}, 409
    if version.operations.filter(closed_at__isnull=True).exists():
        return {"text": "Ya hay una operación abierta. Podés seguir con sus verificaciones en el chat."}, 200

    operation = Operation.objects.create(version=version, site=version.work.site, started_by=turn.author.get_username())
    questions = dict(version.verifications.filter(operation__isnull=True).values_list("step_id", "question"))
    sections = [target for target in ats_sections(version) if target in questions and target not in steps]
    ordered_steps = sorted(steps, key=lambda step: int(step.removeprefix("paso-")))
    Verification.objects.bulk_create([
        Verification(
            version=version, operation=operation, step_id=step, site=operation.site,
            question=questions.get(step, "¿Se completó este paso conforme al ATS?"),
        )
        for step in (*sections, *ordered_steps)
    ])
    turn.reply = {
        "text": f"Registré el aviso de inicio con la revisión {version.number}. Completá las verificaciones en orden.",
        "operation_started": operation.pk,
    }
    turn.save(update_fields=["reply"])
    return turn.reply, 200


def parse_changes(raw, version, current_site, message):
    """Valida la propuesta del agente contra el ATS guardado y el mensaje de la cuadrilla."""
    def text(value, limit=600):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
            raise ValueError
        return value.strip()

    data = json.loads(raw)
    site = text(data["site"], 60) if data.get("site") else ""
    if site == current_site:
        site = ""
    mentioned = mentioned_sites(message)
    if site and site not in mentioned and (
        re.fullmatch(r"D-[0-9]+", site) or site.casefold() not in message.casefold()
    ):
        raise ValueError
    changes = []
    for item in data["changes"]:
        step = text(item["step"])
        excerpt = ats_excerpt(version, step)
        if not excerpt or step in {change["step"] for change in changes}:
            raise ValueError
        change = {"step": step, "after": text(item["after"]), "check": text(item["check"])}
        # Sin una frase del ATS que lo respalde, el cambio no se propone.
        if quote := literal_quote(text(item["quote"]), excerpt["markdown"]):
            changes.append({**change, "quote": quote})
    if not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError
    sources = data.get("sources", [])
    if not isinstance(sources, list) or len(sources) > 8 or any(not isinstance(code, str) for code in sources):
        raise ValueError
    return {"site": site, "reason": text(data["reason"]), "changes": changes, "sources": sources}


@require_POST
@ats_access(AtsRole.RESPONSIBLE)
def decide(request, code):
    try:
        payload = json.loads(request.body)
        proposal_id = payload["proposal_id"]
        decision = payload["decision"]
        if type(proposal_id) is not int or decision not in ("accepted", "edited", "rejected"):
            raise ValueError
        edits = payload["after"] if decision == "edited" else {}
        if decision == "edited" and (not isinstance(edits, dict) or not edits or not all(
            isinstance(value, str) and 1 <= len(value.strip()) <= 2000 for value in edits.values()
        )):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "La decisión o el texto editado no son válidos."}, status=400)

    with transaction.atomic():
        # Acquire SQLite's writer lock before reading the current revision.
        if not Work.objects.filter(pk=code).update(site=F("site")):
            raise Http404
        review = get_object_or_404(
            Review.objects.select_related("base", "observation"), pk=proposal_id, base__work_id=code,
        )
        work, base = Work.objects.get(pk=code), review.base
        changes = {change.step_id: change for change in review.proposals.order_by("pk")}
        if not changes or edits.keys() - changes.keys():
            return JsonResponse({"error": "La decisión o el texto editado no son válidos."}, status=400)
        texts = {step: edits.get(step, change.after).strip() for step, change in changes.items()}
        first = next(iter(changes.values()))
        if first.decision != ChangeProposal.Decision.PENDING:
            saved = {note["id"]: note["description"] for note in first.result.steps} if first.result else {}
            if first.decision == decision and (not first.result or all(saved[step] == texts[step] for step in texts)):
                return JsonResponse({"decision": decision, "version": first.result.number if first.result else None})
            return JsonResponse({"error": "La propuesta ya tiene una decisión."}, status=409)
        if AtsVersion.objects.filter(work_id=code, number__gt=base.number).exists():
            return JsonResponse({"error": "El ATS cambió. Pedí una nueva revisión."}, status=409)
        result = None
        if decision != "rejected":
            site = review.observation.site or work.site
            result = AtsVersion.objects.create(
                work_id=code, number=base.number + 1, previous=base, reference_id=base.reference_id,
                steps=[note for note in base.steps if note["id"] not in changes] + [
                    {"id": step, "description": text} for step, text in texts.items()
                ],
                recorded_by=request.ats_account["username"],
            )
            for check in base.verifications.filter(operation__isnull=True).exclude(step_id__in=changes):
                check.pk, check.version = None, result
                if check.site != site:
                    # Lo revisado en otro lugar se vuelve a revisar en el nuevo.
                    check.site, check.state = site, Verification.State.PENDING
                    check.checked_by, check.checked_at, check.evidence = "", None, ""
                check.save()
            for step, change in changes.items():
                Verification.objects.create(version=result, step_id=step, site=site, question=change.question)
            Work.objects.filter(pk=code).update(site=site)
        review.proposals.update(
            decision=decision, decided_by=request.ats_account["username"], decided_at=timezone.now(), result=result,
        )
    return JsonResponse({"decision": decision, "version": result.number if result else None})


@require_POST
@ats_access(AtsRole.FIELD)
def record_verification(request, code, pk):
    try:
        payload = json.loads(request.body)
        state, note = payload["state"], payload.get("evidence", "")
        if state not in (Verification.State.VERIFIED, Verification.State.FAILED):
            raise ValueError
        if not isinstance(note, str) or len(note.strip()) > 2000:
            raise ValueError
        if state == Verification.State.FAILED and not note.strip():
            return JsonResponse({"error": "Contá qué encontraron para registrar un desvío."}, status=400)
    except (AttributeError, KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá un resultado y una nota de hasta 2000 caracteres."}, status=400)

    with transaction.atomic():
        # Serialize result entry with changes to the current revision.
        if not Work.objects.filter(pk=code).update(site=F("site")):
            raise Http404
        check = get_object_or_404(
            Verification.objects.select_related("version", "operation"), pk=pk, version__work_id=code,
        )
        if check.operation is None:
            return JsonResponse({"error": "Avisá el inicio de la operación para registrar verificaciones."}, status=409)
        result = (state, request.ats_account["username"], note.strip())
        if check.state != Verification.State.PENDING:
            if (check.state, check.checked_by, check.evidence) == result:
                return JsonResponse({"state": check.state})
            return JsonResponse({"error": "Esta verificación ya tiene un resultado."}, status=409)
        if AtsVersion.objects.filter(work_id=code, number__gt=check.version.number).exists():
            return JsonResponse({"error": "El ATS cambió. Registrá el resultado en la revisión actual."}, status=409)
        pending = check.operation.checks.filter(state=Verification.State.PENDING)
        if check.operation.closed_at or pending.order_by("pk").first() != check:
            return JsonResponse({"error": "Completá primero el paso anterior de la operación."}, status=409)
        check.state, check.checked_by, check.evidence = result
        check.checked_at = timezone.now()
        saved = {"state": check.state, "checked_by": check.checked_by, "checked_at": check.checked_at, "evidence": check.evidence}
        check.save(update_fields=saved)
        check.version.verifications.filter(operation__isnull=True, step_id=check.step_id).update(**saved)
        if not pending.exists():
            ChatTurn.objects.create(
                work_id=code, author=request.user, role=AtsRole.FIELD, message="",
                reply={"text": "Ya se registraron todas las comprobaciones. ¿Qué observaciones o comentarios querés dejar sobre la operación?",
                       "operation_closing": check.operation_id},
            )
    return JsonResponse({"state": check.state})


@require_POST
@ats_access(AtsRole.FIELD)
@transaction.atomic
def close_operation(request, code, pk):
    try:
        comments = json.loads(request.body)["comments"]
        if not isinstance(comments, str) or len(comments.strip()) > 2000:
            raise ValueError
        comments = comments.strip()
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá observaciones de hasta 2000 caracteres."}, status=400)
    if not Work.objects.filter(pk=code).update(site=F("site")):
        raise Http404
    operation = get_object_or_404(Operation.objects.select_related("version"), pk=pk, version__work_id=code)
    author = request.ats_account["username"]
    if operation.closed_at:
        if (comments, author) == (operation.comments, operation.closed_by):
            return JsonResponse({"phase": "closed"})
        return JsonResponse({"error": "La operación ya está cerrada."}, status=409)
    if AtsVersion.objects.filter(work_id=code, number__gt=operation.version.number).exists():
        return JsonResponse({"error": "El ATS cambió. La operación pertenece a una revisión anterior."}, status=409)
    if operation.checks.filter(state=Verification.State.PENDING).exists():
        return JsonResponse({"error": "Completá todos los pasos para cerrar la operación."}, status=409)
    operation.comments, operation.closed_by, operation.closed_at = comments, author, timezone.now()
    operation.save(update_fields=["comments", "closed_by", "closed_at"])
    ChatTurn.objects.create(
        work_id=code, author=request.user, role=AtsRole.FIELD, message=comments or "Sin observaciones.",
        reply={"text": f"Registré el cierre de la operación de la revisión {operation.version.number}."},
    )
    return JsonResponse({"phase": "closed"})


@never_cache
@require_GET
@ats_access()
def ats_reference(request):
    reference = reference_detail(selected_revision(request, WORK_CODE))
    if reference is None:
        raise Http404("El ATS de referencia no está disponible para esa revisión.")
    return JsonResponse(reference)


@require_POST
@ats_access()
async def conversation(request):
    try:
        payload = json.loads(request.body)
        message = payload["message"]
        action = payload.get("action")
        if action not in (None, "start_operation"):
            raise ValueError
        if not isinstance(message, str) or not (1 <= len(message.strip()) <= 4000):
            raise ValueError
        work_code = payload.get("work", WORK_CODE)
        if not isinstance(work_code, str):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá un mensaje de 1 a 4000 caracteres."}, status=400)
    if action and request.ats_account["role"] != AtsRole.FIELD:
        return JsonResponse({"error": "El inicio lo registra Operación en campo."}, status=403)
    if not action and chat is None:
        return JsonResponse({"error": "Iniciá el servidor con un agente ACP desde la CLI."}, status=503)
    work = await Work.objects.filter(pk=work_code).afirst()
    if work is None:
        return JsonResponse({"error": "Ese trabajo no está cargado."}, status=503)
    turn = await ChatTurn.objects.acreate(
        work=work, author=request.user, role=request.ats_account["role"], message=message.strip(),
    )
    try:
        async with turn_lock:
            reply, status = await (start_operation(turn) if action else answer_turn(turn, work))
            if not reply.get("proposal"):
                await ChatTurn.objects.filter(pk=turn.pk, reply__isnull=True).aupdate(reply=reply)
    except asyncio.CancelledError:
        await ChatTurn.objects.filter(pk=turn.pk, reply__isnull=True).aupdate(reply={"error": "Se interrumpió este turno."})
        raise
    except Exception:
        logger.exception("No se pudo completar el turno de chat")
        reply, status = {"error": "No se pudo completar el turno."}, 500
        await ChatTurn.objects.filter(pk=turn.pk, reply__isnull=True).aupdate(reply=reply)
    return JsonResponse(reply, status=status)


async def answer_turn(turn, work):
    version = await work.versions.select_related("reference", "work").order_by("-number").afirst()
    if version:
        work = version.work
    notes = json.dumps(version.steps if version else [], ensure_ascii=False)
    sections = ats_sections(version)
    references = [source async for source in work.sources.values(*source_fields)]
    requested_kb = bool(kb_request.search(turn.message))
    has_transpile = any(source["code"].startswith("TP-") for source in references)
    if requested_kb and not has_transpile:
        return {"text": "La KB de Transpile está disponible en W-01, Traslado de una pileta de lodo vacía."}, 200
    retrieved = await sync_to_async(lookup_transpile)(turn.message, references) if requested_kb else []
    knowledge_instruction = "Usá solo lluvia_ayer cuando corresponda a la regla meteorológica."
    if has_transpile:
        knowledge_instruction = (
            "Para justificar o revisar una condición de descarga de la pileta, consultá hse-kb. "
            "Buscá con locate usando dos o tres términos, limit=1, kinds=[\"section\"] y "
            "under=[\"transpile/procedimientos\"]. Para un cambio de destino con lluvia, buscá "
            "\"terreno apoyos destino\" y \"lluvia suelo\". Usá entry.text de cada resultado. "
            "Llamá a read solo si el resultado necesita contexto adicional. "
            "Citá sección y revisión, como [TP-P01-S3@0.1] en una respuesta o TP-P01-S3@0.1 "
            "en la lista sources de la propuesta. Completá esos IDs con los fragmentos leídos, "
            "incluida la sección de clima si se reportó lluvia. Conservá quote como cita literal del ATS. "
            "Si preguntan por un fundamento normativo, buscá la ficha individual por ID dentro de transpile/referencias. "
            "El registro es orientativo. Distinguí el procedimiento sintético, la referencia técnica y el "
            "texto oficial. Dejá pendiente la aplicabilidad o vigencia que requiera verificación oficial. "
            "Usá lluvia_ayer para la consulta de la API meteorológica y las herramientas de hse-kb "
            "solo cuando corresponda buscar un fundamento."
        )
    if retrieved:
        excerpts = "\n\n".join(
            f"[{source['code']}@{source['revision']}]\n{source['text']}" for source in retrieved
        )
        knowledge_instruction = (
            "El usuario pidió consultar la KB. Lens ya recuperó los fragmentos de abajo. "
            "Respondé según las secciones y citá sus IDs con revisión. "
            "Cuando la lluvia sea el contexto de una pregunta de procedimiento, respondé sobre el procedimiento. "
            "Usá lluvia_ayer solo si además preguntan por el dato meteorológico. "
            "Si corresponde una propuesta, mantené la cita literal del ATS en quote.\n\n"
            f"Fragmentos recuperados con Lens:\n{excerpts}"
        )
    can_report = turn.role == AtsRole.FIELD
    role_instruction = (
        "La persona en campo puede informar cambios y completar un reporte anterior."
        if can_report else "El Responsable puede consultar el ATS. Si informa un cambio, pedí que lo reporte Operación en campo y no hagas una propuesta."
    )
    prompt = (
        f"Asistís a una cuadrilla con el ATS simulado {work.code}. Respondé en español, breve y sin deliberar de más. "
        f"Escribe {turn.author.get_username()} ({AtsRole(turn.role).label}). {role_instruction}\n"
        "Si Operación en campo avisa que ya empieza o que va a iniciar ahora la operación, "
        "respondé solo <operacion>iniciar</operacion>. Para una consulta, una planificación futura "
        "o un reporte de cambios, seguí el caso correspondiente. Registrar inicio abre la lista de comprobaciones.\n"
        "Si preguntan qué verificar después de la lluvia, consultá el procedimiento. "
        "Aplicá la regla meteorológica cuando pidan el dato del clima.\n"
        f"E) Si preguntan por novedades del clima o cuántos mm llovieron ayer, llamá a lluvia_ayer "
        f"de hse-clima con trabajo={work.code} y respondé solo [{RAIN_SOURCE}]. "
        "El sistema muestra la fecha y los mm de la fuente. Una consulta sola no genera una propuesta. "
        "Si Operación en campo pide revisar el ATS por la lluvia de la API, consultá también lluvia_ayer "
        "y usá el formato B con site:null cuando el lugar siga igual. "
        "Proponé volver a verificar solo las condiciones pertinentes según el ATS, sin dar por comprobado su estado. "
        "En la propuesta referite al dato de la fuente sin repetir una cantidad en mm.\n"
        "A) Operación en campo avisa un cambio sin el dato necesario, como a qué punto los movieron: hacé una sola pregunta corta.\n"
        "B) Operación en campo confirma un cambio de lugar, equipo, personas, carga, clima u otra condición del trabajo, en este mensaje o "
        "completando el anterior: respondé solo con el bloque <propuesta>JSON</propuesta>. "
        f"Incluí solo las partes del ATS que hay que volver a comprobar por ese cambio, de 1 a {MAX_CHANGES}, empezando por la más "
        "importante. Usá el id de un paso o, si corresponde a todo el trabajo, el de una sección. "
        "Si cambió la descarga, es una sola parte: el paso donde se prepara el destino o se posiciona el equipo. "
        'Forma: {"site":null,"reason":"Cambió el malacate.","sources":[],"changes":[{"step":"id","after":"Queda por verificar …",'
        '"check":"¿…?","quote":"…"}]}. site es el lugar nuevo, como D-02 (también si dicen D02 o punto 2), o null si no cambió. '
        "after es una oración sobre lo que cambió; si cambió la descarga, «Queda por verificar terreno y apoyos en D-02.». "
        "check es una pregunta corta que se responde mirando en el lugar, donde «sí» significa que está en condiciones. "
        "quote es una o dos frases seguidas de esa parte, copiadas sin modificar.\n"
        "C) Preguntan por el ATS vigente: contestá con una frase directa según el documento y sin indicaciones propias. "
        "Si no lo dice o está sin completar, aclaralo. Agregá una sola marca [ATS:id] de la "
        "parte más específica y una o más frases textuales de esa parte, cada una en <cita>…</cita>.\n"
        "D) Es administrativo o ajeno al trabajo: aclaralo en una frase, sin marca, citas ni propuesta.\n"
        "Nunca des por guardado un cambio. El Responsable decide y Operación en campo verifica. "
        f"{knowledge_instruction}\n\n"
        f"Partes del ATS (id: título): {json.dumps(sections, ensure_ascii=False)}\n"
        f"Trabajo: {work.task}. Lugar actual: {work.site or 'sin definir'}. Notas vigentes: {notes}\n\n"
        f"ATS:\n{ats_prompt(version)}\n\nMensaje de la cuadrilla:\n{turn.message}"
    )
    try:
        with weather.for_turn(work.code, work.site) as rainfall:
            text = await chat.ask(prompt, work.code)
    except ChatBusy:
        return {"error": "Ya hay una consulta en curso."}, 409
    except TimeoutError:
        return {"error": "Se agotó el tiempo de respuesta del agente."}, 504
    except Exception:
        logger.exception("Falló el turno ACP")
        return {"error": "El agente ACP no pudo completar el turno."}, 502
    if text.strip() == "<operacion>iniciar</operacion>":
        if not can_report:
            return {"text": "Operación en campo registra el aviso de inicio."}, 200
        return await start_operation(turn)
    text, marker, raw_proposal = text.partition("<propuesta>")
    target = next((value for value in ats_target_pattern.findall(text) if value in sections), None)
    quotes = quote_pattern.findall(text)
    text = quote_pattern.sub("", ats_target_pattern.sub("", text))
    cited = set(source_pattern.findall(text))
    allowed = {
        source["code"] if source["code"].startswith("F-") else f"{source['code']}@{source['revision']}": source
        for source in references
    }
    lens_sources = {f"{source['code']}@{source['revision']}": source for source in retrieved}
    allowed.update(lens_sources)
    cited.update(lens_sources)
    if rainfall.consulted:
        allowed[RAIN_SOURCE] = rainfall.source()
        cited.add(RAIN_SOURCE)
    if marker and not can_report:
        if not rainfall.consulted:
            return {"text": "Pedile a Operación en campo que reporte el cambio en este chat."}, 200
        marker = ""
    data = None
    if marker:
        try:
            raw, closing, trailing = raw_proposal.partition("</propuesta>")
            if version is None or not closing or trailing.strip():
                raise ValueError
            data = parse_changes(raw, version, work.site, turn.message)
            cited.update(data["sources"])
        except (AttributeError, KeyError, TypeError, ValueError):
            logger.warning("Propuesta inválida del agente: %s", raw_proposal)
            return {"error": "El agente devolvió una propuesta inválida. Volvé a consultar."}, 422
        count = len(data["changes"])
        text = "Cambia 1 parte del ATS. ¿La actualizo así?" if count == 1 else f"Cambian {count} partes del ATS. ¿Las actualizo así?"
    if cited - allowed.keys():
        return {"error": "La respuesta citó una fuente ajena al caso. Volvé a consultar."}, 422
    if requested_kb and not any(key.startswith(("TP-", "AR-", "INT-")) for key in cited):
        return {"text": "No encontré una sección de la KB para esa consulta. Indicá qué tarea o control querés buscar."}, 200
    sources = [source for code, source in allowed.items() if code in cited]
    # La interfaz muestra las fuentes por su nombre.
    text = re.sub(r"[ \t]*" + source_pattern.pattern, "", text)
    if rainfall.consulted:
        follow_up = text if data or requested_kb else "Operación en campo puede pedir una revisión del ATS por esta lluvia."
        text = f"{rainfall.summary}\n\n{follow_up}"
    reply = {
        "text": text.strip() or "Esto dice el ATS:", "sources": sources, "proposal": None,
        "ats_target": data["changes"][0]["step"] if data else target,
        "ats_excerpt": None if data else quoted_excerpt(version, target, quotes),
    }
    if data:
        reply = await save_review(turn, work, version, data, reply)
        if reply is None:
            return {"error": "El ATS cambió durante la consulta. Volvé a reportar el cambio."}, 409
    return reply, 200


urlpatterns = [
    path("", index),
    path("app.js", lambda request: asset("app.js")),
    path("app.css", lambda request: asset("app.css")),
    path("admin/", admin.site.urls),
    path("slides", slides),
    path("slides/", slides),
    path("slides/<str:name>", slides),
    path("api/session", session),
    path("api/session/logout", end_session),
    path("api/works", work_list),
    path("api/work/<slug:code>", work_detail),
    path("api/chat", conversation),
    path("api/voice", voice_status),
    path("api/voice/transcribe", transcribe),
    path("api/voice/speak", speak),
    path("api/work/W-01/ats-reference", ats_reference),
    path("api/work/<slug:code>/decisions", decide),
    path("api/work/<slug:code>/verifications/<int:pk>", record_verification),
    path("api/work/<slug:code>/operations/<int:pk>/comments", close_operation),
]
