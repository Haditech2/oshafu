"""Forms for the certificates application."""

from django import forms

from accounts.models import Role, User

AWARD_TYPES = [
    ("Degree", "Degree"),
    ("Diploma", "Diploma"),
    ("Certificate", "Certificate"),
    ("Master", "Master's Degree"),
    ("PhD", "PhD"),
]


class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.full_name} ({obj.email})"


class IssueCertificateForm(forms.Form):
    student = StudentChoiceField(
        queryset=User.objects.filter(role=Role.STUDENT, is_active=True), empty_label="Select a student"
    )
    institution = forms.CharField(max_length=200)
    title = forms.CharField(max_length=180, label="Certificate title")
    award_type = forms.ChoiceField(choices=AWARD_TYPES, initial="Degree")
    field_of_study = forms.CharField(max_length=180, required=False)
    grade = forms.CharField(max_length=30, required=False, help_text="e.g. First Class Honours, Distinction")
    gpa = forms.DecimalField(
        required=False, min_value=0, max_value=4, max_digits=4, decimal_places=2, label="GPA (0–4, optional)"
    )
    issue_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    award_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    expiry_date = forms.DateField(
        required=False, label="Expiry date (optional)", widget=forms.DateInput(attrs={"type": "date"})
    )
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        data = super().clean()
        issue, expiry = data.get("issue_date"), data.get("expiry_date")
        if issue and expiry and expiry < issue:
            self.add_error("expiry_date", "Expiry date cannot be before the issue date.")
        return data


class RevokeForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}), max_length=1000, label="Reason for revocation"
    )
