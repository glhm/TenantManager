from src.domain.correspondence import receipt_cover_letter
from src.domain.period import Month
from tests.factories import make_lease


def test_receipt_cover_letter():
    letter = receipt_cover_letter(make_lease().tenant, Month(2026, 3), landlord_name="Le Bailleur")
    assert letter.subject == "Quittance de loyer 03 2026 Jeanne Dupont"
    assert letter.body == "Veuillez trouver ci-joint votre quittance de loyer.\n\nBien à vous,\nLe Bailleur"
