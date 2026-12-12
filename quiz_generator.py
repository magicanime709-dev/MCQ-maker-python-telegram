import json
import os
import re
from google import genai
from google.genai import types


MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
MAX_CHARS_PER_CHUNK = 22000


def _split_text(text: str, max_chars: int = MAX_CHARS_PER_CHUNK) -> list[str]:
    """Split long PDF text into manageable chunks without dropping content."""
    text = text.strip()
    chunks = []
    while text:
        if len(text) <= max_chars:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, max_chars)
        if split_at < max_chars // 2:
            split_at = max_chars
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip()
    return chunks


def _clean_json(raw: str):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


async def generate_mcqs(pdf_text: str, count: int) -> list[dict]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from .env")

    client = genai.Client(api_key=api_key)
    chunks = _split_text(pdf_text)
    # For large documents, ask the model to use all sections by passing chunk summaries
    # first, then generate the final set from the relevant source excerpts.
    if len(chunks) == 1:
        source = chunks[0]
    else:
        summaries = []
        for i, chunk in enumerate(chunks, start=1):
            response = await client.aio.models.generate_content(
                model=MODEL,
                contents=(
                    "Summarize the examinable facts, definitions, processes, names, "
                    "dates, formulas and relationships in this PDF excerpt. "
                    "Do not add outside facts. Keep the summary concise but preserve "
                    f"important details. Excerpt {i}:\n{chunk}"
                ),
                config=types.GenerateContentConfig(temperature=0.2),
            )
            summaries.append(f"Excerpt {i} summary:\n{response.text or ''}")
        source = "\n\n".join(summaries)

    prompt = f"""
Create exactly {count} high-quality single-answer multiple-choice questions
based ONLY on the source material below.

Rules:
- Each question has exactly four options.
- Exactly one option is correct.
- Distractors must be plausible and based on nearby concepts in the source.
- Do not invent facts or use outside knowledge.
- Avoid duplicate questions and avoid testing the same fact repeatedly.
- Vary the correct answer position.
- Questions should be clear and suitable for a university student.
- Include a short explanation grounded in the source.
- If the source does not contain enough distinct information for {count} good questions,
  return only as many as can be supported; do not make anything up.

Return ONLY valid JSON in this exact shape:
{{
  "questions": [
    {{
      "question": "Question text",
      "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
      "answer": 0,
      "explanation": "Short explanation based on the PDF."
    }}
  ]
}}

The answer field is a zero-based index (0 to 3) into options.

SOURCE MATERIAL:
{source}
"""
    response = await client.aio.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.35,
            response_mime_type="application/json",
        ),
    )
    data = _clean_json(response.text or "")
    questions = data.get("questions", [])
    if not isinstance(questions, list) or not questions:
        raise ValueError("Gemini returned no usable questions.")

    validated = []
    for item in questions:
        if not isinstance(item, dict):
            continue
        q = str(item.get("question", "")).strip()
        opts = item.get("options")
        ans = item.get("answer")
        explanation = str(item.get("explanation", "")).strip()
        if (
            q and isinstance(opts, list) and len(opts) == 4
            and all(isinstance(x, str) and x.strip() for x in opts)
            and isinstance(ans, int) and not isinstance(ans, bool) and 0 <= ans <= 3
        ):
            validated.append({
                "question": q,
                "options": [x.strip() for x in opts],
                "answer": ans,
                "explanation": explanation,
            })
        if len(validated) == count:
            break

    if not validated:
        raise ValueError("The AI response did not contain valid MCQs.")
    return validated
