<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img src="assets/banner-light.svg" width="100%" alt="John Patrick. Full-stack and AI engineer working on document intelligence: OCR, classification, hybrid retrieval and agents.">
</picture>

I build document-intelligence systems end to end, from OCR and classification to hybrid retrieval and multi-agent orchestration, along with the full-stack applications around them. Right now I'm moving the agent tools of a LangGraph RAG application into an independent MCP server with signed-identity access control.

<!-- TODO before publishing: add resume.pdf to this repository. -->
[Email](mailto:patrickdulin02@gmail.com) · [LinkedIn](https://www.linkedin.com/in/john-patrick-dulin-5598a7298) · [Résumé](resume.pdf)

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

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig-1-ingestion-dark.svg">
  <img src="assets/fig-1-ingestion-light.svg" width="560" alt="Fig. 1, ingestion pipeline: upload, extract with RapidOCR fallback, classify with a tiered ensemble, chunk into parent and child chunks with tables linearized by DepicDocs, embed and index in pgvector with full-text and trigram indexes, then archive review by the archiving agent. A revision cloud marks classify: ADR-001 proposes moving it off the critical path.">
</picture>

<sub>Fig. 1. The Celery chain as it runs on `main`. The revision cloud marks the change ADR-001 proposes; the dashed redline is the path documents would take.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig-2-retrieval-dark.svg">
  <img src="assets/fig-2-retrieval-light.svg" width="560" alt="Fig. 2, retrieval path: the user's clearance is resolved to allowed document versions above a trust boundary. Below it, dense pgvector search and PostgreSQL full-text plus trigram search each return 20 candidates, fused with reciprocal rank fusion at k = 60, reranked to the top 5, and returned as cited chunks. Evaluation is not yet measured.">
</picture>

<sub>Fig. 2. Clearance becomes a list of allowed versions before any search runs, so ranking never sees a document the user can't read. Dense and lexical search run in parallel, and search degrades to one side if the other fails. Retrieval quality is not yet measured.</sub>

**Stack.** Next.js 16 · React 19 · TypeScript · FastAPI · SQLAlchemy · LangGraph · Celery · Redis · PostgreSQL 16 + pgvector

[Repository](https://github.com/patrick-john02/Intelligent-Document-Search) · [Tests](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/test) · [Retrieval parity harness](https://github.com/patrick-john02/Intelligent-Document-Search/tree/main/evals/retrieval)

## 02 · Document-Intelligence-MCP

**Problem.** When an LLM chooses tool arguments, a user ID or access filter passed as an argument can be forged by prompt injection: the confused-deputy problem.

**Approach.** A standalone server on the official MCP Python SDK. User identity is designed to arrive as a short-lived RS256 token, never as a tool argument. All data access goes through a read-only role and versioned SQL views that the application owns.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/fig-3-identity-dark.svg">
  <img src="assets/fig-3-identity-light.svg" width="560" alt="Fig. 3, identity path: the LLM agent sends a tool call with query arguments only. IDS, which signed the user in, signs a five-minute RS256 token and sends the tool call with a bearer JWT across the trust boundary to the MCP server. In progress: the server verifies signature, issuer, audience, expiry and scope, runs a scoped SELECT on Postgres views, and returns cited chunks.">
</picture>

<sub>Fig. 3. Solid steps are on `main`: IDS signs a five-minute token for each MCP call. Dashed steps are the server side, in progress.</sub>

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

## Toolkit

| Domain | In the projects above | Elsewhere |
|---|---|---|
| Product engineering | FastAPI, Next.js, React, TypeScript | Django REST Framework, Vue |
| AI systems | LangChain, LangGraph, MCP, hybrid RAG, reranking | Qdrant, Ollama |
| Machine learning | scikit-learn, SetFit, BERTopic, sentence-transformers | PyTorch (learning) |
| Data and infrastructure | PostgreSQL + pgvector, Redis, Celery, Docker Compose, GitHub Actions | Cloudflare Workers AI |

## Revisions

Milestones dated from commit history and ADRs, newest first.

| Rev | Date | Change |
|---|---|---|
| next | — | Retrieval and document tools in the MCP server ([ADR-0004](https://github.com/patrick-john02/Document-Intelligence-MCP/blob/main/docs/adr/0004-ids-tool-migration.md), wave 1); SetFit against LinearSVC on identical folds; recall@5 and MRR for Fig. 2 |
| E | 2026-12-20 | IDS signs MCP tokens and adds read-only contract views and a retrieval parity harness; ADR-0004 accepted |
| D | 2026-12-19 | Document-Intelligence-MCP started; ADR-0001 to ADR-0003 accepted |
| C | 2026-11-24 | Classification run log reaches v2: 0.958 accuracy, 0.929 macro-F1 |
| B | 2026-10-20 | BERTopic runs on 1,600 RVL-CDIP scans logged |
| A | 2026-08-29 | DepicDocs started |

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
