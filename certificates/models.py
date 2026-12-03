"""Academic certificates, revocations and verification audit trails."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from ledger.models import TransactionType


class CertificateStatus(models.TextChoices):
    ACTIVE = "active", "Valid"
    REVOKED = "revoked", "Revoked"
    EXPIRED = "expired", "Expired"
    PENDING = "pending", "Pending"


class Certificate(models.Model):
    """An academic credential issued on the CertChain ledger."""

    certificate_id = models.CharField(max_length=40, unique=True, db_index=True)
    verification_code = models.CharField(
        max_length=24, unique=True, db_index=True, help_text="Code used for public lookup"
    )

    # -- Holder ------------------------------------------------------------
    student = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="certificates"
    )
    student_name = models.CharField(max_length=150)
    student_identifier = models.CharField(max_length=50, blank=True)

    # -- Award ------------------------------------------------------------
    institution = models.CharField(max_length=200)
    title = models.CharField(max_length=180, help_text="e.g. Bachelor of Science in Computer Science")
    field_of_study = models.CharField(max_length=180, blank=True)
    award_type = models.CharField(
        max_length=40, default="Degree", help_text="Degree, Diploma, Certificate…"
    )
    grade = models.CharField(max_length=30, blank=True, help_text="e.g. First Class Honours")
    gpa = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True, help_text="Grade point average"
    )

    # -- Dates ------------------------------------------------------------
    issue_date = models.DateField(default=timezone.localdate)
    award_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)

    # -- State ------------------------------------------------------------
    status = models.CharField(
        max_length=20, choices=CertificateStatus.choices, default=CertificateStatus.ACTIVE
    )
    notes = models.TextField(blank=True)

    # -- Blockchain linkage ----------------------------------------------
    document_hash = models.CharField(max_length=64, blank=True, db_index=True)
    block_index = models.PositiveIntegerField(null=True, blank=True)
    blockchain_tx_hash = models.CharField(max_length=64, blank=True, db_index=True)

    # -- Revocation -------------------------------------------------------
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.TextField(blank=True)
    revoked_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_certificates",
    )

    issued_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="issued_certificates"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-issue_date", "-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"{self.certificate_id} — {self.student_name}"

    # -- Presentation -----------------------------------------------------
    @property
    def is_valid(self):
        return self.status == CertificateStatus.ACTIVE

    @property
    def short_document_hash(self):
        return f"{self.document_hash[:12]}…" if self.document_hash else "—"

    @property
    def status_tone(self):
        return {
            CertificateStatus.ACTIVE: "success",
            CertificateStatus.REVOKED: "danger",
            CertificateStatus.EXPIRED: "warning",
            CertificateStatus.PENDING: "info",
        }.get(self.status, "muted")

    @property
    def verify_url(self):
        return reverse("core:verify_public", args=[self.verification_code])

    @property
    def absolute_verify_url(self):
        return self.verify_url

    @property
    def document_payload(self):
        """The canonical payload that is hashed and written to the ledger."""
        return {
            "certificate_id": self.certificate_id,
            "verification_code": self.verification_code,
            "holder": self.student_name,
            "student_identifier": self.student_identifier,
            "institution": self.institution,
            "award": self.title,
            "award_type": self.award_type,
            "field_of_study": self.field_of_study,
            "grade": self.grade,
            "gpa": f"{Decimal(self.gpa):.2f}" if self.gpa is not None else "",
            "issue_date": self.issue_date.isoformat(),
            "award_date": self.award_date.isoformat() if self.award_date else "",
            "expiry_date": self.expiry_date.isoformat() if self.expiry_date else "",
        }


class Revocation(models.Model):
    """An auditable record of a certificate being withdrawn."""

    certificate = models.ForeignKey(
        Certificate, on_delete=models.CASCADE, related_name="revocations"
    )
    reason = models.TextField()
    revoked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    revoked_at = models.DateTimeField(default=timezone.now)
    block_index = models.PositiveIntegerField(null=True, blank=True)
    tx_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-revoked_at"]

    def __str__(self):
        return f"Revocation of {self.certificate.certificate_id}"
