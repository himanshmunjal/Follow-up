"""Read a student list and write the same list back with interview links."""

import csv
import io
import re
from datetime import datetime, timedelta, timezone
from zipfile import ZipFile

from fastapi import HTTPException, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from backend.drafting import MAX_FILE

MAX_ROWS = 500
EMAIL = re.compile(r"[^\s@<>(),;]+@[^\s@<>(),;]+\.[^\s@<>(),;]+")


def table(file: UploadFile):
    """Return the first sheet as rows of text."""
    data = file.file.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise HTTPException(413, "Choose a file under 2 MB.")
    ext = (file.filename or "").lower().split(".")[-1]
    if ext not in ("xlsx", "csv"):
        raise HTTPException(
            422, "Upload an .xlsx or .csv file. Save older .xls files as .xlsx first."
        )
    try:
        if ext == "csv":
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        else:
            with ZipFile(io.BytesIO(data)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 16 * 1024 * 1024:
                    raise ValueError
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheet = book.worksheets[0]
            # Some exporters record the wrong size, which would hide rows.
            sheet.reset_dimensions()
            rows = list(sheet.iter_rows(max_row=5000, max_col=50, values_only=True))
    except Exception:
        raise HTTPException(
            422, "Could not read this file. Save it again as .xlsx and retry."
        )
    return [
        [" ".join(str(c).split()) if c is not None else "" for c in row]
        for row in rows
    ]


def columns(row):
    """Find the name columns and the email column in a heading row."""
    heads = [re.sub(r"[^a-z]+", " ", c.lower()).strip() for c in row]
    email = next(
        (i for i, h in enumerate(heads) if re.search(r"\be ?mail\b|^mail\b", h)), None
    )
    if email is None:
        return None
    for wanted in (
        ("name",),
        ("student name", "candidate name", "full name", "name of student"),
        ("student", "candidate"),
    ):
        for i, h in enumerate(heads):
            if h in wanted:
                return [i], email
    split = [heads.index(h) for h in ("first name", "last name") if h in heads]
    if split:
        return split, email
    names = [i for i, h in enumerate(heads) if "name" in h.split() and i != email]
    # Several unknown name columns, such as father and college, are ambiguous.
    return (names, email) if len(names) == 1 else None


def students(file: UploadFile, count: int):
    """Validate the whole list before any link is created."""
    rows = table(file)
    for start, row in enumerate(rows[:20]):
        if found := columns(row):
            break
    else:
        raise HTTPException(
            422, "Add a heading row with a Name column and an Email column."
        )
    names, email = found
    people, problems, seen = [], [], {}
    for number, row in enumerate(rows[start + 1 :], start + 2):
        if not any(row):
            continue
        row = row + [""] * (max(*names, email) + 1 - len(row))
        name = " ".join(row[i] for i in names if row[i])
        address = row[email]
        if not name and not address:
            continue
        if not name or len(name) > 120:
            problems.append(f"Row {number}: check the name.")
        if len(address) > 254 or not EMAIL.fullmatch(address):
            problems.append(f"Row {number}: check the email address.")
        elif first := seen.get(address.casefold()):
            problems.append(f"Row {number}: same email as row {first}.")
        else:
            seen[address.casefold()] = number
        people.append((name, address))
    if problems:
        more = len(problems) - 5
        raise HTTPException(
            422,
            "No links were created. "
            + " ".join(problems[:5])
            + (f" And {more} more." if more > 0 else ""),
        )
    if len(people) != count:
        raise HTTPException(
            422,
            f"No links were created. You asked for {count} but the file has "
            f"{len(people)} students.",
        )
    return people


def reference(name, email):
    return f"{name} ({email})"


def address(ref):
    """The email inside a bulk reference. Other references have none."""
    match = re.search(r"\(([^()]+@[^()]+)\)$", ref)
    return match and match[1].casefold()


def clock(at):
    return at.strftime("%I:%M %p").lstrip("0")


def slots(count, minutes, first, opens, closes, gap, zone, limit):
    """Back-to-back times from `first`, carried over to the next day when full.

    `zone` is minutes ahead of UTC and `limit` is the latest allowed start.
    """
    tz = timezone(timedelta(minutes=zone))
    day = datetime.combine(first, opens, tz)
    if day <= datetime.now(tz):
        raise HTTPException(422, "No links were created. Choose a later start.")
    if datetime.combine(first, closes, tz) < day + timedelta(minutes=minutes):
        raise HTTPException(
            422,
            f"No links were created. The daily hours are too short for one "
            f"{minutes}-minute interview.",
        )
    made, at = [], day
    while len(made) < count:
        end = at + timedelta(minutes=minutes)
        if end > datetime.combine(day.date(), closes, tz):
            day += timedelta(days=1)
            at = day
            continue
        if at.timestamp() >= limit:
            raise HTTPException(
                422,
                f"No links were created. Interviews must start before "
                f"{datetime.fromtimestamp(limit, tz):%d %b %Y}, so only {len(made)} of "
                f"{count} fit. Start earlier, use longer daily hours or invite fewer "
                "students at a time.",
            )
        made.append(
            dict(
                date=at.strftime("%a %d %b %Y"),
                time=f"{clock(at)} - {clock(end)}",
                ends=end.timestamp(),
            )
        )
        at = end + timedelta(minutes=gap)
    return made


def zone_name(zone):
    hours, minutes = divmod(abs(zone), 60)
    return f"UTC{'-' if zone < 0 else '+'}{hours:02}:{minutes:02}"


def workbook(rows, zone=None):
    book = Workbook()
    sheet = book.active
    sheet.title = "Interview links"
    keys = ["name", "email", "link", "status"]
    heads = ["Name", "Email", "Interview link", "Status"]
    if zone is not None:
        keys += ["date", "time"]
        heads += ["Interview date", f"Interview time ({zone_name(zone)})"]
    sheet.append(heads)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for r, row in enumerate(rows, 2):
        for c, key in enumerate(keys, 1):
            cell = sheet.cell(r, c, row.get(key, ""))
            # Uploaded text must never run as a formula.
            if cell.value:
                cell.data_type = "s"
    for column, width in zip("ABCDEF", (28, 34, 80, 34, 20, 30)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
