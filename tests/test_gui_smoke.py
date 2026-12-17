# -*- coding: utf-8 -*-
"""界面冒烟测试（v1.1 双页签）

需要桌面环境（tkinter Tk()）。无显示器的 CI 上自动 skip。
测的是界面这一层：页签结构、默认数字、改参数会重算、非法输入被拦住、
单轴涡喷结果能导出 CSV。
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import tkinter as tk
    HAS_TK = True
except Exception:          # 无 tk
    HAS_TK = False


@unittest.skipUnless(HAS_TK, "没有可用的 tk 显示环境")
class TestGui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gui
        cls.gui = gui
        try:
            cls.app = gui.App()
        except tk.TclError as exc:      # 无桌面 / 无显示
            raise unittest.SkipTest("tk 起不来：%s" % exc)
        cls.app.withdraw()
        cls.tf = cls.app.tabs[0]
        cls.tj = cls.app.tabs[1]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.app.destroy()
        except Exception:
            pass

    def tearDown(self):
        # 每个用例后把两页恢复默认，避免互相污染
        self.tf.reset_cfg()
        self.tj.reset_cfg()

    # ------------------------------------------------------------------ 结构
    def test_two_tabs(self):
        texts = [self.app.notebook.tab(i, "text").strip()
                 for i in range(self.app.notebook.index("end"))]
        self.assertEqual(texts, ["双轴涡扇", "单轴涡喷"])

    def test_select_tab(self):
        self.app.select_tab("turbojet")
        self.assertEqual(self.app.notebook.index(self.app.notebook.select()), 1)
        self.app.select_tab("turbofan")
        self.assertEqual(self.app.notebook.index(self.app.notebook.select()), 0)

    # ------------------------------------------------------------------ 涡扇
    def test_turbofan_default_cards(self):
        self.assertAlmostEqual(float(self.tf.cards["F"].value.cget("text")), 27.39, places=2)
        self.assertAlmostEqual(float(self.tf.cards["sfc"].value.cget("text")), 0.0697, places=4)
        self.assertAlmostEqual(float(self.tf.cards["B"].value.cget("text")), 6.68, places=2)
        self.assertAlmostEqual(float(self.tf.cards["OPR"].value.cget("text")), 41.99, places=2)
        self.assertEqual(len(self.tf.tree.get_children()), 10)
        self.assertGreaterEqual(len(self.tf.detail.get_children()), 15)

    def test_turbofan_change_updates(self):
        before = self.tf.cards["F"].value.cget("text")
        self.tf.vars["qm"].set("25")
        self.tf.recompute()
        after = self.tf.cards["F"].value.cget("text")
        self.assertNotEqual(before, after)
        self.assertIn("计算完成", self.tf.status_msg)
        # 混合排气也能算
        self.tf.exhaust_mode.set("混合排气")
        self.tf.recompute()
        self.assertIn("混合排气", self.tf.status_msg)
        self.tf.exhaust_mode.set("分开排气")

    def test_turbofan_load_grouped_config(self):
        self.tf.vars["qm"].set("25")
        with patch.object(self.gui.filedialog, "askopenfilename",
                          return_value=self.gui.config.DEFAULT_CONFIG):
            self.tf.load_cfg()
        self.assertEqual(float(self.tf.vars["qm"].get()), 20.0)
        self.assertIn("已读入参数", self.tf.status_msg)

    def test_turbofan_bad_input_is_marked(self):
        self.tf.vars["qm"].set("不是数")
        self.tf.recompute()
        self.assertIn("不是数字", self.tf.note.cget("text"))
        self.assertEqual(str(self.tf.entries["qm"].cget("style")), "Bad.TEntry")
        self.tf.vars["qm"].set("20")
        self.tf.recompute()
        self.assertEqual(self.tf.note.cget("text"), "")

    # ------------------------------------------------------------------ 涡喷
    def test_turbojet_golden_cards(self):
        self.assertEqual(self.tj.cards["F"].value.cget("text"), "36.41")
        self.assertEqual(self.tj.cards["sfc"].value.cget("text"), "0.1028")
        self.assertEqual(self.tj.cards["Fs"].value.cget("text"), "560.2")
        self.assertEqual(self.tj.cards["V5"].value.cget("text"), "542.6")
        self.assertEqual(len(self.tj.tree.get_children()), 5)
        self.assertEqual(len(self.tj.bench.get_children()), 5)

    def test_turbojet_change_updates(self):
        before = self.tj.cards["F"].value.cget("text")
        self.tj.vars["pi_c"].set("10")
        self.tj.recompute()
        self.assertNotEqual(before, self.tj.cards["F"].value.cget("text"))
        # 改回来应回到 golden 值
        self.tj.vars["pi_c"].set("8.75")
        self.tj.recompute()
        self.assertEqual(self.tj.cards["F"].value.cget("text"), "36.41")

    def test_turbojet_bad_input_is_marked(self):
        self.tj.vars["pi_c"].set("oops")
        self.tj.recompute()
        self.assertIn("不是数字", self.tj.note.cget("text"))
        self.assertEqual(str(self.tj.entries["pi_c"].cget("style")), "Bad.TEntry")
        self.tj.vars["pi_c"].set("8.75")
        self.tj.recompute()
        self.assertEqual(self.tj.note.cget("text"), "")

    def test_turbojet_csv_export(self):
        from engine import turbojet
        d = turbojet.design_point()
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            self.gui.write_turbojet_csv(path, d)
            with open(path, encoding="utf-8-sig") as fh:
                txt = fh.read()
            self.assertIn("推力 F", txt)
            self.assertIn("36411.6", txt)
            self.assertIn("喷口速度 V5", txt)
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
