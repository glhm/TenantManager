from datetime import date
from decimal import Decimal

import pytest
import requests

from src.application.ports import RentIndexUnavailable
from src.domain.rent_index import RentIndex
from src.infrastructure.insee import IRL_SERIES_URL, InseeRentIndexSource, parse_observations

# Réponse SDMX de la BDM, réduite et avec des valeurs inventées.
SDMX = b"""<?xml version="1.0" encoding="UTF-8"?>
<message:StructureSpecificData xmlns:message="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message">
  <message:DataSet>
    <Series IDBANK="001515333" FREQ="T" TITLE_FR="Indice de reference des loyers (IRL)">
      <Obs TIME_PERIOD="2026-Q3" OBS_VALUE="146.10" OBS_STATUS="A" OBS_QUAL="DEF" DATE_JO="2026-10-16"/>
      <Obs TIME_PERIOD="2026-Q2" OBS_VALUE="145.2" OBS_STATUS="A" OBS_QUAL="DEF" DATE_JO="2026-07-12"/>
    </Series>
  </message:DataSet>
</message:StructureSpecificData>"""


class FakeResponse:
    def __init__(self, content=SDMX, status_code=200):
        self.content, self.status_code = content, status_code


class FakeSession:
    def __init__(self, response=None, error=None):
        self.calls, self.response, self.error = [], response or FakeResponse(), error

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.error:
            raise self.error
        return self.response


class TestParse:
    def test_reads_quarter_value_and_publication_date(self):
        assert parse_observations(SDMX) == [
            RentIndex(2026, 3, Decimal("146.10"), date(2026, 10, 16)),
            RentIndex(2026, 2, Decimal("145.2"), date(2026, 7, 12)),
        ]

    @pytest.mark.parametrize("xml", [
        b"<pas du xml",
        b"<root/>",
        b'<root><Obs TIME_PERIOD="2026-Q3" OBS_VALUE="146.1"/></root>',  # sans date de parution
        b'<root><Obs TIME_PERIOD="2026-S2" OBS_VALUE="146.1" DATE_JO="2026-10-16"/></root>',
        b'<root><Obs TIME_PERIOD="2026-Q3" OBS_VALUE="NA" DATE_JO="2026-10-16"/></root>',
    ])
    def test_an_unreadable_answer_stops_everything(self, xml):
        with pytest.raises(RentIndexUnavailable):
            parse_observations(xml)


class TestSource:
    def test_downloads_once_the_last_observations_of_the_irl_series(self):
        session = FakeSession()
        source = InseeRentIndexSource(session=session)
        assert source.published() == source.published()
        assert session.calls == [(IRL_SERIES_URL, {"lastNObservations": 8})]

    def test_network_and_http_errors_are_translated(self):
        with pytest.raises(RentIndexUnavailable, match="injoignable"):
            InseeRentIndexSource(session=FakeSession(error=requests.ConnectionError("down"))).published()
        with pytest.raises(RentIndexUnavailable, match="HTTP 503"):
            InseeRentIndexSource(session=FakeSession(FakeResponse(b"", 503))).published()
