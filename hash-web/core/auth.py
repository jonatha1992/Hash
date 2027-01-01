from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST


LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_TIMEOUT = 900
LOGIN_FAILURE_MESSAGE = "Demasiados intentos fallidos. Espera 15 minutos antes de volver a intentar."


def _login_key(request, username):
    # REMOTE_ADDR puede ser el proxy detrás de nginx/Cloudflare; no confiar en cabeceras sin configuración verificada.
    address = request.META.get("REMOTE_ADDR", "desconocida")
    return f"login-fail:{username.strip().lower()}:{address}"


class RateLimitedAuthenticationMixin:
    def clean(self):
        username = self.data.get("username", "")
        key = _login_key(self.request, username)
        if cache.get(key, 0) >= LOGIN_FAILURE_LIMIT:
            self._login_blocked = True
            raise ValidationError(LOGIN_FAILURE_MESSAGE)
        try:
            cleaned_data = super().clean()
        except ValidationError:
            failures = cache.get(key, 0) + 1
            cache.set(key, failures, LOGIN_FAILURE_TIMEOUT)
            if failures >= LOGIN_FAILURE_LIMIT:
                self._login_blocked = True
                raise ValidationError(LOGIN_FAILURE_MESSAGE)
            raise
        cache.delete(key)
        return cleaned_data


class RateLimitedAuthenticationForm(RateLimitedAuthenticationMixin, AuthenticationForm):
    pass


class RateLimitedAdminAuthenticationForm(RateLimitedAuthenticationMixin, AdminAuthenticationForm):
    pass


class RateLimitedLoginView(LoginView):
    authentication_form = RateLimitedAuthenticationForm
    template_name = "rest_framework/login.html"

    def form_invalid(self, form):
        response = super().form_invalid(form)
        if getattr(form, "_login_blocked", False):
            response.status_code = 429
        return response


@method_decorator(never_cache, name="dispatch")
class RateLimitedAdminLoginView(LoginView):
    authentication_form = RateLimitedAdminAuthenticationForm
    template_name = "admin/login.html"

    def form_invalid(self, form):
        response = super().form_invalid(form)
        if getattr(form, "_login_blocked", False):
            response.status_code = 429
        return response


@require_POST
def logout_view(request):
    logout(request)
    return HttpResponseRedirect(reverse("rest_framework:login"))


def admin_login(request, site, extra_context=None):
    if request.method == "GET" and request.user.is_authenticated and request.user.is_staff:
        return HttpResponseRedirect(reverse("admin:index", current_app=site.name))
    request.current_app = site.name
    next_url = request.POST.get("next") or request.GET.get("next")
    if not next_url or not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
        next_url = reverse("admin:index", current_app=site.name)
    context = {
        **site.each_context(request),
        "title": "Iniciar sesión",
        "app_path": request.get_full_path(),
        "username": request.user.get_username(),
        "next": next_url,
    }
    context.update(extra_context or {})
    return RateLimitedAdminLoginView.as_view(extra_context=context)(request)
