"""The days and the PDF template, without Home Assistant."""
from datetime import date
from io import BytesIO

import pytest

from custom_components.hulladeknaptar.pdf import NotACalendar, parse, read_pdf
from custom_components.hulladeknaptar.schedule import build, names, rule_days

from .data import LAYOUT_A, LAYOUT_B, LAYOUT_C, LAYOUT_D, PLAIN_A, PLAIN_B, PLAIN_D

TODAY = date(2027, 1, 5)


def test_rules():
    weekly = {"tipus": "vegyes", "elso": "2026-03-04", "gyakorisag": "heti"}
    days = rule_days(weekly, TODAY)
    assert days[0] == date(2026, 12, 30) and days[1] == date(2027, 1, 6) and len(days) == 59
    assert all(d.weekday() == 2 for d in days)
    season = {"tipus": "zold", "elso": "2027-03-08", "gyakorisag": "ketheti", "utolso": "2027-04-05"}
    assert rule_days(season, TODAY) == [date(2027, 3, 8), date(2027, 3, 22), date(2027, 4, 5)]
    assert rule_days({"tipus": "lom", "elso": "2027-05-08", "gyakorisag": "egyszer"}, TODAY) == [date(2027, 5, 8)]


def test_moves():
    days = {"vegyes": ["2027-01-01", "2027-01-08"], "szelektiv": ["2027-01-08"]}
    moves = [{"regi": "2027-01-01", "uj": "2027-01-08"}, {"regi": "2027-01-08", "uj": "2027-01-09"}, {"regi": "2027-02-01", "uj": "2027-02-02"}]
    assert build(days, [], moves, TODAY) == {date(2027, 1, 8): ["vegyes"], date(2027, 1, 9): ["vegyes", "szelektiv"]}
    assert date(2027, 1, 1) not in build(days, [], [{"regi": "2027-01-01"}], TODAY)


def test_names():
    assert names(["vegyes"]) == "Vegyes"
    assert names(["vegyes", "szelektiv", "zold"]) == "Vegyes, szelektív és zöldhulladék"
    assert names([]) == ""


def test_template_with_full_dates():
    year, days = parse(LAYOUT_A, PLAIN_A)
    assert year == 2027 and set(days) == {"szelektiv", "zold", "fenyofa", "vegyes", "lom"}
    assert len(days["szelektiv"]) == 13 and days["szelektiv"][9:11] == ["2027-10-01", "2027-10-29"]
    assert days["fenyofa"] == ["2027-01-28", "2027-02-12"] and days["zold"][0] == "2027-03-25" and len(days["zold"]) == 8
    assert days["vegyes"][0] == "2027-01-07" and days["lom"] == ["2027-04-10"]
    assert "2027-12-22" in days["vegyes"] and "2027-12-23" not in days["vegyes"]


def test_template_with_columns():
    _, days = parse(LAYOUT_B, PLAIN_B)
    assert days["szelektiv"][:5] == ["2027-01-02", "2027-01-15", "2027-01-29", "2027-02-12", "2027-02-26"]
    assert days["szelektiv"][-3:] == ["2027-12-03", "2027-12-17", "2027-12-31"] and len(days["szelektiv"]) == 27
    assert days["fenyofa"] == ["2027-01-08", "2027-01-22"] and days["zold"][0] == "2027-03-05"
    assert {date.fromisoformat(d).weekday() for d in days["vegyes"]} == {1, 4}
    assert "2027-07-06" in days["vegyes"] and "2027-05-25" not in days["vegyes"]


def test_cells_with_more_lines():
    _, days = parse(LAYOUT_C, "2027. évi hulladéknaptár\nVegyes hulladékgyűjtési nap: SZERDA\nA januári zöldhulladékgyűjtés során kizárólag fenyőfákat viszünk el.")
    assert len(days["szelektiv"]) == 26 and {date.fromisoformat(d).weekday() for d in days["szelektiv"]} == {4}
    assert days["fenyofa"] == ["2027-01-06", "2027-01-20"] and len(days["zold"]) == 9
    assert len(days["vegyes"]) == 52


def test_rules_and_remarks_in_the_table():
    _, days = parse(LAYOUT_D, PLAIN_D)
    assert days["szelektiv"][:2] == ["2027-01-15", "2027-02-19"] and len(days["szelektiv"]) == 12
    assert "2027-08-18" in days["szelektiv"] and "2027-08-20" not in days["szelektiv"]
    assert days["fenyofa"] == ["2027-01-20", "2027-02-03"]
    assert days["zold"][0] == "2027-03-03" and "2027-08-18" in days["zold"] and len(days["zold"]) == 20
    assert "vegyes" not in days  # which of the two days it is depends on the street


def make_pdf(rows, text):
    """A table drawn like in the template, to go through the real PDF reader as well."""
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    import reportlab, pathlib

    pdfmetrics.registerFont(TTFont("Vera", str(pathlib.Path(reportlab.__file__).parent / "fonts" / "Vera.ttf")))
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=landscape(A4))
    c.setFont("Vera", 7)
    c.drawString(40, 560, "2027. évi hulladéknaptár - Mintafalu")
    for y, (label, cells) in enumerate(rows):
        c.drawString(40, 520 - 14 * y, label)
        for x, cell in enumerate(cells):
            c.drawCentredString(130 + 57 * x, 520 - 14 * y, cell)
    for y, line in enumerate(text):
        c.drawString(40, 400 - 12 * y, line)
    c.save()
    return out.getvalue()


def test_real_pdf():
    # the font has no "ő" and "ű", so the words in this one do without them
    months = "január február március április május június július augusztus szeptember október november december".split()
    rows = [("", months), ("szelektív", ["2., 15., 29.", "12., 26.", "12.", "9.", "7.", "4.", "2.", "13.", "10.", "8.", "5.", "3., 31."]),
            ("zöldhulladék", ["-", "-", "5., 19.", "2., 16., 30.", "14.", "11.", "9.", "6.", "3.", "1.", "12.", "-"])]
    year, days = read_pdf(make_pdf(rows, ["Kérjük, 5 óráig tegye ki."]))
    assert year == 2027
    assert days["szelektiv"][:5] == ["2027-01-02", "2027-01-15", "2027-01-29", "2027-02-12", "2027-02-26"] and days["szelektiv"][-1] == "2027-12-31"
    assert days["zold"][:3] == ["2027-03-05", "2027-03-19", "2027-04-02"]


def test_not_a_calendar():
    for content in (b"", b"%PDF-1.4 broken"):
        with pytest.raises(NotACalendar):
            read_pdf(content)
    with pytest.raises(NotACalendar):
        parse("2027. évi hulladéknaptár\nAdy Endre u. - Alma u.", "2027. évi hulladéknaptár Ady Endre u.")
