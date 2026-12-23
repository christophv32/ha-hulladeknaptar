"""Reads the "2027. évi hulladéknaptár" PDFs. Most Hungarian providers use the same one-page template:

a table with the months as columns and a row for each type, and the weekday of the mixed waste in the text.
The first versions of these rules are based on the Depónia, STKH and Siókom sources of
https://github.com/mampfes/hacs_waste_collection_schedule (MIT, Copyright (c) 2020 Steffen Zimmermann).
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from io import BytesIO
import re

from .schedule import Days

_MONTHS = ("január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember", "október",
           "november", "december")
_WEEKDAYS = ("hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap")
_MONTH = "|".join(_MONTHS)
_DAY_NAME = "|".join(_WEEKDAYS)
_LABELS = (
    ("szelektiv", r"szelektív"), ("zold", r"zöld ?hulladék|zöld\b"), ("vegyes", r"vegyes|kommunális"), ("konyhai", r"konyhai"),
    ("uveg", r"üveg"), ("papir", r"papír"), ("muanyag", r"műanyag"), ("fenyofa", r"fenyő\w*"),
)
_ITEM = re.compile(r"(?<![\d.])\d{1,2}(?:\.\d{1,2})?\.?(?!\d)|(?<=\s)[-–—](?=\s|$)")
_TREE = re.compile(r"\(?\s*(?:csak\s+)?fenyő\w*\s*:?\s*\)?", re.I)
_FULL_DATE = re.compile(rf"(20\d\d)\.\s*(?:(\d{{1,2}})\.|({_MONTH}))\s*(\d{{1,2}})", re.I)
_RANGE = r"\d{1,2}\.\d{1,2}\.?\s*[-–]\s*\d{1,2}\.\d{1,2}\.?"
_RANGED = re.compile(rf"({_RANGE}(?:\s+és\s+{_RANGE})*)\s+között\s+((?:{_DAY_NAME})(?:\s*(?:,|és)\s*(?:{_DAY_NAME}))*)", re.I)
_MOVES = (
    re.compile(rf"áthelyezés:\s*(?P<m1>{_MONTH})\s+(?P<d1>\d{{1,2}})\.\s*gyűjtés\s*(?P<m2>{_MONTH})\s+(?P<d2>\d{{1,2}})", re.I),
    re.compile(rf"(?P<m1>{_MONTH})\s+(?P<d1>\d{{1,2}})\.?\s*(?:-?\s?[ae]\s+)?helyett\s*(?P<m2>{_MONTH})\s+(?P<d2>\d{{1,2}})", re.I),
    re.compile(r"20\d\d\.\s?(?P<m1>\d\d)\.\s?(?P<d1>\d\d)\.?[^.\d]{0,80}?(?:áthelyezésre kerül|helyett)\s*20\d\d\.\s?(?P<m2>\d\d)\.\s?(?P<d2>\d\d)", re.I),
)
_Months = dict[int, tuple[list[tuple[int, int]], bool]]  # month -> its days, and whether it goes on in the next line
_Row = tuple[int, str, _Months]  # line, type
_NTH = {"első": 0, "második": 1, "harmadik": 2, "negyedik": 3, "utolsó": -1}


class NotACalendar(Exception):
    """Not this template (for example a list of streets), or a scanned picture."""


def read_pdf(content: bytes) -> tuple[int, Days]:
    from pypdf import PdfReader

    try:
        pages = PdfReader(BytesIO(content)).pages
        layout = "\n".join(p.extract_text(extraction_mode="layout") or "" for p in pages)
        plain = "\n".join(p.extract_text() or "" for p in pages)
    except Exception as err:  # noqa: BLE001 - a broken file can fail in many ways
        raise NotACalendar from err
    return parse(layout, plain)


def parse(layout: str, plain: str) -> tuple[int, Days]:
    year = re.search(r"(20\d\d)\.?\s*évi\s+hulladék|hulladék\w*\s*naptár\w*\s*[-–]?\s*(20\d\d)", f"{plain}\n{layout}", re.I)
    if not year:
        raise NotACalendar
    y = int(year[1] or year[2])
    found = _table(layout, y)
    flat = re.sub(r"\s+", " ", plain)
    if "vegyes" not in found and (mixed := _mixed(flat, y)):
        found["vegyes"] = mixed
    # in January (and February) the green waste is only the Christmas trees
    if trees := re.search(r"januári( és (?:a )?februári)?\s+zöld ?hulladék[^.]{0,80}?kizárólag[^.]{0,140}?fenyő", flat, re.I):
        last = 2 if trees[1] else 1
        if early := {d for d in found.get("zold", ()) if d.month <= last}:
            found["zold"] -= early
            found.setdefault("fenyofa", set()).update(early)
    for pattern in _MOVES:
        for m in pattern.finditer(flat):
            old, new = (_date(y, _month(m[f"m{i}"]), int(m[f"d{i}"])) for i in (1, 2))
            # "SZELEKTÍV: 2027.08.20-a helyett 2027.08.18-án" is only about that type
            named = re.findall(r"([a-záéíóöőúüű]+)(?: ?hulladék)?\s*:", flat[max(0, m.start() - 160):m.start()], re.I)
            only = _kind(named[-1]) if named else None
            for kind, dates in found.items():
                if old and new and old in dates and only in (None, kind):
                    dates.remove(old)
                    dates.add(new)
    # only the dates that follow directly
    if junk := re.search(rf"lomtalanítás\w*(?: időpont\w*)?\s*:?\s*((?:(?:{_FULL_DATE.pattern})[\s.,és]*)+)", flat, re.I):
        for m in _FULL_DATE.finditer(junk[1]):
            if int(m[1]) == y and (day := _date(y, _month(m[2] or m[3]), int(m[4]))):
                found.setdefault("lom", set()).add(day)
    out = {kind: [d.isoformat() for d in sorted(dates)] for kind, dates in found.items() if dates}
    if not out:
        raise NotACalendar
    return y, out


def _month(text: str) -> int:
    return int(text) if text.isdigit() else _MONTHS.index(text.lower()) + 1


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _kind(text: str) -> str | None:
    return next((k for k, p in _LABELS if re.match(rf"\s*(?:{p})", text.lower())), None)


def _table(layout: str, year: int) -> dict[str, set[date]]:
    lines = layout.splitlines()
    head = next((n for n, line in enumerate(lines) if all(m in line.lower() for m in _MONTHS)), None)
    if head is None:
        return {}
    low = lines[head].lower()
    columns = [(p := low.find(m), p + len(m) / 2) for m in _MONTHS]

    # the rows: the label is on the left (maybe after the name of the town), and a cell can have more lines
    rows: list[tuple[int, str, int]] = []  # line, type, where the cells begin
    for n, line in enumerate(lines[head + 1:], head + 1):
        low = line.lower()
        if re.search(r"(?:gyűjtési|szállítási)\s+nap|kérjük|szolgáltató", low):
            break
        # "zöldhulladék" can reach below the name of the first month
        label = next((m for k, p in _LABELS[:-1] if (m := re.search(rf"(?:^|\s)(?:{p})", low[:columns[0][0] + 4]))), None) or re.search(
            r"(?:^|\s)fenyő\s?(?:fa)?\s?gyűjtés", low[:columns[0][0] + 4])
        kind = _kind(label[0]) if label else None
        rows.append((n, kind or "", label.end() if label else max(0, columns[0][0] - 5)))

    found: dict[str, set[date]] = {}
    trees: set[tuple[str, int]] = set()  # "(fenyő)" can be above or below its date
    parsed: list[_Row] = []
    for n, kind, start in rows:
        text = lines[n][start:]
        if kind and (rule := _phrase(text, year)):
            found.setdefault(kind, set()).update(rule)
            continue
        marks = {_column(columns, start + m.start(), start + m.end()) for m in _TREE.finditer(text)}
        trees |= {(kind, month) for month in marks}
        text = _TREE.sub(lambda m: " " * len(m[0]), text)
        if re.search(r"[a-záéíóöőúüű]{3}", text, re.I):
            continue  # not a row of dates
        cells = _cells(" " * start + text, start)
        months = {}
        for i, (left, right, numbers) in enumerate(cells):
            # a full row has every month; otherwise the cell is below the name of its month
            month = i + 1 if len(cells) == 12 else _column(columns, left, right)
            if numbers:
                days, _ = months.get(month, ([], False))
                months[month] = days + numbers, text[right - start:].lstrip().startswith(",") or text[:right - start].rstrip().endswith(",")
        parsed.append((n, kind, months))

    usual = {n: _usual_day(year, months) for n, (_, kind, months) in enumerate(parsed) if kind}
    for at, (n, kind, months) in enumerate(parsed):
        above = next((i for i in range(at - 1, -1, -1) if parsed[i][1]), None)
        below = next((i for i in range(at + 1, len(parsed)) if parsed[i][1]), None)
        for month, (numbers, _) in months.items():
            dates = {d for m, day in numbers if (d := _date(year, m or month, day))}
            mine = at if kind else _neighbour(parsed, lines, n, month, dates, above, below, usual)
            if mine is not None:
                found.setdefault(parsed[mine][1], set()).update(dates)
    for kind, month in trees:
        if early := {d for d in found.get("zold", ()) if d.month == month}:
            found["zold"] -= early
            found.setdefault("fenyofa", set()).update(early)
    return found


def _usual_day(year: int, months: _Months) -> int | None:
    """The weekday of most dates in a row."""
    days = Counter(d.weekday() for month, (numbers, _) in months.items() for m, day in numbers if (d := _date(year, m or month, day)))
    return days.most_common(1)[0][0] if days else None


def _neighbour(
    parsed: list[_Row], lines: list[str], n: int, month: int, dates: set[date], above: int | None, below: int | None, usual: dict[int, int | None]
) -> int | None:
    """Which row has the other lines of this cell, the one above or the one below?"""
    if above is None or below is None:
        return below if above is None else above
    # collected on the usual day of only one of them
    weekdays = {d.weekday() for d in dates}
    fits = [i for i in (above, below) if weekdays == {usual[i]}]
    if len(fits) == 1:
        return fits[0]
    # an empty line separates it from one of them
    up = any(not line.strip() for line in lines[parsed[above][0]:n])
    down = any(not line.strip() for line in lines[n:parsed[below][0]])
    if up != down:
        return below if up else above
    # the cell above goes on, or the row below has nothing for this month in its own line
    before, after = parsed[above][2].get(month), parsed[below][2].get(month)
    return above if not before or before[1] or after else below


def _column(columns: list[tuple[int, float]], left: int, right: int) -> int:
    """The month above a cell, which is centred or aligned left."""
    return 1 + min(range(12), key=lambda i: min(abs(columns[i][0] - left), abs(columns[i][1] - (left + right) / 2)))


def _phrase(text: str, year: int) -> set[date]:
    """A rule in the place of the dates: ``MINDEN HÓNAP UTOLSÓ KEDD``, ``MINDEN PÁROS HÉT PÉNTEK``"""
    monthly = re.search(rf"minden\s+hónap\s+({'|'.join(_NTH)})\s+((?:{_DAY_NAME}))", text, re.I)
    weekly = re.search(rf"minden\s+(páros|páratlan)\s+hét\w*\s*,?\s*((?:{_DAY_NAME}))", text, re.I)
    if not (monthly or weekly):
        return set()
    days = sorted(_weekly(date(year, 1, 1), date(year, 12, 31), (monthly or weekly)[2]))
    if weekly:
        return {d for d in days if (d.isocalendar().week % 2 == 0) == (weekly[1].lower() == "páros")}
    nth = _NTH[monthly[1].lower()]
    return {[d for d in days if d.month == month][nth] for month in range(1, 13)}


def _cells(line: str, start: int) -> list[tuple[int, int, list[tuple[int, int]]]]:
    """Left and right edge of each cell of the table, with its (month or 0, day) pairs. An empty cell has a dash."""
    cells: list[tuple[int, int, list[tuple[int, int]]]] = []
    end = dash = -9
    for item in _ITEM.finditer(line, start):
        numbers = [int(n) for n in re.findall(r"\d+", item[0])]
        if not numbers:
            cells.append((item.start(), item.end(), []))
            end = dash = item.end()
            continue
        # "01.22." has its own month, "2.15." is two days of the same month
        dates = [tuple(numbers)] if re.match(r"\d\d\.\d\d", item[0]) and 1 <= numbers[0] <= 12 else [(0, n) for n in numbers]
        same = cells and end != dash and item.start() - end <= 3 and "," in line[end - 1:item.start()] + line[item.start() - 1] and cells[-1][2] and dates[0] > cells[-1][2][-1]
        if same:
            cells[-1] = (cells[-1][0], item.end(), cells[-1][2] + dates)
        else:
            cells.append((item.start(), item.end(), dates))
        end = item.end()
    return cells


def _mixed(flat: str, year: int) -> set[date]:
    match = re.search(r"(?:vegyes|kommunális)\s+hulladék\s?(?:gyűjtési|szállítási)\s+nap\w*\s*:?\s*(.{0,300})", flat, re.I)
    if not match:
        return set()
    text = re.split(r"szolgáltató|lomtalanítás|kérjük|hulladékudvar|szelektív|körzet", match[1], maxsplit=1, flags=re.I)[0]
    if re.search(_RANGE, text):
        out = set()
        for rule in _RANGED.finditer(text):
            for m1, d1, m2, d2 in re.findall(r"(\d{1,2})\.(\d{1,2})\.?\s*[-–]\s*(\d{1,2})\.(\d{1,2})", rule[1]):
                if (start := _date(year, int(m1), int(d1))) and (end := _date(year, int(m2), int(d2))):
                    out |= _weekly(start, end, rule[2])
        return out
    if re.search(r"páros|páratlan|kéthet|havonta", text, re.I):
        return _phrase(text, year)
    # only the names that follow directly: the next sentence can be about something else
    names = re.match(rf"\W*(?:minden\s+(?:héten?\s+)?)?((?:{_DAY_NAME})\w*(?:\s*(?:,|és|-)\s*(?:{_DAY_NAME})\w*)*)", text, re.I)
    return _weekly(date(year, 1, 1), date(year, 12, 31), names[1]) if names else set()


def _weekly(start: date, end: date, names: str) -> set[date]:
    wanted = {i for i, n in enumerate(_WEEKDAYS) if re.search(rf"\b{n}", names, re.I)}
    return {d for n in range((end - start).days + 1) if (d := start + timedelta(days=n)).weekday() in wanted}
