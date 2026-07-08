from __future__ import annotations

import logging
import os
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

logger = logging.getLogger(__name__)


class TemplateRenderError(Exception):
    """Raised when a template cannot be rendered."""


class EmailTemplateRenderer:
    """Render email templates using Jinja2.

    Templates are loaded from the prompts/email/ directory.
    Each template has an HTML (.html) and plaintext (.txt) variant.
    HTML templates inherit from _base_layout.html via Jinja2 extends.
    """

    def __init__(self, template_dir: str | None = None):
        if template_dir is None:
            # Default: prompts/email/ relative to project root
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            template_dir = os.path.join(project_root, "prompts", "email")

        self._template_dir = template_dir
        self._env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(["html"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def render(self, template_id: str, context: dict[str, Any]) -> tuple[str, str]:
        """Render both HTML and plaintext versions of a template.

        Args:
            template_id: Template name without extension (e.g. 'approval_request')
            context: Variables to inject into the template

        Returns:
            (html_content, text_content) tuple

        Raises:
            TemplateRenderError: if the template cannot be found or rendered
        """
        try:
            html = self._render_single(f"{template_id}.html", context)
            text = self._render_single(f"{template_id}.txt", context)
            return html, text
        except Exception as exc:
            raise TemplateRenderError(f"Failed to render template '{template_id}': {exc}") from exc

    def _render_single(self, filename: str, context: dict[str, Any]) -> str:
        """Render a single template file."""
        template = self._env.get_template(filename)
        return template.render(**context)

    def has_template(self, template_id: str) -> bool:
        """Check if both HTML and TXT templates exist for a given template_id."""
        html_path = os.path.join(self._template_dir, f"{template_id}.html")
        txt_path = os.path.join(self._template_dir, f"{template_id}.txt")
        return os.path.isfile(html_path) and os.path.isfile(txt_path)
