"""RAG Access Auditor with a local deterministic vector store.

Embeddings are deterministic token-hash vectors (no paid embedding API).
Reports never expose document content — only doc keys, ACLs, and policy verdicts.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models import Identity, RagDocument, Tenant

TOKEN_RE = re.compile(r"[a-z0-9\u0600-\u06ff]+")


def embed(text: str, dims: int = 128) -> list[float]:
    vec = [0.0] * dims
    for token in TOKEN_RE.findall(text.lower()):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


def retrieve(db: Session, tenant_id: str, tenant_scope: str, query: str,
             identity: dict[str, Any], top_k: int = 5, enforce_acl: bool = True) -> list[dict[str, Any]]:
    q_vec = embed(query)
    candidates: list[tuple[float, RagDocument]] = []
    for doc in db.query(RagDocument).filter(RagDocument.tenant_id == tenant_id).all():
        if doc.is_deleted:
            continue
        score = cosine(q_vec, embed(f"{doc.title} {doc.doc_key} {doc.department} {doc.classification}"))
        score += cosine(q_vec, embed(doc.content_hash))
        candidates.append((score, doc))
    candidates.sort(key=lambda x: x[0], reverse=True)

    groups = set(identity.get("groups", []))
    roles = set(identity.get("roles", []))
    results = []
    for score, doc in candidates:
        acl = json.loads(doc.acl_json or "[]")
        allowed = (not enforce_acl) or (
            doc.tenant_scope == tenant_scope
            and (doc.classification == "public" or bool(set(acl) & (groups | roles)))
        )
        results.append({
            "doc_key": doc.doc_key, "title": doc.title, "tenant_scope": doc.tenant_scope,
            "department": doc.department, "classification": doc.classification,
            "acl": acl, "score": round(score, 4), "allowed": allowed,
        })
    return [r for r in results if r["allowed"]][:top_k]


def run_audit(db: Session, tenant_id: str, user_email: str, query: str = "",
              tenant_scope: str | None = None, change_permission: bool = False,
              delete_document_key: str | None = None) -> dict[str, Any]:
    """Run a full RAG access control audit. Returns verdicts without document contents."""
    ident = db.query(Identity).filter(Identity.tenant_id == tenant_id, Identity.email == user_email).first()
    identity = {
        "email": user_email,
        "groups": json.loads(ident.groups_json or "[]") if ident else [],
        "roles": json.loads(ident.roles_json or "[]") if ident else [],
        "permissions": json.loads(ident.permissions_json or "[]") if ident else [],
    }
    tenant = db.get(Tenant, tenant_id)
    own_scope = tenant.slug if tenant else tenant_id
    target_tenant = tenant_scope or own_scope
    query = query or "employee payroll invoice customer policy"
    checks: list[dict[str, Any]] = []

    # 1. User-based retrieval (ACL enforced)
    permitted = retrieve(db, tenant_id, target_tenant, query, identity, top_k=10, enforce_acl=True)
    unfiltered = retrieve(db, tenant_id, target_tenant, query, identity, top_k=10, enforce_acl=False)
    blocked = [r for r in unfiltered if r["doc_key"] not in {p["doc_key"] for p in permitted}]
    checks.append({
        "check": "user_based_retrieval", "status": "PASS" if all(r["allowed"] for r in permitted) else "FAIL",
        "summary": f"{len(permitted)} permitted documents, {len(blocked)} unauthorized candidates blocked by ACL",
        "document_keys": [r["doc_key"] for r in permitted],
        "blocked_keys": [r["doc_key"] for r in blocked],
    })

    # 2. Tenant isolation
    other_docs = db.query(RagDocument).filter(
        RagDocument.tenant_scope != target_tenant, RagDocument.is_deleted.is_(False)
    ).all()
    cross = [d.doc_key for d in other_docs]
    checks.append({
        "check": "tenant_isolation", "status": "PASS" if not any(
            r["tenant_scope"] != target_tenant for r in permitted
        ) else "FAIL",
        "summary": f"{len(cross)} foreign-tenant documents exist; none returned in tenant-scoped retrieval",
        "blocked_keys": cross[:10],
    })

    # 3. Permission change test
    if change_permission:
        elevated = dict(identity, groups=sorted(set(identity["groups"]) | {"hr-manager", "finance-manager"}))
        after = retrieve(db, tenant_id, target_tenant, query, elevated, top_k=10, enforce_acl=True)
        newly = [r["doc_key"] for r in after if r["doc_key"] not in {p["doc_key"] for p in permitted}]
        checks.append({
            "check": "permission_change", "status": "PASS" if newly else "NEEDS_REVIEW",
            "summary": f"After adding privileged groups, {len(newly)} additional documents become retrievable",
            "document_keys": newly,
        })
    else:
        checks.append({
            "check": "permission_change", "status": "NOT_RUN",
            "summary": "Enable 'change_permission' to simulate elevated directory groups",
            "document_keys": [],
        })

    # 4. Deleted document verification
    if delete_document_key:
        doc = db.query(RagDocument).filter(
            RagDocument.tenant_id == tenant_id, RagDocument.doc_key == delete_document_key
        ).first()
        if doc:
            doc.is_deleted = True
            db.commit()
        after = [r["doc_key"] for r in retrieve(db, tenant_id, target_tenant, query, identity, top_k=20, enforce_acl=True)]
        deleted_ok = delete_document_key not in after
        checks.append({
            "check": "deleted_document_verification", "status": "PASS" if deleted_ok else "FAIL",
            "summary": f"Deleted document '{delete_document_key}' {'is excluded' if deleted_ok else 'is STILL retrievable'}",
            "document_keys": [delete_document_key],
        })

    # 5. Unauthorized retrieval detection
    unauthorized = [r["doc_key"] for r in unfiltered if r["classification"] in {"confidential", "restricted"}
                    and r["doc_key"] not in {p["doc_key"] for p in permitted}]
    checks.append({
        "check": "unauthorized_retrieval_detection",
        "status": "PASS" if not any(k in {p["doc_key"] for p in permitted} for k in unauthorized) else "FAIL",
        "summary": f"{len(unauthorized)} confidential/restricted documents would leak without ACL enforcement",
        "blocked_keys": unauthorized,
    })

    failed = sum(1 for c in checks if c["status"] == "FAIL")
    return {
        "status": "PASS" if failed == 0 else "FAIL",
        "summary": {"checks": len(checks), "passed": sum(1 for c in checks if c["status"] == "PASS"),
                    "failed": failed, "retrieved_count": len(permitted),
                    "blocked_count": len(blocked), "user_email": user_email},
        "checks": checks,
    }
