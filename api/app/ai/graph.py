"""LangGraph pipeline:  generate → validate → (revise → validate)? → finalize.

- generate:  OpenAI structured output (title, caption, hashtags, CTA, image prompt)
- validate:  deterministic rule checks + optional LLM compliance review vs verified facts
- revise:    one automatic rewrite if blocking (high-severity) claims were found
- finalize:  normalise hashtags and enforce platform limits
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai import prompts
from app.ai.claim_validator import has_blocking_flags, validate_claims
from app.config import get_settings
from app.errors import AppError

log = logging.getLogger(__name__)

MAX_AUTO_REVISIONS = 1


class GeneratedContent(BaseModel):
    title: str = Field(description="3-8 word internal title")
    caption: str = Field(description="Post body without hashtags")
    hashtags: list[str] = Field(description="8-15 hashtags, each starting with #")
    cta: str = Field(description="Short call to action")
    image_prompt: str = Field(description="One-sentence image idea")


class ReviewFlag(BaseModel):
    text: str = Field(description="The exact problematic phrase")
    reason: str = Field(description="Why it is unsupported")
    severity: Literal["low", "medium", "high"]


class ClaimReview(BaseModel):
    flags: list[ReviewFlag]


@dataclass
class Brief:
    business_name: str
    industry: str
    description: str
    verified_facts: list[str]
    topic: str
    audience: str
    tone: str
    platforms: list[str]
    location: str | None = None
    extra_instructions: str | None = None


@dataclass
class GenerationResult:
    content: GeneratedContent
    flags: list[dict]
    auto_revised: bool
    model: str
    steps: list[str] = field(default_factory=list)


class State(TypedDict, total=False):
    brief: Brief
    instruction: str | None
    previous: GeneratedContent | None
    content: GeneratedContent
    flags: list[dict]
    revisions: int
    steps: list[str]


def _facts_block(facts: list[str]) -> str:
    return "\n".join(f"- {f}" for f in facts) if facts else "- (none provided: make no factual claims)"


def post_text(c: GeneratedContent) -> str:
    return f"{c.caption}\n{c.cta}\n{' '.join(c.hashtags)}"


class ContentPipeline:
    def __init__(self, llm: ChatOpenAI, *, llm_review: bool = True):
        self.llm = llm
        self.llm_review = llm_review
        self.writer = llm.with_structured_output(GeneratedContent)
        self.reviewer = llm.with_structured_output(ClaimReview)
        self.graph = self._build()

    # ---- nodes ----
    def _generate(self, state: State) -> State:
        b = state["brief"]
        user = prompts.GENERATE_USER.format(
            name=b.business_name,
            industry=b.industry,
            location=f", {b.location}" if b.location else "",
            description=b.description or "-",
            facts=_facts_block(b.verified_facts),
            topic=b.topic,
            audience=b.audience,
            tone=b.tone,
            platforms=", ".join(b.platforms),
            extra=f"EXTRA INSTRUCTIONS: {b.extra_instructions}" if b.extra_instructions else "",
        )
        prev, instruction = state.get("previous"), state.get("instruction")
        if prev is not None and instruction:
            user += prompts.REVISION_BLOCK.format(
                caption=prev.caption, cta=prev.cta, hashtags=" ".join(prev.hashtags), instruction=instruction
            )
        elif instruction:
            user += f"\nADDITIONAL DIRECTION: {instruction}"
        content = self.writer.invoke([SystemMessage(prompts.GENERATE_SYSTEM), HumanMessage(user)])
        return {"content": content, "steps": [*state.get("steps", []), "generate"]}

    def _validate(self, state: State) -> State:
        b, c = state["brief"], state["content"]
        flags = validate_claims(post_text(c), b.verified_facts)
        if self.llm_review:
            try:
                review = self.reviewer.invoke(
                    [
                        SystemMessage(prompts.REVIEW_SYSTEM),
                        HumanMessage(
                            prompts.REVIEW_USER.format(
                                facts=_facts_block(b.verified_facts),
                                description=b.description or "-",
                                post=post_text(c),
                            )
                        ),
                    ]
                )
                known = {f["text"].lower() for f in flags}
                for f in review.flags:
                    if not any(f.text.lower() in k or k in f.text.lower() for k in known):
                        flags.append({**f.model_dump(), "source": "ai"})
            except Exception as exc:  # review is best-effort; rules still apply
                log.warning("LLM claim review failed: %s", exc)
        return {"flags": flags, "steps": [*state.get("steps", []), "validate"]}

    def _revise(self, state: State) -> State:
        issues = "; ".join(
            f"“{f['text']}” ({f['reason']})" for f in state["flags"] if f["severity"] == "high"
        )
        new_state = self._generate(
            {
                **state,
                "previous": state["content"],
                "instruction": prompts.FIX_INSTRUCTION.format(issues=issues),
            }
        )
        return {
            "content": new_state["content"],
            "revisions": state.get("revisions", 0) + 1,
            "steps": [*state.get("steps", []), "revise"],
        }

    def _finalize(self, state: State) -> State:
        c = state["content"]
        tags: list[str] = []
        for t in c.hashtags:
            t = "#" + t.strip().lstrip("#").replace(" ", "")
            if len(t) > 1 and t.lower() not in {x.lower() for x in tags}:
                tags.append(t)
        c = c.model_copy(update={"hashtags": tags[:30], "caption": c.caption.strip(), "cta": c.cta.strip()})
        return {"content": c, "steps": [*state.get("steps", []), "finalize"]}

    @staticmethod
    def _route(state: State) -> str:
        if has_blocking_flags(state.get("flags", [])) and state.get("revisions", 0) < MAX_AUTO_REVISIONS:
            return "revise"
        return "finalize"

    def _build(self):
        g = StateGraph(State)
        g.add_node("generate", self._generate)
        g.add_node("validate", self._validate)
        g.add_node("revise", self._revise)
        g.add_node("finalize", self._finalize)
        g.add_edge(START, "generate")
        g.add_edge("generate", "validate")
        g.add_conditional_edges("validate", self._route, {"revise": "revise", "finalize": "finalize"})
        g.add_edge("revise", "validate")
        g.add_edge("finalize", END)
        return g.compile()

    def run(self, brief: Brief, *, instruction: str | None = None, previous: GeneratedContent | None = None):
        out = self.graph.invoke(
            {"brief": brief, "instruction": instruction, "previous": previous, "revisions": 0}
        )
        # Final flags must describe the *final* content (rules are cheap: re-run them).
        final = out["content"]
        rule_flags = validate_claims(post_text(final), brief.verified_facts)
        ai_flags = [
            f
            for f in out.get("flags", [])
            if f.get("source") == "ai" and f["text"].lower() in post_text(final).lower()
        ]
        return GenerationResult(
            content=final,
            flags=rule_flags + ai_flags,
            auto_revised=out.get("revisions", 0) > 0,
            model=self.llm.model_name,
            steps=out.get("steps", []),
        )


def _make_pipeline() -> ContentPipeline:
    s = get_settings()
    if not s.openai_api_key:
        raise AppError(503, "AI_NOT_CONFIGURED", "OPENAI_API_KEY is not configured on the server")
    llm = ChatOpenAI(
        model=s.openai_model,
        api_key=s.openai_api_key,
        temperature=0.8,
        timeout=s.ai_timeout_seconds,
        max_retries=1,
    )
    return ContentPipeline(llm, llm_review=s.ai_llm_claim_check)


def generate_content(
    brief: Brief, *, instruction: str | None = None, previous: GeneratedContent | None = None
) -> GenerationResult:
    """Entry point used by the API. Wraps provider errors in a clean 502."""
    pipeline = _make_pipeline()
    try:
        return pipeline.run(brief, instruction=instruction, previous=previous)
    except AppError:
        raise
    except Exception as exc:
        log.exception("AI generation failed")
        raise AppError(
            502, "AI_UNAVAILABLE", "The AI provider failed to generate content. Please retry.", str(exc)[:300]
        ) from exc
