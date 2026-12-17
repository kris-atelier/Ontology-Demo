# Purchase Approval Ontology Demo

A small, standalone learning example illustrating the distinction between a
domain ontology, a knowledge graph, and executable business rules. All data
and policies are fictional. No actual purchases or approvals are executed.

## Concept

An ontology defines **what things mean and how they relate**. Instance data
describes particular things. A rule engine evaluates a policy over those data.

```mermaid
graph LR
  M[Manager] -->|subClassOf| E[Employee]
  F[FinanceReviewer] -->|subClassOf| E
  R[PurchaseRequest] -->|requester| E
  E -->|manager| M
  R -->|supplier| S[Supplier]
  R -->|approval| A[Approval]
  A -->|approver| E
  A -->|approvalFor| R
```

For example, Bob is explicitly a Manager. Since Manager is a subclass of
Employee, the engine can establish that Bob is also an Employee without
duplicating that fact. Approval is related to a specific purchase request,
not merely to a person.

## Run

Python 3.10+; standard library only. No API keys, graph database, LLM, or
network access needed. From the extracted directory:

```shell
python demo.py
python demo.py --policy v2
python demo.py --request medium --policy v2 --json
python -m unittest discover -s tests -v
```

## Example outcomes

| Request | Policy v1 | Policy v2 |
|---|---|---|
| Low (300 units; manager approval) | ELIGIBLE | ELIGIBLE |
| Medium (750 units; manager approval) | ELIGIBLE | REVIEW_REQUIRED |
| High (1,500 units; manager and finance approvals) | ELIGIBLE | ELIGIBLE |
| Blocked supplier | DENIED | DENIED |
| Unknown supplier status | REVIEW_REQUIRED | REVIEW_REQUIRED |
| Manager rejection | DENIED | DENIED |
| Unauthorized approval | REVIEW_REQUIRED | REVIEW_REQUIRED |

The finance approval threshold changes from 1,000 units to 500 units.
The ontology and instance graph remain unchanged. The trace reports policy
version, input hashes, rule IDs, evidence node IDs, and reasons.

## Project files

- `model/ontology.jsonld`: classes, subclass relationships, property domains and ranges.
- `data/scenarios.jsonld`: fictional instance graph.
- `policies/v1.json`, `policies/v2.json`: versioned threshold.
- `demo.py`: compact graph reader, superclass inference, validation, and rules.
- `tests/test_demo.py`: automated checks for policy changes, missing data,
  relationship types, unauthorized votes, cross-request approval reuse,
  conflicting votes, and deterministic trace output.

## What this example demonstrates

- Semantic model: explicit classes and relationships.
- Inference: superclass membership.
- Domain validation: checks that a property connects expected types.
- Rule evaluation: deterministic decisions with a separate versioned policy.
- Unknown facts: missing information results in review, not automatic eligibility.
- Explainability: evidence IDs and rule IDs, not a generated justification.

An AI wiki can document the same vocabulary and rationale in Markdown. An
ontology adds machine-readable, typed semantics; a language model could
interpret user requests or explain the trace, but it is not needed to make
the decision. RAG could retrieve related documentation; it is not a
replacement for the semantic model or rule execution.

## Scope and limitations

This is a learning prototype, not a production purchasing system. It reads
a deliberately restricted JSON-LD data shape and performs subclass checks
in Python. It is not a general RDF parser, OWL reasoner, SPARQL endpoint,
or SHACL validator. RDF interoperability is not independently tested.
Business conditions are implemented in Python; only the threshold is
externalized and versioned. In a production system, the rules and engine
would also need versioning and stronger data provenance, authentication,
authorization, transactions, and audit storage. Approvals here are trusted
fictional fixtures, not authenticated signatures. ELIGIBLE is a read-only
assessment, not an executed approval.

Validated locally with Python 3.12: 20/20 unit tests passed.
This repository is public for demonstration. No open-source license has been selected.
