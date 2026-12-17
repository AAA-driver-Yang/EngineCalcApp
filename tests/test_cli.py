"""从用户给出的配置到命令行表格的回归测试。"""

import contextlib
import io
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import cli
from engine import sensitivity, turbofan


class TestCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "参数.json"

    def test_invalid_config_does_not_run_default_case(self):
        for data in (None, '{}', '{"qm_typo": 25}', '{"qm": "25"}',
                     '{"流量":{"qm":25},"qm":20}', '{"qm":NaN}'):
            with self.subTest(data=data):
                if data is not None:
                    self.path.write_text(data, encoding="utf-8")
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    cli.main(["design", "--config", str(self.path)])
                self.assertEqual(exc.exception.code, 2)

    def test_gui_json_and_utf8_bom(self):
        self.path.write_text('{"B": 6.5, "qm": 25}', encoding="utf-8-sig")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = cli.cmd_design(Namespace(config=str(self.path)))
        self.assertEqual(result["输入"]["qm"], 25)
        self.assertIn("B=6.5", output.getvalue())

    def test_all_sweeps_use_same_design(self):
        self.path.write_text('{"流量":{"qm":25}}', encoding="utf-8")
        args = Namespace(config=str(self.path), h=None, ma=None, t45=None)
        expected = turbofan.design_point({"qm": 25})["性能"]["F"]
        with contextlib.redirect_stdout(io.StringIO()):
            throttle, speed, altitude = cli.cmd_offdesign(args)
        self.assertAlmostEqual(throttle[0]["F"] * 1000, expected, delta=0.01)
        for rows, key, value in [(speed, "Ma", 0.8), (altitude, "H", 11.34)]:
            point = next(row for row in rows if row[key] == value)
            self.assertAlmostEqual(point["F"], expected, delta=0.01)

    def test_deep_throttle_warning(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            cli.main(["offdesign", "--t45", "1000"])
        self.assertIn("超过堵塞点", output.getvalue())
        for rows in (sensitivity.sweep_Ma([0.8], t45=1000),
                     sensitivity.sweep_H([11.34], t45=1000)):
            self.assertEqual(rows[0]["可行"], 1)
            self.assertIn("超过堵塞点", rows[0]["警告"])
