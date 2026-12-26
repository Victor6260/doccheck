def same(expected, predicted):
    """Compare two values. For text, ignore capital letters and extra spaces."""
    if isinstance(expected, str) and isinstance(predicted, str):
        return " ".join(expected.lower().split()) == " ".join(predicted.lower().split())
    if isinstance(expected, list) and isinstance(predicted, list):
        # A table counts as one field: every row must match.
        return len(expected) == len(predicted) and all(map(same, expected, predicted))
    if isinstance(expected, dict) and isinstance(predicted, dict):
        return all(same(expected[key], predicted.get(key)) for key in expected)
    return expected == predicted


def judge(expected, predicted):
    """Return correct, wrong, missed or fabricated for one field."""
    if expected is None and predicted is None:
        return "correct"      # E: not in the document, left empty
    if expected is None:
        return "fabricated"   # D: not in the document, but a value was made up
    if predicted is None:
        return "missed"       # C: in the document, but not found
    if same(expected, predicted):
        return "correct"      # A: the values match
    return "wrong"            # B: both have a value, but they differ
