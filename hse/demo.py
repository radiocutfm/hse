from django.db import transaction
from django.utils import timezone
from sphinx_lens import Lens

from .models import AtsVersion, Observation, SourceFragment, Verification, Work

WORK_CODE = "W-01"
FRAGMENTS = {
    "F-DESTINO": ("Preparación del destino", "pileta#preparacion-del-destino"),
    "F-PREVIAS": ("Datos para el borrador", "pileta#datos-para-el-borrador"),
    "F-CLIMA": ("Contexto meteorológico", "pileta#contexto-meteorologico"),
}


@transaction.atomic
def seed(index):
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
                {"id": "destino", "title": "Preparar destino", "description": "Queda por verificar terreno y apoyos en D-01."},
            ],
        },
    )
    if created:
        Verification.objects.create(
            version=version, step_id="destino", site=work.site,
            question="¿La cuadrilla verificó terreno y apoyos en este sitio?",
        )
        Observation.objects.create(
            work=work, kind=Observation.Kind.SIMULATED, site=work.site,
            description="Pronóstico simulado. Lluvia durante la noche.",
            origin="Escenario de demostración", observed_at=timezone.now(),
        )
