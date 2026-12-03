"""Create demo accounts and sample certificates for local development."""

from django.core.management.base import BaseCommand

from accounts.models import Role, User
from certificates.models import Certificate
from certificates.services import issue_certificate
from ledger.services import ensure_genesis_block

DEMO_PASSWORD = "CertChain-demo-2026"


class Command(BaseCommand):
    help = "Seed demo users (admin, registrar, student, verifier) and a sample certificate."

    def handle(self, *args, **options):
        ensure_genesis_block()
        specs = [
            ("admin@certchain.local", "System Administrator", Role.ADMIN, True),
            ("registrar@certchain.local", "Rita Registrar", Role.REGISTRAR, False),
            ("student@certchain.local", "Sam Student", Role.STUDENT, False),
            ("verifier@certchain.local", "Vera Verifier", Role.VERIFIER, False),
        ]
        users = {}
        for email, name, role, superuser in specs:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": role,
                    "institution": "CertChain University",
                    "is_staff": superuser,
                    "is_superuser": superuser,
                },
            )
            # Keep the command deterministic even when a partially seeded
            # database already exists. This makes the credentials printed at
            # the end true on every run, not only on the first run.
            user.full_name = name
            user.role = role
            user.institution = "CertChain University"
            user.is_staff = superuser
            user.is_superuser = superuser
            user.set_password(DEMO_PASSWORD)
            user.save()
            users[role] = user
            self.stdout.write(f"{'created' if created else 'exists '} {email}")

        if not Certificate.objects.filter(student=users[Role.STUDENT]).exists():
            cert = issue_certificate(
                student=users[Role.STUDENT],
                title="Bachelor of Science in Computer Science",
                institution="CertChain University",
                field_of_study="Computer Science",
                grade="First Class Honours",
                issued_by=users[Role.REGISTRAR],
            )
            self.stdout.write(f"issued {cert.certificate_id} (verification code {cert.verification_code})")
        self.stdout.write(self.style.SUCCESS(f"Done. Demo password for all accounts: {DEMO_PASSWORD}"))
