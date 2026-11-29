"""Deterministic check of printed lab values against printed reference ranges (services/report_values.py).
The expected statuses below were read off the synthetic reports in docs/sample_reports by hand."""
from pathlib import Path

import pytest
from pypdf import PdfReader

from app.api.reports import _tidy
from app.services.report_values import check_report

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "sample_reports"


def _statuses(name: str) -> dict[str, str]:
    text = _tidy("\n".join(p.extract_text() or "" for p in PdfReader(str(SAMPLES / f"{name}.pdf")).pages))
    return {v.name: v.status for v in check_report(text)}


@pytest.mark.parametrize("report,expected", [
    ("cbc", {"Haemoglobin": "low", "MCV": "low", "Platelet count": "within range", "Total WBC count": "within range"}),
    ("glucose", {"Fasting plasma glucose": "high", "Post-prandial glucose": "high", "HbA1c": "high"}),
    ("lipid", {"Total cholesterol": "high", "LDL cholesterol": "high", "HDL cholesterol": "low", "Triglycerides": "within range"}),
    ("thyroid", {"TSH": "high", "Free T4": "within range", "Free T3": "within range"}),
    ("liver", {"ALT (SGPT)": "high", "AST (SGOT)": "high", "Total bilirubin": "within range"}),
    # the model got these wrong in live testing: urea is within range, eGFR 84 is BELOW "above 90", uric acid is missing
    ("kidney", {"Blood urea": "within range", "eGFR": "low", "Uric acid": "missing result", "Serum creatinine": "within range"}),
    ("ambiguous", {"Protein": "outside reference", "RBC": "outside reference", "Pus cells": "high", "Glucose": "within range"}),
])
def test_statuses_match_the_printed_ranges(report, expected):
    got = _statuses(report)
    for name, status in expected.items():
        assert got.get(name) == status, (name, got)


def test_scanned_pdf_gives_nothing_to_check():
    assert check_report(_tidy("\n".join(p.extract_text() or "" for p in PdfReader(str(SAMPLES / "scanned_cbc.pdf")).pages)) or "") == []


@pytest.mark.parametrize("line,status", [
    ("Haemoglobin: 12.8 g/dL (12-15)", "within range"),        # the demo patient's report format
    ("Platelets: 90 x10^9/L (150-400)", "low"),
    ("Vitamin D  12  ng/mL  30 - 100", "low"),
])
def test_other_row_formats(line, status):
    assert [v.status for v in check_report(line)] == [status]


def test_headers_descriptions_and_unranged_rows_are_not_guessed():
    text = "Test  Result  Unit  Reference range\nColour  Pale yellow  Pale yellow\nNS1 antigen (dengue): Negative\nComment: repeat sample advised"
    assert check_report(text) == []
