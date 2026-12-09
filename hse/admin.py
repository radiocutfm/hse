from django.contrib import admin

from .models import AtsReference, AtsVersion, ChangeProposal, Observation, Review, SourceFragment, Verification, Work


@admin.register(AtsReference)
class AtsReferenceAdmin(admin.ModelAdmin):
    readonly_fields = ("digest", "markdown")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AtsVersion)
class AtsVersionAdmin(admin.ModelAdmin):
    list_display = ("work", "number", "reference", "created_at")
    readonly_fields = ("reference",)


@admin.register(ChangeProposal)
class ChangeProposalAdmin(admin.ModelAdmin):
    readonly_fields = ("cited_evidence",)


admin.site.register([Work, SourceFragment, Observation, Review, Verification])
