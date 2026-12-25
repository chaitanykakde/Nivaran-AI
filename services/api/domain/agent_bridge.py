"""Bridge: use the LangGraph intake agent as the API's classifier (opt-in).

Enabled only when NIVARAN_USE_AGENT=1 (and a live catalog DB + LLM are available).
Returns a callable(text) -> CategoryPolicy so DraftService can swap the keyword
classifier for catalog-grounded LLM routing without any other change. PII is
already scrubbed by the API before this is called.
"""

from __future__ import annotations

import pathlib
import sys

from nivaran_contracts import Urgency

from nivaran_catalog.category_canonicalize import canonical_category_id

from .classify import CategoryPolicy, match_taluka


def _agent_app_dir() -> str:
    # services/api/domain/agent_bridge.py -> repo root -> services/intake-agent/app
    root = pathlib.Path(__file__).resolve().parents[3]
    return str(root / "services" / "intake-agent" / "app")


def build_agent_classifier():
    app_dir = _agent_app_dir()
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    from catalog import CatalogProvider  # live Postgres catalog
    from llm_client import build_llm_client

    catalog = CatalogProvider()
    llm = build_llm_client()
    catalog.reload()  # fail fast if the catalog DB is unreachable

    def classify_text(text: str) -> CategoryPolicy | None:
        projection = catalog.projection()
        ext = llm.extract(text, projection)
        category_id = canonical_category_id(text, ext.category_id)
        category = catalog.get_category(category_id) if category_id else None
        if category is None:
            # LLM could not map to a real category -> signal "no confident category"
            # so the draft service asks for a proper description (no mislabeled file).
            return None
        return CategoryPolicy(
            category_id=category.category_id,
            category_label=f"{category.category} / {category.subcategory}",
            department_id=catalog.route_category(category.category_id),
            default_priority=ext.urgency if isinstance(ext.urgency, Urgency) else Urgency(ext.urgency),
            sensitive=bool(category.sensitive),
            identity_hiding=bool(category.identity_hiding),
        )

    return classify_text


def build_taluka_resolver():
    """Return a resolver(text) -> taluka|None backed by the catalog's CLOSED list.

    Unifies the API with the intake agent on the exact same valid talukas.
    """
    app_dir = _agent_app_dir()
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    from catalog import CatalogProvider

    catalog = CatalogProvider()
    catalog.reload()
    talukas = catalog.list_talukas()

    def resolve(text: str):
        return match_taluka(text, talukas)

    return resolve


def build_intake_service():
    """Build the full LangGraph IntakeService (live catalog + LLM) for the AI endpoint."""
    app_dir = _agent_app_dir()
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    from catalog import CatalogProvider
    from llm_client import build_llm_client
    from service import IntakeService

    catalog = CatalogProvider()
    catalog.reload()  # fail fast if DB unreachable
    return IntakeService(catalog, build_llm_client())


__all__ = ["build_agent_classifier", "build_intake_service"]
