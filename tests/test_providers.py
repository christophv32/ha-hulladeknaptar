"""The sites of the providers, with made-up towns in their real structure."""
import json
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.hulladeknaptar import providers as p

from .data import VERTIKAL

DAYS = {"vegyes": ["2027-01-06"], "szelektiv": ["2027-01-07"]}
PDFS = {b"2027": (2027, DAYS), b"2026": (2026, {"vegyes": ["2026-12-30"]})}


@pytest.fixture(autouse=True)
def pdf():
    def read(content):
        if content in PDFS:
            return PDFS[content]
        raise p.NotACalendar

    with patch.object(p, "read_pdf", read):
        yield


def test_towns():
    towns = p.read_towns()
    assert len(towns) > 1200 and set(towns.values()) == set(p.PROVIDERS)
    assert towns["Vác"] == "vertikal" and towns["Csorna"] == "khk"
    names = list(towns)
    assert names.index("Abaújlak") < names.index("Ács") < names.index("Zsira")


def test_which_calendar():
    base = "https://minta.example/"
    links = [
        ("Hulladéknaptár 2026", base + "1066_Minta_Hulladeknaptar2025.pdf"),
        ("Hulladéknaptár 2027 2345_Minta", base + "a/2345_Minta_Hullad%C3%A9knapt%C3%A1r2027.pdf"),
        ("Letöltés: Hulladéknaptár 2027 (PDF)", base + "a/2345_Minta_Hullad%C3%A9knapt%C3%A1r2027.pdf"),
        ("Minta szelektív utcalista 2027", base + "Minta-szelektiv-utcalista-naptar-2027.pdf"),
        ("Lomtalanítási naptár 2027", base + "lom-2027.pdf"),
    ]
    assert p.calendars(links, 2027) == [links[1][1]] and p.calendars(links, 2026) == [links[0][1]] and p.calendars(links, 2028) == []
    halves = [("Minta – 2027. I. félévi hulladéknaptár", base + "1"), ("Minta – 2027. II. félévi hulladéknaptár", base + "2")]
    assert p.calendars(halves, 2027) == [base + "1", base + "2"]


def test_name_of_the_town():
    assert p.town_of("8257 - Badacsonytomaj - Hulladéknaptár - 2027") == "Badacsonytomaj (8257)"
    assert p.town_of("Gyöngyös – Mátraháza Hulladéknaptár2027") == "Gyöngyös – Mátraháza"
    assert p.town_of("Abasár_Hulladéknaptár2027") == "Abasár" and p.town_of("Siófok Cs-v") == "Siófok Cs-v"


async def days(hass, key, years=(2026, 2027), **place):
    return await p.async_days(hass, key, place, years)


BOTH = {"2027": DAYS, "2026": {"vegyes": ["2026-12-30"]}}


@pytest.mark.parametrize(
    ("key", "town", "pages"),
    [
        ("geo", "Mintatomaj (8257)", {"https://geo-tapolca.hu/hulladeknaptarak":
            '<a href="/n/8257_mintatomaj_hulladeknaptar2027.pdf" title="x">8257 - Mintatomaj - Hulladéknaptár - 2027</a>'
            '<a href="/n/8258_mintatomaj_hulladeknaptar2027.pdf">8258 - Mintatomaj - Hulladéknaptár - 2027</a>'
            '<a href="/n/8257_mintatomaj_hulladeknaptar2026.pdf">8257 - Mintatomaj - Hulladéknaptár - 2026</a>',
            "https://geo-tapolca.hu/n/8257_mintatomaj_hulladeknaptar2027.pdf": b"2027",
            "https://geo-tapolca.hu/n/8257_mintatomaj_hulladeknaptar2026.pdf": b"2026"}),
        ("zoldvolgy", "Mintabarakony", {"https://zoldvolgy.hu/hulladeknaptar/":
            '<ul><li><a title="Mintabarakony – Évválasztás" href="/d/Hulladeknaptar-2026.pdf">Mintabarakony</a></li></ul><p>Másfalu <a href="/m26.pdf">2026</a></p>'
            '<p>Mintabarakony <a href="/d/Mintabarakony_Hulladeknaptar-2026.pdf">2026</a> · <a href="/p/Mintabarakony-2027.pdf">2027</a></p>',
            "https://zoldvolgy.hu/d/Mintabarakony_Hulladeknaptar-2026.pdf": b"2026", "https://zoldvolgy.hu/p/Mintabarakony-2027.pdf": b"2027"}),
        ("szelektiv", "Mintakáta", {"https://szelektivkft.hu/telepulesek": '<a href="https://szelektivkft.hu/telepules/mintakata-2255"> Mintakáta </a>',
            "https://szelektivkft.hu/telepules/mintakata-2255":
            '<a href="https://szelektivkft.hu/megtekintes/8">Mintakáta – 2027. évi hulladéknaptár</a><a href="/megtekintes/7">Mintakáta – 2026. évi hulladéknaptár</a>',
            "https://szelektivkft.hu/megtekintes/8": b"2027", "https://szelektivkft.hu/megtekintes/7": b"2026"}),
        ("stkh", "Mintás-Őr", {"https://stkh.hu/hulladeknaptar/mintas-or/":
            '<a href="https://stkh.hu/u/hulladeknaptar-mintas-or-2026-felev-2.pdf">Hulladéknaptár – Mintás-Őr, 2026. II. Félév</a>'
            '<a href="https://stkh.hu/u/9793_Hulladeknaptar2027.pdf"><b>Mintás-Őr</b> – Hulladéknaptár 2027</a>',
            "https://stkh.hu/u/hulladeknaptar-mintas-or-2026-felev-2.pdf": b"2026", "https://stkh.hu/u/9793_Hulladeknaptar2027.pdf": b"2027"}),
        ("dtkh", "Mintatelek", {"https://www.dtkh.hu/szolgaltatassal-ellatott-telepulesek": '<a href="/article-list/15?id_city=4&amp;method=choose_city">Mintatelek</a>',
            "https://www.dtkh.hu/article-list/15?id_city=4&method=choose_city":
            '<a href="/dl/city/1/30_hulladek.pdf">Kommunális hulladékgyűjtés rendje</a><a href="/dl/city/2/9_Hulladeknaptar2025.pdf">Hulladéknaptár 2026</a>'
            '<a href="/dl/city/3/Minta_Hulladeknaptar2027_A4inkjet.pdf">Hulladéknaptár 2027</a>',
            "https://www.dtkh.hu/dl/city/2/9_Hulladeknaptar2025.pdf": b"2026", "https://www.dtkh.hu/dl/city/3/Minta_Hulladeknaptar2027_A4inkjet.pdf": b"2027"}),
    ],
)
async def test_pdf_providers(hass: HomeAssistant, aioclient_mock, key, town, pages):
    for url, answer in pages.items():
        aioclient_mock.get(url, **({"content": answer} if isinstance(answer, bytes) else {"text": answer}))
    assert await days(hass, key, telepules=town) == BOTH
    assert (await p.async_link(hass, key, {"telepules": town}, 2027)) in pages
    if key != "stkh":
        with pytest.raises(p.PlaceNotFound):
            await days(hass, key, telepules="Nincs ilyen")


async def test_page_of_the_year(hass, aioclient_mock, freezer):
    freezer.move_to("2026-12-23")
    aioclient_mock.get("https://mohumiskolc.hu/a-2026-evi-hulladeknaptarak/", status=404)
    aioclient_mock.get("https://mohumiskolc.hu/a-2027-evi-hulladeknaptarak/", text='<a href="/u/3261_Minta_Hulladeknaptar2027-1.pdf">Minta_Hulladéknaptár2027</a>')
    aioclient_mock.get("https://mohumiskolc.hu/u/3261_Minta_Hulladeknaptar2027-1.pdf", content=b"2027")
    assert await days(hass, "miskolc", telepules="Minta") == {"2027": DAYS}


async def test_calendar_that_cannot_be_read(hass, aioclient_mock):
    aioclient_mock.get("https://stkh.hu/hulladeknaptar/minta/", text='<a href="/minta-naptar-2027.pdf">Minta – Hulladéknaptár 2027</a>')
    aioclient_mock.get("https://stkh.hu/minta-naptar-2027.pdf", content=b"other")
    with pytest.raises(p.NotReadable) as err:
        await days(hass, "stkh", telepules="Minta")
    assert err.value.link == "https://stkh.hu/minta-naptar-2027.pdf"


async def test_vertikal(hass, aioclient_mock, freezer):
    freezer.move_to("2026-12-23")
    aioclient_mock.get(p.Vertikal.url.format(year=2027), json=VERTIKAL)
    aioclient_mock.get(p.Vertikal.url.format(year=2026), status=404)
    ask = lambda **place: p.async_ask(hass, "vertikal", place)  # noqa: E731
    assert await ask(telepules="Mintafalu") is None
    assert await ask(telepules="Mintaváros") == ("utca", ["Alma utca", "Körte utca"])
    assert await ask(telepules="Mintaváros", utca="Alma utca") is None
    assert await ask(telepules="Mintaváros", utca="Körte utca") == ("korzet", ["Első körzet", "Második körzet"])
    assert await days(hass, "vertikal", telepules="Mintaváros", utca="Alma utca") == {"2027": {"vegyes": ["2027-01-04", "2027-01-07"], "szelektiv": ["2027-01-15"]}}
    found = await days(hass, "vertikal", telepules="Mintaváros", utca="Körte utca", korzet="Első körzet")
    assert found["2027"]["fenyofa"] == ["2027-01-08"]
    for place in ({"telepules": "Nincs"}, {"telepules": "Mintaváros", "utca": "Nincs"}, {"telepules": "Mintaváros", "utca": "Körte utca", "korzet": "Nincs"}):
        with pytest.raises(p.PlaceNotFound):
            await days(hass, "vertikal", **place)


async def test_gyhg(hass, aioclient_mock):
    api = p.Gyhg.api
    aioclient_mock.post(f"{api}streets", json={"data": ["Alma utca"]})
    aioclient_mock.post(f"{api}house_numbers_with_codes", json={"data": [
        {"gyhg_account_place_code": 1, "house_number": "10", "address_type": {"hu": "Lakossági"}},
        {"gyhg_account_place_code": 2, "house_number": "2/A", "address_type": {"hu": "Lakossági"}},
        {"gyhg_account_place_code": 3, "house_number": "10", "address_type": {"hu": "Közületi"}}]})
    aioclient_mock.get(f"{api}get_schedule_from_code?gyhg_account_place_code=3", json={"data": {
        "leftover": ["2026-12-28", "2027-01-11"], "recycle": ["2027-01-04"], "bio": ["2027-01-06"], "mixed": None}})
    assert await p.async_ask(hass, "gyhg", {"telepules": "Minta"}) == ("utca", ["Alma utca"])
    place = {"telepules": "Minta", "utca": "Alma utca"}
    assert await p.async_ask(hass, "gyhg", place) == ("hazszam", ["2/A", "10", "10 – Közületi"])
    assert await days(hass, "gyhg", **place, hazszam="10 – Közületi") == {
        "2026": {"vegyes": ["2026-12-28"]}, "2027": {"vegyes": ["2027-01-11"], "szelektiv": ["2027-01-04"], "bio": ["2027-01-06"]}}


async def test_budapest(hass, aioclient_mock):
    aioclient_mock.get(p.Budapest.site, text='<select name="district" id="d"><option value="Kérem, válasszon">Kérem, válasszon</option><option value="1011">Budapest I. 1011</option></select>')
    answers = {
        "onSelectDistricts": {".publicPlaces": '<option value="false">Kérem, válasszon</option><option value="Minta---utca">Minta utca</option>'},
        "onSavePublicPlace": {".houseNumbers": '<option value="false">Kérem, válasszon</option><option value="6-8">6-8</option>'},
        "onSearch": {".results": "<table><tr><td>Kedd</td><td>2026.12.29</td><td><div>Kommunális</div></td></tr><tr><td>Szerda</td><td>2026.12.30</td><td></td></tr>"
                     "<tr><td>Péntek</td><td>2027.01.01</td><td><div>Szelektív</div><div>Kommunális</div></td></tr></table>"},
    }
    sent = []

    async def answer(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

        handler = aioclient_mock.mock_calls[-1][3]["X-October-Request-Handler"]
        sent.append((handler, data))
        return AiohttpClientMockResponse(method, url, json=answers[handler])

    aioclient_mock.post(p.Budapest.site, side_effect=answer)
    place = {"telepules": "Budapest"}
    for field, value in (("kerulet", "Budapest I. 1011"), ("utca", "Minta utca"), ("hazszam", "6-8")):
        assert await p.async_ask(hass, "budapest", place) == (field, [value])
        place[field] = value
    assert await p.async_ask(hass, "budapest", place) is None
    assert await days(hass, "budapest", **place) == {"2026": {"vegyes": ["2026-12-29"]}, "2027": {"vegyes": ["2027-01-01"], "szelektiv": ["2027-01-01"]}}
    assert sent[-3:] == [("onSelectDistricts", {"district": "1011"}), ("onSavePublicPlace", {"publicPlace": "Minta---utca"}), ("onSearch", {"houseNumber": "6-8"})]


async def test_deponia(hass, aioclient_mock):
    form = ('<form class="x" id="telepuleskereso-form"><select name="telepules"><option value="">- Választás -</option><option value="7">Mintavár</option></select>'
            '<input type="hidden" name="form_build_id" value="egy" /><input name="form_id" value="f" /></form>'
            '<script type="application/json" data-drupal-selector="drupal-settings-json">{"ajaxPageState": {"theme": "basic", "theme_token": null, "libraries": "a,b"}}</script>')
    aioclient_mock.get(p.Deponia.site, text=form)
    sent = []

    async def answer(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

        sent.append(data)
        body = ('<a href="/d/dijak.pdf">Díjak 2027</a><select name="utca"><option value="">- Választás -</option><option value="Fő út">Fő út</option></select>'
                if data["_triggering_element_name"] == "telepules" else '<a href="/u/Minta_Hullad%C3%A9knapt%C3%A1r_2027.pdf">Utca szintű hulladéknaptár 2027 - Mintavár</a>')
        return AiohttpClientMockResponse(method, url, text=json.dumps([{"command": "update_build_id", "new": "ketto"}, {"command": "insert", "data": body}, {"command": "x", "data": None}]))

    aioclient_mock.post(f"{p.Deponia.site}?ajax_form=1", side_effect=answer)
    aioclient_mock.get("https://deponia.hu/u/Minta_Hullad%C3%A9knapt%C3%A1r_2027.pdf", content=b"2027")
    assert await p.async_ask(hass, "deponia", {"telepules": "Mintavár"}) == ("utca", ["Fő út"])
    place = {"telepules": "Mintavár", "utca": "Fő út"}
    assert await p.async_ask(hass, "deponia", place) is None
    assert await days(hass, "deponia", **place) == {"2027": DAYS}
    assert sent[-1]["form_build_id"] == "ketto" and sent[-1]["telepules"] == "7" and sent[-1]["utca"] == "Fő út" and sent[-1]["ajax_page_state[theme_token]"] == ""
