"""Tests for the MAGE sci_gen corpus fetcher.

Synthetic fixtures only: the real corpus is measured, never committed
(Apache-2.0 allows redistribution, but the benchmark records numbers,
not texts). The tests pin the src-based class split, the machine-model
extraction, the domain scoping, and the deterministic filter request.
"""

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(relpath, name):
    """Load by path, the repo convention for scripts without packages."""
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fetch_mage_corpus = _load("scripts/fetch_mage_corpus.py", "bench_fetch_mage")


def page(src, text, label=""):
    """One synthetic filter-API page with a single row."""
    return [{"row": {"text": text, "label": label, "src": src}}]


class MageFetcherTests(unittest.TestCase):
    LONG = "word " * 60  # clears the 40-word floor

    def test_classes_and_model_from_src(self):
        pages = [
            page("sci_gen_human", self.LONG, "1"),
            page("sci_gen_machine_continuation_gpt-3.5-trubo", self.LONG, "0"),
        ]
        rows = fetch_mage_corpus.corpus_rows(pages, per_class=2, min_words=40)
        self.assertEqual(len(rows["human"]), 1)
        self.assertEqual(len(rows["ai"]), 1)
        self.assertEqual(rows["human"][0]["label"], "human")
        self.assertEqual(rows["ai"][0]["label"], "ai")
        self.assertEqual(rows["ai"][0]["model"], "gpt-3.5-trubo")

    def test_other_domains_and_modes_ignored(self):
        pages = [
            page("cmv_human", self.LONG, "1"),
            page("sci_gen_machine_specified_gpt-3.5-trubo", self.LONG, "0"),
            page("pubmed_gpt4", self.LONG, "0"),
        ]
        rows = fetch_mage_corpus.corpus_rows(pages, per_class=2, min_words=40)
        self.assertEqual(rows, {"ai": [], "human": []})

    def test_min_words_filters_short_texts(self):
        pages = [page("sci_gen_human", "too short", "1")]
        rows = fetch_mage_corpus.corpus_rows(pages, per_class=2, min_words=40)
        self.assertEqual(rows["human"], [])

    def test_per_class_caps_each_side(self):
        pages = [page("sci_gen_human", self.LONG, "1") for _ in range(5)]
        pages += [
            page("sci_gen_machine_continuation_gpt-3.5-trubo", self.LONG, "0") for _ in range(5)
        ]
        rows = fetch_mage_corpus.corpus_rows(pages, per_class=2, min_words=40)
        self.assertEqual(len(rows["human"]), 2)
        self.assertEqual(len(rows["ai"]), 2)

    def test_filter_url_is_deterministic(self):
        url = fetch_mage_corpus.filter_url("\"src\"='sci_gen_human'", 0)
        self.assertIn("dataset=yaful%2FMAGE", url)
        self.assertIn("config=default", url)
        self.assertIn("split=test", url)
        self.assertIn("where=", url)
        self.assertIn("offset=0", url)


if __name__ == "__main__":
    unittest.main()
