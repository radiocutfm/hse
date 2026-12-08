from django.contrib import admin

from .models import AtsVersion, ChangeProposal, Observation, Review, SourceFragment, Verification, Work

admin.site.register([Work, SourceFragment, AtsVersion, Observation, Review, ChangeProposal, Verification])
