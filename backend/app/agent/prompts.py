"""
Prompts for every agent node.
Centralised here so they're easy to iterate on without touching node logic.
"""

CLASSIFIER_PROMPT = """You are classifying a business document uploaded by an Indian freelancer or agency.

Document text:
<document>
{text}
</document>

Classify this document. Respond with ONLY valid JSON, no markdown, no explanation:
{{
  "intent": "<one of: new_project | project_update | payment_discussion | invoice_request | unclear>",
  "summary": "<one sentence describing what this document is about>"
}}

Intent definitions:
- new_project: First contact or project brief for a new engagement
- project_update: Follow-up on an existing project (revisions, status, scope change)
- payment_discussion: Discussion about payment, invoicing, or advance
- invoice_request: Explicit request to send or follow up on an invoice
- unclear: Cannot determine intent with confidence
"""


EXTRACTOR_PROMPT = """You are extracting structured business information from a document for an Indian freelancer's CRM.

Document type: {doc_type}
Document intent: {intent}

Past context about this client / project (may be empty):
<memory>
{context}
</memory>

Document text:
<document>
{text}
</document>

Extract all available information. Respond with ONLY valid JSON conforming to this schema:
{{
  "client": {{
    "name": "<full name or null>",
    "company": "<company name or null>",
    "phone": "<phone number with country code or null>",
    "email": "<email or null>",
    "address": "<address or null>",
    "gst_details": "<GSTIN or other GST details or null>"
  }},
  "project": {{
    "title": "<short project title or null>",
    "scope_summary": "<2-3 sentence scope description or null>",
    "budget": <number in INR or null>,
    "currency": "INR",
    "advance_percent": <number 0-100 or null>,
    "advance_amount": <number or null>,
    "payment_terms": "<payment schedule or terms or null>",
    "deadline": "<YYYY-MM-DD or null>",
    "start_date": "<YYYY-MM-DD or null>",
    "end_date": "<YYYY-MM-DD or null>",
    "deliverables": [
      {{
        "title": "<deliverable name>",
        "description": "<details or null>",
        "due_date": "<YYYY-MM-DD or null>"
      }}
    ]
  }},
  "confidence": <0.0 to 1.0 — how complete and clear the extracted data is>,
  "needs_human_review": <true if critical info is missing or ambiguous>,
  "raw_notes": "<anything you noticed that didn't fit the schema, or null>"
}}

Rules:
- Use null for any field you cannot extract with reasonable confidence
- Phone numbers: include country code (e.g. +919876543210)
- Dates: convert natural language ("end of Jan", "31st") to YYYY-MM-DD using context clues
- Budget: extract the TOTAL project value, not the advance amount
- Keep the total budget, advance amount/percent, and payment terms as separate fields
- Put the agreed final delivery date in deadline and end_date when both mean the same date
- If the document is in Hindi or mixed Hindi/English, extract correctly
- Do not invent information — only extract what is explicitly stated
"""


PLANNER_PROMPT = """You are deciding which actions an AI agent should take based on extracted business data.

Extraction result:
{extraction_json}

Confidence: {confidence}
Needs human review: {needs_review}
Document intent: {intent}

Available tools (in suggested execution order):
- create_client: Create or update client record in CRM
- create_project: Create project with scope and budget
- create_deliverables: Add deliverable items to a project

Rules:
- If confidence < 0.4 or needs_human_review is true: return only ["flag_for_review"]
- If client data exists: always include create_client
- If project data exists with title: include create_project after create_client
- If deliverables exist: include create_deliverables after create_project
- Do not include tools that are not listed above

Respond with ONLY valid JSON:
{{
  "tools": ["<tool_name>", ...]
}}
"""


SUMMARISER_PROMPT = """You are summarising what an AI agent just did for a freelancer's dashboard.

Actions taken:
{actions_json}

Extraction:
{extraction_json}

Write a single short paragraph (2-3 sentences max) in plain English summarising:
1. What was found in the document
2. What records were created, updated, reused, or skipped based on each action's output
3. Any flags or items needing attention

Tone: direct, no fluff. Write as if you're a smart assistant reporting to your boss.
Do not use bullet points. Do not start with "I".
"""
