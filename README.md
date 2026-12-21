<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img src="assets/banner-light.svg" width="100%" alt="John Patrick. Full-stack and AI engineer working on document intelligence: OCR, classification, hybrid retrieval and agents.">
</picture>

I build document-intelligence systems end to end, from OCR and classification to hybrid retrieval and multi-agent orchestration, along with the full-stack applications around them. Right now I'm moving the agent tools of a LangGraph RAG application into an independent MCP server with signed-identity access control.

<!-- TODO before publishing: replace the LinkedIn URL and add resume.pdf to this repository. -->
[Email](mailto:patrickdulin02@gmail.com) · [LinkedIn](https://www.linkedin.com/in/REPLACE-WITH-YOUR-HANDLE) · [Résumé](resume.pdf)

## 00 · System map

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/system-map-dark.svg">
  <img src="assets/system-map-light.svg" width="100%" alt="System map. DepicDocs and doc_classifications feed the ingestion pipeline of Intelligent-Document-Search. Its LangGraph agents call Document-Intelligence-MCP across a trust boundary, which is in progress. The MCP server reads PostgreSQL through read-only versioned views.">
</picture>

Four of my repositories form one system. Solid lines exist on `main`; dashed lines are in progress. The dotted redline is the trust boundary.

| | Connection | Evidence |
|---|---|---|
| 1 | DepicDocs → ingestion: a git dependency that linearizes tables before chunking | [`rag/chunker.py`](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/rag/chunker.py) |
| 2 | doc_classifications → ingestion: trained TF-IDF and SetFit classifier tiers | [`rag/classification/`](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/rag/classification) |
| 3 | Agents → MCP server over streamable HTTP with a signed bearer token, behind a feature flag (in progress) | [`tools/mcp_client.py`](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/tools/mcp_client.py), [ADR-0003](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0003-identity-propagation-jwt.md) |
| 4 | MCP server → PostgreSQL: `SELECT` only, on versioned views, as a read-only role | [migration](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/alembic/versions/b10df167c531_add_mcp_contract_views.py), [ADR-0002](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0002-read-only-db-views.md) |

## 01 · Intelligent Document Search

**Problem.** My thesis with the Provincial Accounting Office, Capitol Cagayan: an archive of scanned and digital records that staff can search by meaning, with access limited by role and clearance level.

**Approach.** A Celery chain extracts (with OCR fallback), classifies, chunks and indexes each upload. Retrieval fuses pgvector and PostgreSQL lexical search with reciprocal rank fusion, then reranks. A LangGraph supervisor routes chat to five specialist agents, with state checkpointed in Postgres. [ADR-001](https://github.com/patrick-john02/Intelligent-Document-Search/blob/main/ADR-001-ingestion-performance.md) proposes taking classification off the critical path so documents are searchable as soon as they are indexed.

**Stack.** Next.js 16 · React 19 · TypeScript · FastAPI · SQLAlchemy · LangGraph · Celery · Redis · PostgreSQL 16 + pgvector

[Repository](https://github.com/patrick-john02/Intelligent-Document-Search) · [Tests](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/test) · [Retrieval parity harness](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/evals/retrieval)

## 02 · Document-Intelligence-MCP

**Problem.** When an LLM chooses tool arguments, a user ID or access filter passed as an argument can be forged by prompt injection: the confused-deputy problem.

**Approach.** A standalone server on the official MCP Python SDK. User identity is designed to arrive as a short-lived RS256 token, never as a tool argument. All data access goes through a read-only role and versioned SQL views that the application owns.

**Evidence.** Four ADRs: [SDK choice](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0001-official-mcp-sdk.md), [read-only views](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0002-read-only-db-views.md), [identity propagation](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0003-identity-propagation-jwt.md), [tool migration](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0004-ids-tool-migration.md). Layer violations fail the build, the tool contract is snapshot-tested, and [CI](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/.github/workflows/ci.yml) runs on Linux and Windows with a secret scan.

**Status.** On `main`: transports, health checks, the read-only database layer and `get_server_info`. In progress: retrieval tools and token verification.

[Repository](https://github.com/patrick-john02/Document-Intelligence-MCP) · [Architecture](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/architecture.md)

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

**Problem.** Fixed-size text splitters cut tables away from their headers, so embedded chunks lose what each cell means.

**Approach.** A deterministic parser rewrites each Markdown or HTML table row as header–value pairs and emits two payloads: key-value rows for embedding, clean Markdown for the answering model. No LLM calls. Intelligent Document Search's chunker depends on it.

[Repository](https://github.com/patrick-john02/DepicDocs) · [Tests](https://github.com/patrick-john02/DepicDocs/tree/main/src/test)

## Toolkit

| Domain | In the projects above | Elsewhere |
|---|---|---|
| Product engineering | FastAPI, Next.js, React, TypeScript | Django REST Framework, Vue |
| AI systems | LangChain, LangGraph, MCP, hybrid RAG, reranking | Qdrant, Ollama |
| Machine learning | scikit-learn, SetFit, BERTopic, sentence-transformers | PyTorch (learning) |
| Data and infrastructure | PostgreSQL + pgvector, Redis, Celery, Docker Compose, GitHub Actions | Cloudflare Workers AI |

## Now

<sub>Updated December 2026</sub>

- Moving retrieval and document tools into the MCP server ([ADR-0004](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0004-ids-tool-migration.md), wave 1).
- Comparing SetFit with the LinearSVC baseline on identical folds.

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
