"""Template context processors."""

from django.conf import settings


def site_context(request):
    """Expose site branding to every template."""
    cfg = settings.CERTCHAIN
    return {
        # Django's built-in authentication views also provide ``site_name``.
        # Use project-specific keys so the login view cannot overwrite the
        # CertChain branding with the request host (for example, 127.0.0.1).
        "certchain_site_name": cfg.get("SITE_NAME", "CertChain"),
        "certchain_site_tagline": cfg.get("SITE_TAGLINE", ""),
    }
