"""JSON file handler: anonymize_json.

Parses JSON, recursively walks the structure.  String leaf values are
anonymized; dict keys, numbers, booleans, and null are left unchanged.
Output is pretty-printed with indent=2, ensure_ascii=False.
"""

from __future__ import annotations

import json
from pathlib import Path

from pii_shield.fileio._common import _read_text, _write_text, AnonFileResult


def anonymize_json(path_in, path_out, anonymizer, vault) -> AnonFileResult:
    """Anonymize PII in a JSON file, preserving structure.

    Walks recursively: strings are anonymized, dict/lists are recursed,
    everything else is left as-is.  Dict keys are NOT anonymized.

    Args:
        path_in: Input JSON path.
        path_out: Output (anonymized) JSON path.
        anonymizer: Anonymizer instance.
        vault: Vault instance.

    Returns:
        AnonFileResult with total replaced count and entity breakdown.
    """
    text = _read_text(Path(path_in))
    obj = json.loads(text)

    total_replaced = 0
    total_entities: dict[str, int] = {}

    def walk(node):
        nonlocal total_replaced, total_entities
        if isinstance(node, str):
            result = anonymizer.anonymize(node, vault)
            total_replaced += result.replaced
            for etype, count in result.entities.items():
                total_entities[etype] = total_entities.get(etype, 0) + count
            return result.text
        elif isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        elif isinstance(node, list):
            return [walk(item) for item in node]
        else:
            return node

    anon_obj = walk(obj)
    anon_text = json.dumps(anon_obj, indent=2, ensure_ascii=False)
    _write_text(Path(path_out), anon_text)

    return AnonFileResult(replaced=total_replaced, entities=total_entities)
