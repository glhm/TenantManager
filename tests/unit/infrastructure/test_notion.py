import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from src.application.messages import SendingStatus, SignatureStatus
from src.domain.lease import LeaseType
from src.domain.measures import Area, Volume
from src.domain.money import Money
from src.domain.parties import PhysicalGuarantor, VisaleGuarantor
from src.infrastructure.french import amount_in_words, format_date, parse_date, parse_month
from src.infrastructure.notion import mappers, schema
from src.infrastructure.notion.client import NotionClient
from src.infrastructure.notion.properties import NotionPage
from src.infrastructure.notion.repository import PENDING_FILTER, NotionLeaseRepository
from tests import notion_pages as np

SNAPSHOT = json.loads((Path(__file__).parents[2] / "fixtures" / "notion_schema.json").read_text())


def constants(cls):
    return {value for key, value in vars(cls).items() if key.isupper()}


@pytest.mark.parametrize(
    "names, database",
    [
        (schema.Tenants, "Locataires"),
        (schema.Properties, "Biens"),
        (schema.Rooms, "Chambres"),
        (schema.Guarantors, "Garants"),
        (schema.Rents, "Loyers"),
    ],
)
def test_every_property_name_exists_in_the_real_notion_schema(names, database):
    assert constants(names) <= set(SNAPSHOT[database])


def test_select_options_exist_in_the_real_notion_schema():
    options = SNAPSHOT["_select_options"]
    assert constants(schema.LeaseTypeOptions) <= set(options["TypeDeBail"])
    assert constants(schema.GuaranteeOptions) <= set(options["Garantie"])
    assert constants(schema.SendingStatusOptions) <= set(options["EnvoiQuittanceResult"])
    assert constants(schema.SignatureStatusOptions) <= set(options["SignatureStatut"])


@pytest.mark.parametrize(
    "value, expected",
    [
        ("80", "quatre-vingts euros"),
        ("81", "quatre-vingt-un euros"),
        ("71", "soixante et onze euros"),
        ("200", "deux cents euros"),
        ("1280", "mille deux cent quatre-vingts euros"),
        ("39216", "trente-neuf mille deux cent seize euros"),
        ("1", "un euro"),
        ("408.50", "quatre cent huit euros et cinquante centimes"),
        ("100.01", "cent euros et un centime"),
        ("2000000", "deux millions d'euros"),
    ],
)
def test_amount_in_words_follows_french_spelling(value, expected):
    assert amount_in_words(Money.of(value)) == expected


def test_french_month_parsing_tolerates_case_and_accents():
    assert parse_month("Février") == parse_month("fevrier") == parse_month(" FÉVRIER ") == 2
    with pytest.raises(ValueError):
        parse_month("Brumaire")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("28 février 2026", date(2026, 2, 28)),
        ("28 Septembre 2027", date(2027, 9, 28)),
        ("23 aôut 2026", date(2026, 8, 23)),  # faute de frappe réelle, tolérée
        ("1er mars 2026", date(2026, 3, 1)),
        (" 06  septembre 2007 ", date(2007, 9, 6)),
        ("09/09/2026", date(2026, 9, 9)),
    ],
)
def test_french_dates_are_parsed(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw, error", [("31 juin 2025", "inexistante"), ("fin septembre", "illisible")])
def test_impossible_or_unreadable_dates_are_rejected(raw, error):
    with pytest.raises(ValueError, match=error):
        parse_date(raw)


def test_dates_are_formatted_the_same_way_everywhere():
    assert format_date(date(2026, 2, 28)) == "28 Février 2026"


def build(tenant=None, rent=None, guarantor="default", room=None):
    return mappers.to_lease(
        NotionPage(tenant or np.tenant_page()),
        property_page=NotionPage(np.property_page()),
        room_page=NotionPage(room or np.room_page()),
        rent_page=NotionPage(rent or np.rent_page()),
        guarantor_page=NotionPage(np.guarantor_page()) if guarantor == "default" else guarantor,
    )


class TestLeaseMapping:
    def test_maps_a_complete_row_to_the_lease_aggregate(self):
        lease = build()
        assert lease.id == "tenant-1"
        assert lease.tenant.full_name == "Jeanne Dupont"
        assert lease.tenant.email == "jeanne@example.com"
        assert lease.occupancy.start == date(2025, 9, 10)
        assert lease.occupancy.end is None
        assert lease.lease_type is LeaseType.FURNISHED
        assert lease.rent.total == Money.of("408.5")
        assert lease.property.address == "8 rue Exemple, 75011 Paris"
        assert lease.room.area == Area(Decimal("10.07"))  # « 10,07 » dans Notion
        assert lease.room.volume == Volume(Decimal("27.27"))  # « 27.27 » dans Notion
        assert lease.property.living_area == Area(Decimal("81.83"))
        assert isinstance(lease.guarantor, PhysicalGuarantor)
        assert lease.guarantor.email == "paul@example.com"
        assert lease.contractual_end == date(2026, 9, 9)  # « 9 septembre 2026 » dans Notion

    def test_reads_the_tenant_phone(self):
        assert build().tenant.phone == ""
        assert build(np.tenant_page(Téléphone=np.phone("06 00 00 00 00"))).tenant.phone == "06 00 00 00 00"

    def test_reads_departure_from_numeric_month(self):
        lease = build(np.tenant_page(**{
            "{JOUR_DEPART}": np.number(15), "{MOIS_DEPART}": np.number(6), "{ANNEE_DEPART}": np.number(2026),
        }))
        assert lease.occupancy.end == date(2026, 6, 15)

    def test_visale_guarantee_reads_the_tenant_row(self):
        lease = build(
            np.tenant_page(**{"Garantie": np.select("Visale"), "{N_VISALE}": np.text("V123")}), guarantor=None
        )
        assert lease.guarantor == VisaleGuarantor(visa_number="V123")

    def test_student_lease(self):
        assert build(np.tenant_page(TypeDeBail=np.select("Etudiant"))).lease_type is LeaseType.STUDENT

    def test_multi_segment_text_is_read_entirely(self):
        lease = build(np.tenant_page(MENTION_SPECIALE_LOYER=np.text("Loyer ", "révisé", " en juillet")))
        assert lease.special_rent_clause == "Loyer révisé en juillet"

    @pytest.mark.parametrize(
        "overrides, reason",
        [
            ({"{ANNEE_ARRIVEE}": np.number(None)}, "date d'arrivée incomplète"),
            ({"{MOIS_ARRIVEE}": np.text("Brumaire")}, "Mois inconnu"),
            ({"{JOUR_DEPART}": np.number(15)}, "date de départ incomplète"),
            ({"TypeDeBail": np.select("Saisonnier")}, "type de bail inconnu"),
            ({"TypeDeBail": np.select(None)}, "type de bail non renseigné"),
            ({"Garantie": np.select(None)}, "garantie non renseignée"),
            ({"Garantie": np.select("Bancaire")}, "garantie inconnue"),
            ({"{NOM_LOCATAIRE}": np.title("")}, "doit avoir un nom"),
            ({"{DATE_FIN}": np.text("31 juin 2025")}, "date de fin du bail : Date inexistante"),
            ({"{DATE_FIN}": np.text("1 janvier 2025")}, "antérieure à l'arrivée"),
        ],
    )
    def test_incomplete_rows_raise_an_explicit_error(self, overrides, reason):
        with pytest.raises(mappers.NotionMappingError, match=reason):
            build(np.tenant_page(**overrides))

    @pytest.mark.parametrize("raw", ["13 m²", "", "environ 12", "NaN", "-3"])
    def test_measures_must_be_plain_positive_numbers(self, raw):
        with pytest.raises(mappers.NotionMappingError, match="surface de la chambre|Surface invalide"):
            build(room=np.room_page(**{"{SURFACE_CHAMBRE}": np.text(raw)}))

    def test_physical_guarantee_without_guarantor_page_is_rejected(self):
        with pytest.raises(mappers.NotionMappingError, match="garantie physique"):
            build(guarantor=None)

    def test_inconsistent_charges_total_is_rejected(self):
        with pytest.raises(mappers.NotionMappingError, match="charges incohérent"):
            build(rent=np.rent_page(charges_total=90))


class TestRequestsMapping:
    def test_reads_checkboxes_years_and_status(self):
        requests = mappers.to_requests(NotionPage(np.tenant_page(**{
            "EnvoyerQuittance": np.checkbox(True),
            "EnvoiQuittanceResult": np.select("Reinit"),
        })))
        assert requests.generate_lease and not requests.generate_receipts
        assert requests.receipt_years == (2025, 2026)
        assert requests.wants_receipt_sent

    def test_reads_the_signature_request(self):
        requests = mappers.to_requests(NotionPage(np.tenant_page(**{
            "EnvoyerSignature": np.checkbox(True),
            "SignatureId": np.text("env-42"),
        })))
        assert requests.send_for_signature
        assert requests.signature_id == "env-42"
        assert not mappers.to_requests(NotionPage(np.tenant_page())).send_for_signature

    def test_missing_relation_is_reported(self):
        page = NotionPage(np.tenant_page(**{"🛏️ Chambres": np.relation()}))
        with pytest.raises(mappers.NotionMappingError, match="chambre"):
            mappers.related_ids(page)

    def test_visale_does_not_fetch_a_guarantor_page(self):
        page = NotionPage(np.tenant_page(Garantie=np.select("Visale")))
        assert mappers.related_ids(page).guarantor is None


class FakeNotionClient:
    def __init__(self, rows, pages):
        self.rows, self.pages = rows, pages
        self.queries, self.fetched, self.updates = [], [], []

    def query_database(self, database_id, filter=None):
        self.queries.append((database_id, filter))
        return self.rows

    def get_page(self, page_id):
        self.fetched.append(page_id)
        return self.pages[page_id]

    def update_page(self, page_id, properties):
        self.updates.append((page_id, properties))


class TestRepository:
    def pages(self):
        return {p["id"]: p for p in (np.property_page(), np.room_page(), np.rent_page(), np.guarantor_page())}

    def test_loads_pending_rows_and_shares_related_pages(self):
        rows = [np.tenant_page("tenant-1"), np.tenant_page("tenant-2")]
        client = FakeNotionClient(rows, self.pages())
        loaded = NotionLeaseRepository(client, "db-locataires").load_pending()

        assert client.queries == [("db-locataires", PENDING_FILTER)]
        assert [p.lease.id for p in loaded.pending] == ["tenant-1", "tenant-2"]
        assert sorted(client.fetched) == ["guarantor-1", "property-1", "rent-1", "room-1"]  # une fois chacune

    def test_incomplete_row_is_rejected_with_its_requests(self):
        broken = np.tenant_page("tenant-3", **{
            "💲 Loyers": np.relation(),
            "EnvoyerQuittance": np.checkbox(True),
            "EnvoiQuittanceResult": np.select("Reinit"),
        })
        loaded = NotionLeaseRepository(FakeNotionClient([broken], self.pages()), "db").load_pending()

        [rejected] = loaded.rejected
        assert (rejected.lease_id, rejected.label) == ("tenant-3", "Jeanne Dupont")
        assert "loyer" in rejected.reason
        assert rejected.requests.wants_receipt_sent

    def test_records_sending_status_by_option_name(self):
        client = FakeNotionClient([], {})
        NotionLeaseRepository(client, "db").record_sending_status("tenant-1", SendingStatus.SUCCESS)
        assert client.updates == [("tenant-1", {"EnvoiQuittanceResult": {"select": {"name": "Success"}}})]

    def test_sent_signature_keeps_the_envelope_id_and_closes_the_request(self):
        client = FakeNotionClient([], {})
        NotionLeaseRepository(client, "db").record_signature_status("tenant-1", SignatureStatus.SENT, "env-42")
        assert client.updates == [("tenant-1", {
            "SignatureStatut": {"select": {"name": "Envoyé"}},
            "SignatureId": {"rich_text": [{"text": {"content": "env-42"}}]},
            "EnvoyerSignature": {"checkbox": False},
        })]

    def test_failed_signature_leaves_the_request_open(self):
        client = FakeNotionClient([], {})
        NotionLeaseRepository(client, "db").record_signature_status("tenant-1", SignatureStatus.FAILED)
        assert client.updates == [("tenant-1", {"SignatureStatut": {"select": {"name": "Échec"}}})]

    def test_a_signature_request_alone_makes_the_row_pending(self):
        assert {"property": "EnvoyerSignature", "checkbox": {"equals": True}} in PENDING_FILTER["or"]


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.headers, self.responses, self.calls = {}, list(responses), []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs.get("json")))
        return FakeResponse(self.responses.pop(0))


def test_client_follows_pagination():
    session = FakeSession([
        {"results": [{"id": "a"}], "has_more": True, "next_cursor": "c1"},
        {"results": [{"id": "b"}], "has_more": False},
    ])
    pages = NotionClient("token", session=session).query_database("db", filter={"x": 1})
    assert [p["id"] for p in pages] == ["a", "b"]
    assert session.calls[1][2]["start_cursor"] == "c1"
    assert session.headers["Notion-Version"] == "2022-06-28"
