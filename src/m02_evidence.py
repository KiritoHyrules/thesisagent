"""Local M02 preparation for the ratified EvidencePack seam."""


def build_evidence(engine, task, *, research_lines=(), grounding_hints=()):
    """Collect retrieval facts without treating a positive score as coverage."""
    query = task["retrieval_query"]
    return {
        "documents": engine.retrieve(query, k=5),
        "statistics": {"corpus": engine.corpus_stats(), "topic": engine.topic_stats(query)},
        "research_lines": list(research_lines),
        "grounding_hints": list(grounding_hints),
        "corpus_version": engine.corpus_version,
    }
