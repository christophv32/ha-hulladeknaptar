"""The Hungarian providers that publish their calendars online, town by town.

``towns.json`` has the towns, so choosing one needs no download. Everything else is read from the
provider: some of them have the days as data, the rest a PDF for each town (see ``pdf.py``).
"""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import date
import html
import json
from pathlib import Path
import re
from typing import Any
import unicodedata
from urllib.parse import unquote, urljoin

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .pdf import NotACalendar, read_pdf
from .schedule import Days

Place = dict[str, str]  # telepules, and what else is needed: utca, korzet, kerulet, hazszam
Question = tuple[str, list[str]]  # name of the field, choices
Years = dict[str, Days]
_HEADERS = {"User-Agent": "HomeAssistant ha-hulladeknaptar (+https://github.com/christophv32/ha-hulladeknaptar)"}
_TIMEOUT = aiohttp.ClientTimeout(total=45)


class PlaceNotFound(Exception):
    """The town, the street or the house is not on the list of the provider any more."""


class NotReadable(Exception):
    """There is a calendar, but not for the whole town, or not in the usual form."""

    def __init__(self, link: str = "") -> None:
        super().__init__(link)
        self.link = link


def plain(text: str) -> str:
    """For comparing names: no accents, no punctuation."""
    text = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def _links(page: str, base: str) -> list[tuple[str, str]]:
    """Text and address of the links."""
    out = []
    for m in re.finditer(r"<a\b[^>]*?\bhref\s*=\s*([\"'])(.*?)\1[^>]*>(.*?)</a>", page, re.I | re.S):
        text = html.unescape(re.sub(r"<[^>]+>", " ", m[3]))
        out.append((re.sub(r"\s+", " ", text).strip(), urljoin(base, html.unescape(m[2]))))
    return out


def _options(page: str, name: str | None = None) -> list[tuple[str, str]]:
    """Value and text of the choices of a <select>, without the empty first one."""
    if name:
        select = re.search(rf"<select\b[^>]*\bname=\"{name}\".*?</select>", page, re.I | re.S)
        page = select[0] if select else ""
    found = re.findall(r"<option\b[^>]*?\bvalue=\"([^\"]*)\"[^>]*>(.*?)</option>", page, re.I | re.S)
    return [(html.unescape(v), html.unescape(t).strip()) for v, t in found if v not in ("", "false") and "válassz" not in t.lower()]


class Client:
    """One visit at a provider, with its own cookies."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar())
        self._unchecked: aiohttp.ClientSession | None = None

    async def request(self, method: str, url: str, **kwargs: Any) -> bytes:
        kwargs["headers"] = {**_HEADERS, **kwargs.get("headers", {})}
        session = self._unchecked or self._session
        try:
            return await self._request(session, method, url, **kwargs)
        except aiohttp.ClientConnectorCertificateError:
            # Some of these servers do not send their whole certificate chain. The calendars are public,
            # there is nothing secret in the request.
            self._unchecked = async_create_clientsession(self.hass, verify_ssl=False, cookie_jar=aiohttp.CookieJar())
            return await self._request(self._unchecked, method, url, **kwargs)

    @staticmethod
    async def _request(session: aiohttp.ClientSession, method: str, url: str, **kwargs: Any) -> bytes:
        async with session.request(method, url, timeout=_TIMEOUT, **kwargs) as response:
            response.raise_for_status()
            return await response.read()

    async def text(self, url: str) -> str:
        return (await self.request("GET", url)).decode("utf-8", "replace")

    async def json(self, url: str, **kwargs: Any) -> Any:
        return json.loads(await self.request("POST" if kwargs else "GET", url, **kwargs))

    def detach(self) -> None:
        for session in (self._session, self._unchecked):
            if session:
                session.detach()


class Provider:
    name = ""
    site = ""
    pdf = False  # read from a PDF: the user has to compare it with the original
    every = 1  # days between two downloads

    async def ask(self, client: Client, place: Place) -> Question | None:
        """What else has to be known about the address?"""
        return None

    async def days(self, client: Client, place: Place, years: Iterable[int]) -> Years:
        """The calendars that have been published. Empty if none of them."""
        raise NotImplementedError


class PdfProvider(Provider):
    pdf = True
    every = 3

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        """Text and address of the links that belong to the town."""
        raise NotImplementedError

    async def days(self, client: Client, place: Place, years: Iterable[int]) -> Years:
        links = await self.documents(client, place)
        out: Years = {}
        failed = ""
        for year in years:
            for url in calendars(links, year):
                try:
                    found, days = await client.hass.async_add_executor_job(read_pdf, await client.request("GET", url))
                except NotACalendar:
                    failed = failed or url
                    continue
                if found == year:
                    for kind, dates in days.items():
                        known = out.setdefault(str(year), {}).setdefault(kind, [])
                        known += [d for d in dates if d not in known]
        if failed and not out:
            raise NotReadable(failed)
        for days in out.values():
            for dates in days.values():
                dates.sort()
        return out

    async def link(self, client: Client, place: Place, year: int) -> str:
        return next(iter(calendars(await self.documents(client, place), year)), self.site)


def calendars(links: Iterable[tuple[str, str]], year: int) -> list[str]:
    """The newest calendar of a year, or both if there is one for each half of it."""
    found: dict[str, str] = {}
    for text, url in links:
        name = unquote(url).rsplit("/", 1)[-1]
        stated = re.findall(r"20\d\d", text) or re.findall(r"20\d\d", name)
        about = plain(f"{text} {name}")
        if str(year) in stated and "napt" in about and not re.search(r"utcalista|lomtal|dijak|edeny", about):
            half = re.search(r"\b(ii?|[12])\b(?= (?:fel|naptar))|felev ([12])\b", about)
            found.setdefault(url, (half[1] or half[2]).replace("ii", "2").replace("i", "1") if half else "")
    urls = list(found)
    halves = [u for u in urls if found[u]]
    return [u for u in urls if not found[u]][-1:] or halves


class ListOfPdfs(PdfProvider):
    """All towns on one page, with a link for each."""

    def __init__(self, name: str, site: str, page: str) -> None:
        self.name, self.site, self.page = name, site, page

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        pages = [self.page]
        if "{year}" in self.page:
            this = date.today().year
            pages = [self.page.format(year=y) for y in (this, this + 1)]
        links = []
        errors = []
        for url in pages:
            try:
                links += self.links(await client.text(url), url)
            except aiohttp.ClientResponseError as err:  # next year's page is not there yet
                errors.append(err)
        if len(errors) == len(pages):
            raise errors[0]
        wanted = plain(place["telepules"])
        mine = [(text, url) for town, text, url in links if plain(town) == wanted]
        if links and not mine:
            raise PlaceNotFound(place["telepules"])
        return mine

    def links(self, page: str, base: str) -> list[tuple[str, str, str]]:
        """Town, text, address"""
        return [(town_of(text), text, url) for text, url in _links(page, base) if ".pdf" in url.lower()]


def town_of(text: str) -> str:
    """``8257 - Badacsonytomaj - Hulladéknaptár - 2027`` or ``Abasár_Hulladéknaptár2027``"""
    town = re.split(r"[\s_–-]*hulladéknaptár", text, maxsplit=1, flags=re.I)[0].strip(" _-–")
    if code := re.match(r"(\d{4})\s*-\s*(.+)", town):
        return f"{code[2]} ({code[1]})"
    return town


class ZoldVolgy(ListOfPdfs):
    """The name of the town stands before the links of the years."""

    def links(self, page: str, base: str) -> list[tuple[str, str, str]]:
        out = []
        for m in re.finditer(r"<p>\s*([^<>]{2,40}?)\s*(<a\b.*?)</p>", page, re.I | re.S):
            out += [(html.unescape(m[1]), f"Hulladéknaptár {text}", url) for text, url in _links(m[2], base) if re.fullmatch(r"20\d\d", text)]
        return out


class TownPages(PdfProvider):
    """A list of towns, and a page for each of them with its documents."""

    def __init__(self, name: str, site: str, page: str, pattern: str, last_page: str = "") -> None:
        self.name, self.site, self.page, self.pattern, self.last_page = name, site, page, pattern, last_page

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        wanted = plain(place["telepules"])
        found = 0
        for number in range(1, 10):
            url = self.page if number == 1 else self.last_page.format(number)
            towns = [(text, link) for text, link in _links(await client.text(url), url) if re.search(self.pattern, link)]
            found += len(towns)
            if link := next((link for text, link in towns if plain(text) == wanted), None):
                return _links(await client.text(link), link)
            if not self.last_page or not towns:
                break
        if found:
            raise PlaceNotFound(place["telepules"])
        raise aiohttp.ClientError(f"No towns on {self.page}")


class Stkh(PdfProvider):
    """The address of the town's page is made of its name."""

    name, site = "STKH Sopron és Térsége", "https://stkh.hu/hulladeknaptar/"
    _SLUGS = {"Jánostelep": "janostelep-kohida-tomalom"}

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        town = place["telepules"]
        url = f"{self.site}{self._SLUGS.get(town) or plain(town).replace(' ', '-')}/"
        try:
            return _links(await client.text(url), url)
        except aiohttp.ClientResponseError as err:
            if err.status == 404:
                raise PlaceNotFound(town) from err
            raise


class Deponia(PdfProvider):
    """A form: town, and in the bigger ones the street."""

    name, site = "Depónia", "https://deponia.hu/telepuleskereso"

    async def _send(self, client: Client, place: Place) -> tuple[list[str], list[tuple[str, str]]]:
        page = await client.text(self.site)
        form = re.search(r"<form\b[^>]*id=\"telepuleskereso-form\".*?</form>", page, re.I | re.S)
        settings = re.search(r"<script type=\"application/json\" data-drupal-selector=\"drupal-settings-json\">(.*?)</script>", page, re.S)
        if not form or not settings:
            raise aiohttp.ClientError("The form has changed")
        town = next((v for v, t in _options(form[0], "telepules") if plain(t) == plain(place["telepules"])), None)
        if not town:
            raise PlaceNotFound(place["telepules"])
        state = json.loads(settings[1])["ajaxPageState"]
        fields = {}
        for tag in re.findall(r"<input\b[^>]*>", form[0], re.I):
            attrs = dict(re.findall(r"\b(name|value)=\"([^\"]*)\"", tag))
            if "name" in attrs:
                fields[attrs["name"]] = html.unescape(attrs.get("value", ""))
        fields |= {
            "telepules": town, "ajax_page_state[theme]": state.get("theme") or "", "ajax_page_state[theme_token]": state.get("theme_token") or "",
            "ajax_page_state[libraries]": state.get("libraries") or "",
        }

        async def post(trigger: str) -> str:
            commands = await client.json(
                f"{self.site}?ajax_form=1", data={**fields, "_triggering_element_name": trigger}, headers={"X-Requested-With": "XMLHttpRequest"})
            for command in commands:
                if command.get("command") == "update_build_id":
                    fields["form_build_id"] = command["new"]
            return "".join(c["data"] for c in commands if isinstance(c.get("data"), str))

        answer = await post("telepules")
        streets = _options(answer, "utca")
        if streets and (street := place.get("utca")):
            value = next((v for v, t in streets if t == street), None)
            if not value:
                raise PlaceNotFound(street)
            fields["utca"] = value
            answer = await post("utca")
        return [t for _, t in streets], _links(answer, self.site)

    async def ask(self, client: Client, place: Place) -> Question | None:
        if "utca" in place:
            return None
        streets, _ = await self._send(client, place)
        return ("utca", streets) if streets else None

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        return (await self._send(client, place))[1]


class Vertikal(Provider):
    """The whole year of every town in one file."""

    name, site = "VERTIKAL Group", "https://ugyfelszolgalat-vertikalgroup.hu/hulladeknaptar"
    url = "https://ugyfelszolgalat-vertikalgroup.hu/media/hulladeknaptar/data-{year}.json"
    _KINDS = {"v": "vegyes", "s": "szelektiv", "z": "zold", "f": "fenyofa"}

    async def _file(self, client: Client, year: int) -> dict[str, Any] | None:
        try:
            return await client.json(self.url.format(year=year))
        except aiohttp.ClientResponseError as err:
            if err.status == 404:
                return None  # not published yet
            raise

    @staticmethod
    def _numbers(data: dict[str, Any], place: Place) -> list[int]:
        town = next((t for t in data["towns"] if t["n"] == place["telepules"]), None)
        if not town:
            raise PlaceNotFound(place["telepules"])
        if not town.get("u"):
            return [town["s"]]
        found = next((s[1] for s in town["u"] if s[0] == place.get("utca")), None)
        if not found:
            raise PlaceNotFound(place.get("utca"))
        return found

    async def ask(self, client: Client, place: Place) -> Question | None:
        year = date.today().year
        data = await self._file(client, year + 1) or await self._file(client, year)
        if not data:
            raise aiohttp.ClientError("No calendar")
        town = next((t for t in data["towns"] if t["n"] == place["telepules"]), {})
        if town.get("u") and "utca" not in place:
            return "utca", [s[0] for s in town["u"]]
        numbers = self._numbers(data, place)
        if len(numbers) > 1 and "korzet" not in place:
            return "korzet", [data["sch"][n]["k"] for n in numbers]
        return None

    async def days(self, client: Client, place: Place, years: Iterable[int]) -> Years:
        out: Years = {}
        for year in years:
            if not (data := await self._file(client, year)):
                continue
            numbers = self._numbers(data, place)
            if len(numbers) > 1:
                numbers = [n for n in numbers if data["sch"][n]["k"] == place.get("korzet")]
                if not numbers:
                    raise PlaceNotFound(place.get("korzet"))
            out[str(year)] = {
                self._KINDS[key]: [date(year, n // 100, n % 100).isoformat() for n in dates]
                for key, dates in data["sch"][numbers[0]]["d"].items() if key in self._KINDS and dates
            }
        return out


def by_year(found: dict[str, list[str]], years: Iterable[int]) -> Years:
    out: Years = {}
    for kind, dates in found.items():
        for iso in dates:
            if int(iso[:4]) in years:
                out.setdefault(iso[:4], {}).setdefault(kind, []).append(iso)
    return out


class Gyhg(Provider):
    """Győr and around, by address."""

    name, site = "GYHG Győr", "https://www.gyhg.hu/hulladeknaptar"
    api = "https://gyhg.bluespot.hu/api/"
    _KINDS = {"leftover": "vegyes", "mixed": "vegyes", "recycle": "szelektiv", "bio": "bio"}

    async def _houses(self, client: Client, place: Place) -> dict[str, int]:
        answer = await client.json(f"{self.api}house_numbers_with_codes", json={"city_name": place["telepules"], "street": place["utca"]})
        houses: dict[str, int] = {}
        for house in answer["data"]:
            number = str(house["house_number"])
            if number in houses:  # a flat and a shop at the same number
                number = f"{number} – {(house.get('address_type') or {}).get('hu') or house['gyhg_account_place_code']}"
            houses.setdefault(number, house["gyhg_account_place_code"])
        return houses

    async def ask(self, client: Client, place: Place) -> Question | None:
        if "utca" not in place:
            answer = await client.json(f"{self.api}streets", json={"city_name": place["telepules"]})
            return "utca", list(answer["data"])
        if "hazszam" not in place:
            return "hazszam", sorted(await self._houses(client, place), key=lambda n: (int((re.match(r"\d+", n) or ["99999"])[0]), n))
        return None

    async def days(self, client: Client, place: Place, years: Iterable[int]) -> Years:
        houses = await self._houses(client, place)
        if place["hazszam"] not in houses:
            raise PlaceNotFound(place["hazszam"])
        answer = await client.json(f"{self.api}get_schedule_from_code?gyhg_account_place_code={houses[place['hazszam']]}")
        found: dict[str, list[str]] = {}
        for key, dates in answer["data"].items():
            if kind := self._KINDS.get(key):
                found.setdefault(kind, []).extend(dates or [])
        return by_year(found, years)


class Budapest(Provider):
    """By address, for the next five weeks."""

    name, site = "MOHU Budapest", "https://mohubudapest.hu/hulladeknaptar"

    async def _post(self, client: Client, handler: str, partial: str, data: dict[str, str]) -> str:
        answer = await client.json(self.site, data=data, headers={
            "X-October-Request-Handler": handler, "X-October-Request-Partials": partial, "X-Requested-With": "XMLHttpRequest"})
        return "".join(v for v in answer.values() if isinstance(v, str))

    async def _streets(self, client: Client, place: Place) -> list[tuple[str, str]]:
        return _options(await self._post(client, "onSelectDistricts", "ajax/publicPlaces", {"district": place["kerulet"][-4:]}))

    async def _numbers(self, client: Client, place: Place) -> list[tuple[str, str]]:
        # the server remembers the district and the street from the requests before
        street = next((v for v, t in await self._streets(client, place) if t == place["utca"]), None)
        if not street:
            raise PlaceNotFound(place["utca"])
        return _options(await self._post(client, "onSavePublicPlace", "ajax/houseNumbers", {"publicPlace": street}))

    async def ask(self, client: Client, place: Place) -> Question | None:
        if "kerulet" not in place:
            return "kerulet", [t for v, t in _options(await client.text(self.site), "district") if v.isdigit()]
        if "utca" not in place:
            return "utca", [t for _, t in await self._streets(client, place)]
        if "hazszam" not in place:
            return "hazszam", [t for _, t in await self._numbers(client, place)]
        return None

    async def days(self, client: Client, place: Place, years: Iterable[int]) -> Years:
        number = next((v for v, t in await self._numbers(client, place) if t == place["hazszam"]), None)
        if not number:
            raise PlaceNotFound(place["hazszam"])
        page = await self._post(client, "onSearch", "ajax/calSearchResults", {"houseNumber": number})
        found: dict[str, list[str]] = {}
        for row in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
            if day := re.search(r"(20\d\d)\.(\d\d)\.(\d\d)", row):
                iso = "-".join(day.groups())
                for word, kind in (("Kommunális", "vegyes"), ("Szelektív", "szelektiv"), ("Zöld", "zold")):
                    if word in row:
                        found.setdefault(kind, []).append(iso)
        return by_year(found, years)


class Dtkh(PdfProvider):
    """The town is chosen by a link, and remembered in a cookie."""

    name, site = "DTkH Duna-Tisza köze", "https://www.dtkh.hu/szolgaltatassal-ellatott-telepulesek"

    async def documents(self, client: Client, place: Place) -> list[tuple[str, str]]:
        towns = [(t, u) for t, u in _links(await client.text(self.site), self.site) if re.search(r"id_city=\d+", u)]
        link = next((u for t, u in towns if plain(t) == plain(place["telepules"])), None)
        if not link:
            raise PlaceNotFound(place["telepules"]) if towns else aiohttp.ClientError("No towns on the page")
        return [(t, u) for t, u in _links(await client.text(link), link) if "/dl/city/" in u]


PROVIDERS: dict[str, Provider] = {
    "budapest": Budapest(),
    "deponia": Deponia(),
    "dtkh": Dtkh(),
    "geo": ListOfPdfs("GEO-Csobánc", "https://geo-tapolca.hu/hulladeknaptarak", "https://geo-tapolca.hu/hulladeknaptarak"),
    "gyhg": Gyhg(),
    "khk": ListOfPdfs("Kisalföldi Hulladékgazdálkodási", "https://kisalfoldikhk.hu/hulladeknaptarak/", "https://kisalfoldikhk.hu/hulladeknaptarak/"),
    "miskolc": ListOfPdfs("MOHU Miskolc", "https://mohumiskolc.hu/", "https://mohumiskolc.hu/a-{year}-evi-hulladeknaptarak/"),
    "siokom": ListOfPdfs("Siókom", "https://www.siokom.hu/jaratterv/", "https://www.siokom.hu/jaratterv/"),
    "stkh": Stkh(),
    "szelektiv": TownPages("Szelektív Nonprofit Kft.", "https://szelektivkft.hu/telepulesek", "https://szelektivkft.hu/telepulesek", r"/telepules/[^#]+$"),
    "vertikal": Vertikal(),
    "zoldvolgy": ZoldVolgy("ZV Zöld Völgy", "https://zoldvolgy.hu/hulladeknaptar/", "https://zoldvolgy.hu/hulladeknaptar/"),
}


def read_towns() -> dict[str, str]:
    """Town -> provider. Reads a file, not for the event loop."""
    data = json.loads((Path(__file__).parent / "towns.json").read_text(encoding="utf-8"))
    return dict(sorted(((town, key) for key, towns in data.items() for town in towns), key=lambda x: plain(x[0])))


async def async_ask(hass: HomeAssistant, key: str, place: Place) -> Question | None:
    client = Client(hass)
    try:
        return await PROVIDERS[key].ask(client, place)
    finally:
        client.detach()


async def async_days(hass: HomeAssistant, key: str, place: Place, years: Iterable[int]) -> Years:
    client = Client(hass)
    try:
        return await PROVIDERS[key].days(client, place, list(years))
    finally:
        client.detach()


async def async_link(hass: HomeAssistant, key: str, place: Place, year: int) -> str:
    """The PDF itself, for comparing."""
    provider = PROVIDERS[key]
    if not isinstance(provider, PdfProvider):
        return provider.site
    client = Client(hass)
    try:
        return await provider.link(client, place, year)
    finally:
        client.detach()


NETWORK_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError)
