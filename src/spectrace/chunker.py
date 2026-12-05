"""요구사항서/테스트케이스 마크다운을 '## / ###' 제목 단위 청크로 분할한다.

'### FR-03 결제 승인' 처럼 제목이 ID(FR/NFR/TC)로 시작하면 청크 ref는 `문서:ID`,
아니면 `문서#번호`가 된다.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path

HEAD_ID = re.compile(r"^((?:NFR|FR|TC)-\d+)\s*(.*)$")
_HEAD = re.compile(r"^#{2,3}\s+(.*)$")


@dataclass(frozen=True)
class Chunk:
    ref: str       # 인용용 식별자: 문서:ID 또는 문서#번호
    doc: str
    ident: str     # FR-03 / NFR-01 / TC-04 / ""
    name: str      # ID 뒤의 제목
    heading: str
    text: str
    title: str
    kind: str      # req | tc | doc


def _kind(ident: str) -> str:
    if ident.startswith("TC-"):
        return "tc"
    return "req" if ident else "doc"


def split_markdown(doc: str, text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    title, heading, ident, name = "", "개요", "", ""
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            # 요구사항과 테스트는 문서명과 구조화 ID로 인용한다. ID가 없는 설명 섹션에만 문서 내부 순번을 대체값으로 쓴다.
            ref = f"{doc}:{ident}" if ident else f"{doc}#{len(chunks) + 1}"
            chunks.append(Chunk(ref, doc, ident, name, heading, body, title, _kind(ident)))

    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        m = _HEAD.match(line)
        if m:
            flush()
            buf.clear()
            heading = m.group(1).strip()
            idm = HEAD_ID.match(heading)
            ident, name = (idm.group(1), idm.group(2).strip()) if idm else ("", heading)
        else:
            buf.append(line)
    flush()
    return chunks


def load_chunks(root: str | Path) -> list[Chunk]:
    out: list[Chunk] = []
    for p in sorted(Path(root).rglob("*.md")):
        out.extend(split_markdown(p.stem, p.read_text(encoding="utf-8")))
    return out
