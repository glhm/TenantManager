from dataclasses import replace
from datetime import date

import pytest

from src.domain import legal_texts as texts
from src.domain.clauses import CautionMention, ContractClauses, ReceiptDetail, duration_label
from src.domain.errors import InvalidLease
from src.domain.lease import LeaseType
from src.domain.period import Month
from tests.factories import make_lease, make_rent, visale_guarantor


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
    def test_one_complete_sentence_per_field_meeting_article_2297(self):
        assert CautionMention.for_lease(make_lease()).sentences == (
            "Je me porte caution solidaire de Jeanne Dupont.",
            "Je m'engage à payer au bailleur ce que lui doit le locataire, s'il est défaillant.",
            "Mon engagement couvre le principal et les accessoires, pour une durée de 8 ans.",
            "Il est limité à la somme de 39216,00 euros.",
            "Soit en toutes lettres : trente-neuf mille deux cent seize euros.",
            "Je renonce aux bénéfices de discussion et de division.",
            "Je reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire.",
            "Je reconnais ne pouvoir exiger qu'il divise ses poursuites entre les cautions.",
        )

    def test_text_is_the_sentences_in_order(self):
        mention = CautionMention.for_lease(make_lease())
        assert mention.text == " ".join(mention.sentences)

    def test_no_mention_without_a_caution_act(self):
        assert CautionMention.for_lease(make_lease(guarantor=visale_guarantor())) is None
        assert CautionMention.for_lease(make_lease(guarantor=None)) is None

    def test_a_sentence_too_long_for_one_line_of_the_act_is_refused(self):
        with pytest.raises(InvalidLease, match="trop longue"):
            CautionMention(("x" * (CautionMention.MAX_CHARS + 1),) * CautionMention.SENTENCES)

    def test_the_act_reserves_one_field_per_sentence(self):
        with pytest.raises(InvalidLease, match="phrases"):
            CautionMention(("Une phrase.",) * (CautionMention.SENTENCES - 1))

    def test_a_long_name_and_a_high_cap_still_fit(self):
        tenant = replace(make_lease().tenant, full_name="Marie-Charlotte de La Rochefoucauld-Montbel")
        lease = replace(make_lease(), tenant=tenant, rent=make_rent(base="1999.99"))  # plafond avec centimes
        assert all(len(s) <= CautionMention.MAX_CHARS for s in CautionMention.for_lease(lease).sentences)
