"""Write the public subset to a Google Sheets spreadsheet, one tab per file (make sheets).

Tableau Public refreshes a Google Sheets source every 24 hours, and no other source.
GOOGLE_SA_KEY (service account JSON key, outside the repo) and PUBLIC_SHEET_ID come from .env.
Each tab is cleared and rewritten. A column of numbers, booleans or dates is sent as values (dates shown
as yyyy-mm-dd), any other column as text. The public check of make check runs again on each file before it is sent.
gspread retries on HTTP 429 and 5xx. A network error gets one retry after 60 s. Any other failure ends with exit code 1, so the refresh stops and notifies.
"""

import csv
import io
import os
import re
import sys
from datetime import date

import gspread

from running import ROOT, athlete
from running.net import retry_once
from running.publish import PUBLIC, PUBLIC_FILES, public_problems, read_env

NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][-+]?\d+)?")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SHEETS_EPOCH = date(1899, 12, 30)  # day 0 of a Sheets date
DATE_FORMAT = {"numberFormat": {"type": "DATE", "pattern": "yyyy-mm-dd"}}


def column(values: list[str]) -> list:
    """CSV texts of one column as typed Sheets values. A column is typed only when every non empty value fits."""
    full = [v for v in values if v]
    if full and all(NUMBER.fullmatch(v) for v in full):
        return [(int(v) if v.lstrip("-").isdigit() else float(v)) if v else "" for v in values]
    if full and all(v in ("true", "false") for v in full):
        return [v == "true" if v else "" for v in values]
    if full and all(ISO_DATE.fullmatch(v) for v in full):
        return [(date.fromisoformat(v) - SHEETS_EPOCH).days if v else "" for v in values]
    return values


def tabs(body) -> dict[str, list[list[str]]]:
    """The public CSV files as rows of text, after the public check. Stops on any problem."""
    found = sorted(p.name for p in PUBLIC.glob("*.csv"))
    if found != sorted(PUBLIC_FILES):
        raise SystemExit(f"public subset: expected {sorted(PUBLIC_FILES)}, found {found}. Run make refresh.")
    out = {}
    for name in PUBLIC_FILES:
        text = (PUBLIC / name).read_text(encoding="utf-8")
        if problems := public_problems(name, text, body):
            raise SystemExit(f"public/{name} not sent to Google Sheets: {', '.join(problems)}")
        out[name.removesuffix(".csv")] = list(csv.reader(io.StringIO(text)))
    return out


def write(book, tables: dict[str, list[list[str]]]) -> None:
    """Clear and rewrite one tab per table. Other tabs are left alone."""
    book.update_locale("en_US")
    existing = {ws.title: ws for ws in book.worksheets()}
    for name, rows in tables.items():
        n_rows, n_cols = max(len(rows), 2), len(rows[0])  # 2 rows minimum, because the header is frozen
        ws = existing.get(name) or book.add_worksheet(name, rows=n_rows, cols=n_cols)
        ws.resize(rows=n_rows, cols=n_cols)
        ws.clear()
        columns = [column([row[j] for row in rows[1:]]) for j in range(n_cols)]
        ws.update([rows[0]] + [list(r) for r in zip(*columns)], "A1", value_input_option="RAW")
        ws.freeze(rows=1)
        for j in range(n_cols):
            full = [row[j] for row in rows[1:] if row[j]]
            if full and all(ISO_DATE.fullmatch(v) for v in full):
                col = gspread.utils.rowcol_to_a1(1, j + 1)[:-1]
                ws.format(f"{col}2:{col}{n_rows}", DATE_FORMAT)
        print(f"sheets: {name}: {len(rows) - 1} rows, {n_cols} columns")


def send(key: str, sheet_id: str, tables: dict[str, list[list[str]]]) -> None:
    """Connect and write every tab. Safe to run again, because each tab is cleared first."""
    client = gspread.service_account(filename=os.path.expanduser(key), http_client=gspread.BackOffHTTPClient)
    write(client.open_by_key(sheet_id), tables)


def main() -> int:
    env = read_env(ROOT / ".env")
    key, sheet_id = env.get("GOOGLE_SA_KEY"), env.get("PUBLIC_SHEET_ID")
    if not key or not sheet_id:
        print("GOOGLE_SA_KEY or PUBLIC_SHEET_ID missing in .env (see .env.example)", file=sys.stderr)
        return 2
    tables = tabs(athlete.load())
    try:
        retry_once(lambda: send(key, sheet_id, tables))
    except Exception as exc:  # noqa: BLE001
        # The message names the error only. The key file content is never printed.
        print(f"Google Sheets publish failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"{len(tables)} tabs written to Google Sheets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
