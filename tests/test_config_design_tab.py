"""The Config Editor's tabs: About, Design, Global, Tracking regions, Counting
regions. About is in pyflic's card layout, Design holds the Experiment, the
design factors (with each factor's kind) and what each level means, and Sex
is one of female, male or mixed."""

from __future__ import annotations

import pytest
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QRadioButton,
    QTableWidgetItem,
)

from labkit.ui.widgets import Card

from test_about_section import (  # noqa: F401  (fixtures)
    FLY,
    KEY,
    dialogs,
    full_about,
    is_dirty,
    open_editor,
    qapp,
    read_config,
    recording,
)


def card_titles(widget) -> list[str]:
    return [card._title_lbl.text() for card in widget.findChildren(Card)]


def test_the_tabs_are_in_order_and_about_is_the_one_it_opens_on(
        tmp_path, open_editor):
    window = open_editor(recording(tmp_path / "M1"))
    tabs = window._tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == [
        "About", "Design", "Global", "Tracking regions", "Counting regions"]
    assert tabs.currentWidget() is window._about_tab
    assert tabs.widget(1) is window._design_tab


def test_about_has_three_cards_and_no_factor_tables(tmp_path, open_editor):
    window = open_editor(recording(tmp_path / "M1"))
    tab = window._about_tab
    assert card_titles(tab) == [
        "About this recording", "The flies", "Protocol and notes"]
    assert not hasattr(tab, "kinds_table")
    assert not tab.isAncestorOf(tab.meanings_table)
    assert window._design_tab.isAncestorOf(tab.meanings_table)
    for widget in (tab.title, tab.purpose, tab.experimenter, tab.series,
                   tab.start_button, tab.run_value):
        assert tab.findChildren(Card)[0].isAncestorOf(widget)
    for widget in (tab.organism, tab.sex_buttons["mixed"], tab.age_at_start):
        assert tab.findChildren(Card)[1].isAncestorOf(widget)
    assert not tab.run_value.isEnabled()          # read-only: greyed


def test_design_has_its_three_cards_and_global_keeps_the_rest(
        tmp_path, open_editor):
    window = open_editor(recording(tmp_path / "M1"))
    design, glob = window._design_tab, window._global_tab
    assert card_titles(design) == [
        "Experiment", "Design factors", "What each level means"]
    for widget in (glob.experiment_type, glob.tracking_type, glob.tracking_rig,
                   glob._type_summary, glob.factors_table):
        assert design.isAncestorOf(widget) and not glob.isAncestorOf(widget)
    for widget in (glob.data_folder, glob.fps, glob.facet_cutoffs):
        assert glob.isAncestorOf(widget)
    assert glob.experiment_type.maximumWidth() == 260
    table = design.factors_table
    assert [table.horizontalHeaderItem(c).text() for c in range(3)] == [
        "Factor", "Kind", "Levels (comma-separated)"]
    assert [design.meanings_table.horizontalHeaderItem(c).text()
            for c in range(3)] == ["Factor", "Level", "What it means"]
    assert [b.text() for b in (design.add_factor_button,
                               design.remove_factor_button,
                               design.factor_up_button,
                               design.factor_down_button)] == [
        "Add factor", "Remove", "Move up", "Move down"]
    assert design.layout().itemAt(0).widget().widget().layout().itemAt(
        design.layout().itemAt(0).widget().widget().layout().count() - 1
    ).spacerItem() is not None                     # ends with addStretch


def test_the_meanings_table_looks_like_pyflics(tmp_path, open_editor):
    window = open_editor(recording(tmp_path / "M1", about=full_about()))
    window.resize(1000, 900)
    window.show()
    window._tabs.setCurrentWidget(window._design_tab)
    QApplication.processEvents()
    design = window._design_tab
    table = design.meanings_table
    QApplication.processEvents()
    assert table.rowCount() == 2
    for r in range(table.rowCount()):
        for c in range(3):
            assert table.cellWidget(r, c) is None
        assert table.item(r, 2).flags() & table.item(r, 2).flags().ItemIsEditable
        assert not table.item(r, 0).flags() & table.item(r, 0).flags().ItemIsEditable
        assert table.rowHeight(r) >= design.factors_table.rowHeight(0)
    width = table.viewport().width()
    assert table.columnWidth(0) >= width / 4 and table.columnWidth(1) >= width / 4
    assert table.columnWidth(2) > 0
    assert QAbstractItemView.EditTrigger.DoubleClicked in table.editTriggers()


def test_a_meaning_and_a_kind_typed_on_design_are_saved_as_before(
        tmp_path, open_editor):
    member = recording(tmp_path / "M1")
    window = open_editor(member)
    tab = window._about_tab
    table = window._design_tab.meanings_table
    table.item(0, 2).setText("w1118 > UAS-GtACR1")          # as a person types
    combo = window._design_tab.factors_table.cellWidget(0, 1)
    combo.setCurrentIndex(combo.findData("genotype"))

    window._save()
    assert read_config(member)[KEY] == {**FLY, "factors": {"Genotype": {
        "kind": "genotype", "levels": {"Ctrl": "w1118 > UAS-GtACR1"}}}}
    assert tab.kinds() == {"Genotype": "genotype"}


def test_factor_rows_add_remove_and_move(tmp_path, open_editor):
    window = open_editor(recording(tmp_path / "M1"))
    glob, design = window._global_tab, window._design_tab
    design.add_factor_button.click()
    table = design.factors_table
    table.setItem(1, 0, QTableWidgetItem("Sex"))
    table.setItem(1, 2, QTableWidgetItem("Female, Male"))
    assert table.cellWidget(1, 1) is not None
    combo = table.cellWidget(1, 1)
    combo.setCurrentIndex(combo.findData("sex"))
    assert list(glob.get_factors()) == ["Genotype", "Sex"]

    table.selectRow(1)
    design.factor_up_button.click()
    assert list(glob.get_factors()) == ["Sex", "Genotype"]
    assert window._about_tab.kinds() == {"Sex": "sex", "Genotype": ""}
    assert table.selectedIndexes()[0].row() == 0
    design.factor_down_button.click()
    assert list(glob.get_factors()) == ["Genotype", "Sex"]
    design.factor_down_button.click()                      # already last
    assert list(glob.get_factors()) == ["Genotype", "Sex"]

    design.remove_factor_button.click()
    assert list(glob.get_factors()) == ["Genotype"]


# ---- Sex: female, male or mixed -------------------------------------------

@pytest.mark.parametrize("value", ["female", "male", "mixed"])
def test_each_sex_round_trips_as_a_one_word_list(tmp_path, open_editor, value):
    member = recording(tmp_path / "M1", about={"sex": [value]})
    window = open_editor(member)
    tab = window._about_tab
    assert tab.sex() == value
    assert all(isinstance(b, QRadioButton) for b in tab.sex_buttons.values())
    tab.title.setText("T")
    assert window._dump_config()[KEY]["sex"] == [value]
    window._save()
    assert read_config(member)[KEY]["sex"] == [value]


def test_female_and_male_read_as_mixed(tmp_path, open_editor):
    member = recording(tmp_path / "M1", about={"sex": ["female", "male"]})
    window = open_editor(member)
    tab = window._about_tab
    assert tab.sex() == "mixed"
    assert "read as mixed" in tab.other_sex_label.text()
    ## Untouched, the file is written back as it was.
    assert window._dump_config()[KEY]["sex"] == ["female", "male"]
    tab.title.setText("T")
    assert window._dump_config()[KEY]["sex"] == ["mixed"]


def test_a_factor_of_kind_sex_makes_it_mixed_with_a_note(tmp_path, open_editor):
    member = recording(tmp_path / "M1", about={
        "factors": {"Genotype": {"kind": "sex"}}})
    tab = open_editor(member)._about_tab
    assert tab.sex() == "mixed"
    assert "sex" in tab.other_sex_label.text()
    ## A file that says one sex keeps it.
    member = recording(tmp_path / "M2", about={
        "sex": ["female"], "factors": {"Genotype": {"kind": "sex"}}})
    assert open_editor(member)._about_tab.sex() == "female"


def test_no_sex_stays_no_sex_and_a_second_click_clears(tmp_path, open_editor):
    member = recording(tmp_path / "M1", about={"title": "T"})
    window = open_editor(member)
    tab = window._about_tab
    assert tab.sex() == ""
    tab.sex_buttons["female"].click()
    assert tab.sex() == "female"
    tab.sex_buttons["male"].click()
    assert tab.sex() == "male" and not tab.sex_buttons["female"].isChecked()
    tab.sex_buttons["male"].click()                      # clicking again clears
    assert tab.sex() == ""
    assert "sex" not in window._dump_config().get(KEY, {})


def test_words_that_are_not_sexes_are_kept(tmp_path, open_editor):
    member = recording(tmp_path / "M1", about={"sex": ["female", "mated"]})
    window = open_editor(member)
    tab = window._about_tab
    assert tab.sex() == "female" and "mated" in tab.other_sex_label.text()
    tab.sex_buttons["mixed"].click()
    assert window._dump_config()[KEY]["sex"] == ["mixed", "mated"]



def test_one_sex_beside_a_factor_of_kind_sex_is_warned_about(
        tmp_path, open_editor, dialogs):
    from pytrackinganalysis import config_validation

    def warned(about):
        return [w for w in config_validation.config_warnings({
            "about": about,
            "global": {"experimental_design_factors": {"Sex": ["F", "M"]}}})
            if "factor of kind sex" in w]

    kind = {"factors": {"Sex": {"kind": "sex"}}}
    assert warned({"sex": ["female"], **kind}) == [
        "about.sex is female, but the design has a factor of kind sex: "
        "a recording with more than one sex is mixed"]
    assert warned({"sex": ["mixed"], **kind}) == []
    assert warned({**kind}) == []
    assert warned({"sex": ["female"]}) == []

    ## On a save it is a note, never a refusal, and the value is unchanged.
    member = recording(tmp_path / "M1", about={"sex": ["male"], **{
        "factors": {"Genotype": {"kind": "sex"}}}})
    window = open_editor(member)
    window._about_tab.title.setText("T")
    window._save()
    assert read_config(member)[KEY]["sex"] == ["male"]
    [said] = dialogs["information"]
    assert "about.sex is male" in said[2]


# ---- Genotype: a lab term, a name typed, or mixed ----------------------------
# The Lab Hub's docs/GENOTYPE_PLAN.md: pyLabKit's field, after Sex.


def test_the_genotype_field_sits_after_sex_and_round_trips(tmp_path, open_editor):
    from labkit.description.genotype_field import GenotypeField

    member = recording(tmp_path / "M1", about={"genotype": "GEN-0002"},
                       extra_global={"experimental_design_factors": {"Food": ["a", "b"]}})
    window = open_editor(member)
    tab = window._about_tab
    assert isinstance(tab.genotype, GenotypeField)
    assert tab.genotype.value() == "GEN-0002"
    tab.genotype.box.setEditText("w1118 x UAS-GtACR1")
    dumped = window._dump_config()[KEY]
    assert dumped["genotype"] == "w1118 x UAS-GtACR1"
    assert list(dumped).index("genotype") == list(dumped).index("sex") + 1 \
        if "sex" in dumped else True
    window._save()
    assert read_config(member)[KEY]["genotype"] == "w1118 x UAS-GtACR1"


def test_a_genotype_factor_of_two_levels_makes_a_blank_genotype_mixed(tmp_path, open_editor):
    member = recording(tmp_path / "M1", about={"title": "T"})     # Genotype: Ctrl, Treated
    window = open_editor(member)
    tab = window._about_tab
    assert tab.genotype.value() == "mixed"
    assert tab.genotype.note.text()
    ## A starting value: untouched, the file is written back as it was.
    assert "genotype" not in window._dump_config()[KEY]
    tab.title.setText("Edited")
    assert window._dump_config()[KEY]["genotype"] == "mixed"
    ## A file that names one genotype keeps it, and is warned about.
    member = recording(tmp_path / "M2", about={"genotype": "GEN-0002"})
    assert open_editor(member)._about_tab.genotype.value() == "GEN-0002"


def test_the_genotype_is_checked_against_the_design():
    from pytrackinganalysis import config_validation

    def warned(about, factors):
        return [w for w in config_validation.config_warnings({
            "about": about, "global": {"experimental_design_factors": factors}})
            if "genotype" in w.lower()]

    assert warned({"genotype": "mixed"}, {"Genotype": ["a", "b"]}) == []
    assert warned({"genotype": "GEN-0002"}, {"Food": ["a", "b"]}) == []
    assert len(warned({"genotype": "mixed"}, {"Food": ["a", "b"]})) == 1
    assert len(warned({"genotype": "GEN-0002"}, {"Genotype": ["a", "b"]})) == 1
    assert any("has one level" in w for w in warned({}, {"Genotype": ["a"]}))


# ---- a tracking type pyTrack cannot analyse ----------------------------------

def _tracking_values(glob) -> list:
    return [glob.tracking_type.itemData(i)
            for i in range(glob.tracking_type.count())]


def test_the_centrophobism_tracker_is_not_offered(tmp_path, open_editor):
    """No analysis is built for it: chosen, the experiment stopped loading
    with "Invalid tracking type" (the Lab Hub's APP_FAULTS_PLAN, decision 4)."""
    glob = open_editor(recording(tmp_path / "M1"))._global_tab
    assert "CENTROPHOBISMTRACKER" not in _tracking_values(glob)
    labels = [glob.tracking_type.itemText(i)
              for i in range(glob.tracking_type.count())]
    assert not any("Centrophobism" in label for label in labels)


def test_a_config_naming_it_keeps_it_and_says_it_cannot_be_analysed(
        tmp_path, open_editor):
    """An old config that names it opens on it, not silently on Tracker,
    and is saved back as it was; the box says it cannot be analysed."""
    member = recording(tmp_path / "M1", tracking_type="CENTROPHOBISMTRACKER")
    window = open_editor(member)
    glob = window._global_tab
    assert glob.tracking_type.currentData() == "CENTROPHOBISMTRACKER"
    assert "cannot be analysed" in glob.tracking_type.currentText()
    assert not is_dirty(window)
    window._save()
    assert read_config(member)["global"]["tracking_type"] == "CENTROPHOBISMTRACKER"

    ## Another config loaded in the same window: the entry goes with it.
    other = read_config(member)
    other["global"]["tracking_type"] = "TRACKER"
    glob.load(other)
    assert "CENTROPHOBISMTRACKER" not in _tracking_values(glob)
    assert glob.tracking_type.currentData() == "TRACKER"


def test_loading_such_an_experiment_still_stops_with_a_clear_error(tmp_path):
    from pytrackinganalysis import Experiment as ExperimentMod
    from test_experiment_integration import write_project

    root = write_project(tmp_path / "Rec", tracking_type="CENTROPHOBISMTRACKER")
    with pytest.raises(ValueError, match="Invalid tracking type"):
        ExperimentMod.Experiment(str(root))
