"""A made-up calendar in the format of the provider, and texts in the format of the PDF template."""
VERTIKAL = {
    "year": 2027,
    "towns": [
        {"n": "Mintafalu", "s": 0},
        {"n": "Mintaváros", "u": [["Alma utca", [1]], ["Körte utca", [0, 1]]]},
    ],
    "sch": [
        {"k": "Első körzet", "d": {"v": [106, 113, 120], "s": [106, 122], "z": [305], "f": [108]}},
        {"k": "Második körzet", "d": {"v": [104, 107], "s": [115], "z": [], "f": []}},
    ],
    "heroes": {},
}
_MONTHS = "január február március április május június július augusztus szeptember október november december".split()


def row(label, cells, width=14):
    return label.ljust(16) + "".join(c.ljust(width) for c in cells)


HEAD = row("", _MONTHS)
# month and day in every cell, and a cell that goes on in the next line
LAYOUT_A = "\n".join([
    "2027. évi hulladéknaptár - Mintafalu", "Ürítési napok hulladék típusonként", HEAD,
    row("szelektív", ["01.22.", "02.19.", "03.19.", "04.16.", "05.14.", "06.11.", "07.09.", "08.06.", "09.03.", "10.01.,", "11.26.", "12.24."]),
    row("", [""] * 9 + ["10.29."]),
    row("zöldhulladék", ["01.28.", "02.12.", "03.25.", "04.22.", "05.27.", "06.24.", "07.22.", "08.26.", "09.23.", "10.28.", "-", "-"]),
    "Kérjük, a hulladékokat a szállítás napján reggel 5 óráig helyezzék ki 2 m távolságra.",
    "szelektív gyűjtésbe tartozó anyagok: 12. oldal",
])
PLAIN_A = """2027. évi hulladéknaptár - Mintafalu
Vegyes hulladékgyűjtési nap: Csütörtök
A januári és februári zöldhulladékgyűjtés során kizárólag a díszítőelemektől és egyéb hulladékoktól mentes fenyőfákat szállítjuk el.
Lomtalanítás: 2027.04.10
A 2027.12.23. ünnep miatt áthelyezésre kerül 2027.12.22"""
# only days, by column
LAYOUT_B = "\n".join([
    "2027. évi hulladéknaptár - Mintaháza", HEAD,
    row("szelektív", ["2., 15., 29.", "12., 26.", "12., 26.", "9., 23.", "7., 21.", "4., 18.", "2., 16., 30.", "13., 27.", "10., 24.", "8., 22.", "5., 19.", "3., 17., 31."]),
    row("", ["Csak fenyő:"]),
    row("zöldhulladék", ["8., 22.", "-", "5., 19.", "2., 16., 30.", "14., 28.", "11., 25.", "9., 23.", "6., 21.", "3., 17.", "1., 15., 29.", "12., 26.", "-"]),
])
PLAIN_B = """2027. évi hulladéknaptár - Mintaháza
Vegyes hulladékgyűjtési nap: 01.01 - 05.31 és 09.01 - 12.31 között péntek 06.01 - 08.31 között kedd és péntek
Szolgáltató: Minta Kft.
A januári zöldhulladékgyűjtés során kizárólag a díszítő elemektől mentes fenyőfákat szállítjuk el."""

# more than one line in a cell, the name of the town in the first column, remarks between the dates
LAYOUT_C = "\n".join([
    "2027. évi hulladéknaptár - MINTAVÁR", row("Település", _MONTHS), "  típusa:", "",
    row("    Szelektív:", ["01.15.", "02.12.", "03.12.", "04.09.", "05.07.", "06.04.", "07.02.", "08.13.", "09.10.", "10.08.", "11.05.", "12.03."]),
    row("    PÉNTEK", ["01.29.", "02.26.", "03.26.", "04.23.", "05.21.", "06.18.", "07.16", "08.27.", "09.24.", "10.22", "11.19.", "12.17."]),
    row("MINTAVÁR", [""] * 6 + ["07.30"] + [""] * 4 + ["12.31."]),
    "",
    row("    Zöldhulladék:", ["01.06.", "", "03.17.", "04.14.", "05.12.", "06.09.", "07.07", "08.18", "09.15", "10.13", "11.10"], 14).replace("Zöldhulladék:   ", "Zöldhulladék:"),
    row("    SZERDA", ["01.20."]),
    "",
    "Vegyes hulladékgyűjtési nap:      SZERDA     Kérjük, 5 óráig helyezzék ki, 01.06. és 12.31. között is.",
])
LAYOUT_D = "\n".join([
    "2027. évi hulladéknaptár - MINTAHEGY", HEAD, "",
    row("MINTA szelektív", ["", "", "", "MINDEN HÓNAP HARMADIK PÉNTEK"]), "",
    row("MINTAHEGY", ["20"]),
    row("zöldhulladék", ["(fenyő)", "03 (fenyő)", "03,  17, 31", "14, 28", "12, 26", "09, 23", "07, 21", "04, 18", "01, 15, 29", "13, 27", "24", "08"]),
    "", "Vegyes hulladékgyűjtési nap: A 2026-os gyűjtési rend szerint: HÉTFŐ és KEDD",
])
PLAIN_D = "2027. évi hulladéknaptár - MINTAHEGY\nVegyes hulladékgyűjtési nap: A 2026-os gyűjtési \nrend szerint: HÉTFŐ és KEDD\nSzolgáltató\nÜrítési nap áthelyezések:\n SZELEKTÍV: 2027.08.20\n-\na helyett 2027.08.18\n-\nán"
