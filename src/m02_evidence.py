"""Local M02 preparation for the ratified EvidencePack seam."""


def build_evidence(engine, task, *, research_lines=(), grounding_hints=()):
    """Collect retrieval facts without treating a positive score as coverage."""
    query = task["retrieval_query"]
    documents = engine.retrieve(query, k=5)
    get_document = getattr(engine, "get_document", None)
    if callable(get_document):
        enriched = []
        for doc in documents:
            record = get_document(doc.get("document_id"))
            if isinstance(record, dict):
                doc = {
                    **doc,
                    "authors": record.get("authors") or None,
                    "document_type": record.get("document_type") or None,
                    "source": record.get("source") or None,
                    "topic": record.get("topic") or None,
                    "abstract_available": bool((record.get("abstract") or "").strip()),
                }
            enriched.append(doc)
        documents = enriched
    with_abstract = sum(1 for doc in documents if doc.get("abstract_available") is True)
    total = len(documents)
    return {
        "documents": documents,
        "statistics": {
            "corpus": engine.corpus_stats(),
            "topic": engine.topic_stats(query),
            "content": {
                "documents": total,
                "with_abstract": with_abstract,
                "without_abstract": total - with_abstract,
                "content_coverage": (with_abstract / total) if total else 0.0,
                "note": "coincidencia léxica de title+abstract+keywords; el contenido solo se inspecciona si hay resumen",
            },
        },
        "research_lines": list(research_lines),
        "grounding_hints": list(grounding_hints),
        "corpus_version": engine.corpus_version,
    }
