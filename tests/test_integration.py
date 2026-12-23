"""The integration in Home Assistant."""
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.hulladeknaptar.const import DOMAIN, EVENT_REMINDER
from custom_components.hulladeknaptar.providers import Vertikal

from .data import LAYOUT_A, PLAIN_A, VERTIKAL

URL = Vertikal.url
TZ = ZoneInfo("Europe/Budapest")
NOW = datetime(2027, 1, 5, 12, 0, tzinfo=TZ)


@pytest.fixture(autouse=True)
async def setting(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("Europe/Budapest")
    freezer.move_to(NOW)
    with patch("custom_components.hulladeknaptar.async_add_card"), patch("custom_components.hulladeknaptar.async_remove_card"):
        assert await async_setup_component(hass, "http", {})
        yield


def online(mock, **years):
    mock.clear_requests()
    for year in (2026, 2027, 2028):
        data = years.get(f"y{year}")
        mock.get(URL.format(year=year), **({"json": data} if data else {"status": 404}))


@pytest.fixture(autouse=True)
def towns():
    with patch("custom_components.hulladeknaptar.config_flow.read_towns", return_value={"Mintafalu": "vertikal", "Mintaváros": "vertikal", "Mintavár": "khk"}):
        yield


async def add(hass, options=None, **place):
    entry = MockConfigEntry(domain=DOMAIN, title="Mintafalu", data={"forras": "online", "szolgaltato": "vertikal", "cim": place}, options=options or {})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def state(hass, entry, key, domain="sensor"):
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    return hass.states.get(entity_id)


async def test_flow_with_street_and_district(hass, aioclient_mock):
    online(aioclient_mock, y2027=VERTIKAL)
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    assert result["menu_options"] == ["online", "pdf", "kezi"]
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "online"})
    result = await flow.async_configure(result["flow_id"], {"telepules": "Nincs ilyen"})
    assert result["errors"] == {"telepules": "nincs_a_listan"}
    result = await flow.async_configure(result["flow_id"], {"telepules": "mintavaros"})
    assert result["step_id"] == "utca"
    result = await flow.async_configure(result["flow_id"], {"utca": "Nincs utca"})
    assert result["step_id"] == "utca" and result["errors"] == {"utca": "nincs_a_listan"}
    result = await flow.async_configure(result["flow_id"], {"utca": "Körte utca"})
    assert result["step_id"] == "korzet"
    result = await flow.async_configure(result["flow_id"], {"korzet": "Második körzet"})
    assert result["step_id"] == "emlekezteto"
    result = await flow.async_configure(result["flow_id"], {"emlekezteto_ido": "19:00:00", "emlekezteto_kinek": []})
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.title == "Mintaváros, Körte utca" and entry.data["cim"]["korzet"] == "Második körzet"
    assert state(hass, entry, "kovetkezo").state == "2027-01-07"

    # the same address once more
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "online"})
    result = await flow.async_configure(result["flow_id"], {"telepules": "Mintaváros"})
    result = await flow.async_configure(result["flow_id"], {"utca": "Körte utca"})
    result = await flow.async_configure(result["flow_id"], {"korzet": "Második körzet"})
    assert result["reason"] == "already_configured"


async def test_other_ways_if_the_town_does_not_work(hass, aioclient_mock):
    flow = hass.config_entries.flow
    page = "https://kisalfoldikhk.hu/hulladeknaptarak/"

    async def choose():
        result = await flow.async_init(DOMAIN, context={"source": "user"})
        result = await flow.async_configure(result["flow_id"], {"next_step_id": "online"})
        return await flow.async_configure(result["flow_id"], {"telepules": "Mintavár"})

    aioclient_mock.get(page, exc=TimeoutError)
    assert (await choose())["step_id"] == "nem_elerheto"

    aioclient_mock.clear_requests()
    aioclient_mock.get(page, text='<a href="/x/naptar-2027-mas.pdf">Másfalu</a>')
    assert (await choose())["step_id"] == "nincs_naptar"

    aioclient_mock.clear_requests()
    aioclient_mock.get(page, text='<a href="/x/hulladeknaptar-2027-mintavar.pdf">Mintavár</a>')
    aioclient_mock.get("https://kisalfoldikhk.hu/x/hulladeknaptar-2027-mintavar.pdf", content=b"not a pdf")
    result = await choose()
    assert result["type"] == "menu" and result["step_id"] == "utcankent" and result["menu_options"] == ["pdf", "kezi", "online"]
    assert result["description_placeholders"]["link"].endswith("mintavar.pdf")
    for step in ("online", "pdf", "kezi"):
        other = await flow.async_configure((await choose())["flow_id"], {"next_step_id": step})
        assert other["type"] == "form" and other["step_id"] == step


async def test_pdf_of_the_provider(hass, aioclient_mock):
    from custom_components.hulladeknaptar.pdf import parse

    aioclient_mock.get("https://kisalfoldikhk.hu/hulladeknaptarak/", text='<a href="/x/hulladeknaptar-2027-mintavar.pdf">Mintavár</a>')
    aioclient_mock.get("https://kisalfoldikhk.hu/x/hulladeknaptar-2027-mintavar.pdf", content=b"%PDF")
    flow = hass.config_entries.flow
    with patch("custom_components.hulladeknaptar.providers.read_pdf", return_value=parse(LAYOUT_A, PLAIN_A)):
        result = await flow.async_init(DOMAIN, context={"source": "user"})
        result = await flow.async_configure(result["flow_id"], {"next_step_id": "online"})
        result = await flow.async_configure(result["flow_id"], {"telepules": "Mintavár"})
        assert result["step_id"] == "ellenorzes" and result["description_placeholders"]["link"].endswith("mintavar.pdf")
        result = await flow.async_configure(result["flow_id"], {})
        result = await flow.async_configure(result["flow_id"], {"emlekezteto_ido": "18:00:00", "emlekezteto_kinek": []})
        await hass.async_block_till_done()
        entry = result["result"]
        assert entry.title == "Mintavár" and state(hass, entry, "szelektiv").state == "2027-01-22"
        # a restart does not download it again
        count = aioclient_mock.call_count
        await hass.config_entries.async_reload(entry.entry_id)
        assert aioclient_mock.call_count == count and state(hass, entry, "szelektiv").state == "2027-01-22"


async def test_entities_and_reminder(hass, aioclient_mock, freezer):
    online(aioclient_mock, y2027=VERTIKAL)
    calls = async_mock_service(hass, "notify", "mobile_app_minta")
    events = []
    hass.bus.async_listen(EVENT_REMINDER, callback(lambda e: events.append(e.data)))
    entry = await add(hass, {"emlekezteto_ido": "18:00:00", "emlekezteto_kinek": ["mobile_app_nincs", "mobile_app_minta"]}, telepules="Mintafalu")

    main = state(hass, entry, "kovetkezo")
    assert main.state == "2027-01-06" and main.attributes["szoveg"] == "Vegyes és szelektív" and main.attributes["hany_nap"] == 1
    assert state(hass, entry, "zold").state == "2027-03-05" and state(hass, entry, "fenyofa").state == "2027-01-08"
    assert state(hass, entry, "ki_kell_tenni", "binary_sensor").state == "on"
    calendar = state(hass, entry, "naptar", "calendar")
    assert calendar.attributes["message"] == "Vegyes és szelektív" and calendar.state == "off"
    found = await hass.services.async_call(
        "calendar", "get_events", {"entity_id": calendar.entity_id, "start_date_time": "2027-01-06 00:00:00", "end_date_time": "2027-01-13 00:00:00"},
        blocking=True, return_response=True)
    assert [e["start"] for e in found[calendar.entity_id]["events"]] == ["2027-01-06", "2027-01-08"]

    async def at(day, hour, minute=0, second=1):
        freezer.move_to(datetime(2027, 1, day, hour, minute, second, tzinfo=TZ))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    await at(5, 18)
    assert len(calls) == 1 and "Vegyes és szelektív" in calls[0].data["message"]  # the missing phone is no problem
    assert events[0]["nap"] == "2027-01-06" and events[0]["tipusok"] == ["vegyes", "szelektiv"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": calls[0].data["data"]["actions"][0]["action"]})
    await hass.async_block_till_done()
    assert state(hass, entry, "kovetkezo").attributes["kint"] is True
    assert state(hass, entry, "ki_kell_tenni", "binary_sensor").state == "off"

    await at(6, 18)  # nothing on the 7th
    assert len(calls) == 1
    await at(7, 0, 0, 2)
    assert state(hass, entry, "kovetkezo").state == "2027-01-08" and state(hass, entry, "kovetkezo").attributes["kint"] is False
    await hass.services.async_call(DOMAIN, "kitettem", {"azonosito": entry.entry_id}, blocking=True)
    await at(7, 18)
    assert len(calls) == 1  # already out
    await hass.services.async_call(DOMAIN, "kitettem", {"kint": False}, blocking=True)
    assert state(hass, entry, "ki_kell_tenni", "binary_sensor").state == "on"


async def test_new_year_and_changed_street(hass, aioclient_mock, freezer, hass_storage):
    freezer.move_to(datetime(2027, 1, 18, 12, tzinfo=TZ))
    online(aioclient_mock, y2027=VERTIKAL)
    entry = await add(hass, telepules="Mintaváros", utca="Alma utca")
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"lejar_{entry.entry_id}")  # the last day was the 15th
    assert state(hass, entry, "kovetkezo").state == "unknown"

    # the network is down at the next start: the stored days are used
    await hass.async_block_till_done()
    entry.runtime_data._fetched = "2027-01-10"
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL.format(year=2027), exc=TimeoutError)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data._years["2027"]["szelektiv"] == ["2027-01-15"]

    # the street is gone from the list
    entry.runtime_data._fetched = ""
    changed = {**VERTIKAL, "towns": [{"n": "Mintaváros", "u": [["Körte utca", [0]]]}]}
    online(aioclient_mock, y2027=changed)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert issues.async_get_issue(DOMAIN, f"hely_{entry.entry_id}")

    freezer.move_to(datetime(2027, 12, 20, 12, tzinfo=TZ))
    online(aioclient_mock, y2027=VERTIKAL, y2028={**VERTIKAL, "year": 2028})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, entry, "kovetkezo").state == "2028-01-04"
    assert not issues.async_get_issue(DOMAIN, f"lejar_{entry.entry_id}") and not issues.async_get_issue(DOMAIN, f"hely_{entry.entry_id}")
    await hass.config_entries.async_remove(entry.entry_id)


async def test_nothing_stored_and_no_network(hass, aioclient_mock):
    aioclient_mock.get(URL.format(year=2027), exc=TimeoutError)
    entry = await add(hass, telepules="Mintafalu")
    assert entry.state.value == "setup_retry"


async def test_by_hand_and_options(hass):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "kezi"})
    result = await flow.async_configure(result["flow_id"], {"nev": "Nyaraló"})
    result = await flow.async_configure(result["flow_id"], {"tipus": "vegyes", "elso": "2027-01-06", "gyakorisag": "heti", "meg_egy": True})
    assert result["step_id"] == "szabaly" and result["description_placeholders"]["darab"] == "1"
    result = await flow.async_configure(result["flow_id"], {"tipus": "zold", "elso": "2027-03-08", "gyakorisag": "ketheti", "utolso": "2027-11-29", "meg_egy": False})
    result = await flow.async_configure(result["flow_id"], {"emlekezteto_ido": "18:00:00", "emlekezteto_kinek": []})
    await hass.async_block_till_done()
    entry = result["result"]
    assert state(hass, entry, "kovetkezo").state == "2027-01-06" and state(hass, entry, "zold").state == "2027-03-08"

    async def change(step, data):
        opened = await hass.config_entries.options.async_init(entry.entry_id)
        opened = await hass.config_entries.options.async_configure(opened["flow_id"], {"next_step_id": step})
        done = await hass.config_entries.options.async_configure(opened["flow_id"], data)
        assert done["type"] == "create_entry", done
        await hass.async_block_till_done()

    await change("athelyezes", {"regi": "2027-01-06", "uj": "2027-01-07"})
    assert state(hass, entry, "kovetkezo").state == "2027-01-07"
    await change("szabaly", {"tipus": "lom", "elso": "2027-01-05", "gyakorisag": "egyszer"})
    assert state(hass, entry, "lom").state == "2027-01-05"
    await change("torles", {"torlendo": ["r2", "m0"]})
    assert state(hass, entry, "kovetkezo").state == "2027-01-06" and len(entry.options["szabalyok"]) == 2
    assert not ir.async_get(hass).issues


async def test_pdf(hass):
    from custom_components.hulladeknaptar.pdf import NotACalendar, parse

    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "pdf"})
    upload = "0123456789abcdef0123456789abcdef"
    with patch("custom_components.hulladeknaptar.config_flow._read_upload", side_effect=NotACalendar):
        result = await flow.async_configure(result["flow_id"], {"nev": "Mintafalu", "fajl": upload})
    assert result["errors"] == {"fajl": "nem_naptar"}
    with patch("custom_components.hulladeknaptar.config_flow._read_upload", return_value=parse(LAYOUT_A, PLAIN_A)):
        result = await flow.async_configure(result["flow_id"], {"nev": "Mintafalu", "fajl": upload})
    assert result["step_id"] == "pdf_ellenorzes" and "**Szelektív** (13 nap): 01.22., 02.19." in result["description_placeholders"]["lista"]
    result = await flow.async_configure(result["flow_id"], {})
    result = await flow.async_configure(result["flow_id"], {"emlekezteto_ido": "18:00:00", "emlekezteto_kinek": []})
    await hass.async_block_till_done()
    entry = result["result"]
    assert state(hass, entry, "kovetkezo").state == "2027-01-07" and state(hass, entry, "lom").state == "2027-04-10"

    # the calendar of the next year
    opened = await hass.config_entries.options.async_init(entry.entry_id)
    assert opened["menu_options"][0] == "pdf"
    opened = await hass.config_entries.options.async_configure(opened["flow_id"], {"next_step_id": "pdf"})
    with patch("custom_components.hulladeknaptar.config_flow._read_upload", return_value=(2028, {"vegyes": ["2028-01-06"]})):
        opened = await hass.config_entries.options.async_configure(opened["flow_id"], {"fajl": upload})
    done = await hass.config_entries.options.async_configure(opened["flow_id"], {})
    assert set(done["data"]["pdf_napok"]) == {"2027", "2028"} and "emlekezteto_ido" in done["data"]


def test_translations():
    import json
    import pathlib

    def keys(d, p=""):
        return {x for k, v in d.items() for x in (keys(v, f"{p}{k}.") if isinstance(v, dict) else {p + k})}

    base = pathlib.Path(__file__).parents[1] / "custom_components" / DOMAIN
    hu, en, strings = (json.loads((base / f).read_text()) for f in ("translations/hu.json", "translations/en.json", "strings.json"))
    assert keys(hu) == keys(en) and en == strings
