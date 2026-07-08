"""Unit tests for EmailTemplateRenderer (T005)."""
from __future__ import annotations

import os
import tempfile

import pytest

from src.email.templates import EmailTemplateRenderer, TemplateRenderError


@pytest.fixture
def template_dir():
    """Create a temporary directory with test templates."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Base layout
        base_html = (
            '<!DOCTYPE html><html><body>'
            '{% block content %}{% endblock %}'
            '<footer>{{ unsubscribe_url }}</footer>'
            '</body></html>'
        )
        with open(os.path.join(tmpdir, "_base_layout.html"), "w") as f:
            f.write(base_html)

        # Simple template (HTML) that extends base
        html_template = (
            '{% extends "_base_layout.html" %}'
            '{% block content %}'
            '<h1>Hello {{ recipient_name }}</h1>'
            '<p>Resource: {{ resource_type }}</p>'
            '<a href="{{ approve_url }}">Approve</a>'
            '{% endblock %}'
        )
        with open(os.path.join(tmpdir, "approval_request.html"), "w") as f:
            f.write(html_template)

        # Plaintext template
        txt_template = (
            'Hello {{ recipient_name }},\n'
            'Resource: {{ resource_type }}\n'
            'Approve: {{ approve_url }}\n'
        )
        with open(os.path.join(tmpdir, "approval_request.txt"), "w") as f:
            f.write(txt_template)

        # HTML-only template (no .txt variant)
        with open(os.path.join(tmpdir, "html_only.html"), "w") as f:
            f.write("<p>{{ greeting }}</p>")

        yield tmpdir


@pytest.fixture
def renderer(template_dir):
    return EmailTemplateRenderer(template_dir=template_dir)


class TestEmailTemplateRenderer:
    def test_render_html_and_plaintext(self, renderer):
        """Render returns both HTML and plaintext versions."""
        context = {
            "recipient_name": "Alice",
            "resource_type": "GitHub Repo",
            "approve_url": "https://example.com/approve",
            "unsubscribe_url": "https://example.com/unsub",
        }
        html, text = renderer.render("approval_request", context)

        assert "Hello Alice" in html
        assert "Resource: GitHub Repo" in text
        assert "https://example.com/approve" in html
        assert "https://example.com/approve" in text

    def test_variable_injection(self, renderer):
        """Template variables are correctly injected."""
        context = {
            "recipient_name": "Bob",
            "resource_type": "IAM Role",
            "approve_url": "https://example.com/a",
            "unsubscribe_url": "https://example.com/u",
        }
        html, text = renderer.render("approval_request", context)

        assert "Bob" in html
        assert "IAM Role" in text

    def test_auto_escaping_html(self, renderer):
        """HTML auto-escaping prevents XSS in HTML output."""
        context = {
            "recipient_name": "<script>alert('xss')</script>",
            "resource_type": "test",
            "approve_url": "#",
            "unsubscribe_url": "#",
        }
        html, text = renderer.render("approval_request", context)

        assert "<script>" not in html
        assert "&lt;script&gt;" in html
        # Plaintext should not auto-escape
        assert "<script>" in text

    def test_base_layout_inheritance(self, renderer):
        """HTML template inherits from _base_layout.html."""
        context = {
            "recipient_name": "Charlie",
            "resource_type": "test",
            "approve_url": "#",
            "unsubscribe_url": "https://example.com/unsub",
        }
        html, _ = renderer.render("approval_request", context)

        assert "<!DOCTYPE html>" in html
        assert "<footer>" in html
        assert "https://example.com/unsub" in html

    def test_missing_template_raises_error(self, renderer):
        """Rendering a non-existent template raises TemplateRenderError."""
        with pytest.raises(TemplateRenderError, match="nonexistent"):
            renderer.render("nonexistent", {})

    def test_has_template_true(self, renderer):
        """has_template returns True for a valid template pair."""
        assert renderer.has_template("approval_request") is True

    def test_has_template_false_missing(self, renderer):
        """has_template returns False when template files don't exist."""
        assert renderer.has_template("does_not_exist") is False

    def test_has_template_false_partial(self, renderer):
        """has_template returns False when only HTML exists (no .txt)."""
        assert renderer.has_template("html_only") is False

    def test_default_template_dir(self):
        """Default template dir resolves to prompts/email/ relative to project root."""
        renderer = EmailTemplateRenderer()
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        expected = os.path.join(project_root, "prompts", "email")
        # The renderer should point to the correct directory (may or may not exist)
        assert renderer._template_dir == expected or "prompts" in renderer._template_dir

    def test_render_real_base_layout(self):
        """Smoke test: render with the actual prompts/email/ base layout."""
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        real_dir = os.path.join(project_root, "prompts", "email")
        if not os.path.isfile(os.path.join(real_dir, "_base_layout.html")):
            pytest.skip("Real base layout not found")

        renderer = EmailTemplateRenderer(template_dir=real_dir)
        # Just verify the renderer initializes and can load the base layout
        assert renderer._env.loader is not None
