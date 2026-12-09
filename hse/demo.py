from datetime import timedelta
from hashlib import sha256

from django.db import transaction
from django.utils import timezone
from sphinx_lens import Lens

from .models import AtsReference, AtsVersion, Observation, SourceFragment, Verification, Work
from .settings import ROOT

WORK_CODE = "W-01"
ATS_REFERENCE_PATH = ROOT / "knowledge" / "ats-pileta-general.md"
TRAILERS_REFERENCE_PATH = ROOT / "knowledge" / "ats-traileres.md"
FRAGMENTS = {
    "F-DESTINO": ("Preparación del destino", "pileta#preparacion-del-destino"),
    "F-PREVIAS": ("Datos para el borrador", "pileta#datos-para-el-borrador"),
    "F-CLIMA": ("Contexto meteorológico", "pileta#contexto-meteorologico"),
}


def attach_reference(work, path):
    current = work.versions.order_by("-number").first()
    if current.reference_id is None and path.is_file() and (markdown := path.read_text(encoding="utf-8")).strip():
        current.reference, _ = AtsReference.objects.get_or_create(
            digest=sha256(markdown.encode("utf-8")).hexdigest(), defaults={"markdown": markdown},
        )
        current.save(update_fields=["reference"])


@transaction.atomic
def seed(index, reference_path=ATS_REFERENCE_PATH, trailers_path=TRAILERS_REFERENCE_PATH):
    lens = Lens.open(index)
    work, _ = Work.objects.get_or_create(
        code=WORK_CODE,
        defaults={
            "task": "Traslado de una pileta de lodo vacía",
            "site": "D-01",
            "scope": "Caso simulado de carga, transporte y descarga con malacate.",
            "context": {"volumen": "70 m³", "tara": None, "equipo": None},
        },
    )
    for code, (title, ref) in FRAGMENTS.items():
        text = lens.read(ref)
        if code not in text:
            raise ValueError(f"El fragmento {ref} no contiene el identificador {code}")
        fragment, _ = SourceFragment.objects.update_or_create(
            code=code, defaults={"title": title, "lens_ref": ref, "revision": "DEMO-1", "text": text},
        )
        fragment.works.add(work)
    version, created = AtsVersion.objects.get_or_create(
        work=work,
        number=1,
        defaults={
            "recorded_by": "Escenario de demostración",
            "steps": [
                {"id": "carga", "title": "Preparar carga", "description": "Identificar equipo y datos pendientes."},
                {"id": "traslado", "title": "Traslado", "description": "Registrar el destino y el equipo asignado."},
                {"id": "destino", "title": "Preparar destino", "site": "D-01", "description": "Terreno y apoyos revisados en D-01."},
            ],
        },
    )
    if created:
        Verification.objects.create(
            version=version, step_id="destino", site=work.site,
            question="¿La cuadrilla verificó terreno y apoyos en este sitio?",
            state=Verification.State.VERIFIED, checked_by="Supervisor del turno anterior",
            checked_at=timezone.now() - timedelta(days=1), evidence="Dato de demostración.",
        )
        Observation.objects.create(
            work=work, kind=Observation.Kind.SIMULATED, site=work.site,
            description="Pronóstico simulado. Lluvia durante la noche.",
            origin="Escenario de demostración", observed_at=timezone.now(),
        )

    attach_reference(work, reference_path)

    # Segundo trabajo, de consulta. Existe solo si está su documento.
    if trailers_path.is_file():
        trailers, _ = Work.objects.get_or_create(code="W-02", defaults={
            "task": "Carga, descarga y transporte de tráileres", "site": "",
            "scope": "Consulta del análisis de riesgo de la maniobra con malacate.",
        })
        AtsVersion.objects.get_or_create(
            work=trailers, number=1, defaults={"recorded_by": "Escenario de demostración"},
        )
        attach_reference(trailers, trailers_path)
