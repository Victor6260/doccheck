# DocCheck

**Catch AI extraction errors before they reach your spreadsheet.**

[Live demo](https://doccheck-victor.streamlit.app/) · [Evaluation](https://doccheck-victor.streamlit.app/evaluation)

![DocCheck flags a customer order date that was extracted as the invoice date](assets/home/screenshot.png)

An LLM can copy the fields of an invoice into a table with about 96% accuracy. The problem is the rest: when a
field is missing from the document, the model often fills in something that looks right, and nothing tells you.
DocCheck adds checks around the model and sends doubtful values to a person, with the reason and the place on
the page.

## Results

Each method reads the same 240 synthetic test documents once, 1,680 fields in total. In 144 of those fields the
right answer is empty, because the document does not contain the value.

| Method | Correct values | Errors with no warning | Made-up values with no warning |
|---|---|---|---|
| OCR and rules, no AI | 50.8% | 827 | 21 of 144 |
| Gemini alone | 96.2% | 64 | 39 of 144 |
| **Gemini + DocCheck** | **97.1%** | **9** | **3 of 144** |

- Errors with no warning fell by 86% compared with Gemini alone, from 3.8% to 0.5% of all fields.
- 99.4% of the fields that DocCheck accepted without review were correct (1,415 of 1,424).
- In return, a person looks at 15.2% of the fields. Of these 256 flags, 39 were errors, 101 were required fields that
  really are missing, and 116 were false alarms.

The improvement has two sources. DocCheck uses a stricter prompt than "Gemini alone", in a separate model call, and
matches every value with its quote. That lowered the errors from 64 to 48. The checks then flagged 39 of those 48.
Flagging does not change a value, so it makes errors visible and does not remove them.

The checks were designed on 160 other documents, where errors with no warning went from 37 to 10.

Definitions, limits and all numbers are on the
[evaluation page](https://doccheck-victor.streamlit.app/evaluation).

## How it works

1. **Extract.** Gemini reads the page image and returns every field as JSON: the value, the label printed next to
   it and an exact quote.
2. **Match the evidence.** Code checks that the value really appears in its quote. A total that the model
   calculated by itself is removed.
3. **Validate.**
   - A second Gemini call sees only the label and decides if it names the field. This stops an order date from
     passing as an invoice date.
   - Sums and date order are tested with rules from the schema file.
   - Tesseract OCR reads names and IDs again.
4. **Review.** Flagged fields come first. You confirm, correct or empty them, and the CSV keeps every status.

Fields and rules live in [`schemas/`](schemas), one YAML file per document type.

## What did not work

The first version of the checks only asked the model to quote its source. Errors did not go down. The estimate
number on an invoice is a real quote too, so the check passed. That led to the label check. The next version deleted
every doubtful value, and accuracy fell from 96.7% to 94.2% because it threw away correct values with unusual labels.
Now a doubtful value stays as a suggestion that a person confirms.

These steps were tested on the development documents.

## Run it locally

Tested with Python 3.12. Tesseract is needed for the OCR checks.

```bash
git clone https://github.com/Victor6260/doccheck.git
cd doccheck
pip install -r requirements.txt
brew install tesseract              # Ubuntu: sudo apt install tesseract-ocr
streamlit run app.py
```

To read your own PDFs, create a free [Gemini API key](https://aistudio.google.com) and save it in a file named `.env`:

```
GEMINI_API_KEY=your-key
```

A page called Your Document then appears in the menu. The page image is sent to Google Gemini, so use made-up or
public documents only.

## Reproduce the evaluation

```bash
python -m scripts.make_dataset
python -m scripts.evaluate baseline
python -m scripts.evaluate llm_simple --model gemini-3.5-flash-lite
python -m scripts.evaluate llm_verified --model gemini-3.5-flash-lite
python -m pytest
```

These commands score the development set. Saved Gemini replies in `results/cache` are reused, so they need no API
calls.

## Project layout

| Folder | Contents |
|---|---|
| `doccheck/` | Extraction methods, checks and scoring |
| `schemas/` | Fields and rules of each document type |
| `scripts/` | Dataset, evaluation and demo builder |
| `web/`, `app.py` | Website: review logic, metrics, pages and styles |
| `data/` | Synthetic documents with answer keys |
| `results/` | One row per judged field, and saved model replies |

## Use of AI

I built this project with an AI coding assistant (Claude). I chose to use two sources of test data, asked for harder cases with missing fields, and ran the experiments. Claude and ChatGPT wrote the content of the synthetic documents, and DocCheck itself uses Gemini to read them.

## Limits

- All documents are synthetic, and the pen marks use a handwriting font. Results on real scans will differ.
- In about a quarter of the invoices, the date has a label such as Move Date or Order Date. The answer key counts it
  as the invoice date, which is open to debate.
- Two document types, one page each, in English, and one model.
- 9 of the 48 errors in the final test had no warning. In 4 of them, the model copied only part of a
  service name. The "Missed detection" example in the demo explains a similar case from the development documents.
