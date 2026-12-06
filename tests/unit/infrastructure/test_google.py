import base64
import email
import re
from datetime import date
from itertools import count

import httplib2
import pytest
from googleapiclient.errors import HttpError

from src.application.messages import Attachment, Document, DocumentKind, Email
from src.application.ports import MailDeliveryError
from src.domain.clauses import CautionMention
from src.domain.lease import LeaseType
from src.domain.period import Month
from src.infrastructure.google.docs_renderer import GoogleDocsRenderer, replace_requests
from src.infrastructure.google.drive_archive import FOLDER_MIME, ArchiveError, GoogleDriveArchive
from src.infrastructure.google.gmail import GmailMailer, to_raw_message
from src.infrastructure.google.naming import document_name, file_label, receipt_pattern
from src.domain.money import Money
from src.infrastructure.google.templates import TEMPLATE_PLACEHOLDERS, amount, build_placeholders
from tests.factories import make_lease, rent_index, visale_guarantor

LEASE_WITH_DEPARTURE = make_lease(arrival=date(2025, 9, 10), departure=date(2026, 6, 15))


def documents_of_every_kind():
    lease = LEASE_WITH_DEPARTURE
    yield Document(DocumentKind.LEASE, lease, rent_index=rent_index())
    yield Document(DocumentKind.LEASE, make_lease(guarantor=visale_guarantor(), lease_type=LeaseType.STUDENT), rent_index=rent_index())
    yield Document(DocumentKind.LEASE, make_lease(guarantor=None), rent_index=rent_index())
    yield Document(DocumentKind.CAUTION_ACT, lease, rent_index=rent_index())
    yield Document(DocumentKind.DEPOSIT_CERTIFICATE, lease)
    for month in (Month(2025, 9), Month(2025, 10), Month(2026, 6)):
        yield Document(DocumentKind.RECEIPT, lease, lease.receipt_for(month))


class TestPlaceholders:
    @pytest.mark.parametrize("document", list(documents_of_every_kind()), ids=lambda d: d.kind.name)
    def test_every_placeholder_of_the_real_template_is_filled(self, document):
        values = build_placeholders(document)
        assert TEMPLATE_PLACEHOLDERS[document.kind] <= set(values)
        unresolved = {k: v for k, v in values.items() if "{{" in v}
        assert unresolved == {}

    def test_lease_values(self):
        values = build_placeholders(Document(DocumentKind.LEASE, make_lease(arrival=date(2025, 9, 10)), rent_index=rent_index()))
        assert values["DATE_CONTRAT"] == "10 Septembre 2025"
        assert values["DATE_FIN"] == "9 Septembre 2026"
        assert values["MONTANT_LOYER"] == "320,00"
        assert values["MONTANT_TOTAL"] == "408,50"
        assert values["MONTANT_TOTAL_LETTRES"] == "quatre cent huit euros et cinquante centimes"
        assert values["MENAGE"] == "8,50"
        assert values["PRORATA_TOTAL_CC"] == "285,95"
        assert values["TOTAL_1ER_MOIS"] == "925,95"
        assert values["MONTANT_GARANTIES"] == "640,00"
        assert values["DUREE_CONTRAT"] == "1 an"
        assert "Paul Martin" in values["LA_CAUTION"] and "Rennes" in values["CAUTIONNEMENT"]

    def test_caution_act_states_the_cap_in_figures_and_in_words(self):
        values = build_placeholders(Document(DocumentKind.CAUTION_ACT, make_lease(), rent_index=rent_index()))
        assert values["MONTANT_MAX_CAUTION"] == "39216"
        assert values["MONTANT_MAX_CAUTION_LETTRES"] == "trente-neuf mille deux cent seize euros"

    def test_caution_act_details_rent_and_charges(self):
        """Art. 22-1 loi 89-462 : l'acte indique le montant du loyer ; il le donne hors charges, charges à part."""
        assert {"MONTANT_LOYER", "MONTANT_CHARGES", "MONTANT_TOTAL"} <= TEMPLATE_PLACEHOLDERS[DocumentKind.CAUTION_ACT]
        values = build_placeholders(Document(DocumentKind.CAUTION_ACT, make_lease(), rent_index=rent_index()))
        assert (values["MONTANT_LOYER"], values["MONTANT_CHARGES"]) == ("320,00", amount(make_lease().rent.charges.total))

    def test_caution_act_prints_the_numbered_lines_between_one_pair_of_quotes(self):
        lease = make_lease()
        printed = build_placeholders(Document(DocumentKind.CAUTION_ACT, lease, rent_index=rent_index()))["MENTION_CAUTION"]
        lines = CautionMention.for_lease(lease).lines
        assert printed.split("\n") == [f"{n}. " + ("« " if n == 1 else "") + s + (" »" if n == len(lines) else "")
                                       for n, s in enumerate(lines, start=1)]
        assert printed.startswith("1. « Je me porte caution solidaire de Jeanne Dupont\n2. et m'engage")
        assert printed.endswith("8. ou qu'il divise ses poursuites entre les cautions. »")

    @pytest.mark.parametrize("kind", [DocumentKind.LEASE, DocumentKind.CAUTION_ACT])
    def test_lease_and_act_cite_the_reference_rent_index(self, kind):
        index = rent_index(year=2026, quarter=3, value="146.10", published=date(2026, 10, 16))
        values = build_placeholders(Document(kind, make_lease(), rent_index=index))
        assert (values["IRL_TRIMESTRE"], values["IRL_DATE_JO"], values["IRL_VALEUR"]) == (
            "3ᵉ trimestre 2026", "16 Octobre 2026", "146,10")

    def test_first_quarter_is_written_premier(self):
        values = build_placeholders(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index(quarter=1)))
        assert values["IRL_TRIMESTRE"] == "1ᵉʳ trimestre 2026"

    def test_lease_without_rent_index_is_not_generated(self):
        with pytest.raises(ValueError, match="IRL"):
            build_placeholders(Document(DocumentKind.LEASE, make_lease()))

    def test_no_mention_without_physical_guarantor(self):
        values = build_placeholders(Document(DocumentKind.LEASE, make_lease(guarantor=visale_guarantor()), rent_index=rent_index()))
        assert values["MENTION_CAUTION"] == ""

    def test_measures_are_plain_french_numbers_the_template_carries_the_unit(self):
        values = build_placeholders(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index()))
        assert (values["SURFACE_HABITABLE"], values["SURFACE_CHAMBRE"], values["VOLUME_HABITABLE"]) == (
            "95,5", "9,10", "23,29",
        )

    def test_amounts_use_a_decimal_comma_and_no_thousands_separator(self):
        assert amount(Money.of("1048.5")) == "1048,50"

    def test_student_lease_with_visale(self):
        lease = make_lease(guarantor=visale_guarantor(), lease_type=LeaseType.STUDENT)
        values = build_placeholders(Document(DocumentKind.LEASE, lease, rent_index=rent_index()))
        assert values["TYPE_BAIL_MEUBLE"] == "Bail Etudiant"
        assert values["DUREE_CONTRAT"] == "9 mois"
        assert values["LA_CAUTION"] == "" and "visale" in values["CAUTIONNEMENT"]

    def test_move_out_receipt_details_the_prorata(self):
        receipt = LEASE_WITH_DEPARTURE.receipt_for(Month(2026, 6))
        values = build_placeholders(Document(DocumentKind.RECEIPT, LEASE_WITH_DEPARTURE, receipt))
        assert values["SOMME_DUE"] == "204,25"
        assert values["JOUR_FIN_QUITTANCE"] == "15"
        assert values["NOMBRE_JOUR_MOIS"] == "30"
        assert "(15 / 30 * 408,50), soit 204,25 euros" in values["PARAGRAPHE_DETAIL_REGLEMENT_QUITTANCES"]

    def test_full_month_receipt_has_no_detail(self):
        receipt = LEASE_WITH_DEPARTURE.receipt_for(Month(2025, 10))
        values = build_placeholders(Document(DocumentKind.RECEIPT, LEASE_WITH_DEPARTURE, receipt))
        assert values["SOMME_DUE"] == "408,50"
        assert values["PARAGRAPHE_DETAIL_REGLEMENT_QUITTANCES"] == ""

    def test_replace_requests_wrap_keys_in_double_braces(self):
        [request] = replace_requests({"NOM_LOCATAIRE": "Jeanne"})
        assert request["replaceAllText"]["containsText"] == {"text": "{{NOM_LOCATAIRE}}", "matchCase": True}


class TestNaming:
    def test_receipt_name_keeps_the_historical_convention(self):
        receipt = LEASE_WITH_DEPARTURE.receipt_for(Month(2025, 10))
        name = document_name(Document(DocumentKind.RECEIPT, LEASE_WITH_DEPARTURE, receipt))
        assert name == "Quittance--Jeanne_Dupont--20251008--320v00--88v50"

    def test_receipt_pattern_matches_only_the_month_and_the_tenant(self):
        pattern = receipt_pattern(LEASE_WITH_DEPARTURE, Month(2026, 3))  # mois < 10 : zéro initial
        assert pattern.match("Quittance--Jeanne_Dupont--20260308--320v00--88v50")
        assert not pattern.match("Quittance--Jeanne_Dupont--20260408--320v00--88v50")
        assert not pattern.match("Quittance--Jeanne_Dupontel--20260308--320v00--88v50")

    def test_file_label(self):
        assert file_label("Marie, Claire DURAND") == "Marie_Claire_DURAND"
        assert file_label("Anne D'Arc") == "Anne_D_Arc"

    def test_lease_documents_names(self):
        lease = make_lease()
        assert document_name(Document(DocumentKind.LEASE, lease, rent_index=rent_index())) == "Bail_location_Jeanne_Dupont"
        assert document_name(Document(DocumentKind.CAUTION_ACT, lease, rent_index=rent_index())) == "Acte_de_caution_solidaire_Jeanne_Dupont"


class _Request:
    def __init__(self, result):
        self._result = result

    def execute(self):
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class FakeDrive:
    """Drive en mémoire : assez pour exercer la logique des adaptateurs."""

    def __init__(self):
        self.items = {}
        self.calls = []
        self._ids = count(1)

    def add(self, name, parent, mime="application/pdf", content=b"%PDF"):
        item_id = f"id{next(self._ids)}"
        self.items[item_id] = {"name": name, "parent": parent, "mime": mime, "content": content}
        return item_id

    def files(self):
        return self

    def copy(self, fileId, body):
        self.calls.append(("copy", fileId))
        self.copied_names = getattr(self, "copied_names", []) + [body["name"]]
        return _Request({"id": self.add(body["name"], "root", "doc")})

    def export(self, fileId, mimeType):
        self.calls.append(("export", fileId))
        return _Request(b"%PDF-exported")

    def delete(self, fileId):
        self.calls.append(("delete", fileId))
        self.items.pop(fileId, None)
        return _Request(None)

    def create(self, body, media_body=None, fields=None):
        content = media_body.getbytes(0, media_body.size()) if media_body else b""
        return _Request({"id": self.add(body["name"], body["parents"][0], body["mimeType"], content)})

    def update(self, fileId, body=None, media_body=None, fields=None):
        self.calls.append(("update", fileId))
        item = self.items[fileId]
        if media_body is not None:
            item["content"] = media_body.getbytes(0, media_body.size())
        if body and body.get("trashed"):
            item["trashed"] = True
        return _Request({"id": fileId})

    def get(self, fileId, fields=None):
        item = self.items[fileId]
        return _Request({"id": fileId, "name": item["name"], "mimeType": item["mime"], "trashed": item.get("trashed", False)})

    def get_media(self, fileId):
        return _Request(self.items[fileId]["content"])

    def list(self, q, fields, pageSize=None, pageToken=None):
        parent = re.search(r"'([^']+)' in parents", q).group(1)
        name = re.search(r"name = '((?:[^'\\]|\\.)+)'", q)
        mime = re.search(r"mimeType = '([^']+)'", q)
        files = [
            {"id": i, "name": f["name"]}
            for i, f in self.items.items()
            if f["parent"] == parent
            and not f.get("trashed")
            and (not name or f["name"] == re.sub(r"\\(.)", r"\1", name.group(1)))
            and (not mime or f["mime"] == mime.group(1))
        ]
        return _Request({"files": files})


class FakeDocs:
    def __init__(self, failing=False):
        self.updates = []
        self.failing = failing

    def documents(self):
        return self

    def batchUpdate(self, documentId, body):
        self.updates.append((documentId, body["requests"]))
        return _Request(RuntimeError("quota Docs") if self.failing else {})


TEMPLATES = {kind: f"template-{kind.name}" for kind in DocumentKind}


class TestDocsRenderer:
    def test_copies_fills_exports_then_deletes_the_temporary_copy(self):
        drive, docs = FakeDrive(), FakeDocs()
        pdf = GoogleDocsRenderer(drive, docs, TEMPLATES).render(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index()))

        assert pdf == b"%PDF-exported"
        copy_id = docs.updates[0][0]
        assert drive.calls == [("copy", "template-LEASE"), ("export", copy_id), ("delete", copy_id)]
        assert drive.copied_names == ["Bail_location_Jeanne_Dupont"]  # devient le titre du PDF

    def test_temporary_copy_is_deleted_even_when_filling_fails(self):
        drive = FakeDrive()
        with pytest.raises(RuntimeError):
            GoogleDocsRenderer(drive, FakeDocs(failing=True), TEMPLATES).render(
                Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index())
            )
        assert drive.calls[-1][0] == "delete"


class TestDriveArchive:
    def archive(self, drive):
        return GoogleDriveArchive(drive, leases_folder_id="baux", property_folders={"property-1": "bien"})

    def test_receipts_go_to_property_year_recettes_at(self):
        drive = FakeDrive()
        lease = LEASE_WITH_DEPARTURE
        receipt = lease.receipt_for(Month(2025, 10))
        self.archive(drive).store(Document(DocumentKind.RECEIPT, lease, receipt), b"%PDF-octobre")

        folders = {i: f for i, f in drive.items.items() if f["mime"] == FOLDER_MIME}
        by_name = {f["name"]: (i, f["parent"]) for i, f in folders.items()}
        assert by_name["2025"][1] == "bien"
        assert by_name["Recettes"][1] == by_name["2025"][0]
        assert by_name["AT"][1] == by_name["Recettes"][0]
        [pdf] = [f for f in drive.items.values() if f["mime"] == "application/pdf"]
        assert pdf["parent"] == by_name["AT"][0] and pdf["content"] == b"%PDF-octobre"

    def test_lease_documents_go_to_the_leases_folder(self):
        drive = FakeDrive()
        self.archive(drive).store(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index()), b"%PDF")
        [item] = drive.items.values()
        assert item["parent"] == "baux"

    @pytest.mark.parametrize("kind", [DocumentKind.LEASE, DocumentKind.CAUTION_ACT, DocumentKind.DEPOSIT_CERTIFICATE])
    def test_regenerating_a_lease_document_replaces_it_in_place(self, kind):
        drive = FakeDrive()
        archive = self.archive(drive)
        document = Document(kind, LEASE_WITH_DEPARTURE)
        archive.store(document, b"%PDF-v1")
        [first_id] = drive.items
        archive.store(document, b"%PDF-v2")

        assert list(drive.items) == [first_id]  # même fichier Drive : lien et historique conservés
        assert drive.items[first_id]["content"] == b"%PDF-v2"

    def test_regenerating_trashes_duplicates_left_by_the_old_code(self):
        drive = FakeDrive()
        name = document_name(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index()))
        kept, duplicate = drive.add(name, "baux"), drive.add(name, "baux")
        other_tenant = drive.add("Bail_location_Paul_Martin", "baux")

        self.archive(drive).store(Document(DocumentKind.LEASE, make_lease(), rent_index=rent_index()), b"%PDF-new")

        assert drive.items[kept]["content"] == b"%PDF-new"
        assert drive.items[duplicate].get("trashed") is True  # corbeille, pas suppression définitive
        assert not drive.items[other_tenant].get("trashed")
        assert len(drive.items) == 3

    def test_name_with_apostrophe_is_escaped_in_the_drive_query(self):
        drive = FakeDrive()
        drive.add("Bail_l'exemple", "baux")
        [found] = self.archive(drive)._list("baux", name="Bail_l'exemple")
        assert found.name == "Bail_l'exemple"

    def test_find_and_delete_only_touch_the_given_month(self):
        drive = FakeDrive()
        archive = self.archive(drive)
        lease = LEASE_WITH_DEPARTURE
        for month in (Month(2026, 3), Month(2026, 4)):
            archive.store(Document(DocumentKind.RECEIPT, lease, lease.receipt_for(month)), b"%PDF")

        [march] = archive.find_receipts(lease, Month(2026, 3))
        assert archive.download(march) == b"%PDF"
        assert archive.delete_receipts(lease, Month(2026, 3)) == 1
        assert archive.find_receipts(lease, Month(2026, 3)) == []
        assert len(archive.find_receipts(lease, Month(2026, 4))) == 1

    def test_find_a_generated_lease_document(self):
        drive = FakeDrive()
        archive = self.archive(drive)
        lease = make_lease()
        assert archive.find(Document(DocumentKind.LEASE, lease, rent_index=rent_index())) is None
        archive.store(Document(DocumentKind.LEASE, lease, rent_index=rent_index()), b"%PDF-bail")
        drive.add("Bail_location_Paul_Martin", "baux")

        found = archive.find(Document(DocumentKind.LEASE, lease, rent_index=rent_index()))
        assert found.name == "Bail_location_Jeanne_Dupont"
        assert archive.download(found) == b"%PDF-bail"
        assert archive.find(Document(DocumentKind.CAUTION_ACT, lease, rent_index=rent_index())) is None

    def test_property_annexes_come_from_the_configured_ids_in_order(self):
        drive = FakeDrive()
        diagnostics = drive.add("Diagnostics.pdf", "annexes")
        notice = drive.add("Notice.pdf", "annexes")
        archive = GoogleDriveArchive(drive, "baux", {}, property_annexes={"property-1": [diagnostics, notice]})

        annexes = archive.property_annexes(make_lease())
        assert [a.name for a in annexes] == ["Diagnostics.pdf", "Notice.pdf"]
        assert archive.download(annexes[1]) == b"%PDF"

    def test_property_without_annexes_or_with_a_trashed_annex_is_an_explicit_error(self):
        drive = FakeDrive()
        with pytest.raises(ArchiveError, match="Aucune annexe"):
            GoogleDriveArchive(drive, "baux", {}).property_annexes(make_lease())
        trashed = drive.add("Diagnostics.pdf", "annexes")
        drive.items[trashed]["trashed"] = True
        with pytest.raises(ArchiveError, match="Diagnostics.pdf"):
            GoogleDriveArchive(drive, "baux", {}, {"property-1": [trashed]}).property_annexes(make_lease())

    def test_unknown_property_folder_is_an_explicit_error(self):
        archive = GoogleDriveArchive(FakeDrive(), "baux", property_folders={})
        with pytest.raises(ArchiveError, match="Aucun dossier Drive"):
            archive.find_receipts(make_lease(), Month(2026, 3))


class FakeGmail:
    def __init__(self, error=None):
        self.sent, self.error = [], error

    def users(self):
        return self

    def messages(self):
        return self

    def send(self, userId, body):
        self.sent.append(body["raw"])
        return _Request(self.error or {"id": "msg-1"})


class TestGmail:
    def test_builds_a_mime_message_with_the_pdf_attachment(self):
        raw = to_raw_message(Email("t@example.com", "Quittance", "Bonjour", Attachment.pdf("Quittance--X", b"%PDF")))
        message = email.message_from_bytes(base64.urlsafe_b64decode(raw))
        assert message["To"] == "t@example.com"
        [attachment] = [p for p in message.walk() if p.get_filename()]
        assert attachment.get_filename() == "Quittance--X.pdf"
        assert attachment.get_payload(decode=True) == b"%PDF"

    def test_api_error_becomes_a_mail_delivery_error(self):
        error = HttpError(httplib2.Response({"status": 500}), b"boom")
        with pytest.raises(MailDeliveryError):
            GmailMailer(FakeGmail(error)).send(Email("t@example.com", "s", "b"))
