"""Plain Python checks on what the LLM returned. No AI is used here."""
import re
from datetime import date, datetime
from decimal import Decimal

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%d %b %Y"]
DATE_PATTERN = r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]+ \d{1,2}, \d{4}|\d{1,2} [A-Za-z]{3} \d{4}"


def dates_in(text):
    text = " ".join(text.split())  # a date can be split over two lines
    found = set()
    for match in re.findall(DATE_PATTERN, text):
        for date_format in DATE_FORMATS:
            try:
                found.add(datetime.strptime(match, date_format).date())
            except ValueError:
                pass
    return found


def numbers_in(text):
    return {Decimal(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def is_supported(value, quote):
    """Does the quoted text really contain this value?"""
    if not quote:
        return False
    if isinstance(value, date):
        return value in dates_in(quote)
    if isinstance(value, (int, Decimal)):
        return Decimal(value) in numbers_in(quote)

    def simple(text):
        return " ".join(str(text).lower().split())
    return simple(value) in simple(quote)


def confirmed_by_rows(record, checks):
    """Amounts that equal the sum of the table rows. Arithmetic is better proof than a label."""
    confirmed = set()
    for check in checks:
        if check["rule"] == "list_sum":
            values = [row[check["column"]] for row in record.get(check["list"]) or []]
            if values and None not in values and sum(values) == record[check["total"]]:
                confirmed.add(check["total"])
    return confirmed


def failed_checks(record, checks):
    """Return the names of fields that do not add up. Rules come from the schema file."""
    suspects = set()
    for check in checks:
        rule = check["rule"]
        rows = record.get(check.get("list")) or []
        if rule == "sum":
            names = [*check["parts"], check["total"]]
            values = [record[name] for name in names]
            if None not in values and sum(values[:-1]) != values[-1]:
                suspects.update(names)
        elif rule == "row_product":
            for row in rows:
                a, b = (row[name] for name in check["parts"])
                if None in (a, b, row[check["total"]]) or a * b != row[check["total"]]:
                    suspects.add(check["list"])
        elif rule == "list_sum":
            values, total = [row[check["column"]] for row in rows], record[check["total"]]
            if rows and None not in values and total is not None and sum(values) != total:
                suspects.update([check["list"], check["total"]])
        elif rule == "order":
            first, last = record[check["first"]], record[check["last"]]
            if first and last and first > last:
                suspects.update([check["first"], check["last"]])
        else:
            raise ValueError(f"unknown rule: {rule}")
    return suspects
