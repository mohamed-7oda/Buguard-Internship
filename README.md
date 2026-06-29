# DarkAtlas Asset Management System
### AI Applications Track — Buguard Internship Task

A FastAPI + PostgreSQL + LangChain backend for the **DarkAtlas Attack Surface Monitoring** platform. This module ingests, deduplicates, and tracks internet-facing assets (domains, subdomains, IPs, services, certificates, technologies), and exposes four AI-powered analysis capabilities via a clean REST API.

---

## Table of Contents

- [Overview](#overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Environment Variables](#environment-variables)
- [API Reference](#api-reference)
- [AI Features](#ai-features)
- [Edge Cases Handled](#edge-cases-handled)
- [Running Tests](#running-tests)
- [Design Decisions & Assumptions](#design-decisions--assumptions)

---

## Overview

DarkAtlas continuously discovers and tracks an organization's internet-facing assets so security teams can see and shrink their external attack surface. This module is the system of record for those assets — it ingests them, removes duplicates, tracks lifecycle, models relationships between assets, and provides AI-powered risk analysis.

**Asset types supported:** `domain`, `subdomain`, `ip_address`, `service`, `certificate`, `technology`

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| API Framework | FastAPI |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2 |
| AI / LLM | LangChain + OpenAI GPT-4o-mini (or Anthropic Claude) |
| Containerization | Docker + Docker Compose |
| Testing | pytest + SQLite (in-memory) |

---

## Project Structure

```
.
├── app/
│   ├── main.py              # FastAPI app entry point
│   ├── config.py            # Settings from environment variables
│   ├── database.py          # SQLAlchemy engine & session
│   ├── models.py            # Database models (Asset, AssetRelationship)
│   ├── schemas.py           # Pydantic request/response schemas
│   ├── crud.py              # Database operations (create, read, update, delete)
│   ├── auth.py              # API key authentication
│   ├── routers/
│   │   ├── assets.py        # Asset CRUD + bulk import + relationships endpoints
│   │   └── analyze.py       # AI analysis endpoints
│   └── ai/
│       ├── llm.py           # LLM provider setup (OpenAI / Anthropic)
│       ├── prompts.py       # LangChain prompt templates
│       └── chains.py        # LangChain chains for all 4 AI features
├── data/
│   └── sample_assets.json   # Sample dataset (25 assets, includes intentionally bad records)
├── tests/
│   ├── conftest.py          # Test fixtures (SQLite test DB, test client)
│   └── test_assets.py       # Tests: CRUD, dedup, filtering, pagination, relationships, lifecycle
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## Quick Start

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An OpenAI **or** Anthropic API key

### 1. Clone the repository

```bash
git clone https://github.com/mohamed-7oda/Buguard-Internship.git
cd Buguard-Internship
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Choose your LLM provider
LLM_PROVIDER=openai

# OpenAI
OPENAI_API_KEY=sk-proj-...

# OR Anthropic
# LLM_PROVIDER=anthropic
# ANTHROPIC_API_KEY=sk-ant-...

# Your API write key (used in X-API-Key header)
API_KEY=your-secret-key
```

### 3. Start the application

```bash
docker-compose up --build
```

Wait for:
```
api-1  | INFO:     Application startup complete.
```

### 4. Open the API docs

Visit **http://localhost:8000/docs** for the full interactive Swagger UI.

### 5. Import the sample dataset

Click **Authorize** in Swagger UI and enter your `API_KEY`, then call `POST /assets/import` with:

```json
{
  "assets": [/* contents of data/sample_assets.json */]
}
```

Or use curl:

```bash
curl -X POST http://localhost:8000/assets/import \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-secret-key" \
  -d "{\"assets\": $(cat data/sample_assets.json)}"
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | Yes | `postgresql://postgres:postgres@db:5432/darkatlas` | PostgreSQL connection string |
| `LLM_PROVIDER` | Yes | `openai` | `openai` or `anthropic` |
| `OPENAI_API_KEY` | If using OpenAI | — | OpenAI API key |
| `ANTHROPIC_API_KEY` | If using Anthropic | — | Anthropic API key |
| `API_KEY` | Yes | `change-me-secret-key` | Key required for all write operations |

---

## API Reference

Full auto-generated docs available at **http://localhost:8000/docs**

### Authentication

All write operations (`POST`, `PATCH`, `DELETE`) require the header:
```
X-API-Key: your-secret-key
```
Read operations (`GET`) are public.

### Endpoints

#### Assets

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/assets` | — | List assets with filtering, sorting, pagination |
| `POST` | `/assets` | Required | Create a single asset |
| `GET` | `/assets/{id}` | — | Get asset with its relationship graph |
| `PATCH` | `/assets/{id}` | Required | Update asset status/tags/metadata |
| `DELETE` | `/assets/{id}` | Required | Delete an asset |
| `POST` | `/assets/{id}/stale` | Required | Mark asset as stale |
| `POST` | `/assets/import` | Required | Bulk import with deduplication |
| `POST` | `/assets/relationships` | Required | Create a relationship between two assets |

#### Query Parameters for `GET /assets`

| Param | Example | Description |
|-------|---------|-------------|
| `type` | `certificate` | Filter by asset type |
| `status` | `active` | Filter by status |
| `tag` | `prod` | Filter by tag |
| `value_contains` | `example` | Substring search |
| `sort_by` | `last_seen` | Sort field |
| `sort_dir` | `desc` | `asc` or `desc` |
| `page` | `1` | Page number |
| `page_size` | `20` | Results per page (max 200) |

#### AI Analysis

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/analyze/query` | Natural-language asset query |
| `POST` | `/analyze/risk` | Risk scoring & summarization |
| `POST` | `/analyze/enrich` | Auto-enrich & classify an asset |
| `POST` | `/analyze/report` | Generate a security report |

---

## AI Features

All four LangChain-powered analysis features are live and grounded — the LLM only analyzes data that exists in the database.

### 1. Natural-Language Query — `POST /analyze/query`

Ask a question in plain English. LangChain parses the intent into structured filters, queries the database, and returns real matching assets.

**Request:**
```json
{ "query": "show me all expired certificates on production subdomains" }
```

**Response:**
```json
{
  "query": "show me all expired certificates on production subdomains",
  "interpreted_filters": {
    "type": "certificate",
    "tag": "prod",
    "explanation": "Looking for certificates tagged as prod to find expired ones"
  },
  "results": [
    {
      "id": "cert1",
      "type": "certificate",
      "value": "CN=api.example.com",
      "status": "active",
      "tags": ["prod"],
      "metadata": { "issuer": "Let's Encrypt", "expires": "2025-01-02" }
    }
  ],
  "count": 1
}
```

---

### 2. Risk Scoring — `POST /analyze/risk`

Get a risk score and findings for all assets or a specific group.

**Request (all assets):**
```json
{}
```

**Request (specific assets):**
```json
{ "asset_ids": ["cert1", "svc3", "tech3"] }
```

**Response:**
```json
{
  "overall_risk": "high",
  "score": 78,
  "summary": "Two certificates are expired and an SSH service is publicly exposed on a production server. An end-of-life OpenSSL version was also detected. Immediate remediation is recommended.",
  "findings": [
    { "asset_id": "cert1", "asset_value": "CN=api.example.com", "risk": "critical", "reason": "Certificate expired on 2025-01-02" },
    { "asset_id": "svc3",  "asset_value": "22/tcp",             "risk": "high",     "reason": "SSH port exposed on production IP" },
    { "asset_id": "tech3", "asset_value": "OpenSSL",            "risk": "high",     "reason": "OpenSSL 1.0.1e is end-of-life with known CVEs" }
  ],
  "assets_analyzed": 3
}
```

---

### 3. Auto-Enrichment — `POST /analyze/enrich`

Classify a single asset and enrich its metadata with environment, category, and criticality. The enrichment is also persisted back to the database.

**Request:**
```json
{ "asset_id": "s3" }
```

**Response:**
```json
{
  "asset_id": "s3",
  "environment": "prod",
  "category": "web",
  "criticality": "critical",
  "enriched_metadata": {
    "classified_env": "prod",
    "classified_criticality": "critical"
  },
  "reasoning": "Admin subdomain on a production domain with a 403 response — highly sensitive asset requiring strict access control."
}
```

---

### 4. Report Generation — `POST /analyze/report`

Generate a full markdown security inventory report. Optionally filter to a subset.

**Request (full dataset):**
```json
{}
```

**Request (production only):**
```json
{ "filters": { "tag": "prod" } }
```

**Response (excerpt):**
```json
{
  "report": "# DarkAtlas Security Report\n\n## Executive Summary\nThe organization's attack surface contains 10 assets across 5 types. Two critical risks require immediate attention: an expired TLS certificate and an exposed SSH service on a production server.\n\n## Asset Inventory\n- Domains: 2\n- Subdomains: 3\n- IP Addresses: 1\n- Services: 2\n- Certificates: 2\n\n## Key Findings\n...\n\n## Recommendations\n1. Renew certificate for api.example.com immediately\n2. Restrict SSH (port 22) to VPN access only\n3. Upgrade OpenSSL to a supported version\n",
  "assets_covered": 10
}
```

---

## Edge Cases Handled

| Scenario | How it's handled |
|----------|-----------------|
| Importing the same asset twice | Deduplicates on `(type, value)` — updates `last_seen`, merges tags and metadata |
| Conflicting metadata from two sources | Last-write-wins per metadata key (incoming overwrites existing) |
| Stale asset seen again | Status automatically reset to `active` on re-import |
| Malformed records in bulk import | Invalid records are skipped and reported in `errors[]`; valid records still import |
| Empty or invalid asset value | Rejected with validation error; batch continues |
| Large datasets | Paginated responses with configurable `page_size` (default 20, max 200) |
| Expired vs expiring-soon certificates | Pre-annotated before sending to LLM with `cert_expired` and `cert_expiring_soon` flags |
| Ambiguous NL queries | LLM returns null filters with an explanation; empty result set returned (no hallucination) |
| LLM errors | All AI calls wrapped in try/except; structured error responses returned |
| Forward-reference relationships on import | Relationships processed in a second pass after all assets are inserted |

---

## Running Tests

Tests run against SQLite — no Docker or API key required.

```bash
# Install dependencies
pip install -r requirements.txt

# Run all tests
pytest tests/ -v
```

**Test coverage includes:**
- Asset CRUD operations
- Authentication enforcement
- Deduplication on bulk import
- Idempotent double-import
- Filter by type, tag, value substring
- Pagination
- Relationship creation and retrieval
- Stale asset reactivation on re-import
- Graceful handling of malformed records

---

## Design Decisions & Assumptions

### Deduplication key
Assets are deduplicated on `(type, value)` — the canonical pair that uniquely identifies an asset regardless of source or ID.

### Metadata merge strategy
On conflict, metadata keys are merged with a last-write-wins approach per key. Tags are unioned (no duplicates). `first_seen` is never overwritten; `last_seen` always updates.

### Relationship hints in sample data
The sample dataset uses `parent`, `covers`, and `resolves_to` fields as relationship hints. These are processed in a second pass after all assets are saved to handle forward references correctly.

### LLM guardrails
- The NL query chain outputs structured filters which are applied to the real database — the LLM never returns asset data directly
- Risk and report chains receive only serialized asset data that exists in the database
- All LLM calls are wrapped in error handlers; failures return structured error responses, never crashes

### LLM provider
Set `LLM_PROVIDER=openai` (default, uses `gpt-4o-mini`) or `LLM_PROVIDER=anthropic` (uses `claude-haiku-4-5-20251001`). Keys are read from environment variables and never committed to the repo.

### API authentication
Write operations require `X-API-Key` header. Read operations are intentionally public to support monitoring dashboards and read-only integrations without requiring auth.

### Pagination
Default page size is 20, maximum is 200. The list endpoint never dumps the full dataset without explicit pagination parameters.

### `version` warning in docker-compose
The `version` field in `docker-compose.yml` is obsolete in newer Docker versions but harmless. It can be removed without any functional impact.
