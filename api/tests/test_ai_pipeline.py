from app.ai.claim_validator import has_blocking_flags, validate_claims
from app.ai.graph import Brief, ContentPipeline
from tests.fakes import FakeLLM, content

FACTS = ["Open daily 7am to 10pm", "Every 10th coffee free", "Beans sourced from Chikmagalur estates"]


def brief(**kw) -> Brief:
    base = dict(
        business_name="Brew & Bean",
        industry="Cafe",
        description="Neighbourhood café",
        verified_facts=FACTS,
        topic="Monday coffee",
        audience="Professionals",
        tone="friendly",
        platforms=["instagram"],
    )
    return Brief(**{**base, **kw})


# ---------- rule-based validator ----------
def test_validator_flags_unsupported_claims():
    flags = validate_claims("The best coffee in town, guaranteed! 50% off. Join 10,000 customers.", FACTS)
    reasons = " ".join(f["reason"] for f in flags)
    assert "guarantee" in reasons.lower()
    assert "superlative" in reasons.lower()
    assert "“50%”" in reasons
    assert "10,000 customers" in reasons
    assert has_blocking_flags(flags)


def test_validator_allows_verified_facts_and_plain_copy():
    text = "Treat yourself! We're open daily 7am to 10pm and every 10th coffee free with our loyalty card."
    assert validate_claims(text, FACTS) == []


def test_validator_flags_health_and_ranking_claims():
    flags = validate_claims("Our #1 detox latte is clinically proven: lose 5 kg!", [])
    assert {f["severity"] for f in flags} == {"high"}
    assert len(flags) >= 3


# ---------- LangGraph pipeline ----------
def test_pipeline_clean_content_is_not_revised():
    llm = FakeLLM(
        [content("Fresh Chikmagalur coffee, open daily 7am to 10pm ☕", ["coffee", "coffee", "#Cafe"])]
    )
    result = ContentPipeline(llm, llm_review=True).run(brief())
    assert result.auto_revised is False
    assert result.steps == ["generate", "validate", "finalize"]
    assert result.flags == []
    assert result.content.hashtags == ["#coffee", "#Cafe"]  # normalised + de-duplicated


def test_pipeline_auto_revises_blocking_claims_once():
    llm = FakeLLM(
        [
            content("Guaranteed best coffee, 50% off today!"),
            content("Fresh coffee from Chikmagalur estates, see you soon!"),
        ]
    )
    result = ContentPipeline(llm, llm_review=False).run(brief())
    assert result.auto_revised is True
    assert result.steps == ["generate", "validate", "revise", "validate", "finalize"]
    assert result.flags == []
    assert "50%" not in result.content.caption
    # revision prompt tells the model exactly what to fix
    assert "50%" in llm.writer_calls[1][1].content


def test_pipeline_keeps_flags_if_revision_still_bad():
    llm = FakeLLM([content("Guaranteed results!")])  # always returns the same bad copy
    result = ContentPipeline(llm, llm_review=False).run(brief())
    assert result.steps.count("revise") == 1  # bounded: no infinite loop
    assert has_blocking_flags(result.flags)


def test_pipeline_merges_llm_review_flags():
    review = [{"text": "beloved by everyone", "reason": "Unverified popularity", "severity": "medium"}]
    llm = FakeLLM([content("A spot beloved by everyone in the neighbourhood.")], review_flags=review)
    result = ContentPipeline(llm, llm_review=True).run(brief())
    assert any(f["source"] == "ai" and f["severity"] == "medium" for f in result.flags)
