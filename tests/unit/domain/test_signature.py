from dataclasses import replace

import pytest

from src.domain.parties import Landlord
from src.domain.signature import (
    EnvelopePart,
    PhoneNumber,
    SignatureNotPossible,
    SignaturePlan,
    SignerRole,
    Verification,
)
from tests.factories import make_lease, physical_guarantor, visale_guarantor

LANDLORD = Landlord(full_name="Marc Bailleur", email="bailleur@example.com")
TENANT, GUARANTOR, OWNER = SignerRole.TENANT, SignerRole.GUARANTOR, SignerRole.LANDLORD


def plan_for(**overrides):
    return SignaturePlan.for_lease(make_lease(**overrides), LANDLORD)


def with_guarantor(**fields):
    return replace(physical_guarantor(), email="paul@example.com", **fields)


class TestSigners:
    def test_physical_guarantor_signs_with_tenant_then_landlord_signs_last(self):
        plan = plan_for(guarantor=with_guarantor())
        assert [(s.role, s.signing_order) for s in plan.signers] == [(TENANT, 1), (GUARANTOR, 1), (OWNER, 2)]
        assert plan.signer(GUARANTOR).full_name == "Paul Martin"
        assert plan.signer(OWNER).email == "bailleur@example.com"

    @pytest.mark.parametrize("guarantor", [visale_guarantor(), None])
    def test_without_physical_guarantor_only_tenant_and_landlord_sign(self, guarantor):
        plan = plan_for(guarantor=guarantor)
        assert [s.role for s in plan.signers] == [TENANT, OWNER]
        assert plan.signer(GUARANTOR) is None

    def test_tenant_and_guarantor_attach_an_identity_document_landlord_does_not(self):
        plan = plan_for(guarantor=with_guarantor())
        assert plan.signer(TENANT).identity_document_required
        assert plan.signer(GUARANTOR).identity_document_required
        assert not plan.signer(OWNER).identity_document_required

    def test_sms_verification_when_a_phone_is_known_else_email(self):
        lease = make_lease(guarantor=with_guarantor(phone="+44 7911 123456"))
        lease = replace(lease, tenant=replace(lease.tenant, phone="06 12 34 56 78"))
        plan = SignaturePlan.for_lease(lease, LANDLORD)
        assert plan.signer(TENANT).verification is Verification.SMS
        assert plan.signer(TENANT).phone == PhoneNumber("+33", "612345678")
        assert plan.signer(GUARANTOR).phone == PhoneNumber("+44", "7911123456")
        assert plan.signer(OWNER).verification is Verification.EMAIL
        assert plan_for(guarantor=with_guarantor()).signer(GUARANTOR).verification is Verification.EMAIL

    def test_every_signer_needs_an_email(self):
        with pytest.raises(SignatureNotPossible, match="garant"):
            plan_for(guarantor=physical_guarantor())  # garant sans mail
        lease = make_lease(guarantor=None)
        with pytest.raises(SignatureNotPossible, match="locataire"):
            SignaturePlan.for_lease(replace(lease, tenant=replace(lease.tenant, email=" ")), LANDLORD)
        with pytest.raises(SignatureNotPossible, match="bailleur"):
            SignaturePlan.for_lease(lease, Landlord(full_name="Marc Bailleur", email=""))


class TestDocuments:
    def test_with_physical_guarantor(self):
        plan = plan_for(guarantor=with_guarantor())
        assert [p.part for p in plan.parts] == [EnvelopePart.LEASE, EnvelopePart.CAUTION_ACT, EnvelopePart.ANNEX]

        lease = plan.part(EnvelopePart.LEASE)
        assert lease.initialled_by == lease.signed_by == (TENANT, GUARANTOR, OWNER)
        assert not lease.initials_on_last_page  # page de signature sans paraphes

        act = plan.part(EnvelopePart.CAUTION_ACT)
        assert act.initialled_by == (TENANT, GUARANTOR, OWNER)
        assert act.signed_by == (GUARANTOR,)
        assert act.initials_on_last_page  # dernière page : paraphes, mention et encart du garant
        assert act.mention is not None and "Jeanne Dupont" in act.mention.text  # recopiée par le garant
        assert lease.mention is None

        assert lease.identity_document_by == (TENANT,)
        assert act.identity_document_by == (GUARANTOR,)  # une seule pièce d'identité pour le garant

        annex = plan.part(EnvelopePart.ANNEX)
        assert annex.initialled_by == (TENANT, GUARANTOR)  # pas le bailleur
        assert annex.signed_by == ()

    def test_with_visale_there_is_no_caution_act_and_two_initials(self):
        plan = plan_for(guarantor=visale_guarantor())
        assert [p.part for p in plan.parts] == [EnvelopePart.LEASE, EnvelopePart.ANNEX]
        assert plan.part(EnvelopePart.LEASE).initialled_by == (TENANT, OWNER)
        assert plan.part(EnvelopePart.ANNEX).initialled_by == (TENANT,)
        assert plan.part(EnvelopePart.CAUTION_ACT) is None


class TestPhoneNumber:
    @pytest.mark.parametrize(
        "text",
        ["06 12 34 56 78", "0612345678", "06.12.34.56.78", "+33 6 12 34 56 78", "+33612345678", "0033 612345678"],
    )
    def test_french_formats(self, text):
        assert PhoneNumber.parse(text) == PhoneNumber("+33", "612345678")

    def test_foreign_number_needs_a_space_after_the_country_code(self):
        assert PhoneNumber.parse("+32 470 12 34 56") == PhoneNumber("+32", "470123456")
        with pytest.raises(SignatureNotPossible):
            PhoneNumber.parse("+32470123456")  # indicatif ambigu

    @pytest.mark.parametrize("text", ["12 34", "06 12 34 56", "abc", "+33 06 12 34 56 78"])
    def test_unreadable_numbers_are_rejected(self, text):
        with pytest.raises(SignatureNotPossible):
            PhoneNumber.parse(text)
