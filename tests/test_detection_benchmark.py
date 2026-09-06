"""Tests for the detection benchmark (W4.1) and the HC3 corpus fetcher.

Synthetic fixtures only: the real corpus is measured, never committed
(CC BY-NC-SA). The tests pin the metric math, the signal wiring, and
the deterministic fetcher.
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(relpath, name):
    """Load by path, the repo convention for scripts without packages."""
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bench = _load("evals/detection_benchmark.py", "bench_detection_benchmark")
fetch_hc3_corpus = _load("scripts/fetch_hc3_corpus.py", "bench_fetch_hc3")

BANLIST = bench.BANLIST
auroc = bench.auroc
detection_at_fpr = bench.detection_at_fpr
load_corpus = bench.load_corpus
render_markdown = bench.render_markdown
run_benchmark = bench.run_benchmark
s_banlist = bench.s_banlist
s_kobak_tier1 = bench.s_kobak_tier1
s_rulepack_total = bench.s_rulepack_total


class AurocTests(unittest.TestCase):
    def test_perfect_separation(self):
        # higher score = more AI-like: the AI texts own the top ranks
        self.assertEqual(auroc([3, 4, 1, 2], [1, 1, 0, 0]), 1.0)

    def test_inverted_separation(self):
        # the AI texts own the bottom ranks
        self.assertEqual(auroc([1, 2, 3, 4], [1, 1, 0, 0]), 0.0)

    def test_ties_are_half_credit(self):
        self.assertEqual(auroc([1, 1, 1, 1], [1, 0, 1, 0]), 0.5)

    def test_all_ties_is_half(self):
        self.assertEqual(auroc([2, 2], [1, 0]), 0.5)

    def test_one_class_is_none(self):
        self.assertIsNone(auroc([1, 2], [1, 1]))

    def test_mixed_example(self):
        # ai scores 1 and 3, human score 2: U = 4 - 3 = 1, over n1*n0 = 2
        self.assertEqual(auroc([1, 2, 3], [1, 0, 1]), 0.5)


class DetectionAtFprTests(unittest.TestCase):
    def test_budget_respected(self):
        # 90 humans at 0, 10 at 1: threshold 1 flags exactly 10% FPR
        human = [0.0] * 90 + [1.0] * 10
        ai = [1.0] * 50 + [0.0] * 50
        tpr, fpr = detection_at_fpr(ai, human)
        self.assertEqual((tpr, fpr), (0.5, 0.1))

    def test_no_valid_threshold_flags_nothing(self):
        # >10% of humans share the maximum: flagging anything floods
        human = [0.0] * 100
        ai = [0.0] * 10
        self.assertEqual(detection_at_fpr(ai, human), (0.0, 0.0))

    def test_lowest_valid_threshold_wins(self):
        human = [0.0] * 95 + [0.5] * 3 + [1.0] * 2
        ai = [1.0, 0.5, 0.5]
        tpr, fpr = detection_at_fpr(ai, human)
        self.assertEqual((tpr, fpr), (1.0, 0.05))

    def test_empty_is_none(self):
        self.assertEqual(detection_at_fpr([], []), (None, None))


class SignalTests(unittest.TestCase):
    def test_banlist_parsed_from_evals_run(self):
        self.assertGreaterEqual(len(BANLIST), 10)
        self.assertIn("delve", BANLIST)

    def test_kobak_tier1_separates_synthetic(self):
        sloppy = "This report delves into the realm and showcases results."
        plain = "I walked the dog and made coffee before the rain started."
        self.assertGreater(s_kobak_tier1(sloppy), 0.0)
        self.assertEqual(s_kobak_tier1(plain), 0.0)

    def test_banlist_counts_phrases(self):
        text = "Leverage the robust platform. Unlock value. Utilize tools."
        self.assertGreater(s_banlist(text), 0.0)

    def test_rulepack_total_is_positive(self):
        self.assertGreater(s_rulepack_total("Utilize the robust platform now."), 0.0)


class BenchmarkRunTests(unittest.TestCase):
    def _corpus(self):
        rows = []
        for i in range(6):
            rows.append(
                {
                    "id": f"ai{i}",
                    "label": "ai",
                    "text": (
                        "This system is a robust solution for teams that "
                        f"build services number {i}. This system is a robust "
                        "platform for users that ship features fast. "
                        "This system is a robust answer for admins today. "
                        "This system is a robust choice for buyers now. "
                        "This system is a robust option for sellers here."
                    ),
                }
            )
        for i in range(6):
            rows.append(
                {
                    "id": f"hu{i}",
                    "label": "human",
                    "text": (
                        "I walked the dog this morning and the sky was grey. "
                        "Halfway through the park it started raining, hard, so we "
                        f"ran home fast number {i}. We made coffee. "
                        "It helped, a little, until the rain stopped."
                    ),
                }
            )
        return rows

    def test_run_benchmark_synthetic(self):
        results = run_benchmark(self._corpus())
        by_name = {r["name"]: r for r in results}
        self.assertIn("burstiness", by_name)
        self.assertIn("banlist", by_name)
        self.assertEqual(len(results), 11)
        for r in results:
            if r["auc"] is not None:
                self.assertGreaterEqual(r["auc"], 0.0)
                self.assertLessEqual(r["auc"], 1.0)

    def test_render_markdown_contains_everything(self):
        rows = self._corpus()
        table = render_markdown(run_benchmark(rows), "synthetic.jsonl", len(rows))
        self.assertIn("AUROC", table)
        self.assertIn("`burstiness`", table)
        self.assertIn("synthetic.jsonl", table)

    def test_load_corpus_filters_rows(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
            fh.write(json.dumps({"id": "a", "label": "ai", "text": "hello world"}) + "\n")
            fh.write("\n")
            fh.write(json.dumps({"id": "b", "label": "robot", "text": "nope"}) + "\n")
            fh.write(json.dumps({"id": "c", "label": "human", "text": "  "}) + "\n")
            path = fh.name
        rows = load_corpus(path)
        pathlib.Path(path).unlink()
        self.assertEqual([r["id"] for r in rows], ["a"])


class CliTests(unittest.TestCase):
    def _write(self, tmp, rows):
        path = pathlib.Path(tmp) / "corpus.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return path

    AI = {"id": "a1", "label": "ai", "text": "This robust platform leverages synergy. " * 3}
    HUMAN = {"id": "h1", "label": "human", "text": "I made coffee and walked the dog. " * 3}

    def test_main_prints_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, [self.AI, self.HUMAN])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(bench.main(["--corpus", str(path)]), 0)
            self.assertIn("AUROC", buf.getvalue())

    def test_main_writes_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, [self.AI, self.HUMAN])
            out = pathlib.Path(tmp) / "table.md"
            self.assertEqual(bench.main(["--corpus", str(path), "--out", str(out)]), 0)
            self.assertIn("burstiness", out.read_text(encoding="utf-8"))

    def test_main_rejects_empty_or_single_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = pathlib.Path(tmp) / "empty.jsonl"
            empty.write_text("", encoding="utf-8")
            self.assertEqual(bench.main(["--corpus", str(empty)]), 2)
            one = self._write(tmp, [self.AI] + [dict(self.AI, id="a2")])
            self.assertEqual(bench.main(["--corpus", str(one)]), 2)

    def test_main_limit_balances_classes(self):
        rows = [self.AI, dict(self.AI, id="a2"), self.HUMAN]
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, rows)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(bench.main(["--corpus", str(path), "--limit", "1"]), 0)
            self.assertIn("(corpus:", buf.getvalue())


class FetcherTests(unittest.TestCase):
    PAGE = [
        {
            "row": {
                "id": "q1",
                "question": "?",
                "chatgpt_answers": ["short", "long enough chatgpt answer " + "word " * 40],
                "human_answers": ["tiny", "a much longer human answer " + "word " * 50],
            }
        },
        {
            "row": {
                "id": "q2",
                "question": "?",
                "chatgpt_answers": ["another chatgpt answer " + "word " * 45],
                "human_answers": ["too short"],
            }
        },
    ]

    def test_corpus_rows_balanced_and_filtered(self):
        rows = fetch_hc3_corpus.corpus_rows([self.PAGE], per_class=2, min_words=40)
        self.assertEqual([r["id"] for r in rows["ai"]], ["q1", "q2"])
        self.assertEqual([r["id"] for r in rows["human"]], ["q1"])
        self.assertEqual(rows["ai"][0]["label"], "ai")
        self.assertIn("long enough chatgpt", rows["ai"][0]["text"])

    def test_human_takes_longest_answer(self):
        rows = fetch_hc3_corpus.corpus_rows([self.PAGE], per_class=2, min_words=40)
        self.assertIn("much longer human", rows["human"][0]["text"])

    def test_per_class_cap(self):
        pages = [self.PAGE] * 5
        rows = fetch_hc3_corpus.corpus_rows(pages, per_class=1, min_words=40)
        self.assertEqual(len(rows["ai"]), 1)
        self.assertEqual(len(rows["human"]), 1)

    def test_main_writes_jsonl_and_handles_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "corpus.jsonl"
            with patch.object(fetch_hc3_corpus, "fetch_page", return_value=self.PAGE):
                rc = fetch_hc3_corpus.main(["--out", str(out), "--per-class", "1"])
            self.assertEqual(rc, 0)
            lines = [json.loads(x) for x in out.read_text().splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertEqual({r["label"] for r in lines}, {"ai", "human"})
            # API unreachable -> rc 2, nothing written
            out2 = pathlib.Path(tmp) / "none.jsonl"
            with patch.object(fetch_hc3_corpus, "fetch_page", side_effect=OSError("down")):
                rc = fetch_hc3_corpus.main(["--out", str(out2)])
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()

fetch_defactify = _load("scripts/fetch_defactify_corpus.py", "bench_fetch_defactify")
corpus_from_run = _load("scripts/corpus_from_evals_run.py", "bench_corpus_from_run")


def _defactify_row(text, label_b):
    return {"row": {"Text": text, "Label_A": 1, "Label_B": label_b}}


class DefactifyCleanTests(unittest.TestCase):
    def test_strips_end_of_turn_artifact(self):
        raw = "The mayor said nothing. <end_of_turn>"
        self.assertEqual(fetch_defactify.clean(raw), "The mayor said nothing.")

    def test_strips_backslashed_artifact_variant(self):
        raw = "Story body.\\n<end_of_turn>"
        self.assertEqual(fetch_defactify.clean(raw), "Story body.")

    def test_none_and_plain_text(self):
        self.assertEqual(fetch_defactify.clean(None), "")
        self.assertEqual(fetch_defactify.clean(" plain "), "plain")


class DefactifyCorpusRowsTests(unittest.TestCase):
    def _long(self, tag):
        return " ".join([tag] * 60)

    def test_balanced_selection_from_requested_model(self):
        pages = [
            [
                _defactify_row(self._long("g"), "GPT-4o"),
                _defactify_row(self._long("h"), "Human_Story"),
                _defactify_row(self._long("m"), "Mistral-7B"),
                _defactify_row("too short", "GPT-4o"),
            ]
        ]
        rows = fetch_defactify.corpus_rows(pages, ["GPT-4o"], 10, 40)
        self.assertEqual([r["label"] for r in rows["ai"]], ["ai"])
        self.assertEqual(rows["ai"][0]["model"], "GPT-4o")
        self.assertEqual([r["label"] for r in rows["human"]], ["human"])
        self.assertNotIn("<end_of_turn>", rows["ai"][0]["text"])

    def test_caps_and_early_stop(self):
        filler = [{"row": {"Text": self._long("x"), "Label_B": "GPT-4o"}}] * 5
        pages = [_defactify_row(self._long("h"), "Human_Story")] and [
            [_defactify_row(self._long("h"), "Human_Story")] + filler
        ]
        rows = fetch_defactify.corpus_rows(pages, ["GPT-4o"], 3, 40)
        self.assertEqual(len(rows["ai"]), 3)
        self.assertEqual(len(rows["human"]), 1)

    def test_artifact_stripped_from_fetched_text(self):
        pages = [[_defactify_row(self._long("g") + " <end_of_turn>", "GPT-4o")]]
        rows = fetch_defactify.corpus_rows(pages, ["GPT-4o"], 10, 40)
        self.assertFalse(rows["ai"][0]["text"].endswith("<end_of_turn>"))


class DefactifyMainTests(unittest.TestCase):
    def test_writes_corpus_and_exits_zero(self):
        pages = [
            [
                _defactify_row(" ".join(["ai"] * 50), "GPT-4o"),
                _defactify_row(" ".join(["hu"] * 50), "Human_Story"),
            ]
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "c.jsonl"
            with patch.object(fetch_defactify, "fetch_page", side_effect=pages):
                rc = fetch_defactify.main(["--out", str(out), "--per-class", "1"])
            lines = [json.loads(x) for x in out.read_text().splitlines()]
        self.assertEqual(rc, 0)
        self.assertEqual(len(lines), 2)
        self.assertEqual({r["label"] for r in lines}, {"ai", "human"})

    def test_unreachable_api_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(fetch_defactify, "fetch_page", side_effect=OSError("down")):
                rc = fetch_defactify.main(["--out", str(pathlib.Path(tmp) / "c.jsonl")])
        self.assertEqual(rc, 2)

    def test_no_usable_rows_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(fetch_defactify, "fetch_page", return_value=[]):
                rc = fetch_defactify.main(["--out", str(pathlib.Path(tmp) / "c.jsonl")])
        self.assertEqual(rc, 2)


class RunAdapterTests(unittest.TestCase):
    def _run_dir(self, tmp, cells, model="gpt-test"):
        run = pathlib.Path(tmp) / "run"
        (run / "outputs").mkdir(parents=True)
        (run / "manifest.json").write_text(json.dumps({"model": model}), encoding="utf-8")
        for name, text in cells.items():
            (run / "outputs" / (name + ".md")).write_text(text, encoding="utf-8")
        return run

    def test_load_run_texts_prefers_manifest_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(tmp, {"t1__skill": "long enough " * 10})
            model, cells = corpus_from_run.load_run_texts(run)
        self.assertEqual(model, "gpt-test")
        self.assertEqual([c[0] for c in cells], ["t1__skill"])

    def test_load_run_texts_plain_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = pathlib.Path(tmp)
            (plain / "t__plain.md").write_text("text here", encoding="utf-8")
            model, cells = corpus_from_run.load_run_texts(plain)
        self.assertEqual(model, "unknown")
        self.assertEqual(len(cells), 1)

    def test_build_corpus_condition_and_min_words(self):
        long_ai = " ".join(["word"] * 50)
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(
                tmp,
                {"t1__skill": long_ai, "t1__plain": long_ai, "t2__skill": "short"},
            )
            ai_rows, human_rows = corpus_from_run.build_corpus(
                run, [("h1", long_ai)], condition="skill", min_words=40
            )
        self.assertEqual([r["id"] for r in ai_rows], ["t1__skill"])
        self.assertEqual(ai_rows[0]["model"], "gpt-test")
        self.assertEqual([r["id"] for r in human_rows], ["h1"])

    def test_main_requires_human_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(tmp, {"t1__skill": " ".join(["w"] * 50)})
            rc = corpus_from_run.main(["--run", str(run), "--out", tmp + "/c.jsonl"])
        self.assertEqual(rc, 2)

    def test_main_writes_corpus(self):
        long_ai = " ".join(["word"] * 50)
        with tempfile.TemporaryDirectory() as tmp:
            run = self._run_dir(tmp, {"t1__skill": long_ai})
            human = pathlib.Path(tmp) / "human"
            human.mkdir()
            (human / "note.md").write_text(long_ai, encoding="utf-8")
            out = pathlib.Path(tmp) / "c.jsonl"
            rc = corpus_from_run.main(
                ["--run", str(run), "--human-dir", str(human), "--out", str(out)]
            )
            rows = [json.loads(x) for x in out.read_text().splitlines()]
        self.assertEqual(rc, 0)
        self.assertEqual([r["label"] for r in rows], ["ai", "human"])
        self.assertEqual(rows[0]["model"], "gpt-test")


class RulesModeTests(unittest.TestCase):
    AI_SLOPPY = {
        "id": "a1",
        "label": "ai",
        "text": (
            "It is important to note that this guide delves into the realm of "
            "machine learning and showcases significant improvements. "
        )
        * 3,
    }
    HUMAN_PLAIN = {
        "id": "h1",
        "label": "human",
        "text": "I made coffee and walked the dog. The rain stopped by noon. " * 3,
    }
    HUMAN_RAMBLING = {
        "id": "h2",
        "label": "human",
        "text": (
            "When I finally got around to opening the letter that had been sitting "
            "on the hall table since Tuesday next to the keys and the unpaid bills, "
            "I realized that my plans for the afternoon would have to change. "
        )
        * 2,
    }

    def test_rule_counts_returns_per_rule_hits(self):
        counts = bench.rule_counts(self.AI_SLOPPY["text"])
        self.assertGreaterEqual(counts.get("banned_word", 0), 2)
        self.assertIsInstance(counts, dict)

    def test_rules_benchmark_separation_and_flag_rates(self):
        results = bench.rules_benchmark([self.AI_SLOPPY, self.HUMAN_PLAIN])
        by_rule = {r["rule"]: r for r in results}
        self.assertIn("banned_word", by_rule)
        bw = by_rule["banned_word"]
        self.assertEqual(bw["ai_flag"], 1.0)
        self.assertEqual(bw["human_flag"], 0.0)
        self.assertEqual(bw["auc"], 1.0)
        self.assertGreater(bw["mean_ai"], bw["mean_human"])

    def test_rules_benchmark_sorts_worst_fp_offenders_first(self):
        results = bench.rules_benchmark([self.AI_SLOPPY, self.HUMAN_RAMBLING, self.HUMAN_PLAIN])
        self.assertTrue(results)
        # the rambling human text trips long sentences; that rule burns
        # the most humans, so it sorts first
        self.assertEqual(results[0]["human_flag"], max(r["human_flag"] for r in results))

    def test_rules_benchmark_empty_when_no_rule_fires(self):
        results = bench.rules_benchmark(
            [
                {"id": "a1", "label": "ai", "text": "Fine. " * 20},
                {"id": "h1", "label": "human", "text": "Okay. " * 20},
            ]
        )
        # short plain sentences may still trip nothing; the contract is
        # only that the result is a list and rendering does not explode
        table = bench.render_rules_markdown(results, "none.jsonl", 2)
        self.assertIn("| rule |", table)

    def test_cli_rules_mode_writes_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "corpus.jsonl"
            path.write_text(
                "".join(
                    json.dumps(r) + "\n"
                    for r in [self.AI_SLOPPY, self.HUMAN_PLAIN, self.HUMAN_RAMBLING]
                ),
                encoding="utf-8",
            )
            out = pathlib.Path(tmp) / "rules.md"
            self.assertEqual(bench.main(["--corpus", str(path), "--rules", "--out", str(out)]), 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("| rule |", text)
            self.assertIn("human flagged", text)
            self.assertIn("banned_word", text)
