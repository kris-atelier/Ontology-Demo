"""Small, read-only decision engine over an explicit, versioned semantic model."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NS = "https://example.org/purchase#"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def local(value):
    return value.removeprefix(NS)


class Graph:
    """Restricted JSON-LD reader, not a general RDF/OWL reasoner."""

    def __init__(self, ontology, facts):
        self.classes = {local(n["@id"]): n for n in ontology["@graph"] if n["@type"] == "rdfs:Class"}
        self.properties = {local(n["@id"]): n for n in ontology["@graph"] if n["@type"] == "rdf:Property"}
        self.nodes = {}
        for n in facts["@graph"]:
            ident = n["@id"]
            if not isinstance(ident, str) or ident in self.nodes:
                raise ValueError(f"duplicate or invalid ID: {ident}")
            if n["@type"] not in self.classes:
                raise ValueError(f"unknown class: {n['@type']}")
            self.nodes[ident] = n
        for ident, node in self.nodes.items():
            for prop, value in node.items():
                if prop in ("@id", "@type"):
                    continue
                if prop not in self.properties:
                    raise ValueError(f"unknown property: {prop}")
                spec = self.properties[prop]
                if not self.is_a(ident, local(spec["domain"])):
                    raise ValueError(f"invalid domain: {ident}.{prop}")
                values = value if prop == "approval" and isinstance(value, list) else [value]
                if prop == "approval" and not isinstance(value, list):
                    raise ValueError("approval must be a list")
                if prop == "approval" and len(set(values)) != len(values):
                    raise ValueError("duplicate approval reference")
                for item in values:
                    target = local(spec["range"])
                    if target == "xsd:integer":
                        ok = type(item) is int and item >= 0
                    elif target == "xsd:string":
                        ok = isinstance(item, str)
                    else:
                        ok = isinstance(item, str) and self.is_a(item, target)
                    if not ok:
                        raise ValueError(f"invalid range: {ident}.{prop}")
                if prop == "supplierStatus" and value not in ("ACTIVE", "BLOCKED"):
                    raise ValueError("invalid supplier status")
                if prop == "decision" and value not in ("APPROVE", "REJECT"):
                    raise ValueError("invalid approval decision")

    def ancestors(self, cls):
        result = []
        while cls:
            if cls in result or cls not in self.classes:
                raise ValueError("invalid class hierarchy")
            result.append(cls)
            cls = local(self.classes[cls].get("parent", ""))
        return result

    def is_a(self, ident, cls):
        return ident in self.nodes and cls in self.ancestors(self.nodes[ident]["@type"])


def evaluate(ontology, facts, policy, request_id):
    g = Graph(ontology, facts)
    threshold = policy["financeThreshold"]
    if type(threshold) is not int or threshold <= 0:
        raise ValueError("invalid policy threshold")
    if not g.is_a(request_id, "PurchaseRequest"):
        raise ValueError("unknown purchase request")
    r = g.nodes[request_id]
    trace = []
    missing = []
    denied = []
    def log(rule, evidence, outcome):
        trace.append({"rule": rule, "evidence": evidence, "outcome": outcome})

    for key in ("requester", "supplier", "amount"):
        if key not in r:
            missing.append(f"missing {key}")
            log("R-INPUT", [request_id], f"missing {key}")
    supplier = g.nodes.get(r.get("supplier"), {})
    status = supplier.get("supplierStatus")
    if status == "BLOCKED":
        denied.append("blocked supplier")
    elif status != "ACTIVE":
        missing.append("supplier status unknown")
    log("R-SUPPLIER", [supplier["@id"]] if supplier else [], status or "UNKNOWN")

    requester = r.get("requester")
    manager = g.nodes.get(requester, {}).get("manager")
    if not manager or manager == requester:
        missing.append("independent direct manager unknown")
    log("R-MANAGER", [i for i in (requester, manager) if i], "RESOLVED" if manager and manager != requester else "UNKNOWN")

    amount = r.get("amount")
    needs_finance = amount is not None and amount >= threshold
    log("R-THRESHOLD", [request_id], f"{amount} >= {threshold}: {needs_finance}" if amount is not None else "UNKNOWN")

    votes = {"MANAGER": [], "FINANCE": []}
    for aid in r.get("approval", []):
        approval = g.nodes[aid]
        if approval.get("approvalFor") != request_id:
            log("R-AUTH", [aid], "IGNORED: approval not bound to request")
            continue
        actor = approval.get("approver")
        decision = approval.get("decision")
        roles = []
        # Finance reviewer cannot also be the direct manager for this request.
        if actor and actor != requester:
            if actor == manager and g.is_a(actor, "Manager"):
                roles.append("MANAGER")
            elif g.is_a(actor, "FinanceReviewer"):
                roles.append("FINANCE")
        ev = [aid] + ([actor] if actor else [])
        if not roles or decision is None:
            log("R-AUTH", ev, "IGNORED: unauthorized or incomplete")
        else:
            for role in roles:
                votes[role].append(decision)
                log("R-AUTH", ev, f"{role}: {decision}; types={g.ancestors(g.nodes[actor]['@type'])}")

    required = ["MANAGER"] + (["FINANCE"] if needs_finance else [])
    for role in required:
        decisions = set(votes[role])
        if "REJECT" in decisions and "APPROVE" in decisions:
            missing.append(f"conflicting {role} votes")
            log("R-VOTE", [request_id], f"{role}: CONFLICT")
        elif "REJECT" in decisions:
            denied.append(f"{role} rejected")
            log("R-VOTE", [request_id], f"{role}: REJECT")
        elif "APPROVE" not in decisions:
            missing.append(f"{role} approval missing")
            log("R-VOTE", [request_id], f"{role}: MISSING")
        else:
            log("R-VOTE", [request_id], f"{role}: APPROVE")

    return {
        "request": request_id, "policy_version": policy["version"],
        "ontology_sha256": digest(ontology), "facts_sha256": digest(facts),
        "policy_sha256": digest(policy),
        "decision": "DENIED" if denied else "REVIEW_REQUIRED" if missing else "ELIGIBLE",
        "denied_reasons": denied, "review_reasons": missing, "trace": trace,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--policy", choices=["v1", "v2"], default="v1")
    p.add_argument("--request", help="demo case suffix, e.g. medium")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    ontology = read(ROOT / "model/ontology.jsonld")
    facts = read(ROOT / "data/scenarios.jsonld")
    policy = read(ROOT / f"policies/{args.policy}.json")
    ids = ["urn:demo:" + args.request] if args.request else [
        n["@id"] for n in facts["@graph"] if n["@type"] == "PurchaseRequest"]
    for ident in ids:
        result = evaluate(ontology, facts, policy, ident)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"{ident:25} {result['decision']:16} {', '.join(result['denied_reasons'] + result['review_reasons'])}")


if __name__ == "__main__":
    main()
