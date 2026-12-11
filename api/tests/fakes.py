"""Test doubles for the LLM (no network calls in tests)."""

from app.ai.graph import ClaimReview, GeneratedContent


class _Runnable:
    def __init__(self, fn):
        self.fn = fn

    def invoke(self, messages):
        return self.fn(messages)


class FakeLLM:
    """Mimics ChatOpenAI.with_structured_output(): returns queued writer outputs in order."""

    model_name = "fake-gpt"

    def __init__(self, contents: list[GeneratedContent], review_flags: list[dict] | None = None):
        self.contents = list(contents)
        self.review_flags = review_flags or []
        self.writer_calls: list = []

    def with_structured_output(self, schema):
        if schema is GeneratedContent:

            def write(messages):
                self.writer_calls.append(messages)
                return self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]

            return _Runnable(write)
        if schema is ClaimReview:
            return _Runnable(lambda _m: ClaimReview(flags=self.review_flags))
        raise AssertionError(schema)


def content(caption: str, hashtags=None, cta="Visit us today!", title="Test post") -> GeneratedContent:
    return GeneratedContent(
        title=title,
        caption=caption,
        hashtags=hashtags or ["coffee", "#Bengaluru"],
        cta=cta,
        image_prompt="A latte",
    )
