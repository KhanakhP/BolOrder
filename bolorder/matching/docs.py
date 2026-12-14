"""Search the scheme circular PDFs (document RAG). BM25 over lines, with file and page."""

from __future__ import annotations

from pathlib import Path

from bolorder.matching.bm25 import BM25Retriever
from bolorder.matching.normalize import normalize


class DocumentIndex:
    def __init__(self, pdf_dir: str | Path) -> None:
        from pypdf import PdfReader

        self.chunks: list[dict] = []
        for pdf in sorted(Path(pdf_dir).glob("*.pdf")):
            reader = PdfReader(str(pdf))
            for page_no, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                title = lines[0] if lines else pdf.stem
                for ln in lines[1:] or lines:
                    self.chunks.append({"file": pdf.name, "page": page_no, "title": title,
                                        "text": ln})
        docs = {str(i): [normalize(f"{c['title']} {c['text']}")]
                for i, c in enumerate(self.chunks)}
        self.bm25 = BM25Retriever(docs) if docs else None

    def search(self, query: str, k: int = 3) -> list[dict]:
        if self.bm25 is None:
            return []
        hits = self.bm25.search(normalize(query), k)
        return [{**self.chunks[int(i)], "score": round(s, 3)} for i, s in hits]
