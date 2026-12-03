"""User accounts and role based access control."""

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    """The role of an account inside the platform."""

    STUDENT = "student", "Student"
    REGISTRAR = "registrar", "Registrar / Issuer"
    VERIFIER = "verifier", "Verifier / Employer"
    ADMIN = "admin", "Administrator"


class UserManager(BaseUserManager):
    """Manager for the email based user model."""

    use_in_migrations = True

    def get_by_natural_key(self, username):
        return self.get(email__iexact=username)

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", Role.STUDENT)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", Role.ADMIN)
        extra_fields.setdefault("full_name", "Administrator")
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """A person using the platform."""

    email = models.EmailField("email address", unique=True)
    full_name = models.CharField("full name", max_length=150)
    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.STUDENT, db_index=True
    )
    institution = models.CharField(
        max_length=200, blank=True, help_text="University / organisation"
    )
    student_id = models.CharField(
        max_length=50, blank=True, help_text="Matriculation or enrolment number"
    )
    phone = models.CharField(max_length=30, blank=True)
    avatar_color = models.CharField(max_length=7, default="#2F4B7C")

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    # -- Role helpers -----------------------------------------------------
    @property
    def is_admin(self):
        return self.role == Role.ADMIN or self.is_superuser

    @property
    def is_registrar(self):
        return self.role in (Role.REGISTRAR, Role.ADMIN) or self.is_superuser

    @property
    def is_verifier(self):
        return self.role in (Role.VERIFIER, Role.ADMIN) or self.is_superuser

    @property
    def role_label(self):
        return self.get_role_display()

    @property
    def initials(self):
        parts = [p for p in self.full_name.split() if p]
        if not parts:
            return "?"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def can_issue_certificates(self):
        return self.is_registrar

    def can_revoke_certificates(self):
        return self.is_registrar
