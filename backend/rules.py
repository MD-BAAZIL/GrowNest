from typing import Literal
from pydantic import BaseModel, Field, model_validator

Phase = Literal[
    "New",
    "Calling",
    "Waiting",
    "Nurturing",
    "Callback",
    "Interested",
    "Closed",
    "Review",
]
Trigger = Literal[
    "lead_created",
    "interested",
    "callback",
    "no_answer",
    "inactive",
    "declined",
    "unknown",
]
Action = Literal[
    "call", "followup", "reactivate", "callback", "handoff", "review", "finish"
]


class Rule(BaseModel):
    trigger: Trigger
    phase: Phase | Literal["*"] = "*"
    product: str = ""
    language: str = ""
    action: Action
    delay_minutes: int = Field(0, ge=0, le=525600)
    retries: int = Field(2, ge=0, le=8)


class Config(BaseModel):
    default_team: str = Field("General", min_length=1, max_length=80)
    product_teams: dict[str, str] = Field(default_factory=dict)
    language_teams: dict[str, str] = Field(default_factory=dict)
    representatives: dict[str, str] = Field(default_factory=dict)
    auto_reminders: bool = True
    reminder_minutes: int = Field(30,ge=1,le=525600)
    auto_reactivation: bool = True
    inactivity_minutes: int = Field(2880, ge=1, le=525600)
    rules: list[Rule] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def start(self):
        if not any(
            r.trigger == "lead_created"
            and r.phase in ("New", "*")
            and not r.product
            and not r.language
            for r in self.rules
        ):
            raise ValueError("Provide an unconditional start rule for a new lead")
        return self


DEFAULT = Config(
    product_teams={"Website": "Web solutions", "Commerce": "Retail solutions"},
    representatives={
        "Web solutions": "Asha",
        "Retail solutions": "Kavin",
        "General": "Priya",
    },
    rules=[
        Rule(trigger=t, action=a, delay_minutes=d)
        for t, a, d in [
            ("lead_created", "call", 0),
            ("interested", "handoff", 0),
            ("callback", "callback", 0),
            ("no_answer", "followup", 1),
            ("inactive", "reactivate", 0),
            ("declined", "finish", 0),
            ("unknown", "review", 0),
        ]
    ],
)
