"""Built-in AI-callable tools wired via a JSON-driven Strategy map."""

import json
import statistics
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from agentic_platform.core.schemas import ToolDefinition

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_TEXT_MODE_STRATEGIES: dict[str, Callable[[str], str]] = {
    "normalize": lambda s: s,
    "lowercase": str.lower,
    "uppercase": str.upper,
}


@lru_cache(maxsize=1)
def _load_research_catalog() -> tuple[dict[str, Any], ...]:
    """Lazily load sample research catalog entries from JSON data."""
    items = json.loads((_DATA_DIR / "research_catalog.json").read_text(encoding="utf-8"))
    return tuple(items)


async def _dataset_summary(args: dict[str, Any]) -> dict[str, Any]:
    """Compute descriptive statistics for a numeric research dataset."""
    values = [float(v) for v in args["values"]]
    return {
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "mean": round(statistics.mean(values), 4),
        "median": round(statistics.median(values), 4),
    }


async def _text_transform(args: dict[str, Any]) -> dict[str, Any]:
    """Normalize and transform text using the selected mode strategy."""
    cleaned = " ".join(args["text"].split())
    transform_fn = _TEXT_MODE_STRATEGIES[args.get("mode", "normalize")]
    transformed = transform_fn(cleaned)
    return {
        "transformed_text": transformed,
        "word_count": len(transformed.split()) if transformed else 0,
        "char_count": len(transformed),
    }


async def _citation_lookup(args: dict[str, Any]) -> dict[str, Any]:
    """Look up public-sector research references by topic keyword."""
    topic = args["topic"].strip().lower()
    matches = [
        item
        for item in _load_research_catalog()
        if topic in item["title"].lower() or any(topic in tag for tag in item["tags"])
    ]
    return {"query": args["topic"], "matches": matches, "total": len(matches)}


async def _transform_research_records(args: dict[str, Any]) -> dict[str, Any]:
    """Normalize heterogeneous research records into a canonical platform schema."""
    normalized = [
        {
            "record_id": str(rec.get("id") or f"REC-{idx:04d}"),
            "normalized_title": " ".join(str(rec["title"]).split()),
            "authors": [str(a).strip() for a in (rec.get("authors") or []) if str(a).strip()],
            "published_year": rec.get("year"),
            "tags": sorted(
                {str(t).strip().lower() for t in (rec.get("tags") or []) if str(t).strip()}
            ),
        }
        for idx, rec in enumerate(args["records"], start=1)
    ]
    return {"count": len(normalized), "records": normalized}


TOOL_STRATEGIES: dict[str, ToolHandler] = {
    "dataset_summary": _dataset_summary,
    "text_transform": _text_transform,
    "citation_lookup": _citation_lookup,
    "transform_research_records": _transform_research_records,
}


def load_default_tools(
    definitions_path: Path | None = None,
) -> tuple[tuple[ToolDefinition, ToolHandler], ...]:
    """Load JSON tool contracts and bind each to its execution strategy."""
    path = definitions_path or (_DATA_DIR / "tool_definitions.json")
    raw_items = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        (ToolDefinition.model_validate(item), TOOL_STRATEGIES[item["name"]])
        for item in raw_items
    )
