"""Turns a Pydantic model into the kind of JSON Schema that strict structured output expects."""

from typing import Any

from pydantic import BaseModel

# Not "description": Pydantic fills it with our docstrings, which are notes for developers.
KEPT = {"type", "enum", "const"}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Every field required, no extra fields, and nested models written out in place of $ref.

    Fields keep their order, so the model fills them in the order the class lists them.
    """
    full = model.model_json_schema()
    return _tighten(full, full.get("$defs", {}))


def _tighten(node: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in node:
        return _tighten(definitions[node["$ref"].rsplit("/", 1)[-1]], definitions)
    result = {key: value for key, value in node.items() if key in KEPT}
    if "anyOf" in node:
        result["anyOf"] = [_tighten(option, definitions) for option in node["anyOf"]]
    if "items" in node:
        result["items"] = _tighten(node["items"], definitions)
    if node.get("type") == "object":
        properties = node.get("properties", {})
        result["properties"] = {
            name: _tighten(child, definitions) for name, child in properties.items()
        }
        result["required"] = list(properties)
        result["additionalProperties"] = False
    return result
