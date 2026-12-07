"""The HTML report: structure, theme support, no external assets, the viewer."""

import re
from html.parser import HTMLParser

import pytest

from fhir_flat.html_report import hbar, json_lines, to_html, viewer_key


@pytest.fixture(scope="module")
def html(demo_an):
    return to_html(demo_an)


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.ids = [], [], []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k == "id":
                self.ids.append(v)
        if tag not in ("meta", "br", "rect", "path", "input", "link", "img", "hr", "wbr"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("rect",):
            return
        if not self.stack or self.stack.pop() != tag:
            self.errors.append(tag)


def test_markup_is_balanced(html):
    p = Tags()
    p.feed(html)
    assert not p.errors and not p.stack


@pytest.mark.parametrize("tab", ["overview", "views", "completeness", "drift", "issues", "viewer"])
def test_tab_sections_exist(html, tab):
    assert f'<section id="{tab}"' in html and f'href="#{tab}"' in html


def test_no_external_assets(html):
    assert not re.findall(r'(?:src|href)="https?://', html)
    assert "<link" not in html and "@import" not in html and "url(http" not in html


def test_dark_theme_support(html):
    assert "prefers-color-scheme:dark" in html and "data-theme=dark" in html
    assert 'id="theme"' in html


def test_frosted_glass_styles(html):
    assert "backdrop-filter:blur" in html


def test_charts_are_inline_svg_with_labels(html):
    svgs = re.findall(r"<svg[^>]*>", html)
    assert len(svgs) >= 5 and all("aria-label" in s for s in svgs)


def test_title_and_footer_note(html):
    assert "<title>fhir-flat report</title>" in html and "Synthetic data only" in html


def test_all_rules_in_issues_tab(html):
    for n in range(1, 17):
        assert f"FF{n:03d}" in html


def test_every_view_has_a_completeness_panel(html, demo_an):
    for v in demo_an.views:
        assert f'class="vpanel" data-v="{v}"' in html


def test_only_first_completeness_panel_is_visible(html):
    panels = re.findall(r'<div class="vpanel"[^>]*>', html)
    assert "hidden" not in panels[0] and all("hidden" in p for p in panels[1:])


def test_viewer_picks_a_missing_unit_example(demo_an):
    key = viewer_key(demo_an)
    assert {i.rule for i in demo_an.by_key[key]} >= {"FF010"}


def test_viewer_shows_missing_line_highlighted(html):
    assert re.search(r'<div class="jl warn"><span class="no">\d+</span>\s*'
                     r'&quot;unit&quot;: &lt;missing&gt;', html)


def test_viewer_findings_cells_can_wrap(html):
    # The findings panel is a third of the split; long element paths must break, not push the
    # Text column out of view at 1280 px.
    assert '<table id="vfindings">' in html and "#vfindings td{overflow-wrap:break-word}" in html
    table = re.search(r'<table id="vfindings">(.*?)</table>', html).group(1)
    assert table.count("<th ") == 4 and 'class="n"' not in table
    assert "Observation.<wbr>valueQuantity.<wbr>unit" in table


def test_viewer_names_the_resource(html):
    assert re.search(r"Observation o\d+ in Observation.ndjson line \d+\.", html)


def test_no_viewer_message_for_clean_input():
    from helpers import pat, run

    assert "No flagged resource" in to_html(run([pat()]))


def test_no_drift_message_for_clean_input():
    from helpers import pat, run

    assert "No drift found." in to_html(run([pat()]))


def test_json_lines_marks_existing_and_ghosts():
    doc = {"a": 1, "b": {"c": 2}, "d": [{"e": 3}]}
    lines = json_lines(doc, {("b", "c"): "bad"}, {("d", 0): [("zz", "warn")]})
    assert ("bad", '    "c": 2') in lines
    assert ("warn", '      "zz": <missing>') in lines


def test_json_lines_round_trips_without_marks():
    import json

    doc = {"a": [1, {"b": None, "c": [True, "x"]}], "d": {}, "e": []}
    text = "\n".join(t for _, t in json_lines(doc, {}, {}))
    assert json.loads(text) == doc


def test_json_lines_ghost_in_empty_object():
    lines = json_lines({"q": {}}, {}, {("q",): [("n", "bad")]})
    assert [t for _, t in lines] == ["{", '  "q": {', '    "n": <missing>', "  }", "}"]


def test_hbar_handles_empty_and_zero():
    assert "Nothing to show" in hbar([], "x") and "Nothing to show" in hbar([("a", 0, 1)], "x")


def test_hbar_escapes_labels():
    assert "&lt;b&gt;" in hbar([("<b>", 3, 1)], "x")


def test_report_is_deterministic(demo_an):
    assert to_html(demo_an) == to_html(demo_an)


def test_report_has_no_em_dash(html):
    assert chr(0x2014) not in html


def test_issue_filter_buttons_cover_firing_rules(html, demo_an):
    for r, n in demo_an.rule_counts.items():
        if n:
            assert f'data-k="{r}"' in html


def test_issue_rows_carry_their_rule(html):
    assert len(re.findall(r'<tr data-rule="FF\d{3}">', html)) == 48


def test_every_header_cell_has_a_scope(html):
    assert "<th" in html and all('scope="col"' in t for t in re.findall(r"<th\b[^>]*>", html))


def test_every_chart_sits_in_its_own_scroller(html):
    assert "min-width:640px" in html
    assert html.count('<div class="chart"><svg') == html.count("<svg")


def test_rule_chart_names_the_severity_in_text(html):
    assert ">FF001 error</text>" in html and ">FF015 warning</text>" in html


def test_viewer_tags_highlighted_lines_in_text(html):
    tags = re.findall(r'<div class="jl (bad|warn)">.*?<span class="tag">(\w+)</span></div>', html)
    assert tags and all({"bad": "error", "warn": "warning"}[c] == t for c, t in tags)


def test_overview_tiles_say_what_they_count(html):
    for k in ("Findings", "Error findings", "Warning findings", "Resources with findings",
              "Clean resources"):
        assert f'<div class="k">{k}</div>' in html
    assert "Not checked" not in html


def test_tab_can_be_chosen_by_query(html):
    assert "p.get('tab')" in html
