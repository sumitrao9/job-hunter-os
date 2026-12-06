"""Regression tests for discovery payload normalization.

The UI showed ``{'name': 'Remote, Israel; ...'}`` and ``":GitLab"`` because a
nested ATS location dict reached the model as ``str(dict)`` and the source label
read ``adapter`` from the raw request dict instead of the resolved value.
"""

from app.services.multi_discovery import _clean_text


def test_dict_location_uses_nested_name():
    assert _clean_text({"name": "Remote, Poland"}) == "Remote, Poland"


def test_dict_without_known_key_is_empty_not_repr():
    assert _clean_text({"hierarchy": [{"name": "Berlin"}]}) == ""


def test_list_values_are_joined():
    assert _clean_text(["Remote, UK", "Remote, India"]) == "Remote, UK; Remote, India"


def test_plain_text_is_unchanged():
    assert _clean_text("  Bangalore, India  ") == "Bangalore, India"


def test_html_is_stripped():
    assert _clean_text("<p>Berlin <b>office</b></p>") == "Berlin office"
