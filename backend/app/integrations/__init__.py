"""Integration adapter package; importing registers all built-in adapters."""
from app.integrations import example, informatica, ldap, mcp, rest, sql  # noqa: F401
from app.integrations.base import REGISTRY, BaseAdapter, get_adapter, register_adapter

__all__ = ["REGISTRY", "BaseAdapter", "get_adapter", "register_adapter"]
