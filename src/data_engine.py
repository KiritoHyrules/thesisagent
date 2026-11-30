"""I2 — D04: interfaz inicial. No implementada."""
class DataEngine:
    def __init__(self, path: str):
        raise NotImplementedError("D04: cargar corpus y ajustar TF-IDF")
    def corpus_stats(self) -> dict:
        raise NotImplementedError("D03/D04")
    def retrieve(self, query: str, k: int = 5) -> list[dict]:
        raise NotImplementedError("D04")
    def topic_stats(self, query: str) -> dict:
        raise NotImplementedError("D04")
    def get_document(self, document_id: str) -> dict | None:
        raise NotImplementedError("D04")
