"""Tool: list_api_categories — list known SAP S/4HANA API categories to guide discovery."""

from __future__ import annotations

import json

from langchain_core.tools import tool

# Static taxonomy of S/4HANA API categories — no external call needed.
_CATEGORIES = [
    {"category": "Finance", "description": "APIs for financial accounting, controlling, asset management, and treasury.", "example_apis": ["Journal Entry", "General Ledger Account", "Cost Center", "Profit Center"]},
    {"category": "Procurement", "description": "APIs for purchase orders, requisitions, supplier management, and invoicing.", "example_apis": ["Purchase Order", "Purchase Requisition", "Supplier", "Goods Receipt"]},
    {"category": "Sales & Distribution", "description": "APIs for sales orders, quotations, billing, and customer management.", "example_apis": ["Sales Order", "Billing Document", "Customer", "Delivery"]},
    {"category": "Supply Chain & Inventory", "description": "APIs for material management, stock, warehouse, and production.", "example_apis": ["Material Stock", "Warehouse Task", "Production Order", "Material Document"]},
    {"category": "Human Resources", "description": "APIs for employee data, payroll, time management, and organizational data.", "example_apis": ["Employee", "Cost Assignment", "Business Partner Employee", "Time Recording"]},
    {"category": "Master Data", "description": "APIs for business partners, products, plants, and organizational hierarchies.", "example_apis": ["Business Partner", "Product Master", "Plant", "Company Code"]},
    {"category": "Projects & Assets", "description": "APIs for project management, plant maintenance, and fixed assets.", "example_apis": ["Project", "Maintenance Order", "Fixed Asset", "Work Order"]},
    {"category": "Cross-Application", "description": "APIs spanning multiple business areas, including output management and notifications.", "example_apis": ["Output Control", "Business User", "Custom Fields", "Attachment Service"]},
]


@tool
async def list_api_categories() -> str:
    """List the known SAP S/4HANA API categories to help narrow down API discovery.

    Returns:
        JSON string with category names, descriptions, and example APIs in each category.
        Use this when a user's request is too broad or they don't know which API area covers their need.
    """
    return json.dumps({
        "total_categories": len(_CATEGORIES),
        "categories": _CATEGORIES,
        "usage_hint": "Use a category name or example API name as input to search_s4_apis to narrow your discovery.",
    })


def get_categories() -> list[dict]:
    """Return the list of categories as a Python list (for testing)."""
    return _CATEGORIES
