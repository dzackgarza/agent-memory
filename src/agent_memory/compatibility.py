from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from importlib import resources
from importlib.metadata import version
from typing import Final


BOOTSTRAP_COMMAND: Final = "uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory"
CAPABILITY_PATTERN: Final = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


@dataclass(frozen=True)
class CapabilityId:
    value: str

    def __post_init__(self) -> None:
        if CAPABILITY_PATTERN.fullmatch(self.value) is None:
            raise ValueError("capability IDs must be nonempty kebab identifiers")

    @classmethod
    def parse(cls, value: str) -> CapabilityId | None:
        return cls(value) if CAPABILITY_PATTERN.fullmatch(value) else None


@dataclass(frozen=True)
class CompatibilityDefinition:
    card_schema_revision: str
    guidance_revision: str
    capabilities: tuple[CapabilityId, ...]


@dataclass(frozen=True)
class CapabilityManifest:
    package_version: str
    card_schema_revision: str
    guidance_revision: str
    capabilities: tuple[CapabilityId, ...]

    def render_json(self) -> str:
        return json.dumps(
            {
                "package_version": self.package_version,
                "card_schema_revision": self.card_schema_revision,
                "guidance_revision": self.guidance_revision,
                "capabilities": [capability.value for capability in self.capabilities],
            }
        )


def load_compatibility_definition() -> CompatibilityDefinition:
    resource = resources.files("agent_memory.defaults").joinpath("compatibility.toml")
    payload = tomllib.loads(resource.read_text(encoding="utf-8"))
    return CompatibilityDefinition(
        card_schema_revision=payload["card_schema_revision"],
        guidance_revision=payload["guidance_revision"],
        capabilities=tuple(CapabilityId(value) for value in payload["capabilities"]),
    )


DEFINITION: Final = load_compatibility_definition()
MANIFEST: Final = CapabilityManifest(
    package_version=version("agent-memory"),
    card_schema_revision=DEFINITION.card_schema_revision,
    guidance_revision=DEFINITION.guidance_revision,
    capabilities=DEFINITION.capabilities,
)


@dataclass(frozen=True)
class HelpInvocation:
    pass


@dataclass(frozen=True)
class VersionInvocation:
    required_capability: CapabilityId | None


@dataclass(frozen=True)
class OperationalInvocation:
    arguments: list[str]


@dataclass(frozen=True)
class LegacyInvocation:
    diagnostic: str


@dataclass(frozen=True)
class MissingCapability:
    capability: CapabilityId


@dataclass(frozen=True)
class MalformedStaticRequest:
    diagnostic: str


type Invocation = HelpInvocation | VersionInvocation | OperationalInvocation | LegacyInvocation | MissingCapability | MalformedStaticRequest


def classify_invocation(arguments: list[str]) -> Invocation:
    if arguments and arguments[0] == "--version":
        return classify_version_invocation(arguments)
    if "--require-capability" in arguments:
        return MalformedStaticRequest("--require-capability requires --version --format json.")
    if "--help" in arguments or "-h" in arguments:
        return HelpInvocation()
    if len(arguments) == 3 and arguments[:2] == ["retrieve", "-k"]:
        return LegacyInvocation(
            f"legacy command 'agent-memory retrieve -k {arguments[2]}'; use '{BOOTSTRAP_COMMAND} retrieve {arguments[2]}'."
        )
    if arguments[:2] == ["plan", "list"]:
        return LegacyInvocation(f"legacy command 'agent-memory plan list'; use '{BOOTSTRAP_COMMAND} list --type plan'.")
    if arguments[:2] == ["inspect", "paths"] and "--kind" not in arguments:
        return LegacyInvocation(
            f"inspect paths requires --kind; use '{BOOTSTRAP_COMMAND} inspect paths --scope both --kind all --format json'."
        )
    return OperationalInvocation(arguments)


def classify_version_invocation(arguments: list[str]) -> VersionInvocation | MissingCapability | MalformedStaticRequest:
    if len(arguments) == 3 and arguments == ["--version", "--format", "json"]:
        return VersionInvocation(required_capability=None)
    if len(arguments) != 5 or arguments[:4] != ["--version", "--format", "json", "--require-capability"]:
        return MalformedStaticRequest("--version requires --format json and an optional --require-capability ID.")
    capability = CapabilityId.parse(arguments[4])
    if capability is None:
        return MalformedStaticRequest("--require-capability ID must be a nonempty kebab identifier.")
    if capability not in MANIFEST.capabilities:
        return MissingCapability(capability)
    return VersionInvocation(required_capability=capability)


def missing_capability_diagnostic(capability: CapabilityId) -> str:
    return (
        f"agent-memory {MANIFEST.package_version} does not provide required capability {capability.value!r}.\n"
        f"Run: {BOOTSTRAP_COMMAND}"
    )
