from __future__ import annotations
import argparse
import json
import sys

from .evaluate import run_eval
from .rag import SpecTrace
from .server import serve


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="spectrace")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("question")
    sub.add_parser("matrix")
    sub.add_parser("eval")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    mate = SpecTrace.from_dir()
    if args.cmd == "ask":
        r = mate.ask(args.question)
        print(r.text)
        print("\n(기권)" if r.abstained else "\n근거: " + ", ".join(c.ref for c in r.citations))
    # 요구사항 행과 테스트 링크는 문서 구조에서 만든 추적표이므로 질문 생성·검색 없이 직접 보고서로 출력할 수 있다.
    elif args.cmd == "matrix":
        print(mate.matrix.to_markdown())
    elif args.cmd == "eval":
        print(json.dumps(run_eval(mate), ensure_ascii=False, indent=2))
    else:
        serve(mate, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
