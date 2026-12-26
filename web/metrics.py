"""Turn the saved evaluation files into the numbers on the website. No Streamlit here."""
import csv
from pathlib import Path

RESULTS = Path("results")
MODEL = "gemini-3.5-flash-lite"
OCR, GEMINI, DOCCHECK = "baseline", f"llm_simple_{MODEL}", f"llm_verified_{MODEL}"


def load(method, split, folder=RESULTS):
    """All judged fields of one run, or None if that run has not finished."""
    path = Path(folder) / f"{method}_{split}.csv"
    if not path.exists():
        return None
    with open(path, newline="") as file:
        return list(csv.DictReader(file))


def measure(rows):
    """Count everything the website reports.

    error:   the value is wrong, missed or made up
    flagged: the tool asked a person to check the field
    silent:  an error that was not flagged. A flagged error is still an error.
    absent:  the field is not in the document, so the right answer is empty
    """
    errors = [row for row in rows if row["result"] != "correct"]
    flagged = [row for row in rows if row["review"]]
    absent = [row for row in rows if row["expected"] == ""]
    silent = [row for row in errors if not row["review"]]
    made_up = [row for row in absent if row["result"] == "fabricated"]
    caught = len(errors) - len(silent)
    accepted = len(rows) - len(flagged)
    return {
        "documents": len({row["id"] for row in rows}),
        "fields": len(rows),
        "correct": len(rows) - len(errors),
        "errors": len(errors),
        "silent": len(silent),
        "absent": len(absent),
        "made_up": len(made_up),
        "made_up_silent": sum(not row["review"] for row in made_up),
        "flagged": len(flagged),
        "caught": caught,
        "rightly_empty": sum(row["expected"] == "" and row["result"] == "correct" for row in flagged),
        "accepted": accepted,
        "accepted_correct": accepted - len(silent),
    }


def share(part, whole):
    return f"{part / whole:.1%}" if whole else "n/a"


def drop(before, after):
    """Relative reduction of a rate, such as 73%. Each argument is (count, total)."""
    return f"{1 - (after[0] / after[1]) / (before[0] / before[1]):.0%}"


def points(before, after):
    """Absolute reduction of a rate in percentage points, such as 2.4."""
    return f"{100 * (before[0] / before[1] - after[0] / after[1]):.1f}"


def silent_rates(before, after):
    return [(run["silent"], run["fields"]) for run in (before, after)]


def made_up_rates(before, after):
    return [(run["made_up_silent"], run["absent"]) for run in (before, after)]


def same_fields(rows, others):
    """Two runs can only be compared if they judged the same fields of the same documents."""
    return {(row["id"], row["field"]) for row in rows} == {(row["id"], row["field"]) for row in others}


def by_condition(rows):
    """Correct fields for each kind of document, in the order they appear."""
    groups = {}
    for row in rows:
        groups.setdefault(row["condition"], []).append(row["result"] == "correct")
    return {name: (sum(values), len(values)) for name, values in groups.items()}
