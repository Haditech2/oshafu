"""Business logic for issuing, revoking and verifying certificates."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timezone

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone as django_timezone

from ledger import services as ledger
from ledger.models import TransactionType

from .models import Certificate, CertificateStatus, Revocation


# ---------------------------------------------------------------------------
# Identifiers
# ---------------------------------------------------------------------------
def generate_verification_code() -> str:
    """Return a short, human-friendly and unambiguous verification code."""
    alphabet = settings.CERTCHAIN.get(
        "CODE_ALPHABET", "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
    )
    length = settings.CERTCHAIN.get("CODE_LENGTH", 12)
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(length))
        if not Certificate.objects.filter(verification_code=code).exists():
            return code


def generate_certificate_id(issue_date: date | None = None) -> str:
    """Return a unique, human readable certificate identifier."""
    issue_date = issue_date or django_timezone.localdate()
    year = issue_date.year
    while True:
        suffix = "".join(secrets.choice("0123456789ABCDEF") for _ in range(6))
        candidate = f"CERT-{year}-{suffix}"
        if not Certificate.objects.filter(certificate_id=candidate).exists():
            return candidate


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------
def compute_document_hash(certificate: Certificate) -> str:
    """Hash the canonical payload of a certificate with SHA-256."""
    return ledger.sha256_hex(certificate.document_payload)


# ---------------------------------------------------------------------------
# Issuance
# ---------------------------------------------------------------------------
@db_transaction.atomic
def issue_certificate(
    *,
    student,
    title: str,
    institution: str,
    field_of_study: str = "",
    award_type: str = "Degree",
    grade: str = "",
    gpa=None,
    student_identifier: str = "",
    issue_date: date | None = None,
    award_date: date | None = None,
    expiry_date: date | None = None,
    notes: str = "",
    issued_by=None,
) -> Certificate:
    """Create a certificate and anchor it to the blockchain in one atomic step."""
    issue_date, award_date, expiry_date = (
        date.fromisoformat(v) if isinstance(v, str) and v else (v or None)
        for v in (issue_date, award_date, expiry_date)
    )
    issue_date = issue_date or django_timezone.localdate()
    if not (title or "").strip() or not (institution or "").strip():
        raise ValueError("Title and institution are required.")
    certificate = Certificate.objects.create(
        certificate_id=generate_certificate_id(issue_date),
        verification_code=generate_verification_code(),
        student=student,
        student_name=student.full_name,
        student_identifier=student_identifier or student.student_id,
        institution=institution,
        title=title,
        field_of_study=field_of_study,
        award_type=award_type,
        grade=grade,
        gpa=gpa,
        issue_date=issue_date,
        award_date=award_date,
        expiry_date=expiry_date,
        notes=notes,
        status=CertificateStatus.ACTIVE,
        issued_by=issued_by or student,
    )

    document_hash = compute_document_hash(certificate)
    certificate.document_hash = document_hash

    transaction = {
        "type": TransactionType.ISSUE,
        "certificate_id": certificate.certificate_id,
        "verification_code": certificate.verification_code,
        "holder": certificate.student_name,
        "institution": certificate.institution,
        "award": certificate.title,
        "issue_date": certificate.issue_date.isoformat(),
        "document_hash": document_hash,
        "issued_by": certificate.issued_by.email,
    }

    block = ledger.record_event(TransactionType.ISSUE, transaction)

    certificate.block_index = block.index
    certificate.blockchain_tx_hash = ledger.sha256_hex(transaction)
    certificate.save(update_fields=["document_hash", "block_index", "blockchain_tx_hash"])
    return certificate


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------
@db_transaction.atomic
def revoke_certificate(certificate: Certificate, reason: str, revoked_by=None) -> Certificate:
    """Revoke a certificate and write the revocation to the ledger."""
    if certificate.status == CertificateStatus.REVOKED:
        return certificate

    certificate.status = CertificateStatus.REVOKED
    certificate.revoked_at = django_timezone.now()
    certificate.revocation_reason = reason
    certificate.revoked_by = revoked_by
    certificate.save(
        update_fields=[
            "status",
            "revoked_at",
            "revocation_reason",
            "revoked_by",
            "updated_at",
        ]
    )

    transaction = {
        "type": TransactionType.REVOKE,
        "certificate_id": certificate.certificate_id,
        "verification_code": certificate.verification_code,
        "holder": certificate.student_name,
        "institution": certificate.institution,
        "reason": reason,
        "previous_document_hash": certificate.document_hash,
        "revoked_by": getattr(revoked_by, "email", "system"),
        "timestamp": django_timezone.now().isoformat(),
    }
    block = ledger.record_event(TransactionType.REVOKE, transaction)
    tx_hash = ledger.sha256_hex(transaction)

    Revocation.objects.create(
        certificate=certificate,
        reason=reason,
        revoked_by=revoked_by,
        revoked_at=certificate.revoked_at,
        block_index=block.index,
        tx_hash=tx_hash,
    )
    return certificate


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
class VerificationResult:
    """Outcome of a public certificate lookup."""

    def __init__(self, outcome: str, certificate: Certificate | None = None, message: str = ""):
        self.outcome = outcome  # valid | revoked | expired | invalid | unknown
        self.certificate = certificate
        self.message = message

    @property
    def is_valid(self):
        return self.outcome == "valid"

    @property
    def tone(self):
        return {
            "valid": "success",
            "revoked": "danger",
            "expired": "warning",
            "invalid": "danger",
            "unknown": "muted",
        }.get(self.outcome, "muted")

    @property
    def title(self):
        return {
            "valid": "Certificate is authentic",
            "revoked": "Certificate has been revoked",
            "expired": "Certificate has expired",
            "invalid": "Record could not be validated",
            "unknown": "No matching certificate",
        }.get(self.outcome, "Verification result")


def verify_code(code: str) -> VerificationResult:
    """Look a certificate up by its verification code and evaluate its state."""
    code = (code or "").strip().upper().replace("-", "").replace(" ", "")
    if not code:
        return VerificationResult("unknown", message="Enter a verification code to continue.")

    certificate = Certificate.objects.filter(verification_code=code).first()
    if certificate is None:
        # Certificates issued before the code format existed can also be found by id.
        certificate = Certificate.objects.filter(certificate_id__iexact=code).first()
    if certificate is None:
        return VerificationResult(
            "unknown", message="No certificate matches that code on the CertChain ledger."
        )

    if certificate.status == CertificateStatus.REVOKED:
        return VerificationResult(
            "revoked",
            certificate,
            certificate.revocation_reason or "This credential was withdrawn by the issuing institution.",
        )
    if certificate.status == CertificateStatus.EXPIRED:
        return VerificationResult("expired", certificate, "This credential is no longer current.")

    if certificate.expiry_date and certificate.expiry_date < django_timezone.localdate():
        certificate.status = CertificateStatus.EXPIRED
        certificate.save(update_fields=["status"])
        return VerificationResult("expired", certificate, "This credential expired on its expiry date.")

    # Recompute the document hash to prove the stored record was not altered.
    expected = compute_document_hash(certificate)
    if expected != certificate.document_hash:
        return VerificationResult(
            "invalid",
            certificate,
            "The stored record does not match its blockchain fingerprint.",
        )
    if not ledger.is_anchored(certificate.block_index, certificate.document_hash):
        return VerificationResult(
            "invalid",
            certificate,
            "The ledger block anchoring this certificate is missing or has been tampered with.",
        )

    return VerificationResult("valid", certificate, "Cryptographically confirmed on the public ledger.")
