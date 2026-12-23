"""Applications → .xlsx: one sheet per kind plus the statistics."""

import io
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.db.models import Application, ApplicationKind
from app.domain import application_stats
from app.domain.application_labels import label, status_label

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

COMMON = ("company", "title", "location", "status", "applied_on", "pay_min", "pay_max",
          "currency", "pay_period", "fit_pct", "source")  # fmt: skip
TAIL = ("cv_version", "next_step", "next_step_on", "contact", "url", "notes")
COLUMNS: dict[str, tuple[str, ...]] = {
    ApplicationKind.JOB: (*COMMON, "job_type", *TAIL),
    ApplicationKind.FREELANCE: (
        *COMMON, "connects", "competitors", "client_rating", "earned", *TAIL,
    ),
}  # fmt: skip
MONEY = {"pay_min", "pay_max", "earned"}
MAX_WIDTH = 46
MAX_CELL_CHARS = 32_000  # Excel's limit is 32,767

HEAD_FONT = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="2442C9")


def _write(cell: Cell, value: Any) -> None:
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)[:MAX_CELL_CHARS]
        cell.value = value
        # User text starting with "=" must stay text, never become a formula.
        cell.data_type = "s"
        return
    cell.value = value
    if isinstance(value, date):
        cell.number_format = "DD.MM.YYYY"


def _display(app: Application, column: str, locale: str) -> Any:
    value = getattr(app, column)
    if value is None:
        return None
    if column == "status":
        return status_label(app.kind, value, locale)
    if column in ("job_type", "pay_period"):
        return label(f"{column}.{value}", locale)
    if column == "fit_pct":
        return value / 100
    return float(value) if column in MONEY or column == "client_rating" else value


def _row(sheet: Worksheet, row: int, values: list[Any]) -> None:
    for i, value in enumerate(values, start=1):
        cell = sheet.cell(row=row, column=i)
        assert isinstance(cell, Cell)
        _write(cell, value)


def _header(sheet: Worksheet, titles: list[str]) -> None:
    _row(sheet, 1, titles)
    for cell in sheet[1]:
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"


def _fit_widths(sheet: Worksheet) -> None:
    for i, cells in enumerate(sheet.iter_cols(), start=1):
        longest = max(len(str(c.value)) if c.value is not None else 0 for c in cells)
        sheet.column_dimensions[get_column_letter(i)].width = min(max(longest + 3, 11), MAX_WIDTH)


def _applications_sheet(sheet: Worksheet, apps: list[Application], kind: str, locale: str) -> None:
    columns = COLUMNS[kind]
    _header(sheet, [label(f"column.{c}", locale) for c in columns])
    for r, app in enumerate(apps, start=2):
        _row(sheet, r, [_display(app, c, locale) for c in columns])
        for i, column in enumerate(columns, start=1):
            cell = sheet.cell(row=r, column=i)
            if column in MONEY:
                cell.number_format = "#,##0.00"
            elif column == "fit_pct":
                cell.number_format = "0%"
    sheet.auto_filter.ref = sheet.dimensions
    _fit_widths(sheet)


def _stats_rows(apps: list[Application], kind: str, locale: str, now: date) -> list[list[Any]]:
    stats = application_stats.compute(apps, kind, now)
    rows: list[list[Any]] = [[label(f"kind.{kind}", locale)]]
    for stage in stats.funnel:
        rate = f"{stage.rate}%" if stage.rate is not None else None
        rows.append([status_label(kind, stage.status, locale), stage.count, rate])
    rows.append([label("stats.rejected", locale), stats.rejected])
    rows.append([label("stats.waiting", locale), stats.waiting])
    if stats.fit_average is not None:
        rows.append([label("stats.fit", locale), f"{stats.fit_average}%"])
    if stats.response_days is not None:
        rows.append([label("stats.response_days", locale), stats.response_days])
    for pay in stats.pay:
        basis = label(f"pay_period.{pay.basis}", locale)
        name = f"{label('stats.average_pay', locale)}, {pay.currency}, {basis}"
        rows.append([name, pay.average, f"n = {pay.count}"])
    for money in stats.earned:
        rows.append([f"{label('column.earned', locale)}, {money.currency}", float(money.amount)])
    return rows


def build_workbook(apps: list[Application], locale: str, now: date) -> bytes:
    book = Workbook()
    book.remove(book.worksheets[0])
    split = {kind: [a for a in apps if a.kind == kind] for kind in COLUMNS}
    for kind, items in split.items():
        sheet = book.create_sheet(label(f"kind.{kind}", locale))
        _applications_sheet(sheet, items, kind, locale)

    sheet = book.create_sheet(label("stats.title", locale))
    row = 1
    for kind, items in split.items():
        for i, values in enumerate(_stats_rows(items, kind, locale, now)):
            _row(sheet, row, values)
            if i == 0:
                sheet.cell(row=row, column=1).font = Font(bold=True, size=13)
            row += 1
        row += 1
    _fit_widths(sheet)

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
