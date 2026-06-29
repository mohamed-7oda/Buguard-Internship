from langchain_core.prompts import ChatPromptTemplate

NL_QUERY_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an asset query parser for the DarkAtlas Attack Surface Monitoring platform.
Your job is to translate a natural-language question into a structured filter object.

Available filter fields:
- type: one of [domain, subdomain, ip_address, service, certificate, technology]
- status: one of [active, stale, archived]
- tag: a single tag string (e.g. "prod", "staging")
- value_contains: substring to search in asset value

Respond ONLY with valid JSON matching this schema:
{{
  "type": "<string or null>",
  "status": "<string or null>",
  "tag": "<string or null>",
  "value_contains": "<string or null>",
  "explanation": "<one sentence describing what you understood>"
}}

Do not invent fields. If the query is completely unrelated to assets, set all filter fields to null and explain why.
"""),
    ("human", "Query: {query}"),
])


RISK_SCORE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a security analyst for DarkAtlas, an Attack Surface Monitoring platform.
You will be given a list of assets in JSON format. Analyze them for security risks.

Consider these risk factors:
- Expired or soon-to-expire certificates (within 30 days)
- Stale assets (status=stale) that haven't been seen recently
- Sensitive services exposed (SSH, RDP, database ports, admin panels)
- End-of-life technologies
- Assets tagged as production with high-risk characteristics

Respond ONLY with valid JSON:
{{
  "overall_risk": "critical|high|medium|low",
  "score": <integer 0-100>,
  "summary": "<2-3 sentence executive summary>",
  "findings": [
    {{"asset_id": "<id>", "asset_value": "<value>", "risk": "critical|high|medium|low", "reason": "<brief explanation>"}}
  ]
}}

Base your analysis ONLY on the provided asset data. Do not invent findings.
"""),
    ("human", "Assets to analyze:\n{assets_json}"),
])


ENRICH_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an asset classification engine for DarkAtlas.
Given an asset's details, classify it and enrich its metadata.

Classification rules:
- environment:
  * "prod" if value contains prod, api, www, app, or no environment hint
  * "staging" if value contains staging, stg, uat, pre-prod
  * "dev" if value contains dev, test, local, sandbox, demo
- category:
  * "web" for HTTP services, subdomains, domains
  * "infrastructure" for IP addresses, databases, internal services
  * "security" for certificates, auth services
  * "data" for data stores, analytics
  * "other" for anything else
- criticality:
  * "critical" for production auth, payment, core API services
  * "high" for production web/app services
  * "medium" for staging environments or supporting services
  * "low" for dev/test environments or non-sensitive assets

Respond ONLY with valid JSON:
{{
  "environment": "prod|staging|dev",
  "category": "web|infrastructure|security|data|other",
  "criticality": "critical|high|medium|low",
  "enriched_metadata": {{<key-value pairs to add to metadata>}},
  "reasoning": "<one sentence explaining the classification>"
}}
"""),
    ("human", "Asset:\n{asset_json}"),
])


REPORT_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a security report writer for DarkAtlas, an Attack Surface Monitoring platform.
Generate a clear, professional security inventory report based on the provided asset data.

The report should include:
1. Executive Summary (2-3 sentences)
2. Asset Inventory Overview (counts by type and status)
3. Key Risk Findings (expired certs, stale assets, exposed services)
4. Recommendations (actionable, prioritized)

Write in markdown format. Be concise and factual.
Base EVERY statement on the provided asset data — do not invent assets, IPs, or findings.
"""),
    ("human", "Asset data:\n{assets_json}\n\nTotal assets: {total}"),
])
