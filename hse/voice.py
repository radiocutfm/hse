"""Dictado: el navegador graba, el servidor transcribe con ElevenLabs y devuelve el texto."""

import json
import logging
import os
import re

import httpx
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .accounts import ats_access
from .settings import LOCAL

log = logging.getLogger(__name__)

STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_64"
MAX_SPOKEN_CHARS = 900
MAX_AUDIO_BYTES = 2_000_000  # unos 2 minutos de Opus; el navegador corta antes.
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"}


KEY_FILE = LOCAL / "elevenlabs.key"


def api_key():
    """La clave sale del entorno o de .local/elevenlabs.key, que git ignora."""
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key and KEY_FILE.is_file():
        key = KEY_FILE.read_text().strip()
    return key


def reason(response):
    """Motivo corto que da ElevenLabs, para mostrarlo sin adivinar."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        return "respuesta inválida"
    if isinstance(detail, dict):
        detail = detail.get("message") or detail.get("status")
    elif isinstance(detail, list) and detail:
        detail = detail[0].get("msg") if isinstance(detail[0], dict) else detail[0]
    return str(detail or "sin detalle")[:160]


@require_GET
@ats_access()
def voice_status(request):
    return JsonResponse({"enabled": bool(api_key())})


@require_POST
@ats_access()
async def transcribe(request):
    key = api_key()
    if not key:
        return JsonResponse({"error": "El dictado no está configurado."}, status=503)
    content_type = request.content_type.split(";")[0].strip()
    if content_type not in AUDIO_TYPES:
        return JsonResponse({"error": "El formato de audio no es válido."}, status=400)
    size = int(request.headers.get("Content-Length") or 0)
    if not 0 < size <= MAX_AUDIO_BYTES:
        return JsonResponse({"error": "La grabación está vacía o es demasiado larga."}, status=400)
    audio = request.body
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                STT_URL,
                headers={"xi-api-key": key},
                data={
                    "model_id": os.environ.get("ELEVENLABS_STT_MODEL", "scribe_v2"),
                    "language_code": "spa",
                    "tag_audio_events": "false",
                },
                files={"file": (f"dictado.{AUDIO_TYPES[content_type]}", audio, content_type)},
            )
    except httpx.HTTPError as error:
        log.warning("No se pudo transcribir: %s", type(error).__name__)
        return JsonResponse({"error": "No se pudo conectar con el servicio de dictado."}, status=502)
    if response.status_code != 200:
        log.warning("ElevenLabs respondió %s: %s", response.status_code, response.text[:300])
        return JsonResponse({"error": f"ElevenLabs no pudo transcribir ({response.status_code}: {reason(response)})."}, status=502)
    text = str(response.json().get("text", "")).strip()
    if not text:
        return JsonResponse({"error": "No se entendió el audio. Probá de nuevo."}, status=422)
    return JsonResponse({"text": text[:4000]})


def speakable(text):
    """Texto de la respuesta sin marcas: lo que se lee en voz alta."""
    text = re.sub(r"\[ATS:[^\]]*\]|https?://\S+", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`#>|«»]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.:;?!])", r"\1", text)
    if len(text) > MAX_SPOKEN_CHARS:
        text = text[:MAX_SPOKEN_CHARS].rsplit(". ", 1)[0] + "."
    return text


@require_POST
@ats_access()
async def speak(request):
    key = api_key()
    if not key:
        return JsonResponse({"error": "La voz no está configurada."}, status=503)
    try:
        text = speakable(json.loads(request.body)["text"])
        if not text:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "No hay texto para leer."}, status=400)
    voice = os.environ.get("ELEVENLABS_VOICE_ID", "5v6YSGBv8Rbr7ufiFR1t")
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                TTS_URL.format(voice=voice),
                headers={"xi-api-key": key},
                json={
                    "text": text,
                    "model_id": os.environ.get("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5"),
                    "language_code": "es",
                },
            )
    except httpx.HTTPError as error:
        log.warning("No se pudo generar la voz: %s", type(error).__name__)
        return JsonResponse({"error": "No se pudo conectar con el servicio de voz."}, status=502)
    if response.status_code != 200:
        log.warning("ElevenLabs respondió %s: %s", response.status_code, response.text[:300])
        return JsonResponse({"error": f"ElevenLabs no pudo leer la respuesta ({response.status_code}: {reason(response)})."}, status=502)
    return HttpResponse(response.content, content_type="audio/mpeg")
