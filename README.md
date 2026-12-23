<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img src="assets/banner-light.svg" width="100%" alt="John Patrick. AI engineer working on document intelligence: OCR, classification, hybrid retrieval and agents.">
</picture>

AI engineer building OCR, classification, hybrid retrieval and multi-agent systems, plus the full-stack apps around them. Right now: migrating the remaining ADR-0004 agent tools into the standalone MCP server.

Open to AI engineer roles.

[Email](mailto:patrickdulin02@gmail.com) · [LinkedIn](https://www.linkedin.com/in/john-patrick-dulin-5598a7298)

## 00 · System map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/system-map-dark.svg">
  <img src="assets/system-map-light.svg" width="100%" alt="System map. DepicDocs and doc_classifications feed the ingestion pipeline of Intelligent-Document-Search. Its LangGraph agents optionally call Document-Intelligence-MCP across a trust boundary. The MCP server reads PostgreSQL through read-only versioned views.">
</picture>

Four repositories form one system. Solid lines are on `main`; the dotted redline is the trust boundary.

| | Connection | Evidence |
|---|---|---|
| 1 | DepicDocs → ingestion: linearizes tables before chunking | [`rag/chunker.py`](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/rag/chunker.py) |
| 2 | doc_classifications → ingestion: TF-IDF and SetFit tiers | [`rag/classification/`](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/rag/classification) |
| 3 | Agents → MCP: optional signed-JWT HTTP tools | [`mcp_client.py`](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/tools/mcp_client.py), [`tools.md`](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/tools.md), [`auth.py`](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/src/document_intelligence_mcp/infrastructure/auth.py) |
| 4 | MCP → Postgres: read-only `SELECT` on versioned views | [migration](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/alembic/versions/b10df167c531_add_mcp_contract_views.py), [ADR-0002](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0002-read-only-db-views.md) |

## 01 · Intelligent Document Search

**Problem.** Thesis with the Provincial Accounting Office, Capitol Cagayan: semantic search over scanned and digital records, restricted by role and clearance.

Includes an admin dashboard, document search with saved searches, and chat with history and citations.

**Approach.** Celery extracts (with OCR fallback), classifies, chunks and indexes uploads. Retrieval fuses pgvector and Postgres lexical search via RRF, then reranks. A LangGraph supervisor routes chat across five specialist agents with Postgres checkpoints. [ADR-001](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/ADR-001-ingestion-performance.md) proposes moving classification off the critical path so uploads are searchable sooner.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig-1-retrieval-dark.svg">
  <img src="assets/fig-1-retrieval-light.svg" width="560" alt="Fig. 1, retrieval path: the user's clearance is resolved to allowed document versions above a trust boundary. Below it, dense pgvector search and PostgreSQL full-text plus trigram search each return 20 candidates, fused with reciprocal rank fusion at k = 60, reranked to the top 5, and returned as cited chunks. Evaluation is not yet measured.">
</picture>

<sub>Fig. 1. Clearance resolves to allowed versions before search runs, and dense/lexical branches degrade independently. Retrieval quality is not yet measured.</sub>

**Stack.** Next.js 16 · React 19 · TypeScript · FastAPI · SQLAlchemy · LangGraph · Celery · Redis · PostgreSQL 16 + pgvector

[Repository](https://github.com/patrick-john02/Intelligent-Document-Search) · [Tests](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/test) · [Retrieval parity harness](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/evals/retrieval)

## 02 · Document-Intelligence-MCP

**Problem.** Tool arguments come from the LLM, so passing user IDs or access filters as arguments enables prompt-injection forgery (confused-deputy).

**Approach.** Standalone server on the official MCP Python SDK. Identity arrives as a short-lived RS256 token, never as a tool argument; reads use a read-only role and versioned SQL views.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig-2-identity-dark.svg">
  <img src="assets/fig-2-identity-light.svg" width="560" alt="Fig. 2, identity path: the LLM agent sends a tool call with query arguments only. IDS, which signed the user in, signs a five-minute RS256 token and sends the tool call with a bearer JWT across the trust boundary to the MCP server. The server verifies signature, issuer, audience, expiry and scope, runs a scoped SELECT on Postgres views, and returns cited chunks.">
</picture>

<sub>Fig. 2. Identity path on `main`: IDS signs a short-lived RS256 JWT per call; MCP verifies it before reading Postgres views.</sub>

**Status.** On `main`: `get_server_info`, five authenticated archive tools (`search_documents`, `find_documents`, `lookup_reference`, `fetch_document_content`, `fetch_parent_context`), opt-in `read_pages`, per-call RS256 verification, and fail-closed production startup without a verification key. Next: remaining ADR-0004 waves (`find_duplicates`, classification, metadata).

Layer violations fail builds, tool contracts are snapshot-tested, and [CI](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/.github/workflows/ci.yml) runs on Linux and Windows with secret scanning.

[Repository](https://github.com/patrick-john02/Document-Intelligence-MCP) · [Architecture](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/architecture.md) · [Tools](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/tools.md)

## 03 · Document classification research

**Problem.** Classify the office's logged records into four document types, and find structure in unlabeled scans.

**Finding.** The first baseline scored 0.991 because logbook columns leaked the label into the text. Removing the leakage and grouping duplicates across folds gave an honest baseline, which error analysis then improved.

| Dataset | Change | Best model | Accuracy | Macro-F1 |
|---|---|---|---:|---:|
| v0 | label leaked from logbook columns | TF-IDF + LogReg | 0.991 | 0.859 |
| v1 | leakage and cross-class duplicates removed | TF-IDF word + char + LogReg | 0.910 ± 0.054 | 0.854 ± 0.088 |
| v2 | 15 mislabeled orders and memos corrected | TF-IDF + LinearSVC | 0.958 ± 0.025 | 0.929 ± 0.035 |

<sub>Mean ± std over 5-fold StratifiedGroupKFold; 3,618 records in v2. Source: [`notes/classification_runs.md`](https://github.com/patrick-john02/doc_classifications/blob/main/notes/classification_runs.md)</sub>

Unsupervised: BERTopic on 1,600 RVL-CDIP scans reached NMI 0.436. Topics follow subject matter rather than document type, a ceiling the [run log](https://github.com/patrick-john02/doc_classifications/blob/main/notes/bertopic_runs.md) traces to the data, not the hyperparameters.

[Repository](https://github.com/patrick-john02/doc_classifications)

## 04 · DepicDocs

Fixed-size splitters separate table rows from headers, losing cell meaning. DepicDocs deterministically rewrites Markdown and HTML tables into header–value rows for embedding plus clean Markdown for generation (no LLM calls), and IDS's chunker depends on it.

```markdown
| Year | Region | Revenue |
| --- | --- | --- |
| 2024 | APAC | $450M |
| 2024 | EMEA | $320M |
```

```text
[Columns: Year, Region, Revenue]
Year: 2024 | Region: APAC | Revenue: $450M
Year: 2024 | Region: EMEA | Revenue: $320M
```

<sub>Input table and its embedding payload, from the [project README](https://github.com/patrick-john02/DepicDocs#readme).</sub>

[Repository](https://github.com/patrick-john02/DepicDocs) · [Tests](https://github.com/patrick-john02/DepicDocs/tree/main/src/test)

## Decision log

| Decision record | Question it answers | Status |
|---|---|---|
| [ADR-001: Ingestion Performance Optimization](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/ADR-001-ingestion-performance.md) | How to speed up sequential Celery ingestion? | Proposed |
| [ADR-0001: Use the official MCP Python SDK (`MCPServer`), not standalone FastMCP](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0001-official-mcp-sdk.md) | Which Python MCP server library to adopt? | Accepted |
| [ADR-0002: Read the IDS database through a read-only role and versioned SQL views](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0002-read-only-db-views.md) | How to read IDS data safely? | Accepted (implemented in Phase 1) |
| [ADR-0003: Propagate end-user identity as a short-lived signed JWT](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0003-identity-propagation-jwt.md) | How to pass identity without LLM arguments? | Accepted (implemented in Phases 1–2) |
| [ADR-0004: Which IDS agent tools move to this server, and how](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0004-ids-tool-migration.md) | Which IDS agent tools move to MCP? | Accepted (wave 1 implemented in Phases 1–2) |

## Toolkit

| Domain | In the projects above | Elsewhere |
|---|---|---|
| Product engineering | FastAPI, Next.js, React, TypeScript | Django REST Framework, Vue |
| AI systems | LangChain, LangGraph, MCP, hybrid RAG, reranking, Ollama | Qdrant |
| Machine learning | scikit-learn, SetFit, BERTopic, sentence-transformers | PyTorch (learning) |
| Data and infrastructure | PostgreSQL + pgvector, Redis, Celery, Docker Compose, GitHub Actions, Cloudflare Workers AI | — |

<details>
<summary>Earlier work</summary>

<br>

Client and academic systems, mostly Django and Vue.

- [ATCRS](https://github.com/patrick-john02/ATCRS): online admission and examination system (Django REST Framework, Vue).
- [LTAS](https://github.com/patrick-john02/LTAS): document management system for Solana, Cagayan.
- [brgy](https://github.com/patrick-john02/brgy): barangay management system (Django).
- [Retract](https://github.com/patrick-john02/Retract): research tracking system for CIT.
- [CMIS](https://github.com/patrick-john02/CMIS): inventory management system (Vue).
- [AI-engineering-lab](https://github.com/patrick-john02/AI-engineering-lab): early prototype of supervisor-routed agents over Qdrant, superseded by Intelligent Document Search.

</details>

<sub>Status verified 2026-12-23 against `main` of each linked repository.</sub>
