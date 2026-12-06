"""질문 라우팅: ID 질문/미검증 질문은 추적 매트릭스(결정적), 그 외는 BM25 RAG(근거 인용 + 기권)."""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

from .bm25 import BM25, tokenize
from .chunker import Chunk, load_chunks
from .trace import ID_RE, Matrix, build_matrix, natural_key

# The wheel includes resources alongside the module; source checkouts
# keep the original dataset location.
_bundled_corpus = Path(__file__).resolve().parent / "_docs"
DEFAULT_DATA = _bundled_corpus if _bundled_corpus.is_dir() else Path(__file__).resolve().parents[2] / "data"
ABSTAIN_MSG = "근거 문서에서 답을 찾지 못했습니다. 요구사항서/테스트케이스 담당자에게 문의하세요."
UNCOVERED_RE = re.compile(r"(테스트|TC).{0,8}(없|미)|미검증|커버되지|검증되지|테스트되지|누락")


@dataclass
class Citation:
    ref: str
    doc: str
    heading: str
    score: float


@dataclass
class Answer:
    question: str
    abstained: bool
    text: str
    mode: str          # trace | matrix | rag | abstain
    coverage: float
    citations: list[Citation] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _cite(c: Chunk, score: float = 0.0) -> Citation:
    return Citation(c.ref, c.doc, c.heading, round(score, 3))


class SpecTrace:
    def __init__(self, chunks: list[Chunk], min_coverage: float = 0.15, top_k: int = 3):
        self.chunks, self.min_coverage, self.top_k = chunks, min_coverage, top_k
        self.by_ident = {c.ident: c for c in chunks if c.ident}
        self.matrix: Matrix = build_matrix(chunks)
        self.index = BM25([f"{c.ident} {c.doc} {c.title} {c.heading} {c.text}" for c in chunks])

    @classmethod
    def from_dir(cls, path: str | Path = DEFAULT_DATA, **kw) -> "SpecTrace":
        return cls(load_chunks(path), **kw)

    # ---- 라우팅 ----
    # 명시된 요구사항 ID로 연결을 따라가는 일과 일반 문장으로 문서를 검색하는 일은 다른 경로입니다.
    # 추적 행을 검토할 때는 같은 주제라는 이유만으로 연결을 만들지 말고 어떤 요구사항 ID가 근거인지 확인합니다.
    def ask(self, question: str) -> Answer:
        ids: list[str] = []
        for raw in ID_RE.findall(question):
            if raw.upper() not in ids:
                ids.append(raw.upper())
        # 명시 ID를 묻는 질문은 텍스트 유사도로 추측하지 않는다. 추적표에서 정확히 찾고, 미연결 확인과 일반 근거 검색은 그 뒤에 다른 경로로 처리한다.
        if ids:
            return self._trace(question, ids)
        if UNCOVERED_RE.search(question):
            return self._uncovered(question)
        return self._rag(question)

    # ---- 결정적 경로 ----
    def _trace(self, q: str, ids: list[str]) -> Answer:
        m, lines, cites, unknown = self.matrix, [], [], []
        for i in ids:
            if i in m.reqs:
                tcs = m.coverage[i]
                cites.append(_cite(m.reqs[i]))
                cites.extend(_cite(m.tcs[t]) for t in tcs)
                if tcs:
                    lines.append(f"{i}({m.reqs[i].name})은 {', '.join(tcs)}로 검증됩니다.")
                else:
                    lines.append(f"{i}({m.reqs[i].name})를 검증하는 테스트가 연결되어 있지 않습니다.")
            elif i in m.tcs:
                reqs = m.links[i]
                cites.append(_cite(m.tcs[i]))
                cites.extend(_cite(m.reqs[r]) for r in reqs)
                if reqs:
                    lines.append(f"{i}({m.tcs[i].name})은 {', '.join(reqs)}를 검증합니다.")
                else:
                    lines.append(f"{i}({m.tcs[i].name})는 검증 대상 요구사항이 미기재입니다.")
            else:
                unknown.append(i)
                lines.append(f"문서에 {i} 항목이 없습니다.")
        # 여러 ID를 같이 물으면 찾은 항목의 근거는 제공하고 없는 항목은 명시한다. 전부 없는 요청만 전체 기권으로 분류한다.
        if len(unknown) == len(ids):
            return Answer(q, True, "\n".join(lines), "abstain", 0.0)
        return Answer(q, False, "\n".join(lines), "trace", 1.0, cites)

    def _uncovered(self, q: str) -> Answer:
        m = self.matrix
        if not m.uncovered:
            return Answer(q, False, "모든 요구사항에 검증 테스트가 연결되어 있습니다.", "matrix", 1.0)
        items = ", ".join(f"{r}({m.reqs[r].name})" for r in m.uncovered)
        text = f"검증 테스트가 연결되지 않은 요구사항: {items}"
        if m.unlinked_tcs:
            text += (f"\n검증 대상 미기재 TC: {', '.join(m.unlinked_tcs)}"
                     " (대상 요구사항을 기재하면 커버될 수 있음)")
        return Answer(q, False, text, "matrix", 1.0, [_cite(m.reqs[r]) for r in m.uncovered])

    # ---- RAG 경로 ----
    def _coverage(self, q_tokens: list[str], idx: int) -> float:
        """질의 용어 중 이 청크가 덮는 IDF 가중 비율. 코퍼스에 없는 용어는 미충족으로 계산."""
        uniq = set(q_tokens)
        total = sum(self.index.idf(t) for t in uniq)
        hit = sum(self.index.idf(t) for t in uniq if t in self.index.tf[idx])
        return hit / total if total else 0.0

    def _rag(self, question: str) -> Answer:
        hits = self.index.search(question, self.top_k)
        if not hits:
            return Answer(question, True, ABSTAIN_MSG, "abstain", 0.0)
        q = tokenize(question)
        cov = self._coverage(q, hits[0][0])
        if cov < self.min_coverage:
            return Answer(question, True, ABSTAIN_MSG, "abstain", round(cov, 3))
        cites = [_cite(self.chunks[i], s) for i, s in hits]
        return Answer(question, False, self._compose(q, hits[:2]), "rag", round(cov, 3), cites)

    def _compose(self, q: list[str], hits: list[tuple[int, float]]) -> str:
        qs, parts = set(q), []
        for i, _ in hits:
            c = self.chunks[i]
            cand = [(len(qs & set(tokenize(l))), n, l.strip())
                    for n, l in enumerate(c.text.splitlines()) if l.strip()]
            top = sorted(cand, key=lambda x: (-x[0], x[1]))[:3]
            picked = [l for ov, _, l in sorted(top, key=lambda x: x[1]) if ov > 0]
            if picked:
                parts.append(f"[{c.ref} · {c.heading}]\n" + "\n".join(picked))
        return "\n\n".join(parts) or ABSTAIN_MSG
