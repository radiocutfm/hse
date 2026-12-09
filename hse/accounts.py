import json
from functools import wraps

from asgiref.sync import iscoroutinefunction, sync_to_async
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.models import Group
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .models import AtsRole


def seed_accounts():
    users = get_user_model().objects
    for role in AtsRole:
        group, _ = Group.objects.get_or_create(name=role)
        user, created = users.get_or_create(username=role)
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
            user.groups.add(group)


def account(user):
    if user.is_authenticated:
        roles = list(user.groups.filter(name__in=AtsRole.values).values_list("name", flat=True))
        if len(roles) == 1:
            return {"username": user.get_username(), "role": roles[0]}


def ats_access(required_role=None):
    def decorate(view):
        def authorize(request):
            if not request.user.is_authenticated:
                return JsonResponse({"error": "Iniciá sesión para abrir el ATS."}, status=401)
            request.ats_account = account(request.user)
            if request.ats_account is None or (
                required_role and request.ats_account["role"] != required_role
            ):
                return JsonResponse({"error": "Tu rol no tiene permiso para esta acción."}, status=403)

        if iscoroutinefunction(view):
            @wraps(view)
            async def checked(request, *args, **kwargs):
                error = await sync_to_async(authorize)(request)
                return error if error is not None else await view(request, *args, **kwargs)
        else:
            @wraps(view)
            def checked(request, *args, **kwargs):
                error = authorize(request)
                return error if error is not None else view(request, *args, **kwargs)
        return checked
    return decorate


@never_cache
@require_http_methods(["GET", "POST"])
def session(request):
    if request.method == "GET":
        return JsonResponse({"user": account(request.user)})
    try:
        data = json.loads(request.body)
        username, password = data["username"], data["password"]
        if not isinstance(username, str) or not isinstance(password, str):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({"error": "Ingresá tu usuario y contraseña."}, status=400)
    user = authenticate(request, username=username, password=password)
    identity = account(user) if user is not None else None
    if identity is None:
        return JsonResponse({"error": "El usuario o la contraseña no son válidos para el ATS."}, status=401)
    login(request, user)
    return JsonResponse({"user": identity})


@require_POST
def end_session(request):
    logout(request)
    return JsonResponse({"user": None})
