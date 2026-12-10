"""Tests for the AI Summary feature (CONTEXT.md, ADR-0004): the saved-file
lifecycle, report embedding, the payload builder and the ExperimentType prompt
hook. The provider layer is pyLabKit's (``labkit.ai``), tested there.

Hermetic — no provider SDK call is ever made.
"""

from __future__ import annotations

import os
import pathlib

import numpy as np
import pandas as pd

from labkit.report import model as m

from pytrackinganalysis import Parameters
from pytrackinganalysis.ai.payload import build_payload

_PHASES = [(0, 10), (10, 70), (70, float("inf"))]


class _FakeArena:
    def __init__(self, summary):
        self._summary = summary
        self.experiment_name = "E"

    def summarize(self, range_minutes=(0, 0), remove_partners=False, **kw):
        return self._summary.copy()

    def summarize_facet(self, cutoffs=None, remove_partners=False, **kw):
        frames = []
        for win in _PHASES:
            tmp = self._summary.copy()
            tmp["FacetRange"] = [win] * len(tmp)
            frames.append(tmp)
        return pd.concat(frames, ignore_index=True)

    def supports_data_quality(self):
        return False


def _twochoice_summary():
    treat = ["control"] * 4 + ["chr"] * 4
    n = len(treat)
    return pd.DataFrame({
        "Treatment": treat,
        "TotalDistancePerMin": np.linspace(8, 13, n),
        "PercWalking": np.linspace(0.2, 0.4, n),
        "PercResting": np.linspace(0.5, 0.3, n),
        "FinalPI": np.linspace(-0.5, 0.5, n),
        "FinalPercentage": np.linspace(0.3, 0.8, n),
        "Transitions": np.linspace(2, 16, n),
        "TransitionsPerMin": np.linspace(0.2, 1.6, n),
    })


def _model_exp(tmp_path, facet_cutoffs=(10,)):
    """A minimal real ``Experiment`` (bypassing __init__) over a fake arena."""
    from pytrackinganalysis import experiment_types as et
    from pytrackinganalysis.Experiment import Experiment

    analysis = tmp_path / "analysis"
    qc = tmp_path / "qc"
    analysis.mkdir(exist_ok=True)
    qc.mkdir(exist_ok=True)

    class _Exp(Experiment):
        def __init__(self):
            self.arena = _FakeArena(_twochoice_summary())
            self.project_directory = str(tmp_path)
            self.analysis_path = str(analysis) + os.sep
            self.qc_path = str(qc) + os.sep
            self.config = {"global": {"tracking_rig": "colosseum"}}
            self.facet_cutoffs = list(facet_cutoffs) if facet_cutoffs else None
            self.experiment_type = et.get_experiment_type(None)
            self.parameters = Parameters.Parameters(
                tracking_type=Parameters.TrackingType.TWOCHOICETRACKER)

    return _Exp()


# --------------------------------------------------------------------------
# Saved-file lifecycle
# --------------------------------------------------------------------------

def test_ai_summary_roundtrip_with_provenance(tmp_path):
    exp = _model_exp(tmp_path)
    assert exp.read_ai_summary() is None

    path = exp.write_ai_summary("First para.\n\nSecond para.",
                                "Anthropic (Claude)", "claude-opus-5")
    assert os.path.basename(path) == "E_AI_Summary.txt"
    provenance, body = exp.read_ai_summary()
    assert provenance.startswith("Anthropic (Claude) claude-opus-5, ")
    assert body == "First para.\n\nSecond para."

    exp.delete_ai_summary()
    assert exp.read_ai_summary() is None
    exp.delete_ai_summary()  # deleting twice is fine


def test_writing_a_summary_also_writes_a_greppable_markdown_copy(tmp_path):
    """A fixed filename, so a later agent can find every narrative in a tree
    with one glob — no project or replicate name required."""
    from pytrackinganalysis.ai.narrative import AI_NARRATIVE_FILENAME

    exp = _model_exp(tmp_path)
    exp.write_ai_summary("Chrimson flies avoided the lit side.",
                         "Anthropic (Claude)", "claude-opus-5")
    md = pathlib.Path(exp.analysis_path) / AI_NARRATIVE_FILENAME
    assert md.is_file()
    body = md.read_text(encoding="utf-8")
    assert "Chrimson flies avoided the lit side." in body
    # Front matter says what the prose is about and where it came from.
    assert body.startswith("# AI narrative — E")
    assert "Anthropic (Claude) claude-opus-5" in body
    assert "Experiment (one replicate)" in body


def test_the_markdown_copy_dies_with_its_summary(tmp_path):
    """ADR-0004: a narrative is a derivative of one run. A second copy that
    outlived the run would be exactly the stale prose that rule forbids."""
    from pytrackinganalysis.ai.narrative import AI_NARRATIVE_FILENAME

    exp = _model_exp(tmp_path)
    exp.write_ai_summary("Old prose.", "Anthropic (Claude)", "claude-opus-5")
    md = pathlib.Path(exp.analysis_path) / AI_NARRATIVE_FILENAME
    assert md.is_file()
    exp.delete_ai_summary()
    assert not md.exists()
    exp.delete_ai_summary()          # deleting twice is fine


def test_project_summary_writes_its_own_markdown_copy(tmp_path):
    from pytrackinganalysis import project as prj
    from pytrackinganalysis.ai.narrative import AI_NARRATIVE_FILENAME
    from test_project import _make_project

    _make_project(tmp_path)
    project = prj.Project(str(tmp_path))
    project.write_ai_summary("Pooled PI favoured Chrimson.",
                             "Anthropic (Claude)", "claude-opus-5")
    md = pathlib.Path(project.analysis_path) / AI_NARRATIVE_FILENAME
    body = md.read_text(encoding="utf-8")
    assert "Pooled PI favoured Chrimson." in body
    # Project level names its replicates, so the file stands on its own.
    assert "Project (2 replicates pooled)" in body
    assert "Rep1, Rep2" in body
    project.delete_ai_summary()
    assert not md.exists()


def test_hand_written_summary_file_has_no_provenance(tmp_path):
    # A file without the marker (hand-edited) still yields its body — the
    # report must never silently drop what the file says.
    exp = _model_exp(tmp_path)
    with open(exp._ai_summary_path(), "w", encoding="utf-8") as handle:
        handle.write("Just some prose.\n")
    assert exp.read_ai_summary() == (None, "Just some prose.")


def test_run_analysis_deletes_the_saved_summary(tmp_path):
    # ADR-0004: the summary is a derivative of a single run; a re-run removes
    # it rather than letting stale prose sit beside fresh figures.
    exp = _model_exp(tmp_path)
    exp.write_ai_summary("Old prose.", "Anthropic (Claude)", "claude-opus-5")
    for name in ("experiment_summary", "run_qc", "save_summary", "stats",
                 "save_plots"):
        setattr(exp, name, lambda *a, **k: None)
    exp.run_analysis()
    assert exp.read_ai_summary() is None


# --------------------------------------------------------------------------
# Report embedding
# --------------------------------------------------------------------------

def test_report_embeds_labeled_ai_summary_when_file_exists(tmp_path):
    exp = _model_exp(tmp_path)
    exp.write_ai_summary("Flies preferred light.\n\nNo animals were excluded.",
                         "OpenAI", "gpt-5.2")

    blocks = exp.build_report_model().blocks
    headings = [b.text for b in blocks if isinstance(b, m.Heading)]
    assert "AI Summary" in headings
    paragraphs = [b.text for b in blocks if isinstance(b, m.Paragraph)]
    label = [p for p in paragraphs if p.startswith("AI-generated summary — ")]
    assert label and "OpenAI gpt-5.2" in label[0]
    assert "Review before relying on it." in label[0]
    assert "Flies preferred light." in paragraphs
    assert "No animals were excluded." in paragraphs
    # The section renders once, as prose — the txt must not also be embedded
    # as a raw Preformatted block by the *.txt sweep.
    assert not any(isinstance(b, m.Preformatted) and b.title == "E_AI_Summary"
                   for b in blocks)


def test_report_omits_ai_summary_without_the_file(tmp_path):
    blocks = _model_exp(tmp_path).build_report_model().blocks
    assert "AI Summary" not in [b.text for b in blocks
                                if isinstance(b, m.Heading)]


# --------------------------------------------------------------------------
# Payload builder
# --------------------------------------------------------------------------

def test_payload_serializes_report_and_csvs_and_collects_figures(tmp_path):
    exp = _model_exp(tmp_path)
    _twochoice_summary().to_csv(
        os.path.join(exp.analysis_path, "E_Summary.csv"), index=False)

    payload = build_payload(exp)
    assert "=== Analysis ===" in payload.text
    assert "--- E_Summary.csv ---" in payload.text
    assert "FinalPI" in payload.text                    # CSV content included
    assert payload.images, "report figures should be attached as images"
    for _title, png in payload.images:
        assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_payload_never_contains_the_previous_ai_summary(tmp_path):
    # ADR-0004: a new summary must not quote its predecessor.
    exp = _model_exp(tmp_path)
    exp.write_ai_summary("UNIQUE-OLD-SUMMARY-SENTINEL",
                         "Anthropic (Claude)", "claude-opus-5")
    payload = build_payload(exp)
    assert "UNIQUE-OLD-SUMMARY-SENTINEL" not in payload.text
    # ...even though it IS a *.txt in analysis/ (excluded by name, not luck).
    assert "E_AI_Summary" not in payload.text


# --------------------------------------------------------------------------
# ExperimentType prompt hook
# --------------------------------------------------------------------------

def test_ai_summary_prompt_base_and_valence():
    from pytrackinganalysis import experiment_types as et

    base_prompt = et.get_experiment_type(None).ai_summary_prompt()
    assert "do not perform your own" in base_prompt
    # The mandated structure: quality -> design -> results, in that order.
    quality = base_prompt.index("'Data quality:'")
    design = base_prompt.index("'Experimental design:'")
    results = base_prompt.index("'Results:'")
    assert quality < design < results
    valence_prompt = et.get_experiment_type("Valence").ai_summary_prompt()
    assert valence_prompt.startswith(base_prompt)
    assert "Preference Index" in valence_prompt

