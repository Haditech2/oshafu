"""Core views: landing page, public verification, about and ledger audit."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views import View

from certificates.models import Certificate, CertificateStatus
from certificates.services import verify_code


def health(request):
    """Lightweight endpoint for local monitors and deployment health checks."""
    return JsonResponse({"status": "ok", "service": "certchain"})


class HomeView(View):
    """Landing page for visitors, dashboard for signed-in users."""

    def get(self, request):
        ctx = {}
        user = request.user
        if user.is_authenticated:
            qs = Certificate.objects.all() if user.is_registrar else Certificate.objects.filter(student=user)
            ctx.update(
                total=qs.count(),
                valid=qs.filter(status=CertificateStatus.ACTIVE).count(),
                revoked=qs.filter(status=CertificateStatus.REVOKED).count(),
                recent=qs.order_by("-created_at")[:6],
            )
        return render(request, "core/home.html", ctx)


class VerifyView(View):
    """Public verification (no login required)."""

    def get(self, request, code=None):
        submitted = request.GET.get("code", "").strip()
        if code is None and submitted:
            return redirect("core:verify_public", code=submitted)
        result = verify_code(code) if code else None
        return render(request, "core/verify_public.html", {"result": result, "code": code or ""})


class AboutView(View):
    def get(self, request):
        return render(request, "core/about.html")


class ChainAuditView(LoginRequiredMixin, View):
    """Recompute and display the integrity of the whole ledger."""

    def get(self, request):
        from ledger.services import get_chain, verify_chain

        return render(
            request,
            "core/chain_audit.html",
            {"report": verify_chain(), "blocks": list(reversed(get_chain()))},
        )
