"""IRL publiés par l'INSEE : service web SDMX de la Banque de données macroéconomiques (BDM).

Accès libre, sans compte ni clé. Série 001515333 « Indice de référence des loyers (IRL) ». Chaque
observation donne le trimestre (`TIME_PERIOD` = « 2026-Q3 »), la valeur (`OBS_VALUE`) et la date de
parution au Journal officiel (`DATE_JO`).
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Sequence

import requests

from src.application.ports import RentIndexSource, RentIndexUnavailable
from src.domain.rent_index import RentIndex

IRL_SERIES_URL = "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/001515333"
LAST_OBSERVATIONS = 8  # deux ans : l'indice de référence est l'un des tout derniers

_PERIOD = re.compile(r"^(\d{4})-Q([1-4])$")


class InseeRentIndexSource(RentIndexSource):
    """Lit les derniers IRL au premier appel, puis les garde pour la durée du programme."""

    def __init__(self, session: Optional[requests.Session] = None, timeout: float = 30) -> None:
        self._session = session or requests.Session()
        self._timeout = timeout
        self._indices: Optional[List[RentIndex]] = None

    def published(self) -> Sequence[RentIndex]:
        if self._indices is None:
            self._indices = parse_observations(self._download())
        return self._indices

    def _download(self) -> bytes:
        try:
            response = self._session.get(IRL_SERIES_URL, params={"lastNObservations": LAST_OBSERVATIONS},
                                         timeout=self._timeout)
        except requests.RequestException as error:
            raise RentIndexUnavailable(f"INSEE injoignable pour l'IRL : {error}") from error
        if response.status_code != 200:
            raise RentIndexUnavailable(f"INSEE, lecture de l'IRL : HTTP {response.status_code}")
        return response.content


def parse_observations(xml: bytes) -> List[RentIndex]:
    """Observations SDMX → IRL. Une observation incomplète ou illisible fait échouer toute la lecture :
    mieux vaut ne pas générer le bail que citer un mauvais indice."""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as error:
        raise RentIndexUnavailable(f"INSEE, réponse IRL illisible : {error}") from error
    indices = [_index(obs.attrib) for obs in root.iter() if obs.tag.rsplit("}", 1)[-1] == "Obs"]
    if not indices:
        raise RentIndexUnavailable("INSEE : aucun IRL dans la réponse")
    return indices


def _index(attributes: dict) -> RentIndex:
    period = _PERIOD.match(attributes.get("TIME_PERIOD", ""))
    try:
        if period is None:
            raise ValueError(f"trimestre {attributes.get('TIME_PERIOD')!r}")
        return RentIndex(
            year=int(period[1]),
            quarter=int(period[2]),
            value=Decimal(attributes["OBS_VALUE"]),
            published=date.fromisoformat(attributes["DATE_JO"]),
        )
    except (KeyError, ValueError, InvalidOperation) as error:
        raise RentIndexUnavailable(f"INSEE, IRL illisible ({error}) : {attributes}") from error
