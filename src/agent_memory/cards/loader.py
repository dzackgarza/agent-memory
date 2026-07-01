from __future__ import annotations

from importlib import resources
from pathlib import Path

import yaml
from pydantic import BaseModel

from agent_memory.cards.config import CardSystemConfig
from agent_memory.cards.factory import build_card_models

_CARDS_SCHEMA_PATH = "cards.yaml"


def _load_cards_payload(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    payload = yaml.safe_load(raw)
    if not isinstance(payload, dict):
        # Local import breaks the operations->loader import cycle; operations is always
        # fully loaded by the time a card command reaches this runtime path.
        from agent_memory.operations import MalformedMemoryError

        raise MalformedMemoryError(path, "card schema must be a top-level mapping")
    return payload


def _defaults_payload() -> dict:
    return _load_cards_payload(Path(str(resources.files("agent_memory.defaults").joinpath(_CARDS_SCHEMA_PATH))))


def load_card_system_config(vault: Path | None = None, project_id: str | None = None) -> CardSystemConfig:
    if vault is not None:
        candidates = [vault / "_meta" / _CARDS_SCHEMA_PATH]
        if project_id is not None:
            candidates.insert(0, vault / "projects" / project_id / "_meta" / _CARDS_SCHEMA_PATH)
        for candidate in candidates:
            if candidate.is_file():
                payload = _load_cards_payload(candidate)
                # A file that declares card_types is a complete schema and replaces the
                # defaults outright (historical behavior). A partial file that omits it is
                # an overlay: it inherits the packaged defaults and only overrides the keys
                # it names, so a project can flip a single policy key (e.g.
                # enforce_sibling_ordering for a DAG-style plan graph) without duplicating
                # the whole schema.
                if "card_types" not in payload:
                    payload = {**_defaults_payload(), **payload}
                return CardSystemConfig.model_validate(payload)

    return CardSystemConfig.model_validate(_defaults_payload())


def load_card_models() -> dict[str, type[BaseModel]]:
    return build_card_models(load_card_system_config())
