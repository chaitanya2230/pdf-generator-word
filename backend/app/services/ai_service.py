"""
Optional AI integration service.
Used strictly for assisting with:
  - Detecting placeholders & understanding uploaded templates
  - Suggesting Excel/CSV column-to-placeholder mappings
  - Identifying missing fields
AI NEVER invents candidate data or alters contractual content.
The core document generation engine works 100% offline with zero AI API keys.
"""
from __future__ import annotations

import json
from typing import Any
import httpx

from .data_importer import auto_map_columns


async def suggest_column_mapping(
    columns: list[str],
    placeholders: list[str],
    sample_rows: list[dict[str, Any]],
    settings: dict[str, Any],
) -> dict[str, Any]:
    # Always start with deterministic local heuristic mapping
    heuristic_mapping = auto_map_columns(columns, placeholders)

    provider = str(settings.get("ai_provider") or "none").lower()
    api_key = str(settings.get("ai_api_key") or "").strip()
    if provider == "none" or not api_key:
        return {
            "source": "heuristic",
            "mapping": heuristic_mapping,
            "missing_placeholders": [p for p in placeholders if p not in heuristic_mapping],
            "note": "Mapped deterministically offline (no external AI API configured).",
        }

    prompt = (
        "You are assisting a document automation system. Map spreadsheet columns to template placeholders.\n"
        f"Template placeholders: {json.dumps(placeholders)}\n"
        f"Spreadsheet columns: {json.dumps(columns)}\n"
        f"Sample rows (first 2): {json.dumps(sample_rows[:2])}\n"
        "Return ONLY valid JSON mapping placeholder -> exact column name (omit if no match)."
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if provider == "openai":
                model = settings.get("ai_model") or "gpt-4o-mini"
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0,
                        "response_format": {"type": "json_object"},
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                ai_map = json.loads(content)
            elif provider == "gemini":
                model = settings.get("ai_model") or "gemini-2.0-flash"
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
                    },
                )
                resp.raise_for_status()
                content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                ai_map = json.loads(content)
            else:
                ai_map = {}

        valid_cols = set(columns)
        merged = dict(heuristic_mapping)
        for ph in placeholders:
            if ph in ai_map and ai_map[ph] in valid_cols:
                merged[ph] = ai_map[ph]

        return {
            "source": f"ai:{provider}",
            "mapping": merged,
            "missing_placeholders": [p for p in placeholders if p not in merged],
            "note": f"Enhanced mapping using {provider}.",
        }
    except Exception as exc:
        return {
            "source": "heuristic_fallback",
            "mapping": heuristic_mapping,
            "missing_placeholders": [p for p in placeholders if p not in heuristic_mapping],
            "note": f"AI provider call failed ({exc}); used offline deterministic mapping.",
        }
