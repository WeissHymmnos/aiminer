"""TemplateRenderer must not let a template name escape its directory."""

from aiminer.core.template_renderer import TemplateRenderer


def test_render_returns_the_template(tmp_path):
    (tmp_path / "alpha_note.md").write_text(
        "# {{ hypothesis }}", encoding="utf-8"
    )
    renderer = TemplateRenderer(templates_dir=str(tmp_path))

    assert renderer.render("alpha_note", hypothesis="momentum") == "# momentum"


def test_render_rejects_path_traversal(tmp_path):
    secret = tmp_path / "secret.md"
    secret.write_text("TOP SECRET", encoding="utf-8")
    templates = tmp_path / "templates"
    templates.mkdir()
    renderer = TemplateRenderer(templates_dir=str(templates))

    assert renderer.render("../secret") == ""
    assert renderer.render("../secret.md") == ""
    assert renderer.render("sub/../../secret.md") == ""


def test_render_rejects_a_symlink_that_escapes_the_directory(tmp_path):
    import os

    import pytest

    secret = tmp_path / "secret.md"
    secret.write_text("TOP SECRET", encoding="utf-8")
    templates = tmp_path / "templates"
    templates.mkdir()
    link = templates / "escape.md"
    try:
        os.symlink(secret, link)
    except (OSError, NotImplementedError):  # pragma: no cover
        pytest.skip("symlinks unavailable on this platform")

    renderer = TemplateRenderer(templates_dir=str(templates))

    assert renderer.render("escape") == ""
