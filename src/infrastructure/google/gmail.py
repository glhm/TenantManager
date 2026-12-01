"""Mailer via l'API Gmail (compte du bailleur)."""
from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

from googleapiclient.errors import HttpError

from src.application.messages import Email
from src.application.ports import MailDeliveryError, Mailer


def to_raw_message(email: Email) -> str:
    message = EmailMessage()
    message["To"] = email.to
    message["Subject"] = email.subject
    message.set_content(email.body)
    if email.attachment is not None:
        maintype, subtype = email.attachment.mime_type.split("/", 1)
        message.add_attachment(
            email.attachment.content, maintype=maintype, subtype=subtype, filename=email.attachment.filename
        )
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


class GmailMailer(Mailer):
    def __init__(self, gmail: Any) -> None:
        self._gmail = gmail

    def send(self, email: Email) -> None:
        try:
            self._gmail.users().messages().send(userId="me", body={"raw": to_raw_message(email)}).execute()
        except HttpError as error:
            raise MailDeliveryError(str(error)) from error
