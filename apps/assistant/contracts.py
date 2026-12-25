from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class AssistantResponse:
    content: str
    intent: str
    requirements: dict[str, str] = field(default_factory=dict)
    proposed_action: str | None = None
    executed_action: Literal[None] = None
    mode: str = "guided"


@dataclass(frozen=True)
class ResearchResult:
    title: str
    url: str
    snippet: str
    observed_at: str

