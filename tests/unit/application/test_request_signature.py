from dataclasses import replace
from datetime import date

import pytest

from src.application.messages import (
    DocumentKind,
    LoadedLeases,
    PendingLease,
    PendingRequests,
    RejectedLease,
    SignatureStatus,
)
from src.application.ports import SignatureError
from src.application.process_pending_requests import ProcessPendingRequests
from src.application.request_signature import (
    EnvelopeSentButNotRecorded,
    RequestLeaseSignature,
    SignatureRequestRefused,
)
from src.domain.parties import Landlord
from src.domain.signature import EnvelopePart, SignatureNotPossible, SignerRole
from tests.factories import make_lease, physical_guarantor, rent_index, visale_guarantor
from tests.fakes import (
    FixedClock,
    FixedRentIndices,
    InMemoryArchive,
    InMemoryLeaseRepository,
    RecordingEnvelopeSender,
    RecordingRenderer,
)

LANDLORD = Landlord(full_name="Marc Bailleur", email="bailleur@example.com")
SIGN = PendingRequests(send_for_signature=True)
GUARANTOR = replace(physical_guarantor(), email="paul@example.com")


def lease_with_guarantor():
    return make_lease(guarantor=GUARANTOR)


def ready_archive(lease, with_act=True):
    archive = InMemoryArchive()
    archive.add_stored(lease, DocumentKind.LEASE, b"%PDF-bail")
    if with_act:
        archive.add_stored(lease, DocumentKind.CAUTION_ACT, b"%PDF-acte")
    archive.add_annex(lease, "Diagnostics.pdf", b"%PDF-diag")
    archive.add_annex(lease, "Notice", b"%PDF-notice")
    return archive


def use_case(archive, sender=None, repository=None):
    return RequestLeaseSignature(archive, sender or RecordingEnvelopeSender(), repository or InMemoryLeaseRepository(),
                                 LANDLORD)


class TestRequestLeaseSignature:
    def test_sends_lease_act_and_annexes_in_one_envelope_and_records_it(self):
        lease = lease_with_guarantor()
        sender, repository = RecordingEnvelopeSender(), InMemoryLeaseRepository()

        envelope_id = use_case(ready_archive(lease), sender, repository).execute(lease, SIGN)

        [(envelope, draft)] = sender.sent
        assert not draft
        assert [(d.part, d.content) for d in envelope.documents] == [
            (EnvelopePart.LEASE, b"%PDF-bail"),
            (EnvelopePart.CAUTION_ACT, b"%PDF-acte"),
            (EnvelopePart.ANNEX, b"%PDF-diag"),
            (EnvelopePart.ANNEX, b"%PDF-notice"),
        ]
        assert all(d.filename.endswith(".pdf") for d in envelope.documents)
        assert envelope.documents[2].filename == "Diagnostics.pdf"  # pas de double extension
        assert [s.role for s in envelope.plan.signers] == [SignerRole.TENANT, SignerRole.GUARANTOR, SignerRole.LANDLORD]
        assert envelope.title == "Bail de location - Jeanne Dupont"
        assert "acte de cautionnement" in envelope.message and envelope.message.endswith("Marc Bailleur")
        assert repository.signatures[lease.id] == (SignatureStatus.SENT, envelope_id)

    def test_visale_lease_has_no_caution_act(self):
        lease = make_lease(guarantor=visale_guarantor())
        sender = RecordingEnvelopeSender()
        use_case(ready_archive(lease, with_act=False), sender).execute(lease, SIGN)
        [(envelope, _)] = sender.sent
        assert [d.part for d in envelope.documents] == [EnvelopePart.LEASE, EnvelopePart.ANNEX, EnvelopePart.ANNEX]
        assert "acte" not in envelope.message

    def test_draft_creates_the_envelope_but_records_nothing(self):
        lease = lease_with_guarantor()
        sender, repository = RecordingEnvelopeSender(), InMemoryLeaseRepository()
        use_case(ready_archive(lease), sender, repository).execute(lease, SIGN, draft=True)
        assert sender.sent[0][1] is True
        assert repository.signatures == {}

    def test_an_envelope_already_sent_is_never_sent_again(self):
        lease = lease_with_guarantor()
        sender, repository = RecordingEnvelopeSender(), InMemoryLeaseRepository()
        with pytest.raises(SignatureRequestRefused, match="env-42"):
            use_case(ready_archive(lease), sender, repository).execute(
                lease, replace(SIGN, signature_id="env-42"), draft=True
            )
        assert sender.sent == [] and repository.signatures == {}

    @pytest.mark.parametrize("missing", [DocumentKind.LEASE, DocumentKind.CAUTION_ACT])
    def test_documents_must_be_generated_first(self, missing):
        lease = lease_with_guarantor()
        archive = ready_archive(lease)
        del archive.stored[(lease.id, missing)]
        sender, repository = RecordingEnvelopeSender(), InMemoryLeaseRepository()

        with pytest.raises(SignatureRequestRefused, match=missing.value):
            use_case(archive, sender, repository).execute(lease, SIGN)
        assert sender.sent == []
        assert repository.signatures[lease.id] == (SignatureStatus.FAILED, "")  # demande laissée ouverte

    def test_signer_without_email_fails_before_anything_is_sent(self):
        lease = make_lease(guarantor=physical_guarantor())  # garant sans mail
        sender, repository = RecordingEnvelopeSender(), InMemoryLeaseRepository()
        with pytest.raises(SignatureNotPossible):
            use_case(ready_archive(lease), sender, repository).execute(lease, SIGN)
        assert sender.sent == []
        assert repository.signatures[lease.id][0] is SignatureStatus.FAILED

    def test_sending_failure_is_recorded_except_for_a_draft(self):
        lease = lease_with_guarantor()
        repository = InMemoryLeaseRepository()
        failing = use_case(ready_archive(lease), RecordingEnvelopeSender(failing=True), repository)
        with pytest.raises(SignatureError):
            failing.execute(lease, SIGN, draft=True)
        assert repository.signatures == {}
        with pytest.raises(SignatureError):
            failing.execute(lease, SIGN)
        assert repository.signatures[lease.id][0] is SignatureStatus.FAILED

    def test_sent_envelope_that_cannot_be_recorded_names_its_id(self):
        class BrokenRepository(InMemoryLeaseRepository):
            def record_signature_status(self, lease_id, status, envelope_id=""):
                raise RuntimeError("Notion indisponible")

        lease = lease_with_guarantor()
        with pytest.raises(EnvelopeSentButNotRecorded, match="envelope-1"):
            use_case(ready_archive(lease), repository=BrokenRepository()).execute(lease, SIGN)


class TestSignatureMode:
    def build(self, loaded, sender, archive, repository=None):
        repository = repository or InMemoryLeaseRepository()
        repository.loaded = loaded
        renderer = RecordingRenderer()
        from src.application.generate_documents import GenerateLeaseDocuments, GenerateReceipts
        from tests.unit.application.test_use_cases import make_sender

        return ProcessPendingRequests(
            repository,
            GenerateLeaseDocuments(renderer, archive, FixedRentIndices(rent_index()), FixedClock(date(2026, 9, 1))),
            GenerateReceipts(renderer, archive),
            make_sender(archive, None, repository),
            request_signature=RequestLeaseSignature(archive, sender, repository, LANDLORD),
        ), renderer

    def test_signature_mode_only_sends_envelopes(self):
        lease = lease_with_guarantor()
        archive, sender = ready_archive(lease), RecordingEnvelopeSender()
        other = make_lease(id="other")
        loaded = LoadedLeases(
            [PendingLease(lease, replace(SIGN, generate_lease=True)), PendingLease(other, PendingRequests(generate_lease=True))],
            rejected=[RejectedLease("page-9", "Jean Incomplet", "chambre manquante", PendingRequests(generate_lease=True))],
        )
        application, renderer = self.build(loaded, sender, archive)

        report = application.run(signature=True)

        assert report.ok and report.processed == 1  # la ligne rejetée ne demande pas de signature
        assert renderer.rendered == []  # aucune génération dans ce mode
        assert len(sender.sent) == 1

    def test_default_mode_never_sends_envelopes(self):
        lease = lease_with_guarantor()
        archive, sender = ready_archive(lease), RecordingEnvelopeSender()
        application, _ = self.build(LoadedLeases([PendingLease(lease, SIGN)]), sender, archive)
        assert application.run().ok
        assert sender.sent == []

    def test_errors_are_isolated_and_rejected_signature_rows_reported(self):
        good, bad = lease_with_guarantor(), make_lease(id="bad", guarantor=physical_guarantor())
        archive = ready_archive(good)
        archive.add_stored(bad, DocumentKind.LEASE)
        rejected = RejectedLease("page-9", "Jean Incomplet", "chambre manquante", SIGN)
        loaded = LoadedLeases([PendingLease(bad, SIGN), PendingLease(good, SIGN)], rejected=[rejected])
        sender = RecordingEnvelopeSender()
        application, _ = self.build(loaded, sender, archive)

        report = application.run(signature=True, draft=True)

        assert report.processed == 1 and len(report.errors) == 2
        assert sender.sent[0][1] is True

    @pytest.mark.parametrize("kwargs", [{"signature": True, "sending_only": True}, {"draft": True}])
    def test_incompatible_modes_are_refused(self, kwargs):
        application, _ = self.build(LoadedLeases(), RecordingEnvelopeSender(), InMemoryArchive())
        with pytest.raises(ValueError):
            application.run(**kwargs)
