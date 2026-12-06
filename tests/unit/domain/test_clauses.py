from datetime import date

import pytest

from src.domain import legal_texts as texts
from src.domain.clauses import CautionMention, ContractClauses, ReceiptDetail, duration_label
from src.domain.errors import InvalidLease
from src.domain.lease import LeaseType
from src.domain.period import Month
from tests.factories import make_lease, visale_guarantor


class TestContractClauses:
    def test_furnished_lease_with_physical_guarantor(self):
        clauses = ContractClauses.for_lease(make_lease())
        assert clauses.lease_title == ""
        assert clauses.duration == "1 an"
        assert clauses.duration_paragraph == texts.bail_meuble_duree
        assert clauses.guarantor_designation == texts.la_caution_physique
        assert clauses.guarantee_clause == texts.cautionnement_physique
        assert clauses.guarantor_signature == texts.signature_des_garants
        assert clauses.visale_annex == ""

    def test_student_lease_with_visale(self):
        lease = make_lease(lease_type=LeaseType.STUDENT, guarantor=visale_guarantor())
        clauses = ContractClauses.for_lease(lease)
        assert clauses.lease_title == texts.bail_etudiant_titre
        assert clauses.duration == "9 mois"
        assert clauses.guarantee_clause == texts.cautionnement_visale
        assert clauses.visale_annex == texts.doc_visale
        assert clauses.guarantor_designation == clauses.guarantor_signature == ""

    def test_lease_without_guarantor_has_no_guarantee_clause(self):
        clauses = ContractClauses.for_lease(make_lease(guarantor=None))
        assert clauses.guarantee_clause == clauses.guarantor_designation == clauses.visale_annex == ""

    @pytest.mark.parametrize("months, label", [(12, "1 an"), (9, "9 mois"), (24, "2 ans")])
    def test_duration_label(self, months, label):
        assert duration_label(months) == label


class TestReceiptDetail:
    LEASE = make_lease(arrival=date(2025, 9, 10), departure=date(2026, 6, 15))

    def test_prorated_months_explain_the_computation(self):
        move_in = ReceiptDetail.for_receipt(self.LEASE.receipt_for(Month(2025, 9)))
        move_out = ReceiptDetail.for_receipt(self.LEASE.receipt_for(Month(2026, 6)))
        assert move_in.paragraph == texts.paragraphe_detail_du_reglement_quittance_premier_mois
        assert move_out.paragraph == texts.paragraphe_detail_du_reglement_quittance_dernier_mois
        assert move_in.title == move_out.title == texts.titre_detail_du_reglement_quittance

    def test_full_month_has_no_detail(self):
        assert ReceiptDetail.for_receipt(self.LEASE.receipt_for(Month(2025, 10))) == ReceiptDetail()

    def test_receipts_are_issued_on_the_8th(self):
        assert self.LEASE.receipt_for(Month(2025, 10)).issue_date == date(2025, 10, 8)



class TestCautionMention:
    def test_states_the_commitment_the_cap_in_figures_and_words_the_duration_and_the_waivers(self):
        text = CautionMention.for_lease(make_lease()).text
        assert text.startswith("En me portant caution solidaire de Jeanne Dupont, dans la limite de la somme de 39216,00 euros "
                               "(trente-neuf mille deux cent seize euros) couvrant le paiement du principal et des accessoires")
        assert "pour une durée de 8 ans" in text
        assert "sur mes revenus et mes biens si le locataire n'y satisfait pas lui-même" in text
        assert "En renonçant aux bénéfices de discussion et de division, je m'oblige solidairement" in text

    def test_is_cut_into_short_lines_that_rebuild_the_text(self):
        mention = CautionMention.for_lease(make_lease())
        assert all(len(line) <= CautionMention.LINE_CHARS for line in mention.lines)
        assert " ".join(mention.lines) == mention.text

    def test_no_mention_without_a_caution_act(self):
        assert CautionMention.for_lease(make_lease(guarantor=visale_guarantor())) is None
        assert CautionMention.for_lease(make_lease(guarantor=None)) is None

    def test_a_mention_too_long_for_the_act_is_refused(self):
        with pytest.raises(InvalidLease, match="lignes"):
            CautionMention("mot " * 200).lines
