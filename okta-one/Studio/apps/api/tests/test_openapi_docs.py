"""Tests for openapi_docs.py's route-tagging behavior.

configure_openapi groups routes by path prefix (TAG_RULES) so /docs doesn't dump ~80 routes
into one flat "default" section. A route on a prefix TAG_RULES doesn't know about falls
through to the "misc" tag silently — this test turns that into a build error instead, per the
intent already documented in openapi_docs.py's module docstring and FALLBACK_TAG comment.
"""
import main


def test_misc_tag_is_empty():
    schema = main.app.openapi()
    misc_paths = [
        path
        for path, item in schema["paths"].items()
        for op in item.values()
        if "misc" in op.get("tags", [])
        for path in [path]
    ]
    assert not misc_paths, f"routes fell through to the misc tag: {sorted(set(misc_paths))}"
