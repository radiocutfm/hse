import re
from datetime import timedelta
from hashlib import sha256

from django.db import transaction
from django.utils import timezone
from sphinx_lens import Lens

from .accounts import seed_accounts
from .models import AtsReference, AtsVersion, SourceFragment, Verification, Work
from .settings import ROOT

WORK_CODE = "W-01"
ATS_REFERENCE_PATH = ROOT / "knowledge" / "ats-pileta-general.md"
TRAILERS_REFERENCE_PATH = ROOT / "knowledge" / "ats-traileres.md"
FRAGMENTS = {
    "F-DESTINO": ("Preparación del destino", "pileta#preparacion-del-destino"),
    "F-PREVIAS": ("Datos para el borrador", "pileta#datos-para-el-borrador"),
    "F-CLIMA": ("Contexto meteorológico", "pileta#contexto-meteorologico"),
}
transpile_code = re.compile(r"TP-(?:COM|P\d{2})-S\d+|(?:AR|INT)-[A-Z0-9-]+")


def seed_sources(lens, work):
    fragments = {code: (title, ref, "DEMO-1") for code, (title, ref) in FRAGMENTS.items()}
    for entry in lens.entries:
        if entry.kind != "section" or not entry.document.startswith("transpile/"):
            continue
        code = entry.title.partition(" — ")[0]
        if transpile_code.fullmatch(code):
            revision = lens.documents[entry.document].metadata["revision"]
            fragments[code] = (entry.title, entry.location, revision)
    obsolete = work.sources.filter(lens_ref__startswith="transpile/").exclude(code__in=fragments)
    work.sources.remove(*obsolete)
    for code, (title, ref, revision) in fragments.items():
        text = lens.read(ref)
        if code not in text:
            raise ValueError(f"El fragmento {ref} no contiene el identificador {code}")
        fragment, _ = SourceFragment.objects.update_or_create(
            code=code, defaults={"title": title, "lens_ref": ref, "revision": revision, "text": text},
        )
        fragment.works.add(work)


def attach_reference(work, path):
    current = work.versions.order_by("-number").first()
    if current.reference_id is None and path.is_file() and (markdown := path.read_text(encoding="utf-8")).strip():
        current.reference, _ = AtsReference.objects.get_or_create(
            digest=sha256(markdown.encode("utf-8")).hexdigest(), defaults={"markdown": markdown},
        )
        current.save(update_fields=["reference"])


@transaction.atomic
def seed(index, reference_path=ATS_REFERENCE_PATH, trailers_path=TRAILERS_REFERENCE_PATH):
    seed_accounts()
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
    seed_sources(lens, work)
    version, created = AtsVersion.objects.get_or_create(
        work=work,
        number=1,
        defaults={
            "recorded_by": "Escenario de demostración",
            "steps": [{"id": "paso-9", "description": "Terreno y apoyos revisados en D-01."}],
        },
    )
    if created:
        Verification.objects.create(
            version=version, step_id="paso-9", site=work.site,
            question="¿El terreno y los apoyos están firmes?",
            state=Verification.State.VERIFIED, checked_by="Supervisor del turno anterior",
            checked_at=timezone.now() - timedelta(days=1), evidence="Dato de demostración.",
        )
    attach_reference(work, reference_path)

    # El segundo trabajo existe solo si está su documento.
    if trailers_path.is_file():
        trailers, _ = Work.objects.get_or_create(code="W-02", defaults={
            "task": "Carga, descarga y transporte de tráileres", "site": "",
            "scope": "Maniobra con camión, malacate y semirremolque con rolos.",
        })
        AtsVersion.objects.get_or_create(
            work=trailers, number=1, defaults={"recorded_by": "Escenario de demostración"},
        )
        attach_reference(trailers, trailers_path)
