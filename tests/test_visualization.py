"""Tests for evals/visualization.py

Part of the phase-1 coverage push (ultra-plan 2026-09-04, W1.2).
Render tests need matplotlib (+ numpy for the bar chart); they skip when
the libraries are absent, mirroring the module's own ImportError path.
The no-matplotlib path is exercised explicitly by blocking the module.
Ported to unittest so scripts/check.sh collects it (issue #242).
"""

import contextlib
import importlib.util
import io
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


viz = load("evals/visualization.py", "eval_visualization")

try:
    import matplotlib  # noqa: F401

    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False


class WithTmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = pathlib.Path(self._tmp.name)


class BlockedMatplotlib:
    """Context manager that makes `import matplotlib.pyplot` fail."""

    def __enter__(self):
        self._saved = {}
        for name in ("matplotlib", "matplotlib.pyplot"):
            self._saved[name] = sys.modules.pop(name, None)
            sys.modules[name] = None  # None in sys.modules -> ImportError
        return self

    def __exit__(self, *exc):
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        return False


class TestGenerateBarChart(WithTmpDir):
    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_renders_png_and_reports_path(self):
        out = self.tmp_path / "bar.png"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            viz.generate_bar_chart({"a": [1.0, 2.0], "b": [3.0, 4.0, 5.0]}, str(out))
        self.assertTrue(out.stat().st_size > 0)
        self.assertIn("Bar chart saved", buf.getvalue())

    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_single_score_condition_gets_zero_error_bar(self):
        out = self.tmp_path / "bar_single.png"
        with contextlib.redirect_stdout(io.StringIO()):
            viz.generate_bar_chart({"only": [2.0]}, str(out))
        self.assertTrue(out.stat().st_size > 0)

    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_empty_condition_is_skipped_not_rendered(self):
        out = self.tmp_path / "bar_gap.png"
        with contextlib.redirect_stdout(io.StringIO()):
            viz.generate_bar_chart({"": [], "kept": [1.0, 2.0]}, str(out))
        self.assertTrue(out.stat().st_size > 0)

    def test_missing_matplotlib_prints_warning_and_returns(self):
        out = self.tmp_path / "never.png"
        buf = io.StringIO()
        with BlockedMatplotlib():
            with contextlib.redirect_stdout(buf):
                viz.generate_bar_chart({"a": [1.0, 2.0]}, str(out))
        self.assertIn("matplotlib not available", buf.getvalue())
        self.assertFalse(out.exists())


class TestGenerateBoxPlot(WithTmpDir):
    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_renders_png_and_reports_path(self):
        out = self.tmp_path / "box.png"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            viz.generate_box_plot({"a": [1.0, 2.0, 3.0], "b": [2.0, 4.0]}, str(out))
        self.assertTrue(out.stat().st_size > 0)
        self.assertIn("Box plot saved", buf.getvalue())

    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_condition_without_scores_is_filtered_out(self):
        out = self.tmp_path / "box_gap.png"
        with contextlib.redirect_stdout(io.StringIO()):
            viz.generate_box_plot({"": [], "kept": [1.0, 2.0]}, str(out))
        self.assertTrue(out.stat().st_size > 0)

    def test_missing_matplotlib_prints_warning_and_returns(self):
        out = self.tmp_path / "never.png"
        buf = io.StringIO()
        with BlockedMatplotlib():
            with contextlib.redirect_stdout(buf):
                viz.generate_box_plot({"a": [1.0, 2.0]}, str(out))
        self.assertIn("matplotlib not available", buf.getvalue())
        self.assertFalse(out.exists())


class TestGenerateAllCharts(WithTmpDir):
    @unittest.skipUnless(HAVE_MPL, "matplotlib not installed")
    def test_writes_both_charts_into_directory(self):
        out_dir = self.tmp_path / "charts"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            viz.generate_all_charts({"a": [1.0, 2.0], "b": [3.0, 4.0]}, str(out_dir))
        self.assertTrue((out_dir / "bar_chart.png").stat().st_size > 0)
        self.assertTrue((out_dir / "box_plot.png").stat().st_size > 0)
        self.assertIn("All charts saved", buf.getvalue())

    def test_missing_matplotlib_still_creates_directory(self):
        out_dir = self.tmp_path / "charts"
        buf = io.StringIO()
        with BlockedMatplotlib():
            with contextlib.redirect_stdout(buf):
                viz.generate_all_charts({"a": [1.0]}, str(out_dir))
        self.assertTrue(out_dir.is_dir())
        self.assertIn("All charts saved", buf.getvalue())
        self.assertFalse((out_dir / "bar_chart.png").exists())


if __name__ == "__main__":
    unittest.main()
