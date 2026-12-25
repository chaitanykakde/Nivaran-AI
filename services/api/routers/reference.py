"""Public reference data from CatalogProvider (closed C/D/taluka sets)."""

from __future__ import annotations

import catalog_path  # noqa: F401
from fastapi import APIRouter

from nivaran_catalog import CatalogProvider

router = APIRouter(prefix="/api/reference", tags=["reference"])
_catalog = CatalogProvider()


@router.get("/talukas")
def talukas() -> dict:
    return {
        "talukas": _catalog.list_taluka_names(),
        "taluka_ids": [
            {"taluka_id": rec.taluka_id, "taluka_name": rec.taluka_name}
            for rec in (_catalog.taluka_by_name(name) for name in _catalog.list_taluka_names())
            if rec is not None
        ],
    }


@router.get("/categories")
def categories() -> dict:
    return {
        "categories": [
            {
                "category_id": cat.category_id,
                "label": cat.category_name,
                "sensitive": cat.sensitive,
                "identity_hiding": cat.identity_hiding,
                "department_id": cat.department_id,
            }
            for cat in _catalog.list_categories()
        ]
    }


@router.get("/departments")
def departments() -> dict:
    return {
        "departments": [
            {"department_id": d.department_id, "department_name": d.department_name}
            for d in _catalog.list_departments()
        ]
    }


__all__ = ["router"]
