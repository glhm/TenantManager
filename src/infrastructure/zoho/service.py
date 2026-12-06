"""SignatureService adossé à Zoho Sign : une enveloppe = une « request » Zoho."""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.application.messages import SignatureEnvelope
from src.application.ports import SignatureService
from src.domain.signature import SignaturePlan, Signer, SignerRole, Verification
from src.infrastructure.zoho import layout
from src.infrastructure.zoho.client import ZohoSignClient, ZohoSignError

log = logging.getLogger(__name__)

EXPIRATION_DAYS = 15
REMINDER_PERIOD_DAYS = 3


class ZohoSignatureService(SignatureService):
    """Crée le brouillon, pose les champs (`layout`), puis l'envoie.

    `testing` : envoi de test Zoho (filigrane, sans crédit, 50 par mois), pour les essais.
    """

    def __init__(self, client: ZohoSignClient, testing: bool = False) -> None:
        self._client = client
        self._testing = testing

    def send(self, envelope: SignatureEnvelope, *, draft: bool = False) -> str:
        created = self._client.create_request(
            _request(envelope), [(d.filename, d.content) for d in envelope.documents]
        )
        request_id = str(created["request_id"])
        try:
            action_ids = _action_ids(envelope.plan, created.get("actions", []))
            documents = _placed_documents(envelope, created.get("document_ids", []))
            fields = layout.fields_for(envelope.plan, documents, action_ids)
            self._client.update_request(request_id, {"actions": [
                {**_action(signer), "action_id": action_ids[signer.role], "fields": fields[signer.role]}
                for signer in envelope.plan.signers
            ]})
            for signer in envelope.plan.signers:
                counts = {group: len(items) for group, items in fields[signer.role].items() if items}
                log.info("Zoho %s : %s (%s, ordre %d) : %s", request_id, signer.role.value, signer.verification.value,
                         signer.signing_order, counts)
            if draft:
                log.info("Brouillon Zoho %s créé, rien n'est envoyé", request_id)
                return request_id
            self._client.submit(request_id, testing=self._testing)
        except (ZohoSignError, ValueError, KeyError) as error:
            raise ZohoSignError(f"{error} ; brouillon {request_id} laissé dans Zoho, à supprimer") from error
        log.info("Enveloppe Zoho %s envoyée%s", request_id, " (test)" if self._testing else "")
        return request_id


def _request(envelope: SignatureEnvelope) -> Dict[str, Any]:
    return {
        "request_name": envelope.title,
        "notes": envelope.message,
        "is_sequential": True,  # ordre 1, 1, 2 : locataire et garant ensemble, bailleur ensuite
        "expiration_days": EXPIRATION_DAYS,
        "email_reminders": True,
        "reminder_period": REMINDER_PERIOD_DAYS,
        "actions": [_action(signer) for signer in envelope.plan.signers],
    }


def _action(signer: Signer) -> Dict[str, Any]:
    action: Dict[str, Any] = {
        "action_type": "SIGN",
        "recipient_name": signer.full_name,
        "recipient_email": signer.email,
        "signing_order": signer.signing_order,
        "verify_recipient": True,
        "verification_type": "EMAIL",
        "language": "fr",
    }
    if signer.verification is Verification.SMS and signer.phone is not None:
        action.update(
            verification_type="SMS",
            recipient_countrycode=signer.phone.country_code,
            recipient_phonenumber=signer.phone.number,
        )
    return action


def _action_ids(plan: SignaturePlan, actions: List[Dict[str, Any]]) -> Dict[SignerRole, str]:
    """Zoho renvoie les signataires dans l'ordre d'envoi ; le mail de chacun est vérifié."""
    if len(actions) != len(plan.signers):
        raise ValueError(f"Zoho renvoie {len(actions)} signataire(s) au lieu de {len(plan.signers)}")
    ids = {}
    for signer, action in zip(plan.signers, actions):
        if str(action.get("recipient_email", "")).lower() != signer.email.lower():
            raise ValueError(f"Signataires dans le désordre chez Zoho ({signer.role.value})")
        ids[signer.role] = str(action["action_id"])
    return ids


def _placed_documents(envelope: SignatureEnvelope, documents: List[Dict[str, Any]]) -> List[layout.PlacedDocument]:
    """Documents de Zoho rapprochés des nôtres par leur nom (Zoho retire l'extension `.pdf`)."""
    by_name = {_stem(str(d["document_name"])): d for d in documents}
    placed = []
    for document in envelope.documents:
        zoho = by_name.get(_stem(document.filename))
        if zoho is None:
            raise ValueError(f"Document absent de la réponse Zoho : {document.filename}")
        placed.append(layout.PlacedDocument(document.part, str(zoho["document_id"]), int(zoho["total_pages"])))
    return placed


def _stem(name: str) -> str:
    return name[:-4] if name.lower().endswith(".pdf") else name
