# Author-Aware Translation & Commentary Platform — Final Plan

**Status:** v1.6 — CLI-only pilot, non-linear translation revision, evidence-gated workflow and retrieval, and Microsoft GraphRAG integration  
**Date:** 2026-12-26  
**Revision note (2026-12-26):** This revision makes the pilot a **command-line engine with no user interface**. All web, desktop, reader, reviewer, and browser-facing requirements are removed. The operator supplies a book and configuration to a CLI, inspects status and review tasks in the terminal or JSON, resolves decisions through CLI commands, and exports files. The CLI calls a framework-independent application-service layer so a future API/UI can wrap the same engine without changing domain behavior; no HTTP server or UI is built now. Translation remains non-linear: a translator may raise typed revision proposals against exact versions of other units, forward constraints for untranslated units, and decision requests; a scheduler reopens affected work through normal version and review rules. Microsoft GraphRAG remains a first-class, configurable integration (Appendix C), initially manual and comparison-gated. SQLite owns durable job, review, revision, release, and approval state.  
**Working name:** Author-Aware Translation & Commentary Platform (final product name TBD)

---

## 1. Executive Summary

We are building an **AI-aided research translation and commentary engine** for long-form literary and philosophical works.

A user creates a project, imports multiple documents, and chooses which to translate, annotate, or use as references. Any document can be both a target work and a reference. For eligible passages, the platform produces the requested outputs in independently selected languages:

1. **A high-quality translation** in the user's desired language.
2. **Expert commentary** explaining what the passage means, how it works, and how it connects to the author's wider body of work.

The output pairs the main text with commentary for each passage in readable export files. Commentary is grounded in citations to the source text and to relevant passages from the author's other works. A human expert reviews glossary decisions, contested interpretations, and risky translations through the CLI. **The pilot has no graphical, web, desktop, or reader interface.**

**Translation is intentionally non-linear.** Drafting one passage can reveal that an earlier or parallel passage should change its terminology, pronoun, register, or interpretation. A translator raises a typed proposal against that exact translated version; it does not silently edit another unit. Accepted proposals reopen the affected work through the scheduler, while accepted terminology and style decisions propagate only to checked, identified spans. Approved translations are never rewritten silently.

The platform is not just a translator. Its long-term value is an **accumulating, human-approved knowledge base** built around each author:

- approved glossary decisions and translation memory,
- reviewer-pinned cross-references and term notes,
- optional concept and argument histories,
- comprehension briefs,
- commentaries,
- approved translations and style decisions.

Only the first two are required for the pilot. The richer graph and history assets are added when evaluation shows they improve evidence, quality, or review time.

**Working recommendation:** retrieve evidence from the source passage, the surrounding chapter, and the author's other works, keeping exact quotations and source anchors authoritative. Compare same-book context, cross-corpus lexical/vector search, and cross-corpus retrieval with Microsoft GraphRAG before making graph retrieval the default. Do not treat automatically generated global summaries as the meaning of the text. The source passage, cited evidence, and human expert remain authoritative.

---

## 2. Product Definition

### 2.1 Problem

Expert translation of literary and philosophical books is difficult because meaning is distributed across:

- the immediate paragraph and chapter,
- an author's earlier and later works,
- recurring concepts, terms, arguments, metaphors, and characters,
- the author's own revisions, replies, and self-commentary,
- previous translation decisions and style choices.

Existing translation tools mostly translate isolated segments. They do not give the reader a well-grounded explanation of a difficult passage, and they do not preserve an accumulating interpretation of an author's whole corpus.

### 2.2 Product Idea

A local, project-based translation and commentary engine with three connected concerns:

- **Corpus ingestion:** import and organize an author's works, references, and language assets from the command line.
- **Reviewable assets and optional graph:** approved glossaries, style guides, translation memory, translation decisions, and reviewer-pinned cross-references first; broader concept/argument graph and histories only when evaluation shows they help.
- **Processing and output:** run drafting, review routing, non-linear revisions, checks, and approved exports through the CLI. The resulting files and machine-readable bundles are the product surface in the pilot; presentation interfaces come later through engine APIs.

### 2.3 Goals

- Translate full-length books with high fidelity, terminology consistency, and document-level coherence.
- Generate passage-level commentary that is insightful, readable in the target language, and explicitly grounded in evidence.
- Use the author's other works to explain difficult passages and trace conceptual development across books.
- Support multiple projects and multiple target languages without duplicating the knowledge base.
- Improve over time by turning human-approved outputs into reusable assets.
- Keep humans in control of high-impact terminology and interpretation decisions.

### 2.4 Non-Goals for the MVP

- **Any web app, desktop app, graphical interface, browser extension, or hosted dashboard.** The pilot is CLI-only.
- **Any HTTP API server.** A future UI will connect to engine APIs, but the pilot exposes application services to the CLI only.
- Public social publishing or open community commentary.
- Real-time collaborative editing.
- Training a foundation model from scratch.
- Fully autonomous publication without human review.
- Supporting every document format or every language pair on day one.
- Replacing a scholarly critical edition or peer-reviewed commentary.

---

## 3. Users and Core Workflows

### 3.1 Roles

| Role | Responsibilities |
|---|---|
| **Operator / Researcher** | Creates projects, imports documents with the CLI, edits configuration, starts and resumes runs, inspects status and costs, and exports outputs. |
| **Expert Reviewer** | Uses CLI commands to approve glossary entries, pin or dismiss cross-references and notes, resolve translation decisions and revision proposals, review flagged or contested commentary and translations, and approve exact output versions. May be the same person as the operator; is the same person in the pilot. |

**Pilot scope:** one operator/reviewer on one local machine using a CLI, one author, one main work, one target language, and one review queue. No accounts, remote access, billing, admin console, or reader role exist in the pilot. Readers consume exported files outside the system; a future UI may later provide read access through engine APIs.

**Interface boundary:** the CLI is the only user interface. It invokes a framework-independent application-service layer with typed operations and results. That layer must be usable later by an HTTP or UI adapter without embedding CLI text parsing, terminal formatting, or SQL queries in domain logic. No HTTP server is implemented now.

### 3.2 Primary Workflows

1. **Set up an author knowledge base.** Import the author's works and, optionally, letters, essays, interviews, prior translations, and secondary sources with CLI commands. Assign each document a role.
2. **Create or edit a project configuration.** Declare the target document, reference documents, output types, languages, provider permissions, budgets, revision policy, and export policy in a config file or through CLI commands.
3. **Ingest and prepare.** The CLI runs parsing, passage segmentation, reading-order and coverage validation, and queues glossary candidates and reviewable cross-reference suggestions. The reviewer approves terms and explicitly pins cross-references through CLI commands.
4. **Generate commentary and translation.** The platform builds an evidence pack for each passage, produces a comprehension brief, then generates reader commentary and translation in the target language. While translating, the translator may propose revising another exact translated version, record a constraint for untranslated material, or request a terminology/style decision.
5. **Schedule revisions and review.** The scheduler validates, deduplicates, and groups proposals, then reopens affected units or blocks them for an expert decision. Deterministic checks and evidence validation run on every version. Risky, contested, stale, or decision-changing items go to the human queue. Passing outputs remain visibly marked as unreviewed drafts unless an explicit review decision approves them.
6. **Inspect and export.** The operator inspects run status, coverage, checks, open review items, and cost with CLI commands; exports translation and commentary as Markdown or JSON bundles. Each exported claim identifies its evidence by source and passage ID; each file records whether its content is unreviewed or approved. Approved text remains exportable while revisions are drafted.
7. **Reuse.** A later project for the same author can reuse approved glossary entries, translation memory, style decisions, and reviewer-pinned references. Broad graph reuse is Phase 3.

### 3.3 CLI Output and Review Contract

There is no reading or review UI in the pilot. The operator and reviewer work through the CLI described in §18. The engine must still produce outputs that are complete and inspectable as files:

- **Translation export:** ordered target-language text with stable passage IDs, source anchors, and a manifest recording language, version, review state, and source edition.
- **Commentary export:** per-passage sections for Meaning, Argument / structure where relevant, Context across the author's works, Alternative readings where relevant, Translation notes, and Sources. Content is generated natively in the selected target language; it is not translated from an English intermediate unless explicitly configured.
- **Evidence sidecar:** exact source quotations, work/edition/chapter/passage references, span, and whether each citation is direct support, a parallel, or an inference for the linked claim.
- **Machine-readable bundle:** JSON/JSONL artifacts with stable IDs for automation, future API ingestion, and evaluation. Citations are identified by stable IDs and anchors rather than relying on interactive links.
- **Review artifacts:** CLI-readable review tasks, evidence, diffs, open decisions, revision proposals, checks, and version history. Terminal output is for inspection; semantic edits and decisions are persisted by engine operations, not by screen state.
- **Draft labeling:** an unreviewed export is allowed only when explicitly requested and is labelled unreviewed in both file content and manifest. It is never labelled approved or included in a reviewed export.

The CLI prints human-readable summaries by default and supports machine-readable JSON/NDJSON output. Export is the only pilot delivery mechanism; reader navigation, reading progress, highlights, and interactive annotation are not part of the pilot.

---

## 4. Information Architecture and Domain Model

### 4.1 Local Library Structure

```text
Local library root
├── Author Knowledge Bases
│   ├── Works, editions, source documents
│   ├── Author corpus knowledge graph
│   ├── Glossaries and style guides
│   └── Translation memory and approved decisions
├── Projects
│   ├── Project documents: target works, references, or both
│   ├── Linked author knowledge bases
│   ├── Target languages and output settings
│   ├── Commentary and translation runs
│   └── Review tasks, decision requests, and escalations
├── Exports
└── State (SQLite database, configuration snapshots, logs)
```

An **Author Knowledge Base** is reusable across projects. A project can reference one or more author knowledge bases and additional reference corpora. Everything lives under one configurable local library root.

### 4.2 Core Entities

| Entity | Purpose |
|---|---|
| `Library` | Local library root and data boundary containing author knowledge bases, projects, exports, and state. |
| `ProjectDocument` | Project membership for an edition, with independent target-work and reference flags and per-output language settings. |
| `Author` / `AuthorKB` | Author identity and their reusable corpus knowledge base. |
| `Work` | A book, essay, letter, interview, or other authored text. |
| `Edition` | A specific edition, translation, or source file of a work. |
| `SourceDocument` | An uploaded file with immutable original, metadata, role, and processing status. |
| `Passage` | A stable reading unit: paragraph, section, scene, or argument step. |
| `KnowledgeNode` | An entity, concept, claim, argument, motif, character, place, etc. |
| `KnowledgeEdge` | A sourced relationship between nodes, with provenance and status. |
| `GlossaryEntry` | Approved term mapping with domain, sense, context, status, and notes. |
| `TranslationMemoryUnit` | Approved source–target pair, aligned to passages. |
| `ComprehensionBrief` | Internal evidence-backed analysis of a passage. |
| `Commentary` | Reader-facing target-language commentary, versioned and reviewable. |
| `Translation` | Target-language translation version, aligned to source passages. |
| `TranslationDecision` | Approved language- and sense-scoped choice such as a rendering, register, pronoun convention, or deliberate ambiguity. |
| `RevisionProposal` | A typed request, raised while translating or reviewing, to reconsider an exact span in another output version. It does not itself edit that output. |
| `ForwardConstraint` | A language-specific obligation for material not yet translated, keyed to a term, character, speaker, passage range, or other declared scope. |
| `DecisionRequest` | A proposed new decision or challenge to an existing glossary, style, or interpretation decision. |
| `EvidenceItem` | Exact source quotation plus work/chapter/passage reference. |
| `ReviewTask` | A human decision request with context and proposed output. |
| `ReviewDecision` | Approval, edit, rejection, or comment, with reviewer and timestamp. |

### 4.3 Required Status and Provenance

Every graph fact, glossary entry, brief, commentary, and translation records:

- `origin`: `llm` | `human` | `imported`
- `status`: `proposed` | `approved` | `disputed` | `deprecated`
- `confidence`: optional model confidence, labelled as a heuristic until calibrated against expert findings; never a quality guarantee
- `source_refs`: work, edition, chapter, passage, character offsets
- `created_by`, `reviewed_by`, timestamps
- `version` and superseded-by reference

Three decisions are separate and must not be inferred from one another:

1. **Evidence eligibility.** A project may retrieve only sources admitted by its document and linked-corpus configuration. Exact passages from such sources may be quoted as evidence even when unapproved. `proposed` or imported graph data and generated summaries may suggest where to look, but they are not authoritative interpretation and must resolve to an authorized source passage before use. Only `approved` assets may be treated as authoritative context, pinned to a claim, or reused as trusted exemplars.
2. **Release state.** An output version is `draft` or `released` for inclusion in an export. Making a passing automated output available for export does not make it expert-approved. If a project permits exporting unreviewed versions, the export is explicitly labelled "unreviewed". Changing source-corpus scope or deleting a source re-evaluates whether affected outputs remain eligible for release or export.
3. **Review state.** An output is `unreviewed`, `approved`, `disputed`, or `deprecated`. Only explicit approval of the exact version marks it reviewed. Reviewed exports require that approval. A later edit creates a new unreviewed version and never inherits approval silently.

For translation, a revision proposal is also untrusted model or human input until triaged; it is not an instruction and not a verdict. Proposals and constraints carry the origin output version, target exact version or declared future scope, evidence, rationale, and status. A revision never mutates a stored version in place. Approved translations remain unchanged and retain their approval while a new draft is revised; only approval of the new version replaces the approved one.

Output identity is `(project_id, passage_id, output_type, language, version)`, with separate `review_state` and `release_state` fields. Translation work identity additionally includes the target-language generation group and the originating proposal or decision when a version was produced by revision. An immutable citation ID preserves identity, not availability: when a source is detached, corrected, or deleted, retain the citation record as required by retention policy but do not continue exporting or retrieving withdrawn text.

---

## 5. System Architecture

### 5.1 High-Level Components

```mermaid
flowchart LR
    OP[Operator / Expert Reviewer] --> CLI[Command-Line Interface]
    CLI --> SVC[Application Services]
    SVC --> DB[(SQLite + FTS5 + sqlite-vec)]
    SVC --> OBJ[(Local filesystem)]
    SVC --> Q[SQLite job queue and local worker]

    Q --> ING[Word Import & Segmentation]
    Q --> GRAPH[Graph Builder & Curation]
    Q --> RET[Retrieval & Evidence Pack Service]
    Q --> ORCH[Translation Scheduler & Passage Orchestrator]
    Q --> QA[QA, Evaluation & Review Routing]

    ING --> OBJ
    ING --> DB
    GRAPH --> DB
    RET --> DB
    ORCH --> LLM[LLM Gateway]
    ORCH --> RET
    ORCH --> DB
    QA --> DB
    LLM --> Models[Cloud model APIs]
```

**Interface boundary:** the CLI is a thin adapter over the application services. A later HTTP/API or UI layer may call the same services; no such layer exists in the pilot.

### 5.2 Logical Services

- **CLI adapter:** parses commands and options, loads configuration, calls one application-service operation, and renders the typed result as text, JSON, or NDJSON. It contains no domain rules, SQL, prompt construction, or scheduling logic.
- **Application services and authorization:** typed operations for projects, imports, runs, jobs, reviews, decisions, revision proposals, exports, and usage; project-root and permission checks on every operation; audit records. A future API calls these operations without changing domain behavior.
- **Job queue and state:** SQLite owns durable jobs, leases, retries, completed stage results, revision proposals, work dependencies, review tasks, and release/approval transitions. A worker executes one stage at a time and records its result plus output links in one transaction.
- **Ingestion service:** local DOCX parsing, language detection, passage segmentation, reading-order/coverage checks, and alignment.
- **Graph and reference service:** reviewer-pinned cross-references and term notes in the pilot. Automated entity/relationship extraction and traversal are evaluation-gated; Microsoft GraphRAG suggestions enter only as proposed references to exact passages.
- **Retrieval service:** anchors the passage, retrieves same-book context by default, and adds authorized cross-corpus lexical/vector results. GraphRAG local context is an optional, manually triggered retrieval variant. It ranks evidence and builds token-budgeted evidence packs from exact source quotations.
- **Translation scheduler:** maintains the non-linear translation work queue. It validates and deduplicates proposals, groups them by root cause, enforces one-writer ownership per unit, detects stale proposals and cycles, blocks decision-dependent work, and selects the next ready drafting or revision job. It is deterministic application code, not an LLM role.
- **Orchestrator:** executes explicit, code-routed passage and revision stages and delegates LLM roles to Microsoft Agent Framework through a thin adapter. It does not own durable job, revision, or review state.
- **LLM gateway:** provider abstraction, structured-output validation, retries, rate limits, per-attempt cost tracking, prompt/version logging, and provider-specific data-policy controls.
- **QA and review router:** deterministic checks, citation resolution and support auditing, risk scoring, review task creation, and evaluation logging.
- **Export service:** writes labelled, versioned translation and commentary bundles plus evidence sidecars and manifests. No server or UI is involved.

### 5.3 Recommended Default Stack

Replaceable, but chosen for speed of delivery and operational simplicity:

| Layer | Default choice | Rationale |
|---|---|---|
| User interface | Python CLI (for example `typer` or `click`), text/JSON output | Scriptable, testable, no frontend or server to build; one command maps to one application-service operation. |
| Application layer | Framework-independent Python service module with typed request/result objects | Used by the CLI now and callable later by an HTTP/API or UI adapter without changing domain logic. |
| Agent workflow orchestration | Microsoft Agent Framework 1.x (Python), behind an adapter, inside one SQLite-managed stage | Typed role calls, middleware, and observability without making framework checkpoints a second source of recovery truth. |
| Translation coordination | SQLite work items, dependency links, version checks, and a deterministic scheduler | Reopens any affected unit while retaining exact-version approval, one active writer, and an auditable revision cause without a graph database or agent-to-agent chat. |
| Background jobs | SQLite-backed queue and one local worker initially | Durable progress, expiring leases, idempotent stage completion, and bounded retries without a separate service. |
| Database and graph | SQLite with WAL, foreign keys, indexed joins, and short transactions | One embedded database for project data, approved references, review, outputs, and job state. Multi-hop graph tables are added only if the pilot needs them. |
| Search | SQLite FTS5 and `sqlite-vec` | One local database for lexical and vector retrieval. Validate extension loading on supported platforms and filter candidates to authorized corpus scope before ranking. If the extension is unavailable, use exact vector scoring over a bounded, scoped shortlist and measure recall. |
| File storage | Application-managed local directory | Original files, extracts, GraphRAG workspaces, and exports; back up manifests and files with a consistent SQLite snapshot. |
| Graph retrieval | Manual Microsoft GraphRAG 3.3.x corpus index for comparison and optional passage assistance; SQLite references and FTS5/vector retrieval as the pilot baseline | Satisfies the GraphRAG integration requirement without making indexing latency, cost, and two graph stores part of the default pilot path before evaluation justifies them. |
| Document parsing | Local DOCX parser | Preserve document structure and stable source anchors. |
| Inference | Cloud generation and embedding APIs via configured API keys | Validate provider clients, structured outputs, quotas, and provider-specific document permissions in Phase 0. |
| Observability | Local structured logs and run metrics | Track latency, tokens, and memory without remote exporters. |

SQLite is the default because the Python application can keep full-text search, reviewed references, jobs, review decisions, and canonical records in one embedded store. H2 would introduce a Java dependency; ChromaDB would add a second store to synchronize and back up. Revisit the vector backend only if measured scale or retrieval latency warrants it.

The engine runs on one local machine and is invoked through the CLI against a local library root. There is no web server, HTTP listener, or UI process. DOCX parsing, storage, indexing, review state, and exports are local. Generation, embeddings, and optional GraphRAG indexing send selected text to configured cloud providers and require internet access. Previously generated outputs and review state remain inspectable and exportable offline. Telemetry stays local. Another machine or user is outside the pilot; supporting one requires an API or sharing layer, authentication, transport security, and a defined data boundary, none of which the CLI provides.

---

## 6. Agent Architecture: Structured Multi-Role Workflow and Revision Scheduler

### 6.1 Decision

The platform uses **role-specialized LLM steps coordinated by a deterministic workflow**. It does **not** use autonomous agents that converse, delegate freely, or negotiate the task. In this plan, “multi-agent” means a structured multi-role pipeline, not an open-ended agent society.

| Architecture | Description | Decision |
|---|---|---|
| Single call | One prompt performs analysis, commentary, and translation. | Rejected as the production design; too weak for difficult passages. |
| Single agent with tools | One LLM retrieves evidence, writes, translates, and self-reviews. | Keep as the baseline for ablation, not as the default. |
| **Structured multi-role workflow** | Separate roles with narrow responsibilities exchange typed artifacts under code-controlled routing, budgets, loops, and stopping rules. | **Adopted.** |
| Autonomous multi-agent system | Agents converse freely, decide when to call one another, and negotiate revisions. | Rejected as the foundation; expensive, hard to audit, and prone to drift. |

The rationale is that the required tasks pull in different directions:

- **Comprehension** should explore evidence, ambiguity, and alternative readings.
- **Translation** must commit to a specific rendering.
- **Critique** should aggressively look for omissions and distortions.
- **Revision** should be restrained and fix only accepted issues.
- **Judgment** should decide pass, targeted repair, or escalation — not rewrite the text again.

Combining these into one role encourages self-approval, endless rewriting, or premature flattening of ambiguity. Separating them creates useful checks, but only when every role has a narrow contract, a bounded budget, and a measurable quality contribution.

Research systems that report gains from multi-role designs — for example AIDA-Term, TARL, MAATS, CHORUS, and TransAgents — are mostly **fixed pipelines with role specialization**, not autonomous group chat. The “workflow matters” literary-translation study also indicates that architecture and stopping rules, rather than the mere number of agents, drive quality. Every additional role must therefore justify its cost in evaluation.

**Non-linearity within a structured workflow:** translation is not a forward pass. A translator working on unit B may discover that unit A needs a different term, pronoun, register, or rendering. It records a typed `RevisionProposal` against A's exact version; it does not message another agent or edit A. A deterministic scheduler routes, deduplicates, and reopens work. This preserves the control and audit benefits of a structured workflow while allowing translation choices to converge across the book. The scheduler and the revision records are first-class pilot components, not autonomous agents.

### 6.2 Runtime: Microsoft Agent Framework

**Decision:** use **Microsoft Agent Framework (MAF) 1.x for Python** behind an orchestration adapter to run role-specialized calls and explicit in-stage branches. It is a role and workflow SDK, not the durable system of record. Using framework checkpoints alongside SQLite jobs, artifacts, and review tasks would create two recovery authorities and a reconciliation problem. SQLite remains the only authority for durable progress.

**How we will use MAF:**

1. **A persistent job is a sequence of small durable stages.** For example: retrieve evidence, analyze, draft translation, draft commentary, check each output. SQLite records each completed stage and its artifact. A worker can invoke one or more MAF roles within a stage using `WorkflowBuilder`, custom `Executor`s, and `AgentExecutor`s; it may also call a single role directly when there is no branching to express. Edges are fixed in code, not chosen by an LLM.
2. **Human review is a new job, not a suspended LLM process.** A review decision and any resulting next-stage job are written in one SQLite transaction. Days later, approval starts a new stage from stored artifacts. The pilot does not keep a MAF run paused across a review wait.
3. **Use framework checkpoints only for short, retryable work inside one stage, if at all.** If used, they are disposable: losing them may repeat bounded LLM calls, but must not lose completed artifacts, duplicate outputs, or change review state. A stage commits its result, cost records, and job completion atomically and idempotently.
4. **MAF agents are narrow role wrappers.** An agent gets only the prompt, model configuration, typed input schema, read-only retrieval access, and the context needed for its role. It never receives database write access.
5. **Typed artifacts are the interface.** Handoffs use versioned domain objects (evidence pack, comprehension brief, draft, QA report, findings), not free-form conversation history. Large text stays in SQLite or files; stage state stores IDs and control data.
6. **Retries are safe by design.** Persist versioned artifacts, use unique operation keys and conditional writes, and commit each release or approval transition atomically. A job may run more than once; each effective state change happens once. Store cost records per provider attempt so a crash after a billable call is observable.
7. **Background jobs remain separate.** The SQLite queue handles book-scale fan-out, scheduling, rate limiting, and retries. Ingestion, embedding, extraction, and indexing are ordinary jobs, not conversational agents.
8. **Keep the framework at the edge.** Domain schemas, prompts, routing policy, retrieval, and evaluation live in framework-independent modules. Adapter tests must show that MAF can be replaced without changing them.
9. **Pin a validated version.** Select and lock the Python package version during Phase 0. Run regressions after SDK, inference-runtime, or model upgrades.
10. **Do not make MAF hosted agents or threads the system of record.** Project, artifact, provenance, cost, and review data stay in our storage.

**Revision jobs follow the same rule.** A proposal is committed with its origin draft. After deterministic validation or a human decision, the scheduler creates an ordinary job for the target unit. That job checks the target version, loads the accepted decision or issue being addressed, produces a new draft version, and returns to the same checks and review route. No running translator call waits for or directly invokes another translator call.

**Exit criterion:** replacing MAF with direct typed role calls changes only the orchestration adapter, not artifact schemas, prompts, retrieval, revision scheduling, review logic, or evaluation datasets. If MAF prevents reliable stage execution, debugging, or provider flexibility, replace it at that seam.

### 6.3 Roles and Contracts

The core passage loop has the following roles. “MVP” indicates whether the role exists in the first usable version.

| Role | LLM? | Input | Output | Responsibility | MVP |
|---|---|---|---|---|---|
| **Orchestrator** | No | Stage request, policy, budgets | Stage results and typed artifacts | Runs SQLite-backed stages and thin MAF role calls; enforces order within a stage, concurrency bounds, retry bounds, cost caps, and stopping rules. | Yes |
| **Translation Scheduler** | No | Work items, open revisions, decisions, dependencies, priorities | Ready drafting/revision job or blocked state | Validates target versions, deduplicates and groups proposals by root cause, enforces one writer per unit, detects stale targets and revision cycles, blocks work awaiting decisions, and chooses the next job. | Yes |
| **Comprehension Analyst** | Yes | Source passage, evidence pack, chapter context, glossary, prior decisions | `ComprehensionBrief` | Explains literal sense, argument structure, active term senses, cross-work context, ambiguities, and evidence references. Records meaning in a declared working language without committing either output. | Yes |
| **Translator** | Yes | Source generation group, brief, glossary and accepted decisions, translation memory, style guide, target language, active forward constraints, assigned revision issues | `TranslationDraft` plus `RevisionProposal[]`, `ForwardConstraint[]`, and `DecisionRequest[]` | Produces the target-language draft or a new version addressing assigned issues. Records rendering choices and translation notes. May ask to reconsider other exact versions, constrain future work, or request a decision; it never edits another unit directly and never treats the shared brief as a substitute for the source. | Yes |
| **Commentary Writer** | Yes | Shared brief, evidence pack, reader profile, target language | `CommentaryDraft` | Writes reader-facing commentary natively in the target language, clearly separating text, interpretation, cross-work context, and uncertainty. Does not treat one language's translation decisions as shared meaning. | Yes |
| **Deterministic Grounding Validator** | No | Commentary draft, cited evidence snapshot | `GroundingReport` | Verifies that each citation resolves to an authorized exact quotation at the recorded location. Checks claim coverage structurally; it cannot establish that evidence actually supports an interpretation. | Yes |
| **Grounding Auditor** | Yes | Rendered claims, cited quotations, evidence pack | `SupportAudit` | Audits whether cited evidence actually supports the claim as written, and flags unrelated, overstated, or missing support. Audits the rendered commentary, not only a model-generated claim list. | Evaluation-gated |
| **Reviewer / Critic** | Yes | Source, draft, brief, glossary, selected MQM dimensions | `IssueList` | Finds specific, actionable defects with severity and span. Does not rewrite the passage. | Evaluation-gated |
| **Reviser / Post-editor** | Yes | Draft, accepted issues, locked constraints | `TranslationRevision` | Fixes reported issues and preserves locked terms, approved alternatives, and deliberate ambiguity. | Only with critic or auditor |
| **Deterministic Verifier** | No | Source, draft, glossary, formatting and coverage rules | `QAReport` | Code checks sense-aware terms and names, forbidden renderings, numbers, notes, placeholders, tags, language, and passage coverage. | Yes |
| **Judge** | Yes | Source, draft, issue list, QA report | `JudgeDecision` | Returns pass, targeted repair, or escalate. Never rewrites. | Evaluation only |
| **Human Expert** | No | Review task, evidence, draft, checks, open questions | `ReviewDecision` | Approves, edits, rejects, marks disputed, or requests re-analysis for high-impact or uncertain items. | Yes |
| **Adjudicator** | Yes | Multiple lens analyses and evidence | `AdjudicatedReading` | Compares competing readings against evidence for deep analysis; preserves genuine disagreement rather than forcing consensus. | Phase 2 |
| **Dimension Router** | No | Passage features, issue history, risk score | Selected critic set | Chooses two or three relevant MQM critics instead of running every critic on every passage. | Phase 2 |

The mandatory pilot path for an initial draft is **evidence pack → analyst → translator and commentary writer → deterministic validator and verifier → review routing**. With both outputs requested, that is three generation calls in total: one shared analyst, one translator, and one commentary writer, plus embedding calls where used. Feedback from a reviewed draft creates a **new bounded job for the affected unit**, not another always-on role. Translation and commentary data dependencies are separate. Critique, model-based grounding audit, judge, and deep analysis enter only after comparison with this lean path shows a gain in fidelity, evidence support, or reviewer time. They are measured as additional cost per passage, not assumed improvements.

The **translation scheduler is mandatory in the pilot**, because non-linear revision is part of the product, not an optional quality role. Its deterministic policy is:

1. A translator's cross-unit proposal is validated structurally and against an exact target version. It does not edit anything.
2. A proposal citing an **already approved** glossary, style, or interpretation decision and identifying a concrete mismatch may create a revision job for an **unreviewed draft** after deterministic verification. No new interpretation is accepted this way.
3. A proposal asking for a **new or changed decision**, or targeting an **approved** translation, creates a decision or revision candidate for the expert. The approved version stays unchanged and exportable until a new version is approved.
4. Duplicate proposals are grouped by root cause, not applied once per paragraph. Stale proposals are re-evaluated against the current version. Revision cycles and budget exhaustion block that line of work for human resolution.
5. A forward constraint is carried into future drafting only for its declared scope and language. It is revalidated against the new source passage rather than copied blindly.

**Offline corpus workflows** relevant to the pilot are glossary candidate mining, reviewer-pinned cross-reference suggestions, chapter summaries for retrieval orientation, and optional Microsoft GraphRAG indexing. Ingestion and indexing are ordinary jobs, not conversational agents. Proposed suggestions never enter the authoritative retrieval pool. Entity resolution, broad relationship extraction, argument reconstruction, and motif histories are Phase 2 or later.

### 6.4 Handoff Artifacts and State Rules

Agents exchange artifacts, not raw chat transcripts. The minimum contracts are in Appendix A.

- Every artifact has a JSON Schema or typed model, a schema version, a prompt version, a model identifier, and provenance.
- Stage state stores IDs and control data; large text lives in SQLite or application-managed files. No stage depends on framework memory surviving a restart.
- Executors validate outputs before handoff. A schema failure is a retryable step error, not a silent pass-through.
- Agents have no direct write access to canonical references, glossary, translation-memory, review, or output-version tables. They propose; the application service validates and persists; human review approves.
- A cross-unit `RevisionProposal` names the origin output version and job, target output version and passage/span, language, issue kind and severity, exact current target quotation, source/evidence references, rationale, optional suggested direction, and a stable root-cause key for deduplication. It never contains an instruction to overwrite the target.
- A `ForwardConstraint` is scoped to a declared future target (for example a term sense, speaker, character, or range in one language) and carries origin, rationale, and status. It does not name an invented future output version. Applying it to a later unit is a proposal, not automatic proof that it fits.
- A `DecisionRequest` names the decision ledger key it challenges or proposes, affected spans, evidence, and options. Accepting it changes the ledger record; the decision then creates checked revision or constraint candidates for affected units.
- Findings from deterministic validators, model-based auditors, and critics are stored as typed items tied to exact spans or claims. Revision proposals, constraints, and decision requests are untrusted artifacts until validated and triaged. Hidden chain-of-thought is neither requested nor stored; concise evidence-backed rationales are.
- The shared brief is language-neutral in the sense that it does not carry a target language or choose a rendering. It declares a `working_language` for its prose. Translation implications, rendering choices, and translation notes belong to each language-specific output branch, so a glossary dispute in one language does not block another language's commentary.
- Every run records inputs, prompt and model versions, parameters, and provider request IDs. Replay uses stored artifacts. Reproducing exact model text is not guaranteed; provider-side nondeterminism is recorded, not hidden.

### 6.5 Control Flow, Routing, and Stopping Rules

```mermaid
flowchart TB
    P[Passage or group] --> EP[Evidence pack]
    EP --> AN[Comprehension Analyst]
    AN --> BRIEF[Shared comprehension brief]
    BRIEF --> RISK{Contested or high-impact?}
    RISK -- No --> FAN[Run requested output branches independently]
    RISK -- Yes --> EXP[Expert resolves or explicitly preserves ambiguity]
    EXP -- Resolved --> FAN
    EXP -- Unresolved --> HOLD[Hold affected outputs with open question]
    FAN --> TR[Draft translation and emit typed translation artifacts]
    FAN --> CW[Write commentary in each target language]
    TR --> CHECK[Deterministic validation and verification]
    CW --> CHECK
    CHECK -- Failed or flagged --> HUMAN{Expert review}
    CHECK -- Repairable with evaluated repair role and budget --> FIX[Targeted local repair]
    FIX --> CHECK
    CHECK -- Passed --> RELEASE{Export of unreviewed draft allowed?}
    RELEASE -- No --> HUMAN
    RELEASE -- Yes --> RELEASED[Release for export labelled unreviewed]
    HUMAN -- Approve as-is --> APPROVED[Approve this exact version]
    HUMAN -- Edit --> RECHECK[Create new version and recheck]
    RECHECK --> CHECK
    HUMAN -- Reject or dispute --> HOLD
    RELEASED --> HUMAN
```

**Translation work loop (non-linear):**

```mermaid
flowchart TB
    OUT[Translator or reviewer emits proposal, constraint, or decision request] --> VAL[Persist and validate typed artifact]
    VAL --> TRIAGE{Valid and in scope?}
    TRIAGE -- No --> REJECT[Reject or return for correction with reason]
    TRIAGE -- Yes --> TYPE{Artifact kind}
    TYPE -- Existing approved decision mismatch on unreviewed draft --> SCHED[Scheduler: dedupe, group, check target version]
    TYPE -- New or changed decision, or target is approved --> DEC[Expert decision or approval task]
    TYPE -- Forward constraint --> FUTURE[Activate constraint for declared future scope]
    DEC --> LEDGER[Accept, edit, reject, or record decision]
    LEDGER -- New or changed decision --> AFFECT[Find identified affected spans and revalidate each]
    AFFECT --> SCHED
    SCHED --> READY[Create one revision job for one ready unit]
    READY --> JOB[Translator produces a new version against the checked target version]
    JOB --> CHECK[Deterministic checks and review routing]
    CHECK -- Still actionable within bound --> SCHED
    CHECK -- Stale target or revision cycle --> ESC[Block for expert or consistency arbiter]
    CHECK -- Passed --> DONE[Current version eligible for release or approval]
```

**Routing and translation scheduling policy:**

- **Initial passage path (pilot):** analyst → requested output branches → deterministic validations. A model critic, grounding auditor, or reviser is added only where the evaluation shows it catches defects or reduces reviewer time beyond its cost. A separate judge and deep-reading lenses are evaluation variants, not required calls.
- **Expert-held ambiguity:** if the shared brief identifies a genuine contested interpretation or the evidence conflicts, affected outputs wait for an expert decision or an explicit instruction to preserve ambiguity. This check concerns shared meaning, not a rendering choice in one language.
- **No direct cross-unit edits:** every cross-unit change enters as a typed proposal against an exact version. Agents never invoke another agent directly to rewrite a paragraph.
- **Work selection is not chapter order:** ready initial drafts and ready revisions share the queue. Reviewer-flagged or approval-blocking consistency issues may preempt new drafting; low-severity stylistic proposals are batched. A blocked unit does not stop unrelated drafting, but no output is marked complete while a mandatory unresolved item remains.
- **One writer per unit:** the scheduler grants a lease for one translation unit and version lineage at a time. Proposals created against an older version remain recorded but must be revalidated against the current version before a revision job runs.
- **Disposition of proposals:** proposals are `open`, `triaged`, `grouped`, `accepted for job`, `rejected`, `withdrawn`, `stale`, or `applied`. An applied proposal records the resulting new version and the exact checks that ran. A proposal never proves its own suggestion is correct.
- **Decision propagation:** an accepted decision is stored once and identifies affected units through declared keys and occurrences. Each affected unit is checked and revised separately; there is no blind global replacement. A later disagreement must challenge the decision or supply new evidence, not silently create the opposite revision.
- **Approval barrier:** an unreviewed draft may be revised automatically only for a concrete mismatch with an already-approved decision. Interpretive, glossary, style-changing, or approved-output revisions require the applicable review decision. An approved version remains approved and exportable while its successor is reviewed.
- **Convergence rules:** duplicates share one root-cause key. A revision must cite a new cause—an accepted decision, new evidence, a failed check, or a changed source revision. A proposal that would undo the revision that caused it, or a unit exceeding its revision budget, is blocked for expert or consistency-arbiter resolution. In the one-reviewer pilot, that reviewer is the consistency arbiter.
- **Risk inputs:** reviewer-flagged passages, glossary conflicts, citation failures, cross-work evidence conflict, provider or parsing anomalies, and operator flags recorded through the CLI. Model confidence is recorded but only after calibration against expert findings is it used as a routing signal. High citation density alone is not risk.
- **Repair bound:** if an evaluated local reviser is enabled, at most two automated local repair rounds per output. Cross-unit revision is a separate job recorded against the proposal and the unit's book-wide revision budget; it is not hidden inside local repair.
- **Reviser constraint:** applies assigned accepted issues only. It may not introduce new interpretations or rewrite unaffected text.
- **Judge constraint:** when used for evaluation, selects pass, repair, or escalate. It does not rewrite the translation or add further critique.
- **Budget bound:** each work item has token, wall-clock, and model-call caps; each unit and book has a revision-count cap. Exceeding a cap stops that line of work cleanly with artifacts preserved for review or retry; it never silently removes required checks.
- **Idempotency:** retries and resumed stages reuse completed artifact versions and never duplicate translation units, proposals, work items, cost records, or review tasks. A paid request that succeeded but was not recorded is billed and retried as a new attempt; the cost ledger records both attempts.

### 6.6 Why Not a Single Agent?

A single call or single agent with retrieval tools is the **ablation baseline**. A structured split has real benefits: separate comprehension from committing to wording, avoid self-approval, and catch mechanical defects with code. It is not self-evidently better than a good retrieval prompt. Self-critique can be weak, but extra roles also add cost, latency, failure points, and a chance to flatten ambiguity through repeated commentary. The evaluation set must therefore compare the lean split with a single-agent baseline and with each added role on rendered output, support, and reviewer time.

### 6.7 Framework and Recovery Acceptance Checks

Before the MVP is accepted, durable execution must pass these tests:

- Save a review decision, restart the process, and deliver the same decision twice. The decision applies once, and at most one next-stage job or output transition results.
- Inject a crash after a stage commits its artifact but before acknowledging the job, then retry the job. Verify no duplicate outputs, review tasks, glossary updates, or release transitions.
- Deliver the same worker job concurrently under two leases. Only one may commit the stage result.
- Inject a crash after a billable model call but before recording its result. Verify the cost ledger records the lost attempt when the provider returns a request ID or the retry reveals the gap, and inventory this exposure explicitly.
- Every role rejects malformed structured output without passing it downstream.
- Changing the configured model provider requires no changes to domain schemas, retrieval, or review logic.
- Per-passage and per-book token, cost, and latency are attributable by role, model, provider attempt, and job type, including failed and retried calls.
- The same fixed evidence pack can produce artifact-level comparison results in a lean workflow and in each evaluated role variant. Live model outputs are recorded rather than assumed deterministic.
- While one unit is being drafted, a proposal against a second unit creates at most one grouped revision work item. The second unit is not changed until a scheduled job produces a new version and checks run.
- A proposal created against version A is not applied after the target advances to version B. It is revalidated, marked stale, or explicitly rebased with a new proposal record.
- Two concurrent jobs cannot revise the same unit at once. Duplicate proposals with the same root cause do not fan out into duplicate revision outputs.
- A relationship that would make two units revise each other in a loop is detected and blocked for expert or consistency-arbiter resolution. Exhausting the revision budget does not lose the pending issue.
- An approved translation is byte-for-byte unchanged by revisions or decision propagation until a new version is explicitly approved. An accepted glossary/style decision produces separate checked revision candidates for identified affected units, never a global replace.
- Replacing the MAF adapter with direct role calls passes the orchestration contract tests.

---

## 7. Data Architecture: Three Knowledge Planes

We keep three planes separate so that source facts, interpretation, and translation choices do not silently overwrite one another.

### 7.1 Source Knowledge Plane

Contains the author's works and the evidence used to read them:

- Works, editions, chapters, passages.
- During the pilot: exact passages, reviewer-pinned cross-references, term occurrences, glossary senses, and optionally reviewer-approved source-linked reference notes.
- Later, if evaluation justifies it: entities, claims, arguments, motifs, allusions, and typed relationships.

The source plane records what the author wrote, where, and when. A retrieved passage is evidence that the text is relevant to consider; it does not by itself prove a scholarly relationship such as revision or influence. GraphRAG-extracted relationships and summaries are candidate aids, not source facts.

### 7.2 Interpretation and Commentary Plane

Contains readings of passages:

- Comprehension briefs and working-language analysis.
- Reader-facing commentaries, generated natively per target language.
- Alternatives the expert explicitly wants preserved where a passage is genuinely ambiguous.
- Human expert decisions about contested meaning.
- Later, if justified: cross-work concept histories and argument reconstructions.

Interpretations link to evidence in the source plane. They are never presented as neutral facts without qualification. Translation implications and wording choices are not stored here.

### 7.3 Translation Asset Plane

Contains reusable translation decisions, always scoped by language:

- Glossary entries and approved alternatives, with term sense and context.
- Translation memory units.
- Style guides and voice rules.
- A versioned **translation decision ledger** for locked renderings, register and voice rules, pronoun/antecedent conventions, deliberate ambiguity, and keep-untranslated decisions. Each decision has a stable scope key, language, status, evidence, origin, and supersession link.
- Translation proposals, forward constraints, decision requests, and the links from an accepted item to the versions it produced or affected. These records explain why another paragraph was reopened.
- Approved translations, translation notes, and reviewer corrections.

Deliberate ambiguity is recorded per target language alongside the approved rendering. The shared brief may identify that an ambiguity exists; it must not prescribe how every language resolves it. The decision ledger is the authority that stops two translating units from repeatedly reversing each other's choices.

### 7.4 Reference and Graph Schema

**Pilot subset (SQLite):** works, editions, chapters, passages, glossary entries/senses, reviewer-pinned cross-references, reviewer notes, translation versions/decisions/proposals/constraints, work items, and provenance/status fields. A pinned cross-reference carries both passage IDs, a source quotation for each endpoint, a short reviewer-written reason, and an approval record. It does not require an automated or LLM-selected typed relation. Microsoft GraphRAG entities, relationships, communities, and reports are stored as engine artifacts keyed by engine/index version. Imported GraphRAG material stays non-authoritative; only the passage pointers and their resolved authorized quotations can enter an evidence pack.

**Long-term graph vocabulary, not the pilot schema:** if automated graph curation is later justified, the richer schema may include:

- Node types: `Author`, `Work`, `Edition`, `Chapter`, `Passage`, `Person`, `Character`, `Place`, `Event`, `Concept`, `Term`, `Claim`, `Argument`, `Premise`, `Conclusion`, `Objection`, `Motif`, `Allusion`, `Theme`, `GlossaryEntry`, `TranslationDecision`.
- Edge types: `written_by`, `contains`, `edition_of`, `mentions`, `alias_of`, `appears_in`, `defines`, `uses_sense`, `contrasts_with`, `presupposes`, `supports`, `attacks`, `undercuts`, `responds_to`, `revises`, `develops`, `abandons`, `returns_to`, `quotes`, `alludes_to`, `earlier_formulation_of`, `translated_as`, `has_translation_note`.

`revises`, `undercuts`, `earlier_formulation_of`, and similar relation labels are interpretive claims, not properties that an extraction model can establish from proximity. They require exact supporting quotations at both ends and an explicit reviewer decision. Automated edge extraction, entity merge/split curation, argument reconstruction, and graph publication workflows are deferred until a concrete query or review need demonstrates their value.

### 7.5 Translation Work Graph

Non-linear translation needs a small dependency and work model in SQLite. It is separate from the author knowledge graph and does not require a graph database.

- **Unit:** a target-language generation group, with a stable ID and an ordered list of source passage IDs. A translation version belongs to one unit and one target language.
- **Version lineage:** each new version names its predecessor and the accepted proposal or decision that caused it. The current approved version and any released unreviewed draft are tracked separately.
- **Decision ledger record:** stable key and scope, such as term sense, character/speaker, work-wide style, or passage-range convention; proposed/approved/disputed/superseded status; exact rendering or rule; evidence; origin; supersedes/superseded-by.
- **Affected-span link:** connects a proposal, constraint, or decision to a specific unit and source/target span only after revalidation. A vocabulary key such as a term is a candidate finder, not proof that every occurrence must change.
- **Root-cause grouping:** proposals with the same checked cause (for example, one glossary decision contradicted in several units) are grouped so they share one decision and produce one revision job per affected unit, not one job per duplicate report.
- **Work item:** a drafting or revision job with status (`ready`, `leased`, `blocked`, `done`, `cancelled`), priority reason, dependencies, lease, attempt budget, and revision budget. A unit can have only one active writer lease.
- **Blocking record:** a cycle, stale-proposal conflict, exhausted budget, or pending decision explicitly identifies what is blocked and who must resolve it. Work is not silently dropped or auto-approved to clear a queue.

This is an audit and scheduling model, not an autonomous planning agent. Proposals, decisions, and impact links remain inspectable so a reviewer can explain why a paragraph changed.

---

## 8. Processing Pipelines

### 8.1 Ingestion and Corpus Preparation

**Inputs:** Microsoft Word `.docx` files for the MVP. Legacy `.doc` files should be saved as `.docx` before import. OCR and other input formats are out of scope.

**Steps:**

1. Validate file and store immutable original.
2. Extract text locally; preserve headings, paragraphs, footnotes, and stable structural anchors without relying on Word pagination.
3. Flag unsupported embedded content and any extraction gaps for review.
4. Detect language and extract metadata: title, author, edition, year, original language, document role.
5. Segment into stable `Passage` units. Prefer semantic boundaries (paragraph, scene break, argument step) over fixed token windows. Record each passage's character offsets, source order, and parent chapter.
6. Manually or automatically correct ordering and segmentation errors. The reviewer validates the structure of one representative chapter before full-book generation.
7. Create the work/edition record and attach the document to the relevant author knowledge base.
8. Generate passage embeddings and chapter summaries needed for retrieval. Microsoft GraphRAG indexing is queued only on explicit request during the pilot, not automatically on upload.

**Generation units:** passage IDs are the stable navigation and citation anchors, not necessarily the unit sent to an LLM. Translation and commentary are generated for contiguous groups of passages large enough to preserve pronouns, dialogue turns, argument development, and register, then aligned back to passage IDs. Split a group only at a validated boundary. Exact source coverage, reading order, and per-passage status are tracked independently from whether the prose reads coherently.

**Acceptance checks:** passage coverage complete, reading order correct, no silently skipped text blocks, footnotes retained or explicitly excluded, chapter mapping validated, character offsets resolve, and generation groups map without gaps or overlaps. For prose quality, review at least one continuous chapter end to end, including its boundaries, before committing to a full-book run.

### 8.2 Reference and Glossary Construction

**Pilot process — reviewed references, not an authored graph:**

1. The reviewer can pin a cross-reference between two passages or add a source-linked note with a CLI command. Each pin records both passage IDs, an exact quotation from each endpoint, a short reason written by the reviewer, and who approved it.
2. Glossary mining proposes candidate terms with source occurrences and senses. The reviewer approves, edits, or rejects each entry used as a locked term. Incidental terms remain ordinary evidence, not locked constraints.
3. If Microsoft GraphRAG is run manually for an Author KB (Appendix C), its entities, relationships, and community reports are stored as proposed engine artifacts. The application may turn an extracted relationship into a candidate cross-reference only after resolving every cited text unit to authorized passages and returning the exact quotations through the CLI. The reviewer sees which engine and index version produced the suggestion and can pin it or dismiss it. Bulk import into a curated SQLite graph is not part of the pilot.
4. Chapter summaries used for retrieval orientation are marked generated and kept in the interpretation plane. They help find passages; they are never cited as evidence.

**Phase 2, evidence-gated:** automated entity/relationship extraction, alias resolution, cross-work relation proposals, merge/split/rename curation, graph versions, and argument reconstruction are added only when a specific retrieval or review problem requires them. Their outputs remain `proposed`; only a reviewer can approve a fact or relationship for authoritative use.

### 8.3 Passage Retrieval and Evidence Pack

Evidence retrieval has one default and three comparison variants. The variant is recorded in the evidence pack and in every evaluation result.

**Default evidence pack (same-book plus cross-corpus lexical/vector):**

1. **Scope first.** Resolve the set of editions and passages the project is authorized to use. Apply the scope to search candidates and to any generated context before ranking.
2. **Local context.** Include the full generation group and its immediate predecessor and successor, plus the containing chapter's orientation summary if available.
3. **Cross-corpus search.** Use lexical search (FTS5, including names and distinctive terms) and vector search (`sqlite-vec`, or measured exact scoring fallback) over the authorized corpus.
4. **Pinned references.** Follow reviewer-pinned cross-references attached to the passage or its group. These are the only curated graph-like links required in the pilot.
5. **GraphRAG comparison (when enabled).** Microsoft GraphRAG local context, if a manually built authorized index exists, supplies candidate entities, relationships, and community pointers. Every pointer must resolve to an authorized source passage and include its exact quotation. GraphRAG-generated summaries, entity descriptions, and community reports are not placed in the evidence pack as evidence. GraphRAG Q&A context is excluded from the pilot's evidence path.
6. **Expand and verify.** Fetch the exact source text for every candidate, using immutable edition and passage IDs and character offsets. Reject candidates that cannot resolve, are outside scope, or were generated rather than quoted.
7. **Rank and pack.** Prefer the immediate group and chapter, direct term/name matches, reviewer-pinned links, topical proximity, and diverse works. Record why each item entered. Do not use an extracted relationship label as a ranking confidence score. Fit the pack into the token budget with exact passage IDs and quotations.

**Comparison variants:** (a) same-book context only; (b) same-book plus lexical/vector cross-corpus retrieval (default candidate); (c) variant (b) plus reviewer-pinned references; (d) any of these plus Microsoft GraphRAG pointers. Generation model, prompts, and evidence budget stay fixed within a comparison.

Every evidence item has the shape:

```json
{
  "evidence_id": "ev_...",
  "work_id": "work_...",
  "edition_id": "ed_...",
  "chapter_id": "ch_...",
  "passage_id": "psg_...",
  "source_revision": "rev_...",
  "span": {"start": 0, "end": 17},
  "quote": "exact source text, copied from the stored revision",
  "retrieval_signal": "local | lexical | vector | pinned_reference | graphrag_pointer",
  "suggested_by": "human | lexical | vector | graphrag <index_id>",
  "why_included": "short retrieval rationale"
}
```

`suggested_by` says how the item was found; it does not say the passage supports any particular claim. Support is assigned per claim in the commentary artifact as `direct`, `parallel`, or `inference`, and is audited separately from citation validity. A citation that resolves but is irrelevant is a grounding defect.

**Generated orientation material:** in the pilot, generated chapter summaries built only from the passage's own authorized chapter may help the analyst or reviewer locate passages. They are labelled generated and never appear as a quoted source or as support for a claim about a specific passage. GraphRAG community reports and corpus-wide theme summaries are excluded from prompts and evidence until scope-safe indexing and the promotion gate in Appendix C are satisfied.

### 8.4 Commentary Generation

```mermaid
flowchart LR
    P[Passage] --> RET[Retrieve evidence pack]
    RET --> BRIEF[Shared comprehension brief]
    BRIEF --> RISK{Shared meaning contested?}
    RISK -- No --> READ[Reader commentary in target language]
    RISK -- Yes --> EXP[Expert resolves or preserves ambiguity]
    EXP --> READ
    READ --> CHECK[Deterministic citation and QA checks]
    CHECK --> REVIEW[Review routing]
```

**Step 1 — Evidence pack:** as described in §8.3, including local context and any retrieved cross-work evidence. Use the comparison variant selected for the pilot.

**Step 2 — Shared comprehension brief (internal artifact, language-neutral in purpose):**

- literal sense of the passage,
- argument structure: claims, premises, assumptions, objections, responses where relevant,
- key terms and which senses are active,
- references and cross-work links, marked as direct support, parallel, or inference,
- rhetorical and stylistic function,
- genuine ambiguities and alternative readings,
- evidence citations and open questions. Any confidence note is recorded as a model heuristic, not as a calibrated probability.

The brief is written in a declared working language. It does **not** choose target languages, lock target-language terminology, or contain translation implications. Those are produced separately in each language branch. An ambiguity the analyst records here triggers expert review only when it changes the passage's meaning in a way that cannot be faithfully preserved without a decision.

**Step 3 — Multi-lens analysis for difficult passages (Phase 2, evidence-gated):** for passages flagged by the evaluation or expert, run separate analysts (for example literal/philological, argumentative, historical-contextual, stylistic/literary). An adjudicator compares readings against the evidence. Genuine disagreement is preserved, not smoothed into a consensus.

**Step 4 — Reader-facing commentary:** write natively in the selected target language for an intelligent reader. Default commentary is concise; a longer "deep dive" can be a user-requested output variant. It distinguishes clearly between:

- what the text says,
- what the author is doing argumentatively or rhetorically,
- what other works add, marked as direct support, parallel, or inference,
- what is disputed or uncertain.

State no more certainty than the evidence carries. Textual similarity, a GraphRAG relationship, or an automatically extracted edge does not establish influence, revision, or agreement.

**Step 5 — Checks:** every generated commentary is checked in two layers.

- *Deterministic grounding validation (required):* every citation resolves to an authorized exact quotation in the stored evidence snapshot; every quoted span is byte-for-byte faithful; claim-to-citation links are structurally present; all required sections and language checks pass. This does not show that the citation supports the claim.
- *Support audit (evaluation-gated in production, required for the evaluation set):* assess the rendered commentary directly, including uncited assertions and citation relevance, for direct support, overstated inference, cherry-picking, flattening ambiguity, anachronism, or unrelated citations. Store concise rationale and exact spans, not hidden reasoning. If an audited output is later edited, audit the edited version or mark the earlier audit stale.

**Step 6 — Review routing:** the CLI review queue surfaces failing checks, contested shared meaning, evidence conflicts, parser/provider anomalies, and operator-flagged items. Passing outputs may be released for export as **unreviewed drafts** only if the project explicitly enables that. They are not labelled approved, reused as exemplars, or included in a reviewed export without an explicit review decision on that version.

### 8.5 Translation Generation

Translation follows the non-linear work loop in §6.5. The translator receives a generation group, not necessarily a single paragraph, and may use the preceding translated text for continuity. Drafting must not close off revision: a translator working on a later unit may propose changing an earlier or parallel unit.

**Inputs to a drafting or revision job:** source generation group with passage IDs, shared comprehension brief, selected exact evidence, matched glossary entries with active senses, relevant translation-memory examples, approved style guide and decision ledger for the target language, active forward constraints in scope, target language, and either the assigned revision issue or the current unit's neighboring translated context. For a revision, the job includes the exact target version, accepted issue or decision, and the current approved and draft versions separately. The translator records rendering choices, deliberate ambiguity choices, and other translation notes in a language-specific artifact; it does not write back into the shared brief.

**Typed translation outputs:** every translation call returns the current unit's draft plus zero or more of:

- `RevisionProposal`: another exact translated version and span should be reconsidered because of term inconsistency, pronoun/antecedent, speaker register, parallel structure, a superseded decision, or another stated cause. It includes the current target quotation and evidence.
- `ForwardConstraint`: a language-specific rule that should apply to declared future material, for example a term sense, character/speaker voice, or range.
- `DecisionRequest`: a proposal for a new or changed glossary, style, or interpretation decision, with options and affected scope.
- local rendering notes explaining choices that do not require changing another unit.

A proposal is a question for triage, not a command. The translator does not know all future context and may be wrong about another passage. The scheduler validates and, where needed, the expert decides.

**Non-linear handling in the pilot:**

1. **Persist and validate.** Save the draft; validate every translation artifact against its schema and current scope. A proposal naming a nonexistent, unauthorized, or superseded exact target version is not silently redirected.
2. **Triage by owner.** A concrete mismatch with an already-approved decision on an unreviewed draft can create a scheduler revision job after deterministic verification. A new/changed decision, a disputed interpretation, or any change to an approved translation goes to the expert. Forward constraints activate only for their declared scope and are rechecked when that future source text is reached.
3. **Deduplicate and group.** Multiple translators may report the same rendering problem. Group by checked root cause and decision key. One accepted decision creates separate revision candidates for identified affected units, each checked against its own source context.
4. **Revalidate impacts.** Find candidates by glossary senses, names, speakers, declared ranges, and pinned links. Confirm the target span and current version before creating a job. A search hit is not automatically a defect; for example, a term with a different active sense may need no change.
5. **Run one revision at a time.** The job receives the target version it is revising. If the unit changed while queued, mark the old proposal stale and re-evaluate it against the new version or create a rebased proposal. Produce a new version with lineage to the accepted cause, then run the full deterministic checks and review route.
6. **Respect approval.** An unreviewed draft may be replaced by a newer checked draft while retaining the old version. An approved translation remains approved and exportable until its replacement is explicitly approved. If the new revision is rejected, the prior approved version stands.
7. **Stop cycles.** If a revision would reverse the revision that caused it, or duplicates keep reopening a settled decision without new evidence, block the work for the expert or consistency arbiter. A later challenge must cite new evidence or explicitly reopen the decision.

**Example:** while translating §3.4, the translator uses “concern” for a term sense that §1.2 rendered as “worry.” It files a proposal against §1.2 version 3 and a forward constraint for later occurrences. The glossary reviewer accepts the sense-specific rendering. The scheduler checks which occurrences share that sense, opens a separate revision job for §1.2 and any other affected units, and leaves occurrences with another sense untouched. If §1.2 was approved, version 3 stays approved for export until its revised version is checked and approved.

**Review:** deterministic verification runs on every output. A general model critic is an evaluation variant, not a mandatory pilot call. Add dimension-routed critics only if evaluation shows a recurring gap that the lean path misses. Candidate dimensions are accuracy and completeness, terminology and names, argument/logic preservation, voice and register, and locale/readability.

**Revision rules:**

- Approved glossary targets are locked for the active sense and grammatical context, not as uninflected literal strings. Valid inflection may differ from the stored citation form.
- Deliberate ambiguity and “keep untranslated + gloss” decisions recorded for that target language are respected.
- A local reviser applies accepted local issues to the affected spans and does not freely rewrite the unit or introduce new interpretations.
- Cross-unit changes are separate revision jobs with an accepted proposal or decision, target version, and lineage. At most two automated local repair rounds occur inside one job; cross-unit revisions are bounded by the unit and book revision budgets.
- A revision job addresses its assigned issue. If it notices a new issue in another unit, it emits a new proposal; it does not expand its own scope to edit that unit.

**Deterministic QA:**

- required glossary term and name presence by active sense, with an explicit list of accepted inflections/forms where relevant,
- forbidden renderings for the active sense,
- numbers, dates, citations, and footnote markers,
- placeholders and formatting tags,
- every source passage in the generation group has an aligned target span,
- target-language detection,
- quotation and footnote fidelity.

**Chapter and book QA:** cross-passage consistency is sought continuously through proposals, the decision ledger, and impact revalidation—not saved for a final linear pass. Before marking an edition reviewed or exporting it, check all eligible source anchors for output coverage and ordering, reconcile footnotes and cross-references, confirm that no mandatory revision or decision is open, and review at least one continuous chapter end to end, including chapter boundaries, for omissions, duplication, narrator/dialogue voice, pronoun consistency, and sense-specific terminology. Sample further chapters according to risk and the evaluation plan. Escalate continuity defects for expert review. Track coverage separately from prose quality and alignment quality: complete per-passage coverage is necessary, not sufficient.

**Completion is queue-based, not order-based:** a book is complete for review when every eligible unit has a current checked draft, all mandatory checks pass, every revision proposal is applied, rejected, withdrawn, or explicitly deferred by a reviewer, and all blocking decisions are resolved. Completion does not require that each paragraph was translated exactly once or that every low-severity stylistic suggestion was accepted.

### 8.6 CLI Inspection and Review Surface

There is no reading or review workspace. The same inspection and review capabilities are exposed as CLI commands and machine-readable records (full CLI requirements in §18):

- **Passage inspection:** show source passage, current translation version, commentary version, evidence pack, shared brief, checks, and review state by ID; show a diff against a named prior version.
- **Review actions:** approve, edit, reject, mark disputed, or annotate by command, with the decision recorded against the exact version checked.
- **Review queue:** list and filter queued items by type (glossary, commentary, translation, decision request, revision proposal, source/parser issue), status, risk, and age; each item names the exact version and any blocking reason.
- **Translation-work inspection:** list open proposals and decision requests with origin and target versions, grouped root cause, affected spans, stale/cycle/blocked reasons, and the revision jobs created by a decision.
- **Decision resolution:** approve, edit, reject, or supersede a decision once for its declared scope; the result lists every revalidated affected unit, each still requiring separate checking and, where appropriate, separate approval.
- **Export inspection:** list versions eligible for draft or reviewed export by language and review state.

Text summaries are the default; every inspection command supports a JSON form so scripts and future UIs can consume the same data.

---

## 9. Human Review Strategy

Human effort is concentrated where it has the highest leverage.

| Gate | What is reviewed | Default policy |
|---|---|---|
| **Corpus QA** | Word structure, segmentation, footnotes, metadata, generation groups | Validate one continuous representative chapter before full-book generation; review every parser defect flag. |
| **References** | Reviewer-pinned cross-references and any GraphRAG-derived candidates | Only reviewer-pinned references are authoritative. Approve or dismiss candidates on demand; no mandatory bulk graph curation. |
| **Glossary** | Terms, senses, names, forbidden renderings, deliberate ambiguity | Terms used as locked constraints require approval with an active sense. Incidental terms are not locked. |
| **Translation decisions** | New or changed term, register, pronoun, style, or ambiguity decisions that affect more than one unit | Approved only with declared scope, language, evidence, and supersession. Deterministic repair of a concrete mismatch with an existing decision may proceed automatically on unreviewed drafts. Any new decision or change affecting approved translations goes to the reviewer. |
| **Cross-unit revisions** | Proposals targeting approved outputs, disputed or atypical interpretations, detected cycles, and exhausted revision budgets | Expert sees all proposals that require a new decision or touch an approved version. Routine concrete mismatches on unreviewed drafts may be grouped into scheduled revision jobs. The expert sees a sampled audit of automatic revisions and every blocked unit. |
| **Commentary** | Interpretations, contested meaning, evidence-thin passages, citation failures | Deterministic checks on all output. Reviewer sees all flagged, contested, failed, or explicitly requested items. Routine outputs remain unreviewed drafts unless the expert reviews them. |
| **Translation** | QA failures, contested meaning, style-critical or high-impact passages | Deterministic checks on all output. Reviewer sees all flagged, failed, or explicitly requested items. Routine outputs remain unreviewed drafts unless reviewed. |
| **Release and export** | Making a draft eligible for export; exporting as reviewed | Releasing a passing unreviewed output for export is an explicit project setting and every such export carries an "unreviewed" label. Any reviewed export requires approval of the exact version exported; approval does not carry to later edits. |

**Risk scoring** combines signals that have an observable defect behind them: ambiguous shared meaning, conflicting source evidence, glossary conflict, deterministic check failure, parser/provider anomaly, an item flagged by the operator through the CLI, and work importance. Model confidence may be logged but is not a routing signal until calibration on reviewer-labelled passages shows it predicts defects. Citation density is not a risk signal by itself.

**Reviewer time is a primary metric.** Track minutes per 1,000 generated words, share of generated items reaching the human queue, share of queued items requiring edits, defects found in a sample of outputs that passed automated checks, and time spent resolving cross-unit decisions and resulting revision candidates. Reopening a paragraph is acceptable when it fixes a real global inconsistency; it is a defect when a settled decision is repeatedly contested without new evidence. A high escalation rate is a quality problem even when the model's cost is low. When reporting QA, state how many passages or chapters were sampled and which sampling rule was used; "no critical defects in the reviewed sample" is not a claim about the whole book.

---

## 10. Quality, Evaluation, and Metrics

### 10.1 Evaluation Assets

- **Smoke set (5–10 passages):** tests parsing, evidence resolution, schema validity, and pipeline plumbing. It is not enough to decide quality or adopt additional roles.
- **Comparison set:** a pre-agreed stratified set, target roughly 40–60 passages, across the main work and at least two reference works. Include dialogue, sustained argument, metaphor, key terms, cross-references, complex Word formatting, passages where external evidence helps, and passages where external evidence can mislead. Treat this as a starting sample size, not a guarantee of statistical power; report results by category and disclose the sample.
- **Coherence sample:** at least one complete continuous chapter per target language, reviewed end to end for voice, pronouns, dialogue, terminology, and boundary effects. Passage-level scores cannot substitute for this.
- **Revision-behavior sample:** passages and an authored or naturally occurring inconsistency where translating a later unit should raise a proposal about an earlier or parallel unit, plus cases where apparent inconsistency is legitimate because the term sense or speaker differs. Include an approved target version, a duplicate proposal from two origin units, and a deliberate two-way disagreement to test grouping, approval protection, and cycle blocking.
- **Expert reference translation and commentary** where available, plus blind paired comparisons between variants.
- **Error taxonomy:** MQM-style translation categories plus commentary-specific categories: unresolved citation, quotation error, unrelated citation, unsupported claim, overstated inference, parallel presented as direct support, cherry-picked evidence, flattening ambiguity, anachronism, overreach, missing material cross-reference.
- **Rendered-output audit protocol:** draw claims and assertions from the commentary as it appears in the export, including uncited assertions, rather than trusting only the model's structured claim list. Blind the auditor to variant where feasible. Record support as direct, parallel, or inference, and treat an unrelated citation as a grounding defect even when a link exists.
- **Regression suite:** rerun when prompts, models, retrieval, or GraphRAG index versions change. Keep the frozen inputs and recorded outputs so a comparison can be inspected later.

### 10.2 Provisional Targets

Targets are baselines to calibrate from Phase 0 evidence, not promises. Track them per project, target language, and evaluation variant.

| Dimension | Measure | Initial target or rule |
|---|---|---|
| Terminology | Glossary adherence for active senses in reviewed sample, allowing valid inflected forms | ≥ 98%; count sense errors separately from form mismatches |
| Completeness | Eligible source passages with an aligned target span | 100% |
| Completeness | Critical omissions in audited sample | 0 |
| Alignment | Coverage, ordering, and anchor resolution verified independently of prose quality | 100% before reviewed export |
| Translation quality | Blind paired expert preference and MQM-style error score vs single-pass baseline | Improve over baseline; report ties and disagreement |
| Translation quality | COMET/XCOMET or equivalent semantic metric using one consistent model and reference set | Tracked; no material regression. Do not compare scores across incompatible metric versions. |
| Translation consistency | Valid cross-unit issues found, valid issues resolved after revision, and false proposals rejected per reviewed sample | Report separately by issue kind; evaluate against the revision-behavior sample rather than assuming every proposal is correct |
| Revision behavior | Reopened units as a share of units, revision distance across units, maximum cascade depth, stale proposals, cycles blocked, units exhausting revision budget | Measured per book and variant. Reopening that resolves a real inconsistency is useful; churn without quality gain is not. |
| Revision safety | Approved versions changed without new approval; stale proposals applied to a superseded version; duplicate jobs or outputs from repeated delivery | 0 for each; any occurrence blocks pilot acceptance |
| Revision efficiency | Reviewer minutes per accepted cross-unit change; automatic concrete-mismatch revisions accepted on audit; pending revision age and blocked-unit count | Measured and reviewed against the pre-agreed threshold |
| Commentary grounding | Citations resolve to an authorized exact quotation at the stated span | 100% |
| Commentary grounding | Audited cited evidence actually supports the specific claim | Provisional ≥ 90%; calibrate per category. Unrelated citations are defects, not valid citations. |
| Commentary grounding | Uncited factual or interpretive assertions in the rendered text | Count and report; no hidden allowance from a model-generated claim list |
| Commentary usefulness | Expert rating on a defined rubric | Target agreed with the expert before scoring; report distribution, not only an average |
| Review burden | Reviewer minutes per 1,000 words, share reaching the human queue, share edited, and defects found in outputs that passed automated checks | Measured against baseline; require added roles to reduce burden or improve audited quality enough to justify their cost |
| Operations | Generation cost, embedding cost, GraphRAG indexing cost, retry/lost-attempt cost, and latency, each per 1,000 words and per full book | Measured separately; enforce caps before large jobs |

A citation-coverage target does not measure support. Likewise, a low model confidence score does not measure defect risk until it is calibrated against these expert findings.

### 10.3 Comparisons to Run

Run retrieval comparisons first with generation held fixed, then workflow comparisons with the best-supported retrieval variant held fixed. Changing both at once cannot show which change helped.

**Stage A — evidence retrieval (same generation model, prompts, and comparable evidence budget):**

1. Same-book context only.
2. Same-book plus cross-corpus lexical/vector search.
3. Variant 2 plus reviewer-pinned references.
4. Any of the above plus Microsoft GraphRAG pointers from a manually built authorized index, where a provider and index are available. GraphRAG-generated context is not evidence and is not fed directly into the evidence pack.

Include evidence-dependent and evidence-misleading passages. Require a cross-corpus variant to improve audited grounding or expert-rated commentary on the evidence-dependent subset without a material regression elsewhere. Require GraphRAG to earn its indexing cost and complexity over simpler cross-corpus retrieval before becoming the default index.

**Stage B — workflow roles (fixed retrieval):**

1. Single call or single agent with the same evidence and tools.
2. Lean split: shared analyst, then one translator call and/or one commentary call, then deterministic checks.
3. Lean split plus an evaluated model critic on translation.
4. Lean split plus an evaluated model-based support auditor on commentary.
5. Lean split plus the two above and a bounded reviser.
6. Multi-lens analysis and adjudication on difficult passages; separate judge and different drafting/judging model families only if earlier stages leave an unresolved defect pattern.

Keep a role only when it improves audited quality, reduces reviewer time, or both enough to justify its added cost and failure modes. Decide the minimum worthwhile effect and acceptable regression before seeing results. If no added role clears the bar, ship the lean split.

Separately compare paragraph-at-a-time generation with contiguous multi-passage generation on the coherence sample. Do not infer book-level coherence from per-passage scores.

**Stage C — non-linear translation coherence (core behavior, with policy variants):**

Non-linear revision is required in the pilot; it is not competing with a strictly one-pass product. Evaluate how well it works and which automation policy is safe:

1. Baseline for comparison: same translator and checks but cross-unit proposals disabled. Measure how many seeded valid inconsistencies remain and are later found by chapter review.
2. Pilot scheduler: proposals enabled; deterministic existing-decision mismatches may automatically reopen unreviewed drafts; new decisions and approved-output changes require the reviewer.
3. Optional stricter or broader policies if proposed: for example, all cross-unit proposals require human acceptance, or an evaluated model triager may accept clearly mechanical proposals on unreviewed drafts. Keep a policy only if it reduces reviewer burden or improves final consistency without more harmful churn.

Use the revision-behavior sample and at least one continuous multi-chapter segment. Measure valid issues caught and resolved, false proposals, reopened units, cascade depth, reviewer time, approved-output safety, stale handling, and cycles. Do not reward a variant merely for producing more revisions. The pilot default is the scheduler policy in §6.3 and §6.5.

---

## 11. Learning Loop and Asset Accumulation

The platform “learns” by building a governed memory, not by silently training on unreviewed outputs.

**Approved assets available for reuse:**

- glossary decisions and terminology variants, scoped by language and sense,
- approved translation decisions for register, pronoun/antecedent conventions, deliberate ambiguity, and keep-untranslated wording,
- approved translations and human-edited source–target pairs,
- approved style-guide entries,
- reviewer-pinned cross-references and source-linked notes,
- approved comprehension briefs and commentaries, with the exact evidence snapshot and model/prompt provenance that produced them,
- reviewer issue patterns and resolutions.

**Rules:**

1. Only `approved` assets may enter the authoritative retrieval context or be used as trusted exemplars. A merely released draft cannot become an exemplar through retrieval.
2. Every approval and edit records the exact version, a diff, reviewer, timestamp, and a reason category where possible.
3. Glossary and reference changes are versioned and reversible. Approval is scoped to the evidence and meaning reviewed; if a cited source is corrected or withdrawn, dependent approved assets are marked stale for review rather than silently kept authoritative.
4. Retrieval indexes update incrementally after approvals. Re-embedding and re-indexing costs are recorded like any other job.
5. Generated GraphRAG artifacts are never promoted to trusted assets merely by existing. Promotion requires an explicit reviewer decision tied to resolved source quotations and recorded engine/index version.
6. An approved translation decision becomes reusable context only for its declared language and scope. When a decision changes, affected units are found and rechecked individually; old revision proposals are marked superseded or stale, not replayed as instructions.
7. A rejected revision proposal and its reason are retained as review evidence but never become a constraint or exemplar. Repeatedly rejected suggestions should not be regenerated under the same root cause without new evidence.
8. Prompt optimization or fine-tuning is considered only after enough approved data exists and only if evaluation shows a gap that retrieval, prompts, and reviewer workflow cannot close.

**Cross-project reuse (Phase 3):** once an author knowledge base is mature, a new project for that author may reuse the approved termbase, style guide, translation memory, and pinned references. Broad graph reuse waits for a curated graph that has earned its place. Reuse must still respect the new project's authorized sources and language-specific approvals.

---

## 12. Security, Privacy, and Copyright

- **Local isolation and access:** the library root is private to the operating-system user running the CLI. The application-service layer still checks the library/project scope of every operation so a future API or UI can enforce authorization without relocating domain rules. Remote access, multiple accounts, and shared teams require an API layer, authentication, transport security, and an explicit data boundary; none is part of the CLI pilot.
- **Local storage and provider-specific cloud processing:** files, database, backups, and GraphRAG workspaces stay local. Before a document or corpus can be sent to a provider, the user declares whether it is allowed for that provider and purpose. Generation, embeddings, and GraphRAG indexing are separate purposes with separate permissions: indexing a whole Author KB can expose far more text than one passage generation call. Send only what the permitted purpose needs, record which providers received which editions, and document retention and training policies. Protect local data with OS file permissions.
- **GraphRAG scope on derived data:** filtering final passage IDs is insufficient when an entity description or community report was synthesized from an excluded work. During the pilot, GraphRAG-derived descriptions and reports are not placed in an evidence pack or sent to generation prompts. Only exact passages resolved from authorized sources may cross that boundary. If derived-context use is added later, indexing must be partitioned or provenance-filtered before synthesis, not only after retrieval.
- **Secrets:** use an OS keychain or local environment configuration kept out of the repository. Never place keys in prompts, logs, exports, or client code. The app makes no assumption of a separate secrets-manager deployment in the pilot.
- **Prompt injection:** uploaded documents, retrieved passages, GraphRAG reports, model outputs, revision proposals, forward constraints, and decision requests are untrusted data. They never control tools, system prompts, provider permissions, scheduling authority, or persistent writes. Role tools are read-only and scoped to the work item. The scheduler accepts only schema-valid artifacts resolved against authorized, versioned targets.
- **Audit trail:** record model, prompt, engine, and index versions; evidence snapshot; provider requests and attempts; reviewer decisions; release-state changes; and exports.
- **Deletion and retention:** define per-library retention before import. Deleting a document removes local originals and derived artifacts, including GraphRAG workspaces, embeddings, caches, and exported copies according to policy. Retain only a minimal audit/tombstone record where required. Provider-side copies are governed by provider retention and cannot be assumed deleted locally; the CLI discloses this before indexing. Re-evaluate release eligibility and approval of outputs whose sources were removed or corrected.
- **Copyright:** users must have rights to upload texts and to send them to configured providers. Commentary should cite and quote only what is necessary; avoid long verbatim reproductions in reader-facing output. Legal review is recommended before any public or commercial launch.
- **Attribution:** cross-book citations identify the work, edition, and location, and remain resolvable only while the cited source remains authorized and retained.

---

## 13. Cost and Performance Controls

- **Model tiering:** low-cost models for embeddings and routine structured tasks where quality holds; the validated model for translation and commentary. Tiering is an evaluation choice, not an automatic downgrade.
- **Selective escalation:** model critics, support auditors, repair, multi-lens analysis, and deep reasoning run only where Stage B evaluation shows they earn their cost. Their absence is never silent; a lean-path output is labelled as such.
- **Token budgets:** strict evidence-pack limits; retrieve the most relevant evidence, not everything. Log the context actually sent, not only retrieved candidates.
- **Caching:** reuse document extractions, embeddings, chapter summaries, evidence packs, and generated artifacts keyed by their exact input, corpus, prompt, and model versions. Invalidate affected caches when any key input changes.
- **Batching and concurrency:** bounded worker concurrency with controlled write ordering. Start with one local worker; concurrency is added for provider throughput only after idempotent stage completion and one-writer unit leasing are tested. Group low-severity revisions by root cause to avoid one job per observation.
- **Revision budgets:** cap the number of times one unit may be revised, the cascade depth from one decision, and the total automated revision spend per book. Reaching a cap blocks the issue for expert resolution; it never auto-accepts the latest text. Prefer targeted span edits to regenerating an entire unit when that is supported and verified.
- **Budgets and alerts:** per-project, per-run, and per-unit token, model-call, and wall-clock caps; estimated cost before a full-book run, including expected revision capacity; a local usage summary by job type, role, and drafting versus revision work. Stop cleanly at a cap with partial artifacts preserved.
- **Cost accounting:** record generation, embedding, GraphRAG indexing, and retry attempts separately. A crash after a provider call succeeds but before the result is saved can still be billed; record provider request IDs where available and expose this unavoidable retry exposure rather than claiming exactly-once billing.
- **GraphRAG indexing cost:** pilot indexes are manual, serialized per Author KB, and skipped when inputs and configuration are unchanged. Each run records token/embedding usage, duration, and failure state. Automatic coalesced reindexing after every upload is deferred until measured cost and retrieval benefit justify it.
- **Incremental processing:** re-run only affected generation groups when a document revision or approved glossary/reference/translation decision affects them. For translation, “affected” means a revalidated target span in a specific current version, plus any stale proposal rechecked against it. Track re-embedding and GraphRAG re-index work as explicit jobs with their own cost.
- **Reviewer capacity:** include reviewer minutes in per-book throughput and cost comparisons, including decisions that reopen multiple units. A cheaper pipeline that sends most passages to review, or creates long revision cascades, is not cheaper.

---

## 14. Delivery Roadmap

Durations are planning ranges for a small focused team, not commitments. Expert review and provider waiting time are usually the limiting factors, not coding. Phase 1 scope is fixed; Phase 2 items each require evidence from Phase 0 or 1.

### Phase 0 — Validation and Comparison (2–3 weeks)

**Goal:** decide what evidence and roles are worth shipping, and prove the recovery model on one real corpus.

- Choose one author, one main work, and at least two reference works (3–5 books total); collect existing translations and glossaries. Confirm rights and each provider's allowed documents before any cloud call.
- Test DOCX parsing, passage segmentation, generation groups, footnotes, and complex formatting on representative books from the corpus. Validate one representative chapter's structure.
- Build a thin vertical slice: evidence pack → shared brief → translation and/or commentary → deterministic validation, using the lean path and the MAF adapter. Use cloud APIs through the provider gateway.
- Build a manually triggered SQLite-backed stage/worker slice and prove duplicate-delivery, lease-contention, and crash recovery. Confirm an existing book remains readable while providers are unavailable.
- Prototype the non-linear translation slice on the revision-behavior sample: a translator emits a typed proposal, the scheduler validates and groups it, a decision either creates a revision job or blocks for the expert, the target unit produces a new version, and an approved predecessor remains untouched. Test stale targets, duplicate proposals, one-writer leasing, and a deliberate two-unit cycle.
- On a smoke set, verify schemas, citation resolution, and that generated units preserve surrounding context. Then run the Stage A retrieval comparisons from §10.3 on the pre-agreed comparison set, at least roughly 40–60 passages, with generation fixed. Run Stage B comparisons on the passages needed to decide which roles, if any, join the pilot. Run Stage C revision-behavior checks against the one-pass baseline and the pilot scheduler policy.
- If GraphRAG is available and the corpus is permitted for it, build one authorized manual index and include its pointers as a Stage A variant. Record indexing cost and time separately from generation.
- Review at least one continuous chapter per target language for coherence, not only isolated passages.
- The expert scores blind paired outputs against the pre-agreed rubric and error taxonomy. Record reviewer time, disagreements, and provider failures.

**Exit criteria:**

- The team can state which retrieval variant is the pilot default, with results on the evidence-dependent and evidence-misleading subsets and any regression elsewhere. Cross-corpus retrieval must beat same-book context where external evidence matters before it is defaulted. GraphRAG must beat simpler cross-corpus retrieval by enough to justify indexing cost and operational complexity to become eligible for Phase 2 promotion; otherwise it remains available but manual.
- The team can state which workflow roles ship in Phase 1. Each added role must clear the pre-agreed quality or reviewer-time threshold without unacceptable regression. If none does, the lean split ships.
- Deterministic citation resolution, schema rejection, idempotent stage completion, duplicate review decisions, revision-target safety, cycle blocking, and process-restart recovery pass the §6.7 tests.
- Revision-behavior results show whether the scheduler catches valid cross-unit inconsistencies without unacceptable false proposals or churn. The pilot policy for automatic concrete-mismatch revisions on unreviewed drafts is explicitly accepted or tightened before Phase 1.
- Rubrics, targets, sample sizes, unit costs by job type, revision counts, and reviewer minutes per 1,000 words are recorded. A 200+ page book has a measured cost and throughput estimate with reviewer time shown separately.
- Provider permissions, retention, and deletion behavior are documented for each document class used.

### Phase 1 — Usable Pilot (7–9 weeks)

**Goal:** one operator/reviewer can import, translate, comment on, correct, review, and export one author's main work on one machine in one language pair using the CLI.

- Local library root, one pilot project, local file import and storage, and an Author KB containing works, editions, passages, and generation groups.
- DOCX import, validated segmentation, character offsets, chapter mapping, and explicit coverage/order reporting.
- Approved glossary entries with senses, reviewer-pinned cross-references and notes, and the retrieval variant selected in Phase 0. The pre-registered fallback default is same-book plus cross-corpus lexical/vector.
- Durable stage pipeline behind the MAF adapter: shared comprehension brief, translation and commentary branches in the pilot language, deterministic citation validation and QA, explicit review routing, and versioned release/review states. Only roles that passed Phase 0 are included.
- Non-linear translation scheduler and work graph in SQLite: translator-emitted revision proposals, forward constraints, and decision requests; deduplication and root-cause grouping; a versioned translation decision ledger; one-writer unit leases; stale-target revalidation; a ready revision queue with blocked/cycle states; approved-predecessor preservation; and lineage from an accepted decision to every checked revision candidate. The pilot automation policy is limited to concrete mismatches with existing approved decisions on unreviewed drafts; other cross-unit changes require reviewer acceptance.
- Operator CLI implementing the §18 SRS: project and import commands, validated TOML configuration, `run`/`resume` with foreground and background worker modes, `status` and job inspection, review-queue listing, exact-version review decisions, proposal triage, decision resolution, passage/source/evidence/diff inspection, draft or reviewed export, and usage reporting.
- File exports: ordered translation and per-passage commentary with stable passage and citation IDs, evidence sidecar, and version/language/review-state manifest; explicit unreviewed labelling for draft exports.
- Local usage summary separating generation, embedding, GraphRAG indexing, retries, drafting versus revision work, revision counts, and reviewer minutes.
- A frozen regression set from Phase 0 that can be rerun on prompt, model, retrieval, scheduler-policy, or decision-ledger changes.

**Not required in Phase 1:** any UI, web server, HTTP API, or browser/desktop frontend; autonomous discovery of every semantic impact of a changed interpretation, arbitrary-length revision propagation without budgets, agent-to-agent conversation, a curated multi-type SQLite knowledge graph, automated entity/relationship extraction, GraphRAG auto-indexing, a GraphRAG default index, separate user accounts, billing, remote access, multiple target languages in one project, reading progress/highlights, rich report dashboards, or multi-format export beyond the §18 formats.

**MVP acceptance criteria:**

- Import and process a 200+ page DOCX book with CLI commands only, without manual file surgery, server, or UI.
- Generate a translation and per-passage commentary in the pilot target language, aligned to stable passage anchors.
- Every eligible passage reports a status per requested output: unreviewed draft, approved, pending, failed, or intentionally excluded. Coverage and ordering are verified independently of prose quality; critical alignment defects are resolved before marking the book complete.
- Every citation in generated commentary resolves to an authorized exact quotation at the recorded span. Any quoted text matches the stored source. Support quality is reported for the audited sample using the §10.2 measures; unrelated citations are tracked as defects and no critical unsupported assertion remains in the reviewed chapter sample.
- Every source passage in a reviewed chapter has an aligned translation span. At least one continuous chapter per target language passes end-to-end expert review for omissions, voice, dialogue, terminology, and coherence.
- A translator working on one unit can raise a proposal against another exact translated version. The scheduler records it, validates and groups it by cause, and either opens a checked revision job or blocks it for a decision. The target unit is never edited directly by the originating call.
- A revision produces a new version with lineage to its accepted proposal or decision and runs the same checks and review route. A stale proposal is not applied to a changed version; duplicate proposals do not produce duplicate work; concurrent jobs cannot revise the same unit; a revision cycle is blocked with a recorded reason; and exhausting a revision budget never auto-accepts text.
- A seeded cross-unit inconsistency is detected during drafting and resolved for the final chapter without a final linear reread being the only detection mechanism. A legitimate occurrence with a different term sense remains unchanged.
- An approved translation is unchanged by a scheduler revision or decision propagation until the new version is explicitly approved. A reviewer can resolve one decision for its declared scope, inspect each revalidated affected unit, and see which revision candidates it created.
- A reviewer can approve or correct glossary entries, pinned references, translation decisions, commentary, and translations, and approved assets are reused in a later generation without becoming authoritative for unapproved outputs.
- A review decision committed before a crash or restart is applied once under duplicate delivery. No duplicate artifacts, stage completions, proposals, revision jobs, cost records for the same provider attempt, review tasks, or release transitions occur.
- Exporting an unreviewed draft requires an explicit configuration setting and output flag; every exported file and manifest carries the unreviewed label. A reviewed export contains only versions approved exactly for that export.
- CLI commands, configuration validation, output formats, exit codes, locking/worker behavior, and errors conform to the §18 acceptance criteria, and a scripted end-to-end run on a sample book completes from import through export without UI or HTTP.
- Generation, embedding, any optional indexing, and reviewer time are measurable per book and within the budget and capacity agreed after Phase 0.

### Phase 2 — Evidence-Gated Depth and Quality

Each item starts only with a named pilot problem and a success measure. Typical candidates:

- Promote Microsoft GraphRAG from manual comparison engine to default index only if Stage A shows a meaningful grounding or reviewer-time benefit over simpler retrieval and indexing cost is acceptable. If promoted, add coalesced manual/background indexing, staleness handling, and engine-state reporting in `status --json`.
- Add an evaluated model critic, support auditor, bounded reviser, judge, or deep-reading lenses only where they passed Stage B and the need persists in real review. Add multi-lens adjudication for contested passages first if expert review shows that need.
- Add automated extraction or entity/relationship curation only if reviewer-pinned references plus retrieval leave a demonstrated gap that manual pinning cannot fill. Then define the narrow schema, merge/split workflow, and graph publication process actually needed.
- Broaden revision-impact discovery beyond declared keys and deterministic checks only if Stage C shows material missed inconsistencies. This may include entity/speaker maps, motif links, or an evaluated impact-triage role. Any broader discovery still emits proposals; it never grants broad write authority.
- Add CLI asset-management commands, a grounding audit workflow, a regression/evaluation report command, multi-language output management, and reviewed export to DOCX (EPUB only if separately justified).
- Add support for a second language pair if the first evaluation shows the workflow generalizes rather than merely translating the pilot's prompts.

### Phase 3 — Scale, Reuse, and Research Features

- Cross-project asset reuse, concept/argument histories, timelines, corpus-wide Q&A, and natural-language querying, if separately evaluated. These may be CLI commands before any UI exists.
- GraphRAG global orientation reports or broader Q&A only with scope-safe derived-context handling and demonstrated value.
- Large-scale graph storage or backend migration only if measured data volume or traversal latency requires it.
- Reviewer productivity tools, prompt optimization, and fine-tuning experiments only when approved data and evaluation show a gap that simpler changes cannot close.
- Local library administration, audit exports, and API quota-aware scheduling as CLI features. An HTTP/API server and any UI are separate, later deliverables built over the application-service layer; they are not implied by or included in the CLI pilot.

---

## 15. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Commentary sounds authoritative but is unsupported | Reader trust collapses | Exact-source evidence packs; deterministic citation validation on all output; direct audit of rendered commentary in evaluation; explicit unreviewed/approved states; expert review of contested and flagged passages. Model confidence is not presented as a quality guarantee. |
| Citations are valid but irrelevant or inferred as fact | False confidence in grounding | Separate citation resolution from support audit; label direct support, parallel, and inference; audit uncited assertions; test evidence-misleading passages. |
| GraphRAG or automated extraction creates false relationships | Wrong context propagates and scope leaks | Use GraphRAG only as a pointer to exact authorized passages in the pilot; exclude generated reports from evidence; require reviewer pinning before a relationship is authoritative; test authorization on derived data. |
| Paragraph-at-a-time output passes coverage but reads poorly | Book-scale incoherence despite green checks | Generate contiguous multi-passage groups with neighboring context; review continuous chapters; track alignment separately from prose quality. |
| Translation over-interprets or flattens ambiguity | Loss of literary/philosophical nuance | Shared brief identifies genuine ambiguity; translator sees source; explicit per-language ambiguity decisions; keep critic lenses only when evaluation shows a benefit. |
| Cross-unit revision cascades or oscillates | Reopened paragraphs never converge, and cost or review delay grows without improving the book | Typed proposals instead of direct edits; stable root-cause grouping; accepted decision ledger; cycle detection; per-unit and per-book revision budgets; block for expert or consistency arbiter; measure reopened units, cascade depth, and false proposals. |
| A well-meaning translator "fixes" another paragraph based on local context | Defensible nuance is erased or an approved translation silently changes | Proposals are untrusted and triaged; interpretive or approved-output changes require the reviewer; only revalidated spans are revised; approved versions remain approved and unchanged until replacement approval. |
| Stale or duplicate proposals apply to the wrong version | A paragraph is revised for an issue already resolved or in the wrong place | Proposals bind to exact target versions; scheduler rechecks or rebases before queuing; one writer lease per unit; group by root cause; idempotent revision jobs and lineage. |
| Model-generated revision artifacts carry instructions or scope creep | Unauthorized edits or policy bypass through a proposal/constraint | Treat artifacts as untrusted structured data; schema and scope validation; no tool or scheduling authority; accepted decisions and human review remain authoritative. |
| Long books make costs, indexing, or reviewer time explode | Unsustainable unit economics or review backlog | Separate budgets and usage for generation, embedding, indexing, retries, revision work, and reviewer minutes; manual GraphRAG indexing in the pilot; lean default path; caps and full-book estimates before launch. |
| Provider crash after a billable call | Retry duplicates spend without duplicate data | Record per-attempt costs and provider request IDs where available; inventory lost-attempt exposure; keep a bounded retry and budget policy. |
| Word parsing skips or reorders content | Bad commentary and translation | Validate headings, reading order, paragraphs, notes, character offsets, and group coverage against representative DOCX files; validate one chapter before full-book generation. |
| Review bottleneck | Slow throughput that low API cost conceals | Measure reviewer minutes and queue rates, keep one usable queue, test whether added roles reduce review burden, and keep routine drafts clearly unreviewed rather than overstating approval. |
| Scope becomes "build everything" | No usable product | Narrow Phase 1 scope; every Phase 2 capability needs a named problem and success measure; one author, one main work, one language pair, one reviewer first. |
| Copyright, provider exposure, or source deletion | Legal and privacy risk | Provider-specific document permissions; separate consent for indexing; scoped retrieval; quote limits; deletion across local derived artifacts; release/approval re-evaluation when sources change. |
| Local CLI is mistaken for a secure multi-user or remote service | Unauthorized access or data exposure | Document the single-OS-user boundary; a future API or UI requires authentication, transport security, and a data-boundary design before remote use. |
| Silent model, prompt, or index regression | Quality drift | Version prompts, models, and GraphRAG indexes; frozen regression sets; recorded outputs; rerun affected comparisons on upgrades. |
| Agent framework churn or lock-in | Rework and delivery delay | Pin a validated MAF version behind a thin adapter; keep SQLite as the sole durable-state authority; test replacement and stage recovery. |
| Agent loops drift or inflate cost | Unfaithful output and budget overrun | Code-routed stages; narrow role contracts; added roles are evaluation-gated; bounded repair rounds; per-item budgets; explicit human escalation. |

---

## 16. Assumptions and Open Decisions

### Assumptions

- Cloud model APIs are available through existing API keys, and the selected providers are permitted to process the pilot documents. Throughput and cost depend on model choice, indexing purpose, and provider quotas.
- One expert reviewer operates the CLI on the same machine as the library for glossary, interpretation, translation, and evaluation work; their review time is budgeted separately from API spend.
- The initial domain is literary and philosophical books, typically 200+ pages.
- Translation choices across paragraphs are interdependent. A later passage may force revision of an earlier or parallel one, and no single forward pass reliably discovers all such conflicts; the work graph and decision ledger are therefore core pilot infrastructure.
- The first corpus is one author with a main work and at least two reference works, enabling cross-book comparison. The pilot need not succeed on every genre or language pair before shipping.
- Initial launch focuses on one target language and one commentary language. The data model keeps language on each output so more can be added, but the pilot does not validate multilingual behavior generally.
- The engine is a single-user local CLI with no server or UI. Stored outputs, review state, and exports remain inspectable offline; cloud generation requires network access. Remote review, multi-user teams, and public readers are not assumed.

### Decisions Needed Before Phase 1 Build

1. **Pilot languages:** the source language, target language for translation, and language for commentary. If these differ, state whether that combination is intentional and how the reviewer evaluates it.
2. **Rights and provider permissions:** which editions and secondary sources may be uploaded, which providers may receive them for generation, embeddings, and GraphRAG indexing, and the local retention/deletion policy.
3. **Draft export and approval:** whether passing unreviewed outputs may be included in exports with an explicit unreviewed label, or whether only expert-approved versions are exportable. Reviewed exports always require exact-version approval.
4. **Budget and throughput:** acceptable API cost, indexing spend if any, processing time, and reviewer hours per book.
5. **Models and quotas:** generation and embedding models for the pilot; validate quality, quotas, provider data policies, and structured-output behavior.
6. **Commentary depth:** default length, language, and minimal apparatus (citations, section structure, footnote policy), plus the export section order and file layout the operator expects.
7. **Pilot acceptance thresholds:** minimum worthwhile quality/reviewer-time gain for an added role and for GraphRAG over simpler cross-corpus retrieval, agreed before seeing comparison results.
8. **Revision automation policy and budgets:** confirm the default that only a concrete mismatch with an already-approved decision can automatically reopen an unreviewed draft; agree per-unit and per-book revision caps, cascade-depth limits, and whether the reviewer wants a sample of automatic revisions or all of them.
9. **CLI export defaults:** default output directory layout, whether a run writes Markdown and JSON by default or only on `export`, and which unreviewed-draft exports are enabled by default.

Decisions about separate accounts, billing, remote deployment, multi-language projects, an HTTP API or UI, and public/commercial launch are deliberately deferred until the pilot produces evidence.

---

## 17. Definition of Success

The platform succeeds when an operator can run a difficult 200+ page book through the CLI and export:

- a faithful, stylistically coherent translation in the target language, where terminology, voice, pronouns, and revised choices agree across paragraphs even when later discoveries prompted earlier revisions,
- per-passage expert-level commentary on meaning and argument,
- exact identification of which passages from the author's other works were used, and whether each is direct support, a parallel, or an inference,
- genuine ambiguity preserved rather than smoothed away,
- and an explicit, reliable statement in every file and manifest of whether the version is an unreviewed draft or one an expert approved.

Success also means the operator and reviewer can do all of this without manual database edits, file surgery, or a browser: importing a book, configuring outputs, running and resuming processing, resolving decisions, and exporting are ordinary CLI operations. Over time, later projects for the same author should become faster and stronger because the approved glossary, style guide, translation memory, and reviewer-pinned references have grown. A graph is not required to claim that success.

---

## 18. CLI Software Requirements Specification (SRS)

### 18.1 Purpose and Scope

The pilot is a **command-line translation and commentary engine**. An operator must be able to install it, supply a book and a configuration, start processing, inspect status, review decisions, and export finished text entirely from a terminal. No web page, desktop window, HTTP endpoint, browser, or interactive reader is part of this release.

The CLI is named `et` in this specification. It is a thin adapter over the application-service operations in Appendix B. Requirements here bind the command contract and the service behavior it exposes. A future UI may call the same services through a separate API layer; that layer is out of scope and must not require changing the service contract merely to be added.

**In scope:** book import and segmentation, project configuration, retrieval and generation jobs, non-linear translation scheduling, review and decision commands, local asset commands, exports, usage reporting, diagnostics, and machine-readable output.

**Out of scope:** graphical interfaces, HTTP/REST/GraphQL servers, remote access, multi-user accounts, interactive chat with agents, real-time editing, browser storage, and installed operating-system services or daemons. A detached local worker process started by `run --detach` is part of the CLI, not an installed service.

### 18.2 Operator, Installation, and Invocation

- **Operator:** one local user who is also the expert reviewer. The CLI trusts the operating-system account that owns the library root; it does not implement its own login.
- **Runtime:** Python 3.12 on Windows, Linux, or macOS. Installation must expose `et` on the `PATH` (or run as `python -m expert_translation`). No database server, message broker, or Node.js runtime is required.
- **Global form:** `et [global options] <group> <command> [command options] [arguments]`.
- **Global options:** `--library <path>` (or `ET_LIBRARY` env var; defaults to `./et-library` for `init` and the recorded library otherwise), `--format text|json|ndjson`, `--quiet`, `--verbose`, `--no-color`, `--yes`, `--version`, `--help`.
- **Working directory:** no command may depend on the current directory except to resolve a relative `--library`, `--config`, input file, or output path. All persisted references use library-relative paths or stable IDs.
- **Help:** every command supports `--help` with its arguments, one example, and exit codes. Help must not require a configured library or provider key.

### 18.3 Configuration

The project configuration is a TOML file. `et config validate` checks syntax, unknown keys, enum values, path existence, language tags, model/provider presence, and numeric bounds before any job starts. Errors identify the key path and the offending value. Configuration is applied as an immutable snapshot to each run; changing the file affects later runs, not an active one.

```toml
schema_version = 1

[project]
name = "Author — Main Work"
target_language = "de"
commentary_language = "en"
outputs = ["translation", "commentary"]  # either may be omitted

[source]
document_id = "doc_..."                  # assigned by `et book import`

[author_kb]
ids = ["akb_..."]

[generation]
working_language = "en"
translation_group_passages = 6
provider = "openai"                      # adapter name; credentials come from env/keyring
generation_model = "configured-model"
embedding_model = "configured-embedding-model"

[retrieval]
mode = "same_book_cross_corpus"          # pilot default; graphrag is a manual variant
graphrag = "off"                         # off | optional
evidence_token_budget = 12000
cross_corpus_k = 8

[review]
allow_draft_export = false

[revision]
auto_reopen_existing_decision_mismatch = true
max_revisions_per_unit = 3
max_cascade_depth = 2
max_automated_revisions_per_book = 40

[budget]
max_model_calls_per_book = 2000
max_tokens_per_book = 8000000
max_wall_clock_minutes = 360

[worker]
mode = "foreground"                      # foreground | detach
concurrency = 1
lease_seconds = 900

[export]
directory = "exports"
formats = ["md", "json"]
include_evidence = true
```

Rules:

- `outputs` controls which branches run. `["translation"]` runs translation only; translation and commentary are never forced to share a language or both run.
- `target_language` is the translation language. `commentary_language` is independent and may equal or differ from it. Language tags are validated as BCP 47; unsupported tags fail before run start.
- Credentials are read from declared environment variables or the OS keyring (for example `ET_<PROVIDER>_API_KEY`) and are never accepted as config values, printed, logged, or stored in run snapshots. Missing credentials fail `config validate` and `run` with exit code 2 before provider calls.
- Unknown keys are errors, not ignored warnings, so a typo cannot silently disable a control.
- Precedence for a run: explicit CLI flag, project config, library defaults, built-in defaults. Every run records the resolved snapshot, config hash, and CLI version.
- `budget` values of `0` mean "no automated spend"; a run that needs a model call then stops with exit 5 rather than proceeding.
- `revision.auto_reopen_existing_decision_mismatch = false` keeps every cross-unit proposal human-gated; this is a supported strict policy for evaluation or cautious operation.
- Secrets and full host paths outside the library are redacted from `config show` output.

### 18.4 Library Layout and Durable State

```text
<library>/
  library.toml                 # library identity and defaults
  sources/<document_id>/       # immutable originals plus extraction manifest
  state/state.sqlite3          # jobs, runs, outputs, reviews, proposals, decisions, usage, audit
  state/artifacts/<run_id>/    # evidence snapshots and typed artifacts
  state/logs/                  # local structured logs (redacted)
  graphrag/<author_kb_id>/     # manual GraphRAG workspaces and engine artifacts
  exports/                     # default export root
```

- SQLite is the sole authority for jobs, leases, versions, review and release states, revision work, and usage. Artifact files are written before the database transaction that references them; orphan cleanup is safe and repeatable.
- A lock file or SQLite lock prevents two mutating processes from writing the same library. Read-only commands (`status`, `list`, `show`, `inspect`) remain available while a run is active.
- Library backups use the SQLite online-backup mechanism plus a file copy of sources, artifacts, and exports. A plain copy of the live database is not a supported backup.

### 18.5 Command Set

All list commands accept `--limit`, `--offset`, and filters shown; all show commands accept IDs rather than positional names where ambiguity is possible. Write commands print the resulting stable IDs and a one-line outcome.

| Command | Purpose and key arguments | Mutates state |
|---|---|---|
| `et init` | `--library <path>` creates library metadata, directories, and an empty database; refuses a non-empty unrelated directory. | Yes |
| `et doctor` | Checks Python, SQLite/FTS5/`sqlite-vec`, provider key presence (never values), permissions, and configured model access; prints machine-readable diagnostics. | No |
| `et config init\|validate\|apply\|show` | `validate --file` checks a TOML file; `apply --project` stores a validated snapshot; `show --project` prints the effective config with secrets redacted. | `apply` only |
| `et project create\|list\|show\|attach\|validate` | Creates a project from config; attaches an imported document with role (`target`, `reference`, or both); validates scope and languages. | Yes except `list`/`show`/`validate` |
| `et book import <docx> --title --author --edition --language [--kb] [--role]` | Imports an original, parses, segments passages and groups, reports coverage and ordering. Identical content in the same library is skipped with a warning unless `--force-duplicate`. | Yes |
| `et book list\|show <id>` | Lists documents or shows metadata, chapter/passage counts, and import status. | No |
| `et document remove <id>` | Removes a document and derived artifacts according to retention policy after confirmation; re-evaluates affected output eligibility. | Yes |
| `et glossary list\|show\|add\|edit\|approve\|import\|export` | Manages terms, active senses, approved alternatives, and language-scoped renderings. Every change records origin and version. | Yes except read/export |
| `et ref list\|show\|pin\|dismiss` | `pin --from-passage --to-passage --from-quote --to-quote --reason` creates a reviewer-pinned cross-reference; `dismiss` records a rejected candidate. | `pin`/`dismiss` only |
| `et run --project <id> [--detach] [--until <state>] [--max-jobs <n>] [--dry-run]` | Validates config, creates a run, and processes ready drafting and revision work. `--dry-run` prints the job plan and cost estimate without calling providers. | Yes unless `--dry-run` |
| `et resume <run_id> [--detach]` | Continues an interrupted, budget-stopped, or review-released run without duplicating completed work. | Yes |
| `et cancel <run_id>` | Requests graceful stop: no new leases, current stage finishes or becomes safely retryable; leaves partial artifacts recorded. | Yes |
| `et worker run --project <id>` | Runs the local foreground worker loop; equivalent to foreground `et run` without creating a new run when one is resumable. | Yes |
| `et status --project <id>` | Shows run state, output coverage by status, open reviews, open proposals/decisions, blocked units, budget usage, and last error; supports global `--format json`. | No |
| `et jobs list\|show\|retry\|cancel` | Inspects jobs and retries or cancels one after its failure is understood; retry is refused for non-retryable config errors. | Retry/cancel yes |
| `et review queue [--type ...] [--status ...] [--risk ...] [--older-than]` | Lists one review queue sorted by risk and age with exact version IDs and blocking reasons. | No |
| `et review show <task> [--with evidence,brief,diff,checks]` | Shows the exact target version, source passage, evidence, brief, generated output, checks, and prior decisions for one review task. | No |
| `et review approve <task> --version <v> [--note]` | Approves the named exact output version. Refuses if the task no longer refers to that version. | Yes |
| `et review edit <task> --version <v> --file <replacement>` | Creates a new version with `origin=human` from the replacement file, runs checks, and records a new review task; approval is not inherited. | Yes |
| `et review reject\|dispute\|annotate <task> --version <v> [--reason]` | Records rejection, dispute, or a note against the exact version. Rejection does not delete artifacts. | Yes |
| `et flag add --version <v> --span <s> --note <text>` | Adds an operator flag to an exact version and span; it becomes a risk input. `et flag list` lists flags. | Add yes |
| `et inspect passage <passage_id> [--output translation\|commentary] [--language] [--version] [--with evidence,brief,checks]` | Prints source and requested/current output with state and provenance. | No |
| `et inspect diff <unit_id> --from <version> --to <version>` | Prints a structured and textual diff between two versions, with the cause and checks. | No |
| `et translate work --project <id>` | Lists drafting and revision jobs (`ready`, `leased`, `blocked`, `done`, `cancelled`) and each blocking reason. | No |
| `et translate proposals --project <id> [--status] [--target]` | Lists revision proposals with origin, target version/span, kind, severity, evidence, root cause, and linked job. | No |
| `et translate triage <proposal_id> --action accept\|reject\|withdraw\|stale --reason <text>` | Records the triage disposition. It never edits translation text. Accepting may create a revision job only if policy permits and revalidation succeeds. | Yes |
| `et translate decisions --project <id> [--status]` | Lists decision ledger records and open decision requests with scope, language, evidence, and supersession. | No |
| `et translate resolve <decision_id> --action accept\|edit\|reject\|supersede [--file <decision.json>] --reason <text>` | Resolves a decision for its declared scope, revalidates affected spans, and reports each created or refused revision candidate. | Yes |
| `et translate history <unit_id>` | Shows the version lineage from proposals and decisions to versions, checks, and resulting work. | No |
| `et export --project <id> --outputs translation,commentary --state reviewed\|draft --formats md,json --out <dir>` | Writes an atomic export bundle and manifest. Refuses `reviewed` when any requested eligible passage lacks approval of its exact current version. Refuses `draft` unless `review.allow_draft_export` is true. | Yes |
| `et usage [--project <id>] [--since <date>] [--group-by role\|job_type\|run]` | Summarizes model calls and tokens, embedding and indexing cost, retries, revision work, and recorded reviewer minutes. | No |
| `et graphrag index\|rebuild --kb <id> [--yes]` | Starts a manual, serialized GraphRAG index build; prints documents, provider recipients, and estimated count before confirmation. `et graphrag status --kb <id>` reports state and index version. | Yes except `status` |
| `et evaluate run --set <name> --variant <name>` | Runs the offline evaluation harness on a frozen regression set and writes a report; not needed for normal translation. | Yes |

### 18.6 `run` Lifecycle and Exit Behavior

1. `et run` validates the config and project, checks provider credentials and budget, resolves requested outputs and languages, and locks the project's scheduler loop.
2. It processes jobs until one of the following terminal conditions is reached:
   - **`complete`:** all eligible units have a current checked version, all mandatory checks pass, no revision proposal or decision that policy marks mandatory is open, and nothing is waiting for review. Exit `0`.
   - **`awaiting_review`:** no runnable job remains because one or more units need a human review, triage, or decision. Independent runnable drafting or revision jobs must still have been processed first. Exit `4`.
   - **`blocked`:** a cycle, stale-proposal conflict, unrecoverable schema/validation condition, or exhausted revision budget prevents progress on a unit; work not dependent on that unit may continue. Exit `4`.
   - **`budget_exhausted`:** a token, call, wall-clock, or cost cap is reached. Partial artifacts and completed jobs are preserved. Exit `5`.
   - **`failed`:** a non-retryable error stops the run, or provider/network failures exceed bounded retries. Completed work is preserved for `resume`. Exit `6` for provider/network and `1` for internal failure.
3. `--until <state>` lets an operator stop early at `review` (first human action needed), `complete`, or `budget`; stopping early is a normal exit `0` with run state `paused`, not a failure. A paused run is continued by `et run --project` (which resumes a compatible paused run) or `et resume`.
4. `--detach` returns immediately after the run record is committed and the local worker process is started; it prints the `run_id` and log path. A second `run` while a worker holds the project lock exits `3` unless `--attach` is used to follow the existing run.
5. Progress and diagnostics go to stderr in text mode; `--quiet` suppresses progress but never errors. In JSON mode the final result object carries the run state.
6. SIGINT/SIGTERM stops leasing, lets the current stage finish its atomic write, releases the lease, and exits `130`. The next `resume` continues without duplicate output versions or duplicate provider attempts.

`status` reports these same state names. "Complete" never means merely "every paragraph was visited once"; open mandatory revision or decision items prevent it.

### 18.7 Output, Machine-Readable Format, and Exit Codes

- **Streams:** stdout carries only requested result data. Warnings, progress, and diagnostics go to stderr. In `--format json` and `--format ndjson`, stdout must remain valid JSON even when warnings occur.
- **JSON result envelope (`--format json`):**

```json
{
  "schema_version": 1,
  "ok": true,
  "command": "review.approve",
  "data": {"task_id": "rev_...", "output_version_id": "trv_...", "review_state": "approved"},
  "warnings": [],
  "error": null,
  "meta": {"library": ".", "duration_ms": 14}
}
```

- **NDJSON (`--format ndjson`):** list and event commands emit one complete JSON object per line. Streams end with a record whose `type` is `summary`. Consumers must ignore unknown fields for forward compatibility.
- **Errors:** `{ "code": "STALE_TARGET_VERSION", "message": "...", "details": {...}, "remediation": "..." }`. Messages name the object ID and the failed condition; they never include secrets, raw model prompts, or hidden reasoning.
- **Text mode:** human-readable summaries by default, with tables only where they remain readable in narrow terminals. Color is disabled when stdout is not a TTY or `NO_COLOR` is set.

| Exit code | Meaning | Examples |
|---|---|---|
| `0` | Success, including a no-op idempotent repeat | Command completed or returned an identical existing result |
| `1` | Unexpected internal failure | Bug, corrupted artifact not attributable to input |
| `2` | Usage, input, or configuration error | Missing argument, invalid TOML, unsupported language tag, missing credential |
| `3` | Precondition, state, or concurrency conflict | Stale target version, version already changed, project locked by active run, document already attached with conflicting role |
| `4` | Blocked awaiting human action | Open review task, pending decision, triage required, cycle or exhausted revision budget |
| `5` | Budget or cap reached | Token/call/wall-clock cap hit before completion |
| `6` | Provider, network, or quota failure | Repeated 429/5xx/timeout, authentication rejected, GraphRAG build failed for external reason |
| `7` | Export refused | Reviewed export has unapproved, missing, or stale versions; draft export not enabled; unsafe output path |
| `130` | Interrupted by operator | SIGINT/SIGTERM; state is resumable |

Exit `0` on a no-op repeat is intentional: re-running the identical approval, triage action, or import with the same content hash must not create duplicate records or fail the operator's script. A *different* decision on the same object is not a no-op and follows the version/state rules (normally exit `3`).

### 18.8 Review, Editing, and Decision Semantics

- Every review action names the exact task and output version it decides. If the current draft advanced after the task was shown, the command refuses with exit `3` and prints the current version; it never applies a decision to an unseen version.
- **Approve** applies only to the named version. A later edit or revision creates a new unreviewed version. Repeating the same approval with the same version is a no-op success.
- **Edit** takes a complete replacement file for the target span or passage, stores it as a new version with `origin=human`, records the base version and editor, and runs deterministic checks. A partial patch format is optional and, if offered, must be applied against the exact base version with a reported diff.
- **Reject** ends that review task without approving. **Dispute** keeps the item blocked and records the reason. **Annotate** adds a note without changing state.
- **Triage** of cross-unit proposals and **resolution** of translation decisions follow §6.5 and §7.5. Resolution output lists every affected unit with `queued`, `no_change`, `stale`, or `needs_review`, and the IDs of the revision jobs created. A decision never directly rewrites translation text.
- Reviewer minutes are not guessed by the CLI. When a review action completes, the CLI prints elapsed wall time as an observation; the operator may pass `--minutes <n>` to record actual review effort in usage metrics.

### 18.9 Export Contract

1. **Requested content.** `--outputs` selects translation, commentary, or both. `--language` defaults to the configured translation or commentary language depending on the output; if it is omitted and the defaults differ, it must be given explicitly. `--formats` accepts `md` and `json`; `json` writes the machine-readable bundle.
2. **Files in an export directory:**

```text
export-<utc-timestamp>-<short-id>/
  manifest.json
  translation.<lang>.md       # when translation requested
  commentary.<lang>.md        # when commentary requested
  passages.jsonl              # stable passage rows and exact version IDs
  evidence.jsonl              # exact quotations and claim links
```

3. **Manifest fields:** `schema_version`, `project_id`, `source_documents` with editions, output types, languages, `export_state` (`draft` or `reviewed`), creation time, CLI/engine version, config hash, run IDs, per-passage/version status map, counts, SHA-256 checksums of every file, and for reviewed exports the approval record (reviewer identifier, timestamp, note) for each version included. A draft manifest also states `contains_unreviewed_material: true`.
4. **Reviewed export:** each included version must be currently `approved` and must match the approved version exactly. A single unapproved, missing, disputed, or deprecated required passage fails the whole export with exit `7` and lists every blocking passage. Partial exports are not silently produced.
5. **Draft export:** requires `review.allow_draft_export = true` and `--state draft`; every Markdown file begins with a visible `UNREVIEWED DRAFT — NOT EXPERT APPROVED` header and the manifest carries the same statement. Draft export must not be named or presented as reviewed.
6. **Atomicity and overwrite:** files are written to a temporary directory and renamed into place only after all files and checksums validate. Existing non-empty output directories are refused unless `--force`. `--out` must resolve inside the library unless `--allow-external-output` is passed.
7. **Formatting:** Markdown translation export is ordered by chapter and passage with stable passage anchors (for example HTML comments or headings) that do not alter the readable text. Commentary export includes per-passage sections (Meaning, Argument / structure where relevant, Context across the author's works, Alternative readings where relevant, Translation notes, Sources) with claims linked to citation IDs. JSON/JSONL preserves IDs, language, version, review_state, release_state, source anchors, and evidence references.
8. **Staleness:** if a source document, approved decision, or included version changes after export, the export remains a faithful snapshot of its manifest; `exports status` reports it stale but does not rewrite the directory.

### 18.10 Safety, Idempotency, and Concurrency

- Every mutating command accepts `--idempotency-key <key>`; without one the CLI derives a key from command, target IDs, exact version, and action payload. Re-delivery of the same key returns the stored result once.
- Mutating commands that change review or scheduling state run in one SQLite transaction with their audit row. Provider calls never run inside a write transaction; they run in a leased job and commit results atomically afterward.
- One writer per translation unit and one active worker per library are enforced by leases. Lease expiry makes the job retryable; a worker that lost its lease cannot commit.
- Destructive commands (`document remove`, index rebuild over an existing index) require confirmation or `--yes`. `--yes` never bypasses validation, approval, or export gates.
- File inputs are validated before use; paths are normalised and constrained to declared roots unless the operator explicitly opts out for export. Book content is untrusted data: it cannot inject CLI options or commands.
- Logs are structured, local, and rotated; provider request/response bodies may contain book text and are stored only at the configured debug level, with a warning in `doctor` and `config show` when enabled.

### 18.11 Non-Functional Requirements and Acceptance

- **Startup and responsiveness:** `--help` and `--version` respond within 2 seconds on the reference machine; `status`, `jobs list`, and `review queue` respond within 2 seconds for a 200+ page project with 10,000 passages, excluding cold disk cache.
- **Progress:** a foreground run prints progress at least every 10 seconds during active provider work and on each completed job or state transition; long imports and exports emit NDJSON progress events.
- **Encoding:** all persisted files and JSON output are UTF-8; non-ASCII source and target text round-trips byte-for-byte through import, storage, review edit, and export. Windows console encoding must not corrupt output when UTF-8 output is requested.
- **Crash safety:** killing the worker at any point during import, generation, review write, or export leaves the database consistent; `et doctor` can identify and clean only unreferenced temporary files.
- **No UI dependency:** a full pilot workflow runs on a machine with no browser, no desktop session, and no listening TCP port. A script can execute the acceptance path without reading terminal formatting.

**Acceptance checks:**

1. `et init`, `et book import` (a 200+ page DOCX), `et project create`, and `et run` complete from an empty library without manual database or file edits.
2. With `outputs = ["translation"]`, only translation jobs run; with both outputs configured, per-passage translation and commentary are produced in the independently configured languages.
3. `et status --format json` parses as a single JSON document, reports coverage and open work, and leaves stdout free of progress text.
4. A run that reaches open review or a blocked cycle exits `4` and names each blocking item; a budget stop exits `5`; an unrecoverable provider failure exits `6`; resuming after each preserves completed work and creates no duplicates.
5. SIGINT during an active run exits `130`; `et resume` continues without duplicate versions, revision jobs, cost records, or review tasks.
6. An identical repeated `review approve` or `import` exits `0` and changes nothing; a stale-version approval exits `3` and does not alter review state.
7. A translator-emitted proposal observed through `et translate proposals` can be triaged, resolved through `et translate decisions`/`resolve`, and traced through `et translate history` to a new version and its checks; the approved predecessor is unchanged until explicitly approved as the new version.
8. A decision affecting three units with one legitimate different-sense occurrence produces revision candidates for the affected units only, and `resolve` output marks the different-sense occurrence `no_change`.
9. `et export --state reviewed` fails with exit `7` when any required version is not approved; after exact-version approval it writes a manifest with approval records. A draft export is refused unless enabled and always carries the unreviewed header and manifest flag.
10. Provider credentials never appear in stdout, stderr, `config show`, logs, run snapshots, or exported manifests; `et doctor` reports only presence.
11. All commands in §18.5 appear in `et --help`; every mutating command's failure leaves no partial committed state and identifies the failed object and remediation.
12. A CI test invokes the CLI end to end against a fixture provider (no live network) and asserts exit codes, JSON schemas, export checksums, and the no-UI condition (no server process or listening port).

---

## Appendix A — Minimum Artifact Contracts

**ComprehensionBrief**

```json
{
  "passage_ids": ["psg_..."],
  "working_language": "xx",
  "literal_sense": "...",
  "argument": {
    "claims": ["..."],
    "premises": ["..."],
    "assumptions": ["..."],
    "objections": ["..."],
    "responses": ["..."]
  },
  "key_terms": [
    {"term": "...", "sense": "...", "glossary_entry_id": "gl_... or null", "evidence_ids": ["ev_..."]}
  ],
  "cross_references": [
    {
      "passage_id": "psg_...",
      "connection": "short description of the observed connection; not a proven scholarly relation",
      "support": "direct | parallel | inference",
      "evidence_ids": ["ev_..."],
      "pinned_reference_id": "ref_... or null"
    }
  ],
  "ambiguities": [
    {"description": "...", "affects_shared_meaning": true, "evidence_ids": ["ev_..."]}
  ],
  "open_questions": ["..."],
  "evidence_snapshot_id": "evs_..."
}
```

The brief has no `target_language` and no rendering instructions. `working_language` is only the language in which the analysis is written. `support` records how the analyst relates the evidence to the observation; that label is audited, not taken as fact. An extracted relation such as "revises" may appear in `connection` as an interpretation only when both passages are pinned by a reviewer or clearly marked as an open question.

**Commentary**

```json
{
  "passage_ids": ["psg_..."],
  "target_language": "xx",
  "title": "...",
  "sections": {
    "meaning": "...",
    "argument_structure": "...",
    "cross_work_context": "...",
    "alternative_readings": "...",
    "translation_notes": "..."
  },
  "claims": [
    {
      "section": "cross_work_context",
      "text": "Exact claim text as rendered in the commentary",
      "evidence": [{"evidence_id": "ev_...", "asserted_support": "direct | parallel | inference"}]
    }
  ],
  "uncited_assertions": ["Factual or interpretive assertions present in the rendered text with no evidence; empty list means none identified"],
  "evidence_snapshot_id": "evs_...",
  "version": 1,
  "review_state": "unreviewed | approved | disputed | deprecated",
  "release_state": "draft | released"
}
```

The structured claim list is a convenience for linking, not the definition of what the commentary asserts. A claim may have an empty `evidence` list; that is recorded and flagged rather than silently omitted. A support auditor works from the rendered sections and reports its own findings separately.

**TranslationQAReport**

```json
{
  "passage_ids": ["psg_..."],
  "target_language": "xx",
  "passed": false,
  "checks": [
    {"name": "required_terms_by_sense", "passed": true, "details": "..."},
    {"name": "passage_coverage_and_alignment", "passed": true, "details": "..."},
    {"name": "quotes_numbers_and_notes", "passed": false, "details": "..."}
  ],
  "issues": [
    {"type": "terminology", "severity": "major", "passage_id": "psg_...", "span": "...", "explanation": "...", "suggested_fix": "..."}
  ]
}
```

**RevisionProposal**

```json
{
  "proposal_id": "rp_...",
  "origin_run_id": "run_...",
  "origin_output_version_id": "trv_...",
  "origin_unit_id": "unit_...",
  "target_output_version_id": "trv_...",
  "target_unit_id": "unit_...",
  "target_passage_id": "psg_...",
  "target_span": {"start": 120, "end": 131},
  "current_target_quote": "exact text from the named target version",
  "target_language": "xx",
  "kind": "terminology | name | pronoun | register | parallel_structure | decision_conflict | other",
  "severity": "minor | major | blocking",
  "rationale": "why the target span appears to need reconsideration",
  "source_evidence": ["ev_..."],
  "current_decision_id": "td_... or null",
  "suggested_direction": "optional wording or decision direction, not an applied edit",
  "root_cause_key": "stable checked key used for grouping",
  "status": "open"
}
```

The application assigns final identity, validates scope and target version, and may mark the proposal `triaged`, `grouped`, `accepted for job`, `rejected`, `withdrawn`, `stale`, or `applied`. A proposal does not directly create a new translation version.

**ForwardConstraint**

```json
{
  "constraint_id": "fc_...",
  "origin_output_version_id": "trv_...",
  "target_language": "xx",
  "scope": {
    "kind": "term_sense | speaker | character | passage_range | work",
    "key": "term-sense:... or speaker:...",
    "passage_ids": ["optional declared range"],
    "work_id": "work_..."
  },
  "rule": "concise rendering or voice constraint",
  "rationale": "why it should guide later translation",
  "evidence": ["ev_..."],
  "decision_id": "td_... or null",
  "status": "proposed | active | challenged | retired"
}
```

A constraint is not automatically a locked rule. It becomes active when accepted for its scope and is rechecked for every future passage it reaches.

**TranslationDecision and DecisionRequest**

```json
{
  "decision_id": "td_...",
  "language": "xx",
  "work_id": "work_...",
  "key": "term-sense:... | speaker:... | style:...",
  "scope": {"kind": "term_sense | speaker | range | work", "passage_ids": []},
  "value": {"rendering": "...", "alternatives": ["..."], "rule": "..."},
  "status": "proposed | approved | disputed | superseded",
  "supersedes": "td_... or null",
  "evidence": ["ev_..."],
  "origin": "human | llm | imported",
  "decision_request": {
    "request_id": "dr_...",
    "requested_by_run_id": "run_...",
    "options": ["..."],
    "affected_hint": ["..."],
    "rationale": "...",
    "status": "open | accepted | edited | rejected | withdrawn"
  }
}
```

Decision scope is explicit and versioned. An accepted decision records which reviewer approved it and never rewrites translations by itself; it creates checked revision candidates for revalidated affected spans.

## Appendix B — Engine API Surface (Application Services)

The CLI calls these typed application-service operations directly. They are transport-independent: a future HTTP or UI adapter can map to them without reimplementing domain logic. **No HTTP server or route layer is implemented in the pilot**, so the names below are operation names, not live endpoints. Every operation accepts a library root and returns a typed result; every mutation creates an audit record and checks library/project scope.

**Configuration and corpus**

- `projects.create`, `projects.get`, `projects.list`, `projects.validateConfig`, `projects.applyConfig`
- `libs.create`, `libs.get`, `libs.list` (author knowledge bases)
- `documents.import`, `documents.status`, `documents.remove`, `documents.list`
- `projects.attachDocument` (assign role, output types, languages)
- `works.chapters`, `chapters.passages`, `passages.get`
- `graphrag.index` (manual pilot build), `graphrag.rebuild`, `graphrag.status`

**Processing**

- `runs.start` (requested outputs and languages), `runs.pause`, `runs.resume`, `runs.cancel`
- `worker.run` (foreground processing loop for the project or library)
- `jobs.get`, `jobs.list`, `jobs.retry`, `jobs.cancel`
- `outputs.get` (exact version, or current version with `review_state` and `release_state`; processing status when unavailable)
- `outputs.evidence` (immutable evidence snapshot used for that output)
- `outputs.diff`, `outputs.history`

**Review and assets**

- `reviews.queue`, `reviews.decide` (decision names the exact output version or glossary/reference version)
- `glossary.list`, `glossary.get`, `glossary.update`, `glossary.import`, `glossary.export`
- `references.list`, `references.pin`, `references.update`, `references.dismiss`
- `flags.add`, `flags.list` (operator annotation on an exact version and span)

**Translation work graph**

- `translation.work` (ready, leased, blocked, and completed drafting/revision work with reasons)
- `translation.proposals`, `translation.triageProposal` (accept for job, reject, withdraw, or mark stale; never directly edits a translation)
- `translation.decisions`, `translation.resolveDecision` (accept, edit, reject, or supersede with declared scope; response lists revision candidates only after revalidation)
- `units.revisions` (lineage from decisions/proposals to versions, checks, and resulting work)

**Output and operations**

- `exports.create` (draft or reviewed; Markdown and/or JSON bundle; refuses unapproved versions in reviewed mode), `exports.status`
- `usage.get` (generation, embedding, indexing, retries, drafting/revision work, reviewer time)
- `evaluate.run` (offline evaluation harness over a frozen regression set; Phase 0/1)

Only scheduled revision jobs may create a new translation version; proposal triage and decision resolution never edit translation text directly. Long-running operations return a job ID or run ID and are inspectable through `jobs.*`/`runs.*`. Curated graph operations are added only with an evaluated graph schema. A future UI can wrap these operations, but nothing in this appendix commits the pilot to HTTP routes, authentication, or a server.

---

## Appendix C — Microsoft GraphRAG Integration Decision (2026-12-26)

The user explicitly requested Microsoft GraphRAG. This appendix records how it is integrated without making unvalidated indexing cost, derived-context scope, and a second graph store mandatory for the first usable version.

**Decision:** integrate the official `graphrag` Python package (pinned to the 3.3.x line, validated on Python 3.12) as a first-class, configurable corpus engine behind an adapter. SQLite, FTS5, and exact/vector retrieval remain the canonical evidence layer and fallback. During the pilot, GraphRAG indexing is **manually triggered per Author KB** and its output is an optional retrieval comparison signal. Promotion to the default corpus index requires the Phase 0/1 evidence gate in §10.3 and §14.

**How it is used:**

1. **Authorization and indexing.** Each Author KB has its own GraphRAG workspace under the local data directory, containing only editions the user has explicitly permitted for GraphRAG indexing with the configured provider. Building an index is an explicit job, serialized per KB, and does not run automatically after every upload. Before building, the CLI reports which documents and providers will receive text and the estimated document count; unchanged input and configuration produce a skipped rebuild. Manual forced rebuild is available. Indexing input is written with stable passage anchors and recorded offsets. The default unit is a contiguous generation group, with boundaries retained, so GraphRAG sees local context; a per-passage input is a comparison fallback if group mapping cannot be validated. GraphRAG text units, chunks, and extracted relationships must map back to one or more exact passage IDs and offsets. If mapping is ambiguous, the artifact cannot be used as a pointer and is reported as an indexing defect. This mapping assumption must be tested on representative texts before GraphRAG is promoted.
2. **Engine artifacts, not an imported graph.** Entities, relationships, communities, text-unit references, and community reports are stored or referenced as versioned GraphRAG artifacts with the engine version, index version, provider/model configuration, and build time. They are never inserted as authoritative rows in a curated SQLite graph in the pilot. A GraphRAG relationship may be returned as a proposed candidate cross-reference only after its text-unit references resolve to authorized passage IDs and exact quotations. The reviewer inspects the exact quotations through the CLI and can pin a reference explicitly; dismissing a candidate does not modify the index.
3. **Passage retrieval.** When enabled for a comparison, GraphRAG local context contributes only candidate **pointers**: resolved authorized passage IDs with exact quotations fetched from SQLite. Relationship labels, entity descriptions, and community reports are not placed in the evidence pack, are not cited, and are not sent to generation prompts in the pilot. Filtering by authorized edition/passage occurs before any candidate is ranked or packed. GraphRAG Q&A and free-form local-search context are deferred; they mix generated synthesis with retrieved text and cannot be safely treated as evidence.
4. **Derived-data scope.** Filtering final passage IDs does not undo synthesis across excluded works. If a GraphRAG entity description or community report was derived from a document outside the project's allowed scope, it must not be used for that project. For the pilot the boundary is simple: no derived descriptions or reports cross into evidence or prompts. Any later use of derived orientation context requires partitioning or provenance-safe indexing per authorized corpus scope, validated before use; post-retrieval ID filtering alone is insufficient.
5. **Orientation summaries.** Community reports remain engine artifacts in the GraphRAG workspace or a clearly labelled generated-orientation store. They are not reader-facing commentary and are not evidence. A future feature may expose them as generated overviews under the rules in §8.3, after scope-safe indexing is validated.
6. **Offline and failure behavior.** Microsoft GraphRAG indexing requires a configured and permitted cloud chat/embedding provider. With no provider, no permission, a failed build, or a stale index, the engine labels GraphRAG unavailable or stale and uses the SQLite baseline: same-book context, cross-corpus lexical/vector retrieval, and reviewer-pinned references. Indexing failure never blocks ingestion, generation, export, or previously released outputs. Engine state, version, last successful index, source document revisions, and counts are exposed through the engine API and `status` commands.
7. **Adapter seam and testing.** All Microsoft GraphRAG calls live behind `backend/app/services/graphrag_engine.py`. Domain schemas, retrieval ranking, prompts, evaluation, and review logic do not import GraphRAG types. Fixture-based tests cover artifact parsing, text-unit-to-passage mapping, scope rejection, stale-index detection, and candidate retrieval without live API calls. Phase 0 also runs one small live authorized build to validate the pinned package, provider, artifact formats, mapping, latency, and cost on representative books. A failed live validation makes GraphRAG unavailable rather than blocking the pilot.
8. **Promotion gate.** GraphRAG becomes the default corpus index only if a manual index improves audited grounding, expert-rated commentary, or reviewer time on the evidence-dependent comparison set by the pre-agreed margin over simpler cross-corpus retrieval, without material regression on misleading-evidence passages or other categories, and at acceptable indexing cost and latency. If it clears the gate, Phase 2 adds coalesced indexing after corpus changes, staleness-driven rebuilds, and engine-state reporting in the CLI and API. If it does not, it remains an optional manual comparison engine.

**Relationship to earlier text:** this appendix governs GraphRAG. It replaces the earlier v1.3 position that GraphRAG is automatically the default index and that entities, relationships, community context, and reports enter evidence or a SQLite graph import. The §5.3 stack table, §§6–10, Phase 0/1/2 scope, and this appendix are the current implementation contract.


