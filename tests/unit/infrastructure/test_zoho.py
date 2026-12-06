import json
import re
from dataclasses import replace
from itertools import combinations

import pytest
import requests

from src.application.messages import EnvelopeDocument, SignatureEnvelope
from src.application.ports import SignatureError
from src.domain.clauses import CautionMention
from src.domain.parties import Landlord
from src.domain.signature import EnvelopePart, SignaturePlan, SignerRole
from src.infrastructure.zoho import layout
from src.infrastructure.zoho.client import ZohoCredentials, ZohoSignClient, ZohoSignError
from src.infrastructure.zoho.envelope_sender import ZohoEnvelopeSender
from tests.factories import make_lease, physical_guarantor, visale_guarantor

TENANT, GUARANTOR, LANDLORD = SignerRole.TENANT, SignerRole.GUARANTOR, SignerRole.LANDLORD
OWNER = Landlord(full_name="Marc Bailleur", email="bailleur@example.com")
CREDENTIALS = ZohoCredentials("https://accounts.example", "https://sign.example", "id", "secret", "refresh")
LEASE_PAGES, ACT_PAGES, NOTICE_PAGES = 10, 2, 17


def plan(guarantor="physical", tenant_phone=""):
    if guarantor == "physical":
        guarantor = replace(physical_guarantor(), email="paul@example.com", phone="06 11 22 33 44")
    lease = make_lease(guarantor=guarantor)
    lease = replace(lease, tenant=replace(lease.tenant, phone=tenant_phone))
    return SignaturePlan.for_lease(lease, OWNER)


def placed(the_plan):
    docs = [layout.PlacedDocument(EnvelopePart.LEASE, "doc-lease", LEASE_PAGES)]
    if the_plan.part(EnvelopePart.CAUTION_ACT):
        docs.append(layout.PlacedDocument(EnvelopePart.CAUTION_ACT, "doc-act", ACT_PAGES))
    docs.append(layout.PlacedDocument(EnvelopePart.ANNEX, "doc-notice", NOTICE_PAGES))
    return docs


def fields(the_plan):
    action_ids = {s.role: f"action-{s.role.name}" for s in the_plan.signers}
    return layout.fields_for(the_plan, placed(the_plan), action_ids)


def all_fields(result, role=None):
    roles = [role] if role else list(result)
    return [f for r in roles for group in result[r].values() for f in group]


class TestLayout:
    def test_initials_on_every_page_except_the_lease_signature_page(self):
        result = fields(plan())
        for role in (TENANT, GUARANTOR, LANDLORD):
            assert layout.initial_count(result, role, "doc-lease") == LEASE_PAGES - 1
            assert layout.initial_count(result, role, "doc-act") == ACT_PAGES
        last_page = [f for f in all_fields(result) if f["document_id"] == "doc-lease" and f["page_no"] == LEASE_PAGES - 1]
        assert {f["field_type_name"] for f in last_page} == {"Signature", "Date", "Attachment"}

    def test_annexes_are_initialled_by_tenant_and_guarantor_in_percent_of_the_page(self):
        result = fields(plan())
        assert layout.initial_count(result, TENANT, "doc-notice") == NOTICE_PAGES
        assert layout.initial_count(result, GUARANTOR, "doc-notice") == NOTICE_PAGES
        assert layout.initial_count(result, LANDLORD, "doc-notice") == 0
        annex = [f for f in all_fields(result) if f["document_id"] == "doc-notice"]
        assert all("x_value" in f and "x_coord" not in f for f in annex)

    def test_every_page_of_every_annex_is_initialled_by_tenant_and_guarantor(self):
        the_plan = plan()
        documents = placed(the_plan) + [layout.PlacedDocument(EnvelopePart.ANNEX, "doc-diagnostics", 63)]
        result = layout.fields_for(the_plan, documents, {s.role: f"action-{s.role.name}" for s in the_plan.signers})
        for document_id, pages in (("doc-notice", NOTICE_PAGES), ("doc-diagnostics", 63)):
            for role in (TENANT, GUARANTOR):
                initialled = sorted(f["page_no"] for f in result[role]["image_fields"]
                                    if f["document_id"] == document_id and f["field_type_name"] == "Initial")
                assert initialled == list(range(pages))  # dernière page comprise
        names = [f["field_name"] for f in all_fields(result)]
        assert len(names) == len(set(names))

    def test_each_identity_document_is_asked_once_tenant_on_the_lease_guarantor_on_the_act(self):
        result = fields(plan())
        attachments = {role: [f["document_id"] for f in result[role]["file_fields"]] for role in result}
        assert attachments == {TENANT: ["doc-lease"], GUARANTOR: ["doc-act"], LANDLORD: []}
        assert all(f["is_mandatory"] for role in result for f in result[role]["file_fields"])

    def test_date_cannot_be_edited_and_names_come_from_the_document(self):
        all_ = all_fields(fields(plan()))
        dates = [f for f in all_ if f["field_type_name"] == "Date"]
        assert dates and all(f["text_property"]["is_read_only"] for f in dates)  # clé dans text_property (code 9043)
        assert not [f for f in all_ if f["field_type_name"] in ("Name", "Email")]  # en lecture seule, ils restent vides

    def test_signature_blocks(self):
        result = fields(plan())
        signatures = {(f["document_id"], role): f["y_coord"]
                      for role in result for f in result[role]["image_fields"] if f["field_type_name"] == "Signature"}
        assert signatures == {
            ("doc-lease", LANDLORD): 74 + 16, ("doc-lease", TENANT): 175 + 16, ("doc-lease", GUARANTOR): 277 + 16,
            ("doc-act", GUARANTOR): 643 + 16,
        }
        attachments = {(f["document_id"], role) for role in result for f in result[role]["file_fields"]}
        assert attachments == {("doc-lease", TENANT), ("doc-act", GUARANTOR)}
        dates = [f for f in all_fields(result) if f["field_type_name"] == "Date"]
        assert all(f["date_format"] == "dd/MM/yyyy" and f["text_property"]["is_fixed_width"] for f in dates)

    def test_guarantor_copies_each_line_of_the_mention_in_its_own_blue_field(self):
        the_plan = plan()
        result = fields(the_plan)
        lines = the_plan.part(EnvelopePart.CAUTION_ACT).mention.lines
        typed = result[GUARANTOR]["text_fields"]
        assert [f["field_name"] for f in typed] == [f"Ligne {n}" for n in range(1, len(lines) + 1)]
        assert [f["description_tooltip"] for f in typed] == list(lines)  # la ligne reste en infobulle
        assert all(f["field_type_name"] == "Textfield" and f["is_mandatory"] for f in typed)
        assert all(f["text_property"]["font_color"] == "1F4E9F" for f in typed)  # « le texte en bleu » de l'acte
        assert [f["validation"] for f in typed] == [layout.exact_copy(s, n) for n, s in enumerate(lines, 1)]
        assert {(f["document_id"], f["page_no"]) for f in typed} == {("doc-act", ACT_PAGES - 1)}
        # entre le bloc imprimé (fin y 396) et la légende (y 599), au-dessus de la signature
        assert all(396 <= f["y_coord"] and f["y_coord"] + f["abs_height"] <= 599 for f in typed)
        assert result[TENANT]["text_fields"] == result[LANDLORD]["text_fields"] == []

    def test_absolute_positions_are_whole_points(self):
        positions = [f[key] for f in all_fields(fields(plan())) if "x_coord" in f
                     for key in ("x_coord", "y_coord", "abs_width", "abs_height")]
        assert all(isinstance(value, int) for value in positions)  # Zoho refuse 288.0 (code 9011)

    def test_longest_mention_still_fits_above_the_signature_block(self):
        the_plan = plan()
        act = the_plan.part(EnvelopePart.CAUTION_ACT)
        longest = CautionMention(("x" * CautionMention.MAX_CHARS,) * CautionMention.LINES)
        the_plan = replace(the_plan, parts=tuple(replace(p, mention=longest) if p is act else p for p in the_plan.parts))
        boxes = [(f["x_coord"], f["y_coord"], f["abs_width"], f["abs_height"]) for f in all_fields(fields(the_plan))
                 if f["document_id"] == "doc-act" and f["page_no"] == ACT_PAGES - 1]
        for (x1, y1, w1, h1), (x2, y2, w2, h2) in combinations(boxes, 2):
            assert not (x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1)

    def test_with_visale_two_initials_and_no_act(self):
        result = fields(plan(guarantor=visale_guarantor()))
        assert set(result) == {TENANT, LANDLORD}
        assert {f["document_id"] for f in all_fields(result)} == {"doc-lease", "doc-notice"}
        assert layout.initial_count(result, TENANT, "doc-lease") == LEASE_PAGES - 1

    def test_no_two_fields_overlap_on_a_page(self):
        result = fields(plan())
        boxes = {}
        for f in all_fields(result):
            if "x_coord" in f:
                key = (f["document_id"], f["page_no"])
                boxes.setdefault(key, []).append((f["x_coord"], f["y_coord"], f["abs_width"], f["abs_height"], f["field_name"]))
        for page_boxes in boxes.values():
            for (x1, y1, w1, h1, n1), (x2, y2, w2, h2, n2) in combinations(page_boxes, 2):
                overlap = x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1
                assert not overlap, f"{n1} chevauche {n2}"

    def test_every_field_stays_inside_an_a4_page_and_below_the_zoho_banner(self):
        for f in all_fields(fields(plan())):
            if "x_coord" in f:
                assert f["x_coord"] + f["abs_width"] <= 595 and f["y_coord"] + f["abs_height"] <= 842
                assert f["y_coord"] >= 40  # bandeau Zoho en haut de page (y 6 à 34)

    def test_act_with_an_unexpected_page_count_is_refused(self):
        the_plan = plan()
        docs = [layout.PlacedDocument(EnvelopePart.LEASE, "l", 10), layout.PlacedDocument(EnvelopePart.CAUTION_ACT, "a", 3)]
        ids = {s.role: "x" for s in the_plan.signers}
        with pytest.raises(ValueError, match="remesurer"):
            layout.fields_for(the_plan, docs, ids)

    def test_field_names_are_unique(self):
        names = [f["field_name"] for f in all_fields(fields(plan()))]
        assert len(names) == len(set(names))

    def test_field_names_tell_the_signer_what_to_do(self):
        result = fields(plan())  # l'app mobile affiche le nom dans le champ vide, pas l'infobulle
        assert [f["field_name"] for f in result[GUARANTOR]["file_fields"]] == ["Pièce d'identité du garant (recto verso)"]
        assert [f["field_name"] for f in result[TENANT]["file_fields"]] == ["Pièce d'identité du locataire (recto verso)"]
        dates = [f["field_name"] for f in result[TENANT]["date_fields"]]
        assert dates == [f"Date du locataire, bail n° 1, page {LEASE_PAGES}"]

    def test_attachment_tooltip_asks_for_the_identity_document(self):
        result = fields(plan())  # sans infobulle, Zoho affiche « Charger une pièce jointe »
        tooltips = [f["description_tooltip"] for role in (TENANT, GUARANTOR) for f in result[role]["file_fields"]]
        assert tooltips == [layout.ID_TOOLTIP] * 2
        assert layout.ID_TOOLTIP.startswith("Chargez votre pièce d'identité")
        assert len(layout.ID_TOOLTIP) <= 100  # limite de Zoho mesurée


    def test_initial_tooltip_is_plural(self):
        result = fields(plan())  # sans infobulle, Zoho affiche « Entrez votre initiale. »
        tooltips = {f["description_tooltip"] for role in result for f in result[role]["image_fields"]
                    if f["field_type_name"] == "Initial"}
        assert tooltips == {"Entrez vos initiales."}

class TestExactCopy:
    LINE = "et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire"

    def matches(self, typed, line=LINE):
        return re.fullmatch(layout.exact_copy(line, 7)["validation_regex"], typed) is not None

    def test_zoho_custom_validation(self):
        validation = layout.exact_copy(self.LINE, 7)
        assert validation["validation_type"] == "CUSTOM"
        assert validation["validation_error_message"] == "Recopiez la ligne 7 exactement, accents et ponctuation compris."

    @pytest.mark.parametrize("typed", [
        LINE,
        "et reconnais ne pouvoir exiger du bailleur qu\u2019il poursuive d\u2019abord le locataire",  # iPhone
        "et reconnais  ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire",
        " et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire ",
    ])
    def test_accepts_the_same_line(self, typed):
        assert self.matches(typed)

    @pytest.mark.parametrize("typed", [
        "Et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire",
        "et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire.",
        "et reconnais ne pas pouvoir exiger du bailleur qu'il poursuive d'abord le locataire",
        "et reconnais ne pouvoir exiger du bailleur qu'il poursuive dabord le locataire",
        "et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire et plus",
        "",
    ])
    def test_refuses_anything_else(self, typed):
        assert not self.matches(typed)

    def test_quotes_of_the_first_and_last_lines_may_be_typed_or_not(self):
        first = "Je me porte caution solidaire de Jeanne Dupont"
        assert self.matches(first, first) and self.matches("« Je me porte caution solidaire de Jeanne Dupont", first)
        last = "ou qu'il divise ses poursuites entre les cautions."
        assert self.matches(last, last) and self.matches("ou qu'il divise ses poursuites entre les cautions. »", last)

    def test_the_comma_ending_a_line_is_required(self):
        line = "dans la limite de la somme de 39216 euros, principal et accessoires compris,"
        assert self.matches(line, line)
        assert not self.matches(line[:-1], line)

    def test_longest_line_stays_within_zoho_limits(self):
        line = "Je reconnais qu'il l'a d'abord : " + "a b " * 40
        line = line[:CautionMention.MAX_CHARS]
        validation = layout.exact_copy(line, 8)
        assert len(validation["validation_regex"]) <= layout.REGEX_MAX == 255
        assert len(validation["validation_error_message"]) <= layout.ERROR_MESSAGE_MAX

    def test_figures_letters_and_accents_must_be_exact(self):
        figures = "dans la limite de la somme de 39216 euros, principal et accessoires compris,"
        assert not self.matches("dans la limite de la somme de 39 216 euros, principal et accessoires compris,", figures)
        assert not self.matches("dans la limite de la somme de 39216 euros, principal et accessoires compris.", figures)
        letters = "soit en toutes lettres : trente-neuf mille deux cent seize euros,"
        assert self.matches("soit en toutes lettres: trente-neuf mille deux cent seize euros,", letters)
        assert not self.matches("soit en toutes lettres : trente neuf mille deux cent seize euros,", letters)
        accents = "et m'engage à payer au bailleur ce que lui doit le locataire en cas de défaillance de celui-ci,"
        assert not self.matches(accents.replace("défaillance", "defaillance"), accents)


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code, self.text = body, status, json.dumps(body)

    def json(self):
        return self.body


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def token(value="tok-1", expires_in=3600):
    return FakeResponse({"access_token": value, "expires_in": expires_in})


def ok(**requests_body):
    return FakeResponse({"code": 0, "status": "success", "requests": requests_body})


class TestClient:
    def test_token_is_reused_until_it_expires(self):
        now = [0.0]
        session = FakeSession(token("tok-1"), ok(), ok(), token("tok-2"), ok())
        client = ZohoSignClient(CREDENTIALS, session=session, clock=lambda: now[0])
        client.get_request("r1")
        client.get_request("r1")
        now[0] = 3600
        client.get_request("r1")
        auth = [kw["headers"]["Authorization"] for method, url, kw in session.calls if "/api/" in url]
        assert auth == ["Zoho-oauthtoken tok-1", "Zoho-oauthtoken tok-1", "Zoho-oauthtoken tok-2"]
        assert session.calls[0][2]["data"]["grant_type"] == "refresh_token"

    def test_create_sends_the_request_as_json_and_every_file(self):
        session = FakeSession(token(), ok(request_id="r1"))
        created = ZohoSignClient(CREDENTIALS, session=session).create_request(
            {"request_name": "Bail"}, [("BAIL.pdf", b"%PDF-1"), ("ACTE.pdf", b"%PDF-2")])
        method, url, kwargs = session.calls[1]
        assert (method, url) == ("POST", "https://sign.example/api/v1/requests")
        assert json.loads(kwargs["data"]["data"]) == {"requests": {"request_name": "Bail"}}
        assert [f[1][0] for f in kwargs["files"]] == ["BAIL.pdf", "ACTE.pdf"]
        assert created == {"request_id": "r1"}

    def test_testing_flag_is_sent_once_as_a_form_field(self):
        session = FakeSession(token(), ok(), ok())
        client = ZohoSignClient(CREDENTIALS, session=session)
        client.submit("r1", testing=True)
        client.submit("r1")
        assert session.calls[1][2]["data"] == {"testing": "true"}
        assert session.calls[2][2]["data"] is None
        assert "params" not in session.calls[1][2]

    def test_zoho_errors_are_translated(self):
        session = FakeSession(token(), FakeResponse({"code": 12000, "status": "failure", "message": "Buy credits"}, 400))
        with pytest.raises(ZohoSignError, match="crédits Zoho Sign épuisés") as error:
            ZohoSignClient(CREDENTIALS, session=session).submit("r1")
        assert isinstance(error.value, SignatureError)

    def test_refused_token_and_network_errors(self):
        session = FakeSession(FakeResponse({"error": "invalid_code"}, 400))
        with pytest.raises(ZohoSignError, match="invalid_code") as error:
            ZohoSignClient(CREDENTIALS, session=session).get_request("r1")
        assert "secret" not in str(error.value) and "refresh" not in str(error.value)
        session = FakeSession(token(), requests.ConnectionError("down"))
        with pytest.raises(ZohoSignError, match="injoignable"):
            ZohoSignClient(CREDENTIALS, session=session).get_request("r1")

    def test_incomplete_credentials_are_rejected(self):
        with pytest.raises(ValueError, match="refresh_token"):
            ZohoCredentials("https://a", "https://s", "id", "secret", "")


class FakeZohoClient:
    """Répond comme Zoho : actions dans l'ordre, noms de documents sans `.pdf`."""

    def __init__(self, fail_on=None):
        self.created, self.updated, self.submitted, self.fail_on = None, None, [], fail_on

    def create_request(self, request, files):
        self.created = (request, files)
        return {
            "request_id": "req-1",
            "actions": [{"action_id": f"a{i}", "recipient_email": a["recipient_email"]}
                        for i, a in enumerate(request["actions"])],
            "document_ids": [{"document_id": f"d{i}", "document_name": name[:-4], "total_pages": pages}
                             for i, (name, pages) in enumerate(zip([f[0] for f in files], [10, 2, 17]))],
        }

    def update_request(self, request_id, request):
        if self.fail_on == "update":
            raise ZohoSignError("Zoho Sign, pose des champs : refus")
        self.updated = (request_id, request)
        return {}

    def submit(self, request_id, testing=False):
        self.submitted.append((request_id, testing))
        return {}


def envelope(the_plan=None):
    the_plan = the_plan or plan(tenant_phone="06 12 34 56 78")
    documents = [EnvelopeDocument(EnvelopePart.LEASE, "Bail.pdf", b"%PDF")]
    if the_plan.part(EnvelopePart.CAUTION_ACT):
        documents.append(EnvelopeDocument(EnvelopePart.CAUTION_ACT, "Acte.pdf", b"%PDF"))
    documents.append(EnvelopeDocument(EnvelopePart.ANNEX, "Notice.pdf", b"%PDF"))
    return SignatureEnvelope("Bail - Jeanne Dupont", the_plan, tuple(documents), "Merci de signer.")


class TestService:
    def test_creates_places_fields_and_sends(self):
        client = FakeZohoClient()
        request_id = ZohoEnvelopeSender(client, testing=True).send(envelope())

        assert request_id == "req-1"
        request, files = client.created
        assert [f[0] for f in files] == ["Bail.pdf", "Acte.pdf", "Notice.pdf"]
        assert request["is_sequential"] and request["notes"] == "Merci de signer."
        tenant, guarantor, owner = request["actions"]
        assert (tenant["verification_type"], tenant["recipient_countrycode"], tenant["recipient_phonenumber"]) == (
            "SMS", "+33", "612345678")
        assert guarantor["verification_type"] == "SMS"
        assert owner["verification_type"] == "EMAIL" and "recipient_phonenumber" not in owner
        assert [a["signing_order"] for a in request["actions"]] == [1, 1, 2]

        _, update = client.updated
        assert [a["action_id"] for a in update["actions"]] == ["a0", "a1", "a2"]
        initials = [f for f in update["actions"][2]["fields"]["image_fields"] if f["field_type_name"] == "Initial"]
        assert {f["document_id"] for f in initials} == {"d0", "d1"}  # le bailleur ne paraphe pas la notice
        assert client.submitted == [("req-1", True)]

    def test_draft_is_not_sent(self):
        client = FakeZohoClient()
        assert ZohoEnvelopeSender(client).send(envelope(), draft=True) == "req-1"
        assert client.updated is not None and client.submitted == []

    def test_failure_after_creation_names_the_draft_left_in_zoho(self):
        with pytest.raises(ZohoSignError, match="brouillon req-1"):
            ZohoEnvelopeSender(FakeZohoClient(fail_on="update")).send(envelope())

    def test_visale_envelope_has_two_signers(self):
        client = FakeZohoClient()
        ZohoEnvelopeSender(client).send(envelope(plan(guarantor=visale_guarantor())))
        assert [a["recipient_email"] for a in client.created[0]["actions"]] == ["jeanne@example.com", "bailleur@example.com"]


class TestEnvelope:
    def test_lease_and_act_are_required_annexes_are_optional(self):
        the_plan = plan()
        with pytest.raises(ValueError, match="acte de cautionnement"):
            SignatureEnvelope("x", the_plan, (EnvelopeDocument(EnvelopePart.LEASE, "Bail.pdf", b""),))
        SignatureEnvelope("x", the_plan, (EnvelopeDocument(EnvelopePart.LEASE, "Bail.pdf", b""),
                                          EnvelopeDocument(EnvelopePart.CAUTION_ACT, "Acte.pdf", b"")))

    def test_document_names_must_be_unique(self):
        with pytest.raises(ValueError, match="même nom"):
            SignatureEnvelope("x", plan(guarantor=None), (EnvelopeDocument(EnvelopePart.LEASE, "A.pdf", b""),
                                                          EnvelopeDocument(EnvelopePart.ANNEX, "A.pdf", b"")))
