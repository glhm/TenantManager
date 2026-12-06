from src.domain.correspondence import receipt_cover_letter
from src.domain.period import Month
from tests.factories import make_lease


def test_receipt_cover_letter():
    letter = receipt_cover_letter(make_lease().tenant, Month(2026, 3), landlord_name="Le Bailleur")
    assert letter.subject == "Quittance de loyer 03 2026 Jeanne Dupont"
    assert letter.body == "Veuillez trouver ci-joint votre quittance de loyer.\n\nBien à vous,\nLe Bailleur"


def test_signature_invitation_mentions_the_caution_act_only_when_there_is_one():
    from src.domain.correspondence import signature_invitation
    from tests.factories import make_lease, visale_guarantor

    letter = signature_invitation(make_lease(), "Marc Bailleur")
    assert letter.subject == "Bail de location - Jeanne Dupont"
    assert "acte de cautionnement" in letter.body and "8 rue Exemple" in letter.body
    assert letter.body.endswith("Marc Bailleur")
    assert "acte" not in signature_invitation(make_lease(guarantor=visale_guarantor()), "X").body


def test_signature_invitation_tells_each_signer_what_to_do():
    from src.domain.correspondence import signature_invitation
    from tests.factories import make_lease, visale_guarantor

    body = signature_invitation(make_lease(), "Marc Bailleur").body
    tenant, guarantor_lease, guarantor_act, landlord = (line for line in body.split("\n") if line.startswith("- "))
    assert tenant.startswith("- Jeanne Dupont, locataire, dans le bail et ses annexes :") and "pièce d'identité" in tenant
    assert guarantor_lease == "- Paul Martin, garant, dans le bail et ses annexes : paraphez chaque page, puis signez le bail."
    assert guarantor_act.startswith("- Paul Martin, garant, dans l'acte de cautionnement :")
    assert "phrase numérotée de la mention" in guarantor_act and "pièce d'identité" in guarantor_act
    assert landlord.startswith("- Moi, bailleur : je signe en dernier")
    assert "datez" not in body  # la date est posée par le service de signature
    alone = signature_invitation(make_lease(guarantor=visale_guarantor()), "X").body
    assert "garant" not in alone and "et ses annexes" in alone
