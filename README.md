# SpecTrace

요구사항↔테스트케이스 추적 RAG. **ID 질문과 미검증 질문은 정규식 추적 매트릭스로 결정적으로 답하고, 그 밖의 질문은 BM25 RAG로 근거를 인용하며, 근거가 없으면 기권한다.** 외부 의존성 없음(Python 표준 라이브러리).

## 실행
```bash
cd spectrace
set PYTHONPATH=src            # PowerShell: $env:PYTHONPATH="src"
python -m spectrace ask "FR-03은 어떤 테스트로 검증되나?"
python -m spectrace ask "테스트가 없는 요구사항은?"
python -m spectrace matrix    # 추적 매트릭스(마크다운)
python -m spectrace eval      # 골든셋 평가
python -m spectrace serve     # http://127.0.0.1:8000
python -m unittest discover -s tests
```

설치 후에는 `python -m pip install .`을 실행하고, 다른 디렉터리에서도 `spectrace eval`로 내장 예제의 평가를 실행할 수 있습니다.

## 구조
```
data/requirements/  요구사항서 2개 (### FR-xx 제목)
data/tests/         테스트케이스 2개 (### TC-xx 제목, '- 검증: FR-xx' 줄)
src/spectrace/      chunker · trace · bm25 · rag · evaluate · cli · server
eval/golden.json    골든셋 (답변 13 + 기권 5)
docs/               요구사항 분석서·명세서, 데이터 정의서, 개발일정표, 포트폴리오, 순서도
```

## 동작
1. 질문에 `FR-/NFR-/TC-` ID가 있으면 매트릭스 조회(없는 ID면 기권).
2. "테스트가 없는/미검증/누락" 질문이면 미검증 요구사항 목록을 출력.
3. 그 외 질문은 BM25(한글 bigram + stop 토큰) → IDF 가중 커버리지 검사(미달 시 기권) → 근거 문장 추출, 인용은 `문서:ID`.

## 현재 평가 (샘플 코퍼스 27청크, 회귀 방지용)
hit@1 0.923 · hit@3 1.0 · 내용 일치 1.0 · 오기권 0 · 기권 정확도 1.0 · 단위 테스트 10개 통과

샘플 데이터와 소규모 골든셋 기준이라 일반 성능이 아닙니다. 자세한 내용과 한계는 [docs/](docs/) 참고.
