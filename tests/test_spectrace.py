import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from spectrace.bm25 import tokenize
from spectrace.chunker import split_markdown
from spectrace.evaluate import run_eval
from spectrace.rag import SpecTrace
from spectrace.trace import build_matrix


class TestSpecTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mate = SpecTrace.from_dir()

    def test_tokenize(self):
        self.assertIn("fr-03", tokenize("FR-03은 어떤 테스트?"))
        self.assertNotIn("은", tokenize("FR-03은"))

    def test_chunker_ids(self):
        cs = split_markdown("d", "# T\n## S\n### FR-01 로그인\n- 본문\n### 일반 제목\n내용")
        self.assertEqual([c.ref for c in cs], ["d:FR-01", "d#2"])
        self.assertEqual(cs[0].kind, "req")
        self.assertEqual(cs[0].name, "로그인")

    def test_matrix_uncovered_and_unlinked(self):
        m = self.mate.matrix
        self.assertEqual(m.uncovered, ["FR-05", "FR-10", "NFR-02"])
        self.assertEqual(m.unlinked_tcs, ["TC-07", "TC-14"])
        self.assertEqual(m.coverage["FR-03"], ["TC-04", "TC-05"])

    # 요구사항에 테스트가 전혀 없는 경우와 링크가 존재하지만 대상 테스트를 찾을 수 없는 경우는 고칠 위치가 다르다.
    def test_matrix_dangling_reference(self):
        cs = split_markdown("r", "### FR-01 가\n- x") + \
            split_markdown("t", "### TC-01 나\n- 검증: FR-01, FR-77")
        m = build_matrix(cs)
        self.assertEqual(m.dangling, [("TC-01", "FR-77")])
        self.assertEqual(m.coverage["FR-01"], ["TC-01"])

    def test_trace_answer(self):
        a = self.mate.ask("FR-03은 어떤 테스트로 검증되나?")
        self.assertEqual(a.mode, "trace")
        self.assertIn("TC-04", a.text)
        self.assertIn("TC-05", a.text)
        self.assertEqual(a.citations[0].ref, "req-order:FR-03")

    def test_uncovered_question(self):
        a = self.mate.ask("테스트가 없는 요구사항은?")
        self.assertEqual(a.mode, "matrix")
        for rid in ("FR-05", "FR-10", "NFR-02"):
            self.assertIn(rid, a.text)

    def test_unknown_id_abstains(self):
        self.assertTrue(self.mate.ask("FR-99는 어떤 테스트로 검증되나?").abstained)

    def test_rag_cites_source(self):
        a = self.mate.ask("계정 잠금 조건은 무엇인가요?")
        self.assertFalse(a.abstained)
        self.assertEqual(a.mode, "rag")
        self.assertIn(a.citations[0].ref, a.text)

    def test_abstains_out_of_scope(self):
        self.assertTrue(self.mate.ask("점심 메뉴 추천해줘").abstained)

    def test_golden_quality_gate(self):
        r = run_eval(self.mate)
        self.assertGreaterEqual(r["hit@3"], 0.9, r["misses"])
        self.assertGreaterEqual(r["content_ok"], 1.0, r["misses"])
        self.assertGreaterEqual(r["abstain_accuracy"], 0.8, r["misses"])


if __name__ == "__main__":
    unittest.main()
