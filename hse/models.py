from django.conf import settings
from django.db import models


class AtsRole(models.TextChoices):
    RESPONSIBLE = "responsable", "Responsable"
    FIELD = "campo", "Responsable de operación en campo"


class Work(models.Model):
    code = models.SlugField(primary_key=True)
    task = models.CharField(max_length=200)
    site = models.CharField(max_length=120)
    scope = models.TextField()
    context = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.code


class SourceFragment(models.Model):
    code = models.SlugField(primary_key=True)
    title = models.CharField(max_length=200)
    revision = models.CharField(max_length=50)
    lens_ref = models.CharField(max_length=240)
    text = models.TextField()
    works = models.ManyToManyField(Work, related_name="sources")


class AtsReference(models.Model):
    digest = models.CharField(max_length=64, unique=True, editable=False)
    markdown = models.TextField(editable=False)

    class Meta:
        verbose_name = "ATS de referencia"
        verbose_name_plural = "ATS completos"

    def __str__(self):
        return f"ATS · {self.digest[:12]}"


class AtsVersion(models.Model):
    work = models.ForeignKey(Work, related_name="versions", on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    reference = models.ForeignKey(AtsReference, null=True, on_delete=models.PROTECT, editable=False)
    steps = models.JSONField(default=list)
    recorded_by = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["work", "number"], name="unique_ats_version"),
        ]


class Observation(models.Model):
    class Kind(models.TextChoices):
        REPORTED = "reported", "Reportada"
        MEASURED = "measured", "Medición"
        FORECAST = "forecast", "Pronóstico"
        SIMULATED = "simulated", "Simulada"

    work = models.ForeignKey(Work, related_name="observations", on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=Kind)
    site = models.CharField(max_length=120)
    description = models.TextField()
    origin = models.CharField(max_length=160)
    observed_at = models.DateTimeField()


class Review(models.Model):
    base = models.ForeignKey(AtsVersion, on_delete=models.PROTECT)
    observation = models.ForeignKey(Observation, null=True, blank=True, on_delete=models.PROTECT)
    agent = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)


class ChatTurn(models.Model):
    work = models.ForeignKey(Work, related_name="chat_turns", on_delete=models.PROTECT)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=20, choices=AtsRole.choices)
    message = models.TextField()
    reply = models.JSONField(null=True)
    review = models.OneToOneField(Review, null=True, on_delete=models.PROTECT)


class ChangeProposal(models.Model):
    class Decision(models.TextChoices):
        PENDING = "pending", "Pendiente"
        ACCEPTED = "accepted", "Aceptada"
        EDITED = "edited", "Editada"
        REJECTED = "rejected", "Rechazada"

    review = models.ForeignKey(Review, related_name="proposals", on_delete=models.PROTECT)
    step_id = models.SlugField()
    before = models.TextField(blank=True)
    after = models.TextField()
    reason = models.TextField()
    # Frase textual del ATS que respalda el cambio y lo que hay que comprobar en campo.
    quote = models.TextField(blank=True)
    question = models.TextField(blank=True)
    sources = models.ManyToManyField(SourceFragment)
    cited_evidence = models.JSONField(null=True, editable=False, verbose_name="Evidencia citada")
    decision = models.CharField(max_length=10, choices=Decision, default=Decision.PENDING)
    decision_id = models.UUIDField(unique=True, null=True, blank=True)
    decided_by = models.CharField(max_length=120, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    result = models.ForeignKey(AtsVersion, null=True, blank=True, on_delete=models.PROTECT)


class Operation(models.Model):
    version = models.ForeignKey(AtsVersion, related_name="operations", on_delete=models.PROTECT)
    site = models.CharField(max_length=120)
    started_by = models.CharField(max_length=120)
    started_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True)
    closed_by = models.CharField(max_length=120, blank=True)
    comments = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["version"], condition=models.Q(closed_at__isnull=True), name="one_open_operation_per_ats",
            ),
        ]


class Verification(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Sin verificar"
        VERIFIED = "verified", "Sin desvíos"
        FAILED = "failed", "Con desvío"

    version = models.ForeignKey(AtsVersion, related_name="verifications", on_delete=models.PROTECT)
    operation = models.ForeignKey(Operation, related_name="checks", on_delete=models.PROTECT, null=True)
    step_id = models.SlugField()
    site = models.CharField(max_length=120)
    question = models.TextField()
    state = models.CharField(max_length=10, choices=State, default=State.PENDING)
    checked_by = models.CharField(max_length=120, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    evidence = models.TextField(blank=True)
