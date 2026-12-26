"""Sends real emails through Brevo's web API. (Render's free plan blocks SMTP, the usual way of sending email.)

Only password reset links are sent. Emails to candidates are still just saved: see send_email in agents/actions.py.
"""
import json
import urllib.request

from . import config

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def enabled() -> bool:
    return bool(config.BREVO_API_KEY and config.MAIL_FROM)


def send(to: str, subject: str, text: str):
    """Raises OSError if Brevo can't be reached or refuses the email."""
    body = {"sender": {"name": "Beyond Hire", "email": config.MAIL_FROM}, "to": [{"email": to}],
            "subject": subject, "textContent": text}
    request = urllib.request.Request(BREVO_URL, data=json.dumps(body).encode(), method="POST", headers={
        "api-key": config.BREVO_API_KEY, "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=15):
        pass
