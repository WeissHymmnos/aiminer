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
