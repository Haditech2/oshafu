"""End-to-end tests for CertChain."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from certificates.models import Certificate, CertificateStatus
from certificates.services import issue_certificate, revoke_certificate, verify_code
from ledger.models import Block
from ledger.services import verify_chain

PW = "S3cure-pass-phrase!"


def make_user(email, role, **kw):
    return User.objects.create_user(email=email, password=PW, full_name=kw.pop("full_name", email.split("@")[0].title()),
                                    role=role, **kw)


class Base(TestCase):
    def setUp(self):
        self.registrar = make_user("reg@x.test", Role.REGISTRAR, institution="Uni")
        self.student = make_user("stu@x.test", Role.STUDENT)
        self.other = make_user("other@x.test", Role.STUDENT)
        self.verifier = make_user("ver@x.test", Role.VERIFIER)

    def issue(self, student=None, **kw):
        return issue_certificate(student=student or self.student, title="BSc", institution="Uni",
                                 issued_by=self.registrar, **kw)


class LedgerTests(Base):
    def test_issue_and_verify(self):
        cert = self.issue()
        self.assertEqual(cert.block_index, 1)  # genesis is block 0
        self.assertTrue(verify_chain().valid)
        self.assertTrue(verify_code(cert.verification_code).is_valid)
        self.assertTrue(verify_code(cert.verification_code.lower()).is_valid)

    def test_unknown_code(self):
        self.assertEqual(verify_code("NOPE").outcome, "unknown")
        self.assertEqual(verify_code("").outcome, "unknown")

    def test_record_tampering_detected(self):
        cert = self.issue()
        Certificate.objects.filter(pk=cert.pk).update(title="PhD")
        self.assertEqual(verify_code(cert.verification_code).outcome, "invalid")

    def test_block_tampering_detected(self):
        cert = self.issue()
        block = Block.objects.get(index=cert.block_index)
        block.data["transactions"][0]["holder"] = "Mallory"
        block.save()
        self.assertFalse(verify_chain().valid)
        self.assertEqual(verify_code(cert.verification_code).outcome, "invalid")

    def test_revoke(self):
        cert = self.issue()
        revoke_certificate(cert, "fraud", revoked_by=self.registrar)
        cert.refresh_from_db()
        self.assertEqual(cert.status, CertificateStatus.REVOKED)
        self.assertEqual(verify_code(cert.verification_code).outcome, "revoked")
        self.assertEqual(cert.revocations.count(), 1)
        self.assertTrue(verify_chain().valid)

    def test_expired(self):
        cert = self.issue(expiry_date="2000-01-01")
        self.assertEqual(verify_code(cert.verification_code).outcome, "expired")


class ViewTests(Base):
    def test_public_pages(self):
        cert = self.issue()
        for name in ("core:home", "core:about", "core:verify", "accounts:login", "accounts:register"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        r = self.client.get(reverse("core:verify_public", args=[cert.verification_code]))
        self.assertContains(r, "Certificate is authentic")
        r = self.client.get(reverse("core:verify"), {"code": cert.verification_code})
        self.assertRedirects(r, reverse("core:verify_public", args=[cert.verification_code]))
        self.assertContains(self.client.get(reverse("core:verify_public", args=["ZZZZ"])), "No matching certificate")

    def test_health(self):
        response = self.client.get(reverse("core:health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "certchain"})

    def test_login_uses_project_branding(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "Login · CertChain")
        self.assertNotContains(response, "Login · testserver")

    def test_login_required(self):
        for name in ("certificates:certificate_list", "certificates:issue_create", "core:chain_audit", "accounts:profile"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn("/accounts/login/", r["Location"])

    def test_login_logout(self):
        r = self.client.post(reverse("accounts:login"), {"username": "STU@x.test", "password": PW})
        self.assertRedirects(r, reverse("core:home"))
        self.assertContains(self.client.get(reverse("core:home")), "Welcome")
        self.client.post(reverse("accounts:logout"))
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)

    def test_register_student_only_privilege(self):
        data = {"email": "New@x.test", "full_name": "New Person", "role": "admin", "institution": "",
                "student_id": "", "phone": "", "password1": PW, "password2": PW}
        self.assertEqual(self.client.post(reverse("accounts:register"), data).status_code, 200)  # invalid role
        data["role"] = "student"
        self.assertRedirects(self.client.post(reverse("accounts:register"), data), reverse("core:home"))
        u = User.objects.get(email="new@x.test")
        self.assertEqual(u.role, Role.STUDENT)
        self.assertFalse(u.is_staff)

    def test_register_duplicate_email(self):
        data = {"email": "STU@x.test", "full_name": "Dup", "role": "student", "institution": "",
                "student_id": "", "phone": "", "password1": PW, "password2": PW}
        self.assertContains(self.client.post(reverse("accounts:register"), data), "already exists")

    def test_profile_update(self):
        self.client.force_login(self.student)
        r = self.client.post(reverse("accounts:profile"), {"full_name": "Renamed", "institution": "", "student_id": "", "phone": ""})
        self.assertRedirects(r, reverse("accounts:profile"))
        self.student.refresh_from_db()
        self.assertEqual(self.student.full_name, "Renamed")

    def test_issue_flow(self):
        self.client.force_login(self.registrar)
        self.assertEqual(self.client.get(reverse("certificates:issue_create")).status_code, 200)
        data = {"student": self.student.id, "institution": "Uni", "title": "MSc", "award_type": "Master",
                "gpa": "3.5", "issue_date": "2025-06-01", "expiry_date": ""}
        r = self.client.post(reverse("certificates:issue_create"), data)
        cert = Certificate.objects.get()
        self.assertRedirects(r, reverse("certificates:certificate_detail", args=[cert.id]))
        self.assertTrue(verify_code(cert.verification_code).is_valid)
        # invalid input does not create anything
        bad = dict(data, gpa="9", expiry_date="2020-01-01")
        self.assertEqual(self.client.post(reverse("certificates:issue_create"), bad).status_code, 200)
        self.assertEqual(Certificate.objects.count(), 1)

    def test_student_cannot_issue_or_revoke(self):
        cert = self.issue()
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("certificates:issue_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("certificates:revoke_certificate", args=[cert.id]), {"reason": "x"}).status_code, 403)
        cert.refresh_from_db()
        self.assertEqual(cert.status, CertificateStatus.ACTIVE)

    def test_student_sees_only_own(self):
        mine, theirs = self.issue(), self.issue(student=self.other)
        self.client.force_login(self.student)
        r = self.client.get(reverse("certificates:certificate_list"))
        self.assertContains(r, mine.certificate_id)
        self.assertNotContains(r, theirs.certificate_id)
        self.assertEqual(self.client.get(reverse("certificates:certificate_detail", args=[theirs.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("certificates:certificate_detail", args=[mine.id])).status_code, 200)

    def test_revoke_flow(self):
        cert = self.issue()
        self.client.force_login(self.registrar)
        url = reverse("certificates:revoke_certificate", args=[cert.id])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"reason": ""}).status_code, 200)  # reason required
        self.assertRedirects(self.client.post(url, {"reason": "Error"}), reverse("certificates:certificate_detail", args=[cert.id]))
        cert.refresh_from_db()
        self.assertEqual(cert.revocation_reason, "Error")
        self.assertContains(self.client.get(reverse("certificates:certificate_list"), {"status": "revoked"}), cert.certificate_id)

    def test_dashboard_and_audit(self):
        self.issue()
        for user in (self.registrar, self.student, self.verifier):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("core:home")).status_code, 200)
            self.assertContains(self.client.get(reverse("core:chain_audit")), "verified")

    def test_admin_site(self):
        admin = User.objects.create_superuser("root@x.test", PW)
        self.client.force_login(admin)
        cert = self.issue()
        for url in ("/admin/", "/admin/accounts/user/", "/admin/accounts/user/add/", "/admin/certificates/certificate/",
                    f"/admin/certificates/certificate/{cert.id}/change/", "/admin/ledger/block/", "/admin/certificates/revocation/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.post("/admin/certificates/certificate/", {"action": "revoke_selected", "_selected_action": [cert.id]})
        cert.refresh_from_db()
        self.assertEqual(cert.status, CertificateStatus.REVOKED)
