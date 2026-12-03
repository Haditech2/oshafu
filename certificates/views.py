"""Certificates views."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .forms import IssueCertificateForm, RevokeForm
from .models import Certificate, CertificateStatus
from .services import issue_certificate, revoke_certificate, verify_code


def _visible_certificates(user):
    """Registrars see everything; everyone else only their own credentials."""
    if user.is_registrar:
        return Certificate.objects.all()
    return Certificate.objects.filter(student=user)


def _require_registrar(user):
    if not user.is_registrar:
        raise PermissionDenied("Only registrars can perform this action.")


@login_required
def certificate_list(request):
    qs = _visible_certificates(request.user).select_related("student")
    status = request.GET.get("status", "")
    if status in CertificateStatus.values:
        qs = qs.filter(status=status)
    else:
        status = ""
    from django.core.paginator import Paginator

    page = Paginator(qs.order_by("-issue_date", "-created_at"), 25).get_page(request.GET.get("page"))
    return render(
        request,
        "certificates/certificate_list.html",
        {
            "page_obj": page,
            "certificates": page.object_list,
            "status": status,
            "statuses": CertificateStatus.choices,
        },
    )


@login_required
def certificate_detail(request, cert_id):
    cert = get_object_or_404(_visible_certificates(request.user), id=cert_id)
    return render(
        request,
        "certificates/certificate_detail.html",
        {"certificate": cert, "verify_result": verify_code(cert.verification_code)},
    )


@login_required
@require_http_methods(["GET", "POST"])
def issue_create(request):
    """Issue a certificate and anchor it to the ledger."""
    _require_registrar(request.user)
    if request.method == "POST":
        form = IssueCertificateForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                cert = issue_certificate(
                    student=d["student"],
                    title=d["title"],
                    institution=d["institution"],
                    field_of_study=d["field_of_study"],
                    award_type=d["award_type"],
                    grade=d["grade"],
                    gpa=d["gpa"],
                    issue_date=d["issue_date"] or None,
                    award_date=d["award_date"],
                    expiry_date=d["expiry_date"],
                    notes=d["notes"],
                    issued_by=request.user,
                )
            except Exception as exc:  # surface ledger / DB problems to the registrar
                messages.error(request, f"Failed to issue certificate: {exc}")
            else:
                messages.success(
                    request,
                    f"Certificate {cert.certificate_id} issued and anchored to ledger block #{cert.block_index}.",
                )
                return redirect("certificates:certificate_detail", cert_id=cert.id)
    else:
        form = IssueCertificateForm(initial={"institution": request.user.institution})
    return render(request, "certificates/issue_form.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def revoke_certificate_view(request, cert_id):
    _require_registrar(request.user)
    cert = get_object_or_404(Certificate, id=cert_id)

    if cert.status == CertificateStatus.REVOKED:
        messages.info(request, "This certificate is already revoked.")
        return redirect("certificates:certificate_detail", cert_id=cert.id)

    if request.method == "POST":
        form = RevokeForm(request.POST)
        if form.is_valid():
            try:
                revoke_certificate(cert, reason=form.cleaned_data["reason"], revoked_by=request.user)
            except Exception as exc:
                messages.error(request, f"Failed to revoke: {exc}")
            else:
                messages.success(request, f"Certificate {cert.certificate_id} revoked and recorded on the ledger.")
                return redirect("certificates:certificate_detail", cert_id=cert.id)
    else:
        form = RevokeForm()
    return render(request, "certificates/revoke_confirm.html", {"certificate": cert, "form": form})
