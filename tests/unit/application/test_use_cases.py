from datetime import date

import pytest

from src.application.generate_documents import GenerateLeaseDocuments, GenerateReceipts
from src.application.messages import (
    DocumentKind,
    LoadedLeases,
    PendingLease,
    PendingRequests,
    RejectedLease,
    SendingStatus,
)
from src.application.process_pending_requests import ProcessPendingRequests
from src.application.send_monthly_receipt import SendMonthlyReceipt
from src.domain.parties import Tenant
from src.domain.period import Month
from tests.factories import make_lease, rent_index, visale_guarantor
from tests.fakes import (
    FixedClock,
    FixedRentIndices,
    InMemoryArchive,
    InMemoryLeaseRepository,
    RecordingMailer,
    RecordingRenderer,
)

READY_TO_SEND = PendingRequests(send_receipt=True, sending_status=SendingStatus.READY)


@pytest.fixture
def renderer():
    return RecordingRenderer()


@pytest.fixture
def archive():
    return InMemoryArchive()


@pytest.fixture
def mailer():
    return RecordingMailer()


@pytest.fixture
def repository():
    return InMemoryLeaseRepository()


def make_sender(archive, mailer, repository, today=date(2026, 3, 3)):
    return SendMonthlyReceipt(
        archive, mailer, repository, FixedClock(today), owner_email="owner@example.com", owner_name="Le Bailleur"
    )


class TestGenerateLeaseDocuments:
    def test_physical_guarantor_gets_lease_and_caution_act(self, renderer, archive):
        GenerateLeaseDocuments(renderer, archive, FixedRentIndices(rent_index()), FixedClock(date(2026, 9, 1))).execute(make_lease())
        assert [d.kind for d in archive.documents] == [DocumentKind.LEASE, DocumentKind.CAUTION_ACT]

    def test_visale_gets_only_the_lease(self, renderer, archive):
        GenerateLeaseDocuments(renderer, archive, FixedRentIndices(rent_index()), FixedClock(date(2026, 9, 1))).execute(make_lease(guarantor=visale_guarantor()))
        assert [d.kind for d in archive.documents] == [DocumentKind.LEASE]


    def test_lease_and_act_cite_the_last_index_published_on_generation_day(self, renderer, archive):
        old = rent_index(quarter=1, published=date(2026, 4, 16))
        current = rent_index(quarter=2, published=date(2026, 7, 12))
        future = rent_index(quarter=3, published=date(2026, 10, 16))
        GenerateLeaseDocuments(renderer, archive, FixedRentIndices(old, future, current),
                               FixedClock(date(2026, 9, 1))).execute(make_lease())
        assert [d.rent_index for d in renderer.rendered] == [current, current]


class TestGenerateReceipts:
    def test_generates_deposit_certificate_and_one_receipt_per_occupied_month(self, renderer, archive):
        lease = make_lease(arrival=date(2025, 9, 10))
        generated = GenerateReceipts(renderer, archive).execute(lease, [2025])
        assert generated == 4
        assert archive.documents[0].kind is DocumentKind.DEPOSIT_CERTIFICATE
        assert [d.receipt.month.month for d in archive.documents[1:]] == [9, 10, 11, 12]

    def test_regenerating_replaces_instead_of_duplicating(self, renderer, archive):
        lease = make_lease(arrival=date(2025, 9, 10))
        use_case = GenerateReceipts(renderer, archive)
        use_case.execute(lease, [2025])
        use_case.execute(lease, [2025])
        assert len(archive.find_receipts(lease, Month(2025, 10))) == 1

    def test_deletes_receipts_after_departure(self, renderer, archive):
        lease = make_lease(arrival=date(2025, 9, 10), departure=date(2026, 6, 15))
        archive.add_receipt(lease, Month(2026, 8))  # quittance générée avant que le départ soit connu
        GenerateReceipts(renderer, archive).execute(lease, [2026])
        assert archive.find_receipts(lease, Month(2026, 8)) == []
        assert len(archive.find_receipts(lease, Month(2026, 6))) == 1


class TestSendMonthlyReceipt:
    def test_sends_the_receipt_of_the_current_month_and_records_success(self, archive, mailer, repository):
        lease = make_lease()
        archive.add_receipt(lease, Month(2026, 3), b"%PDF-mars")
        status = make_sender(archive, mailer, repository).execute(lease)

        assert status is SendingStatus.SUCCESS
        assert repository.statuses[lease.id] is SendingStatus.SUCCESS
        [email] = mailer.sent
        assert email.to == "jeanne@example.com"
        assert email.subject == "Quittance de loyer 03 2026 Jeanne Dupont"
        assert email.attachment.content == b"%PDF-mars"
        assert email.attachment.filename.endswith(".pdf")

    @pytest.mark.parametrize("copies", [0, 2])
    def test_missing_or_duplicated_receipt_alerts_the_owner(self, archive, mailer, repository, copies):
        lease = make_lease()
        for _ in range(copies):
            archive.add_receipt(lease, Month(2026, 3))
        status = make_sender(archive, mailer, repository).execute(lease)

        assert status is SendingStatus.FAILURE
        assert repository.statuses[lease.id] is SendingStatus.FAILURE
        [alert] = mailer.sent
        assert alert.to == "owner@example.com"
        assert "03/2026" in alert.body

    def test_tenant_without_email_alerts_the_owner(self, archive, mailer, repository):
        lease = make_lease(tenant=Tenant(full_name="Sans Mail"))
        archive.add_receipt(lease, Month(2026, 3))
        assert make_sender(archive, mailer, repository).execute(lease) is SendingStatus.FAILURE
        assert mailer.sent[0].to == "owner@example.com"

    def test_mail_failure_is_recorded(self, archive, repository):
        lease = make_lease()
        archive.add_receipt(lease, Month(2026, 3))
        status = make_sender(archive, RecordingMailer(failing=True), repository).execute(lease)
        assert status is SendingStatus.FAILURE
        assert repository.statuses[lease.id] is SendingStatus.FAILURE


class TestProcessPendingRequests:
    def build(self, loaded, renderer, archive, mailer, repository):
        repository.loaded = loaded
        return ProcessPendingRequests(
            repository,
            GenerateLeaseDocuments(renderer, archive, FixedRentIndices(rent_index()), FixedClock(date(2026, 9, 1))),
            GenerateReceipts(renderer, archive),
            make_sender(archive, mailer, repository),
        )

    def test_dispatches_each_request_to_its_use_case(self, renderer, archive, mailer, repository):
        lease = make_lease(arrival=date(2026, 1, 1))
        archive.add_receipt(lease, Month(2026, 3))
        requests = PendingRequests(
            generate_lease=True,
            generate_receipts=True,
            send_receipt=True,
            receipt_years=(2026,),
            sending_status=SendingStatus.READY,
        )
        report = self.build(LoadedLeases([PendingLease(lease, requests)]), renderer, archive, mailer, repository).run()

        assert report.ok and report.processed == 1
        kinds = [d.kind for d in archive.documents]
        assert DocumentKind.LEASE in kinds and DocumentKind.RECEIPT in kinds
        assert repository.statuses[lease.id] is SendingStatus.SUCCESS

    def test_sending_only_mode_generates_nothing(self, renderer, archive, mailer, repository):
        lease = make_lease()
        archive.add_receipt(lease, Month(2026, 3))
        requests = PendingRequests(generate_lease=True, send_receipt=True, sending_status=SendingStatus.READY)
        self.build(LoadedLeases([PendingLease(lease, requests)]), renderer, archive, mailer, repository).run(
            sending_only=True
        )
        assert renderer.rendered == []
        assert len(mailer.sent) == 1

    def test_receipt_is_not_sent_unless_status_is_ready(self, renderer, archive, mailer, repository):
        lease = make_lease()
        archive.add_receipt(lease, Month(2026, 3))
        requests = PendingRequests(send_receipt=True, sending_status=SendingStatus.SUCCESS)
        self.build(LoadedLeases([PendingLease(lease, requests)]), renderer, archive, mailer, repository).run()
        assert mailer.sent == []

    def test_rejected_lease_waiting_for_its_receipt_alerts_the_owner(self, renderer, archive, mailer, repository):
        rejected = RejectedLease("page-9", "Jean Incomplet", "chambre manquante", READY_TO_SEND)
        report = self.build(LoadedLeases(rejected=[rejected]), renderer, archive, mailer, repository).run()

        assert not report.ok
        assert repository.statuses["page-9"] is SendingStatus.FAILURE
        assert "chambre manquante" in mailer.sent[0].body

    def test_one_failing_lease_does_not_stop_the_others(self, renderer, archive, mailer, repository):
        class ExplodingRenderer(RecordingRenderer):
            def render(self, document):
                if document.lease.id == "broken":
                    raise RuntimeError("API Google en échec")
                return super().render(document)

        broken, fine = make_lease(id="broken"), make_lease(id="fine")
        requests = PendingRequests(generate_lease=True)
        loaded = LoadedLeases([PendingLease(broken, requests), PendingLease(fine, requests)])
        report = self.build(loaded, ExplodingRenderer(), archive, mailer, repository).run()

        assert report.processed == 1
        assert len(report.errors) == 1
        assert {d.lease.id for d in archive.documents} == {"fine"}
