"""A design from a CSV: the R code's ExpDesign.csv and one column per factor."""

from __future__ import annotations

from pathlib import Path

import pytest

from pytrackinganalysis import design_csv
from pytrackinganalysis.design_csv import parse_design_csv

R_DDROP = Path(__file__).resolve().parents[2] / "Arena_R_Code" / "Data" / "DDropData" / "ExpDesign.csv"

#: The R code's DDrop design, shortened: trials 1 and 2 re-drop flies 1-3;
#: trial 3 holds new flies, each tube on another treatment.
R_STYLE = """Run,TrackingRegion,ObjectID,Treatment,Fly
1,T1,0,A,1
1,T2,0,B,2
1,T3,0,C,3
2,T1,0,A,1
2,T2,0,B,2
2,T3,0,C,3
3,T1,0,B,4
3,T2,0,C,5
3,T3,0,A,6
"""


def test_the_r_ddrop_layout():
    design = parse_design_csv(R_STYLE, {})
    assert design.rows == 9
    assert design.factors == {"Treatment": ["A", "B", "C"]}
    assert design.added == {"Treatment": ["A", "B", "C"]}
    assert design.ignored == ["ObjectID"]
    ## Every tube of every trial has its own levels (ADR-0025).
    assert design.regions == {}
    assert design.tubes() == ["T1", "T2", "T3"]
    assert design.trials[(1, "T1")] == {"fly": "1", "levels": {"Treatment": "A"}}
    assert design.trials[(3, "T1")] == {"fly": "4", "levels": {"Treatment": "B"}}


def test_a_treatment_column_is_split_over_the_declared_factors():
    text = "TrackingRegion,Treatment\nT_0,\"Fed, Female\"\nT_1,\"Starved, Male\"\nT_2,\n"
    design = parse_design_csv(text, {"Diet": ["Fed", "Starved"], "Sex": ["Female", "Male"]})
    assert design.regions == {"T_0": {"Diet": "Fed", "Sex": "Female"},
                              "T_1": {"Diet": "Starved", "Sex": "Male"}, "T_2": {}}
    assert design.trials == {} and design.added == {}
    assert design.treatment(design.regions["T_1"]) == "Starved, Male"


def test_a_new_level_of_the_only_factor_is_added():
    design = parse_design_csv("Region,Treatment\nT_0,Ctrl\nT_1,RNAi\n",
                              {"Genotype": ["Ctrl"]})
    assert design.factors == {"Genotype": ["Ctrl", "RNAi"]}
    assert design.added == {"Genotype": ["RNAi"]}


def test_one_column_per_factor_and_headers_loosely_matched():
    text = ("tracking_region;diet;Sex;Notes\n"
            "T_0;Fed;Female;broken\nT_1;Starved;Male;\n")
    design = parse_design_csv(text, {"Diet": ["Fed"]})
    assert design.regions["T_1"] == {"Diet": "Starved", "Sex": "Male"}
    assert design.added == {"Diet": ["Starved"], "Sex": ["Female", "Male"]}
    assert design.ignored == ["Notes"]


def test_a_utf8_bom_from_excel_is_read(tmp_path):
    path = tmp_path / "design.csv"
    path.write_text("TrackingRegion,Treatment\nT_0,A\n", encoding="utf-8-sig")
    assert design_csv.read_design_csv(path, {}).regions == {"T_0": {"Treatment": "A"}}


def test_excels_windows_csv_is_read(tmp_path):
    """Excel's "CSV (Comma delimited)" on Windows is cp1252, not UTF-8."""
    path = tmp_path / "design.csv"
    path.write_bytes("TrackingRegion,Dose\r\nT_0,5 µM\r\n".encode("cp1252"))
    assert design_csv.read_design_csv(path, {"Dose": ["5 µM"]}).regions \
        == {"T_0": {"Dose": "5 µM"}}


@pytest.mark.parametrize("text, words", [
    ("Treatment\nA\n", "No TrackingRegion column"),
    ("TrackingRegion\nT_0\n", "No treatment"),
    ("TrackingRegion,Treatment,Diet\nT_0,A,Fed\n", "name the treatment one way"),
    ("TrackingRegion,Treatment\nT_0,Purple\n", "not a level of any design factor"),
    ("TrackingRegion,Treatment\nT_0,Fed\nT_0,Starved\n", "two different assignments"),
    ("Run,TrackingRegion,Treatment\nx,T_0,Fed\n", "not a trial number"),
    ("Run,TrackingRegion,Treatment\n1.5,T_0,Fed\n", "not a trial number"),
    ("TrackingRegion,Treatment\n,Fed\n", "names no tube"),
    ("TrackingRegion,Treatment\n", "no rows"),
    ("", "empty"),
])
def test_what_cannot_be_read_says_why(text, words):
    factors = {"Diet": ["Fed", "Starved"], "Sex": ["Female", "Male"]}
    with pytest.raises(ValueError, match=words):
        parse_design_csv(text, factors)


def test_the_same_row_twice_is_fine():
    design = parse_design_csv("TrackingRegion,Treatment\nT_0,A\nT_0,A\n", {})
    assert design.regions == {"T_0": {"Treatment": "A"}}


def test_export_reads_back_the_same_design():
    factors = {"Diet": ["Fed", "Starved"], "Sex": ["Female", "Male"]}
    regions = {"T_0": {"Diet": "Fed", "Sex": "Male"}, "T_1": {"Diet": "Starved"}}
    text = design_csv.design_csv_text(factors, regions)
    assert text.splitlines()[0] == "TrackingRegion,Diet,Sex"
    assert parse_design_csv(text, factors).regions == regions

    trials = {(1, "T_0"): {"fly": "1", "levels": regions["T_0"]},
              (2, "T_0"): {"fly": "1", "levels": regions["T_0"]},
              (2, "T_1"): {"fly": "", "levels": {"Diet": "Fed", "Sex": "Male"}}}
    text = design_csv.design_csv_text(factors, {}, trials)
    back = parse_design_csv(text, factors)
    assert back.trials == {key: {"fly": entry["fly"] or None, "levels": entry["levels"]}
                           for key, entry in trials.items()}


@pytest.mark.skipif(not R_DDROP.is_file(), reason="the R code's example is not here")
def test_the_r_codes_own_example():
    design = design_csv.read_design_csv(R_DDROP, {})
    assert design.rows == 42 and len(design.tubes()) == 14
    assert {t for t, _ in design.trials} == {1, 2, 3}
    assert all(e["levels"] for e in design.trials.values())
