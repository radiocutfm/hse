import json
import logging
import re
from mimetypes import guess_type

from django.contrib import admin
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .agent import ChatBusy
from .demo import WORK_CODE
from .models import Work
from .settings import ROOT

logger = logging.getLogger(__name__)
chat = None
source_fields = ("code", "title", "revision", "text")
source_pattern = re.compile(r"\[(F-[A-Z0-9-]+)\]")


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
        "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'"
    )
    return response


@require_GET
def work_detail(request, code):
    work = get_object_or_404(Work, pk=code)
    version = work.versions.order_by("-number").first()
    return JsonResponse({
        "code": work.code,
        "task": work.task,
        "site": work.site,
        "scope": work.scope,
        "context": work.context,
        "version": (
            {"number": version.number, "steps": version.steps} if version else None
        ),
        "verifications": list(version.verifications.values(
            "step_id", "site", "question", "state",
        )) if version else [],
        "observations": list(work.observations.values("kind", "description", "site", "observed_at")),
        "sources": list(work.sources.order_by("code").values(*source_fields)),
    })


@require_POST
async def conversation(request):
    try:
        payload = json.loads(request.body)
        message = payload["message"]
        if not isinstance(message, str) or not (1 <= len(message.strip()) <= 4000):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá un mensaje de 1 a 4000 caracteres."}, status=400)
    if chat is None:
        return JsonResponse({"error": "Iniciá el servidor con un agente ACP desde la CLI."}, status=503)
    work = await Work.objects.filter(pk=WORK_CODE).afirst()
    if work is None:
        return JsonResponse({"error": "El caso de demostración todavía no está cargado."}, status=503)
    version = await work.versions.order_by("-number").afirst()
    steps = json.dumps(version.steps if version else [], ensure_ascii=False)
    references = [source async for source in work.sources.values(*source_fields, "lens_ref")]
    catalog = "\n".join(f"{ref['code']}: {ref['lens_ref']}" for ref in references)
    prompt = (
        "Asistís con el ATS simulado W-01. Respondé en español, con brevedad. "
        "Consultá hse-kb con locate y read cuando necesites fundamento, y citá sus IDs como [F-DESTINO]. "
        "Si falta información, pedí una aclaración. Las verificaciones las realiza la cuadrilla. "
        "Mantené como pendiente lo que todavía requiera verificación. "
        f"Trabajo: {work.task}. Sitio del borrador: {work.site}. Pasos: {steps}.\n"
        f"Referencias de este trabajo:\n{catalog}\n\nMensaje de la cuadrilla:\n{message.strip()}"
    )
    try:
        text = await chat.ask(prompt)
    except ChatBusy:
        return JsonResponse({"error": "Ya hay una consulta en curso."}, status=409)
    except TimeoutError:
        return JsonResponse({"error": "Se agotó el tiempo de respuesta del agente."}, status=504)
    except Exception:
        logger.exception("Falló el turno ACP")
        return JsonResponse({"error": "El agente ACP no pudo completar el turno."}, status=502)
    cited = set(source_pattern.findall(text))
    sources = [{field: ref[field] for field in source_fields} for ref in references if ref["code"] in cited]
    if cited - {source["code"] for source in sources}:
        return JsonResponse({"error": "La respuesta citó una fuente ajena al caso. Volvé a consultar."}, status=422)
    return JsonResponse({"text": text, "sources": sources})


urlpatterns = [
    path("", index),
    path("app.js", lambda request: asset("app.js")),
    path("app.css", lambda request: asset("app.css")),
    path("admin/", admin.site.urls),
    path("api/work/<slug:code>", work_detail),
    path("api/chat", conversation),
]
