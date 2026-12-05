"""골든셋 평가: hit@1/hit@3(정답 ref), 내용 포함 검사, 기권 정확도, 오기권율.

golden.json 항목: {question, expect: [ref...] | null, must_include?: [문자열...]}
expect가 null이면 기권이 정답이다.
"""
from __future__ import annotations
import json
from pathlib import Path

from .rag import SpecTrace

_bundled_golden = Path(__file__).resolve().parent / "_eval" / "golden.json"
DEFAULT_GOLDEN = _bundled_golden if _bundled_golden.is_file() else Path(__file__).resolve().parents[2] / "eval" / "golden.json"


def run_eval(mate: SpecTrace, golden_path: str | Path = DEFAULT_GOLDEN) -> dict:
    items = json.loads(Path(golden_path).read_text(encoding="utf-8"))
    ans = [i for i in items if i["expect"]]
    una = [i for i in items if not i["expect"]]
    h1 = h3 = false_abstain = correct_abstain = 0
    checks = ok = 0
    misses: list[str] = []
    for it in ans:
        a = mate.ask(it["question"])
        refs = [c.ref for c in a.citations]
        if a.abstained:
            false_abstain += 1
        if refs[:1] and refs[0] in it["expect"]:
            h1 += 1
        if any(r in it["expect"] for r in refs[:3]):
            h3 += 1
        else:
            misses.append(it["question"])
        # 정답 인용을 찾았는지와 답변에 반드시 필요한 사실이 포함됐는지는 분리한다. 내용 조건이 있는 문항만 그 비율의 분모로 쓴다.
        if it.get("must_include"):
            checks += 1
            if all(s in a.text for s in it["must_include"]):
                ok += 1
            else:
                misses.append("[내용] " + it["question"])
    for it in una:
        if mate.ask(it["question"]).abstained:
            correct_abstain += 1
        else:
            misses.append("[기권 실패] " + it["question"])
    n = max(len(ans), 1)
    return {
        "answerable": len(ans), "unanswerable": len(una),
        "hit@1": round(h1 / n, 3),
        "hit@3": round(h3 / n, 3),
        "content_ok": round(ok / max(checks, 1), 3),
        "false_abstain_rate": round(false_abstain / n, 3),
        "abstain_accuracy": round(correct_abstain / max(len(una), 1), 3),
        "misses": misses,
    }
