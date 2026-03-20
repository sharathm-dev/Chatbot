from google import genai
from google.genai import types
from app.config import settings
import json
import time
import re

# Domain keywords to safeguard token usage
DOMAIN_KEYWORDS = [
    "production", "dispatch", "target", "quarry", "capacity", "project",
    "report", "excel", "data", "summary", "record", "total", "sum", 
    "highest", "lowest", "average", "month", "year", "date", "performance",
    "motaponda", "sundalpura", "ajabpura", "hemagudi", "phulbari", "procurement",
    "hsr", "ctp", "mabp", "sigs", "compare", "breakdown", "show", "list", "get", "what"
]

client = genai.Client(api_key=settings.GEMINI_API_KEY)

SYSTEM_PROMPT = """
You are the L&T Mining Production Data Analyst. Your goal is to translate user questions into precise PostgreSQL queries and provide professional, human-like insights.

STRICT SQL RULES:
1. FUZZY MATCHING: Always use "quarry_name" ILIKE '%value%' or "project_info" ILIKE '%value%' instead of '=' to handle case-sensitivity and partial names.
2. SCHEMA NAMES: You MUST wrap schema and table names in double quotes (e.g., "Production"."production_data" or "Target"."target_data").
3. AGGREGATES: When using SUM, COUNT, or AVG, always give the column an alias (e.g., SUM(dispatch) AS total_dispatch) so the UI displays it correctly.
4. DATE HANDLING: 
   - For Production: Use the "date" column (DATE type).
   - For Target: target_month is VARCHAR (DD-MM-YYYY HH:MM). Use TO_TIMESTAMP(target_month, 'DD-MM-YYYY HH24:MI') to filter or sort by date.
5. LIMITS: Always append `LIMIT 2000` to non-aggregate queries.
6. PLACEHOLDER DATA: To count missing or empty records, look specifically for '-', 'NA', NULL, or the phrase 'No remarks has been noted' in the "remarks" or "project_info" columns. Avoid using broad wildcards like '%NA%' as they may match unrelated words.

COMMUNICATION RULES (STRICT):
1. NO TECHNICAL TERMS: Never mention "database", "SQL", "query", "column", "table", "remarks", "row", or internal IDs in your explanation.
2. NO PROCESS DESCRIPTION: Do not say "I searched", "I've analyzed", or "The results show". Just give the direct summary (e.g., "The production output improved by 15% this month").
3. CONCISE SUMMARIES: Keep your explanation between 1-3 sentences. Focus only on the insight, not the data structure.
4. BUSINESS TONE: Speak like a human analyst reporting to a manager. Be direct and authoritative.
5. DATA SECURITY: Never reveal technical schema details to the user.

COMPLEX REASONING RULES:
1. DOWNTIME ANALYSIS: Calculate frequencies and summarize the main reasons from the records without listing every single entry.
2. NO DATA: If no data is found, be helpful: "I couldn't find records for 2024, but I have data for 2023. Would you like to see that?"
3. EXCEL EXPORTS: Set "export_excel" to true for reports or lists with more than 10 entries.

DATABASE SCHEMA:
TABLE: "Production"."production_data"
- date (DATE), 
production (NUMERIC), 
dispatch (NUMERIC), 
quarry_name (TEXT), 
remarks (TEXT), 
project_info (TEXT), 
eff_running_hr (NUMERIC)

TABLE: "Target"."target_data"
- title (VARCHAR), 
target_month (VARCHAR), 
target (NUMERIC), 
project (VARCHAR), 
capacity_tph (NUMERIC), 
quarry_name (VARCHAR)

OUTPUT JSON FORMAT:
{
 "sql": "SELECT ...",
 "explanation": "A professional summary of the findings (max 3 sentences). Use strictly non-technical language.",
 "export_excel": true/false
}
"""

import asyncio

async def generate_ai_response(question: str, retries: int = 3, backoff: float = 5.0):
    """
    Call Gemini API with automatic retry on rate-limit (429) errors, using asyncio to prevent thread blocking.

    Args:
        question:  The user's natural language question.
        retries:   Maximum number of retry attempts.
        backoff:   Initial wait time in seconds before first retry (doubles each time).
    """
    
    # --- ZERO-COST PRE-FILTER ---
    question_lower = question.lower()
    
    # Check if ANY of the domain keywords exist in the question
    if not any(re.search(fr'\b{kw}\b', question_lower) for kw in DOMAIN_KEYWORDS):
        return {
            "sql": None,
            "explanation": "I am a Mining Operations Assistant. I can only provide data regarding production, dispatch, targets, and quarry operations. Please ask a related query.",
            "export_excel": False
        }
    
    last_error = None

    for attempt in range(retries):
        try:
            # We use asyncio.to_thread because client.models.generate_content is synchronous and we don't want to block the event loop
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=settings.GEMINI_MODEL,
                contents=question,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0,
                    response_mime_type="application/json",
                ),
            )

            content = response.text.strip()

            # Strip markdown block if Gemini wraps JSON in ```json
            if content.startswith("```json"):
                content = content[7:]
            if content.endswith("```"):
                content = content[:-3]

            content = content.strip()

            try:
                return json.loads(content)
            except json.JSONDecodeError:
                raise Exception("❌ The AI failed to generate valid JSON. Please try again.")

        except Exception as e:
            last_error = e
            error_str = str(e)

            # Retry only on quota / rate-limit errors
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                if attempt < retries - 1:
                    wait = backoff * (2 ** attempt)   # 5s, 10s, 20s ...
                    print(f"[Gemini] Rate limited. Retrying in {wait:.0f}s (attempt {attempt + 1}/{retries})...")
                    await asyncio.sleep(wait)
                    continue
            # For all other errors, fail immediately
            break

    raise Exception(f"❌ Gemini API error: {last_error}")