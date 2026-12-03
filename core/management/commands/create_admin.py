"""Create or update the platform administrator account safely in production."""

import getpass
import os

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password

from accounts.models import Role, User


class Command(BaseCommand):
    help = (
        "Create (or promote) a CertChain administrator. Safe to run against a "
        "production database: it never creates the shared demo accounts."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--email",
            default=os.environ.get("ADMIN_EMAIL")
            or os.environ.get("DJANGO_SUPERUSER_EMAIL"),
            help="Administrator email (or set ADMIN_EMAIL).",
        )
        parser.add_argument(
            "--password",
            default=os.environ.get("ADMIN_PASSWORD")
            or os.environ.get("DJANGO_SUPERUSER_PASSWORD"),
            help="Administrator password (or set ADMIN_PASSWORD).",
        )
        parser.add_argument(
            "--name",
            default=os.environ.get("ADMIN_NAME", "Administrator"),
            help="Display name for the administrator.",
        )

    def handle(self, *args, **options):
        email = (options["email"] or "").strip().lower()
        password = options["password"]
        name = (options["name"] or "Administrator").strip()

        if not email:
            raise CommandError("Provide --email or set ADMIN_EMAIL.")
        if not password:
            if not self.stdin.isatty():
                raise CommandError("Provide --password or set ADMIN_PASSWORD.")
            password = getpass.getpass("Password: ")

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))

        user, created = User.objects.get_or_create(
            email=email,
            defaults={"full_name": name},
        )
        user.full_name = name or user.full_name
        user.role = Role.ADMIN
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} administrator {user.email} (role={user.role}, "
                f"is_staff={user.is_staff}, is_superuser={user.is_superuser})."
            )
        )
