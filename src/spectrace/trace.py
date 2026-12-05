"""ID 정규식 기반 결정적 추적 매트릭스 (RAG/검색과 무관하게 항상 같은 결과)."""
from __future__ import annotations
import re
from dataclasses import dataclass, field

from .chunker import Chunk

ID_RE = re.compile(r"(?<![A-Za-z0-9])(?:NFR|FR|TC)-\d+", re.I)
_VERIFY_RE = re.compile(r"^\s*[-*]?\s*검증\s*[:：]\s*(.+)$", re.M)


# ID 뒤 숫자를 정수로 비교하면 FR-2가 FR-10 앞에 온다. 문자열 그대로 정렬할 때 생기는 보고서 순서의 어긋남을 피한다.
def natural_key(ident: str) -> tuple[str, int]:
    prefix, _, num = ident.partition("-")
    return (prefix, int(num) if num.isdigit() else 0)


@dataclass
class Matrix:
    reqs: dict[str, Chunk]
    tcs: dict[str, Chunk]
    links: dict[str, list[str]]            # TC -> 검증 대상 요구사항 ID
    coverage: dict[str, list[str]]         # 요구사항 -> TC
    uncovered: list[str] = field(default_factory=list)
    unlinked_tcs: list[str] = field(default_factory=list)   # '검증:' 줄이 없는 TC
    dangling: list[tuple[str, str]] = field(default_factory=list)  # (TC, 존재하지 않는 요구사항)

    def to_markdown(self) -> str:
        rows = ["| 요구사항 | 제목 | 검증 TC | 상태 |", "|---|---|---|---|"]
        for rid in sorted(self.reqs, key=natural_key):
            tcs = self.coverage[rid]
            rows.append(f"| {rid} | {self.reqs[rid].name} | "
                        f"{', '.join(tcs) if tcs else '-'} | {'커버' if tcs else '미검증'} |")
        total = len(self.reqs)
        rows.append("")
        rows.append(f"커버리지: {total - len(self.uncovered)}/{total}"
                    f" · 미검증: {', '.join(self.uncovered) or '없음'}")
        if self.unlinked_tcs:
            rows.append(f"검증 대상 미기재 TC: {', '.join(self.unlinked_tcs)}")
        if self.dangling:
            rows.append("존재하지 않는 요구사항 참조: "
                        + ", ".join(f"{t}→{r}" for t, r in self.dangling))
        return "\n".join(rows)


def build_matrix(chunks: list[Chunk]) -> Matrix:
    reqs = {c.ident: c for c in chunks if c.kind == "req"}
    tcs = {c.ident: c for c in chunks if c.kind == "tc"}
    links: dict[str, list[str]] = {}
    unlinked: list[str] = []
    dangling: list[tuple[str, str]] = []
    coverage: dict[str, list[str]] = {rid: [] for rid in reqs}
    for tid in sorted(tcs, key=natural_key):
        # 본문의 모든 ID 언급을 링크로 삼지 않는다. 구조화된 검증 줄에 적은 ID만 요구사항과 연결한다.
        m = _VERIFY_RE.search(tcs[tid].text)
        if not m:
            unlinked.append(tid)
            links[tid] = []
            continue
        ids = []
        for raw in ID_RE.findall(m.group(1)):
            rid = raw.upper()
            if rid in ids:
                continue
            ids.append(rid)
            if rid in reqs:
                # 실제로 선언된 요구사항만 커버리지에 포함한다. 철자 실수나 삭제된 요구사항은 미존재 참조로 따로 남겨 잘못된 커버 증가를 방지한다.
                coverage[rid].append(tid)
            else:
                dangling.append((tid, rid))
        links[tid] = [i for i in ids if i in reqs]
    uncovered = sorted((r for r, t in coverage.items() if not t), key=natural_key)
    return Matrix(reqs, tcs, links, coverage, uncovered, unlinked, dangling)
