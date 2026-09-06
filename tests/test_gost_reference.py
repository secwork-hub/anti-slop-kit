"""Tests for the GOST R 58049-2017 (УТР) reference.

The W4.2 acceptance criterion: the mapping table "правило - пункт ГОСТ -
тест" is complete (every rule of the ru pack is mapped) and verifiable
(each test snippet actually fires its rule through the ru linter).
"""

import importlib.util
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(relpath, name):
    """Load by path, the repo convention for scripts without packages."""
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ru_lint = _load("ru/ru-ste-lint.py", "gost_ru_lint")
gost = _load("ru/gost_reference.py", "gost_reference")

CLAUSE_RE = re.compile(r"^8\.2(\.\d+)+$")


class GostReferenceTests(unittest.TestCase):
    def test_mapping_covers_every_rule_of_the_pack(self):
        """Полнота: каждая категория рулпака имеет строку в таблице."""
        self.assertEqual({m.rule for m in gost.MAPPINGS}, set(ru_lint.SUGGEST))

    def test_each_snippet_fires_its_rule(self):
        """Проверяемость: тест колонки флагает именно своё правило."""
        for m in gost.MAPPINGS:
            with self.subTest(rule=m.rule):
                fired = {d[1] for d in ru_lint.diagnostics(m.test)}
                self.assertIn(m.rule, fired)

    def test_clean_utr_text_fires_nothing(self):
        """Нормативная проза проходит рулпак без срабатываний."""
        fired = {d[1] for d in ru_lint.diagnostics(gost.CLEAN_TEXT)}
        self.assertEqual(fired, set())

    def test_clause_references_wellformed(self):
        """Номера пунктов - только 8.2.N(.N), без текста стандарта."""
        for m in gost.MAPPINGS:
            for clause in m.clauses:
                self.assertRegex(clause, CLAUSE_RE)
        for clause, _req in gost.UNCOVERED:
            self.assertRegex(clause, re.compile(r"^8\.2(\.\d+)+(-8\.2(\.\d+)+)?$"))

    def test_relations_are_known(self):
        for m in gost.MAPPINGS:
            self.assertIn(m.relation, {gost.DIRECT, gost.PARTIAL, gost.OUTSIDE})
        self.assertIn(gost.OUTSIDE, {m.relation for m in gost.MAPPINGS})

    def test_committed_doc_matches_render(self):
        """Закоммиченная страница синхронна данным модуля."""
        committed = (ROOT / "docs" / "gost-r-58049.md").read_text(encoding="utf-8")
        self.assertEqual(gost.render_markdown(), committed)


if __name__ == "__main__":
    unittest.main()
