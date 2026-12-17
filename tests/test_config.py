"""配置文件与代码默认值的一致性测试

为什么要测这个：
    config/设计点配置.json 和 engine/turbofan.py 里的 DEFAULT 是同一套参数的两份拷贝。
    改了其中一份忘了另一份，就会出现「看配置文件以为是 6.68，程序实际按 5.0 算」这种
    最难查的错——两边都自洽，只是不一致。

运行：python tests/test_config.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import config, turbofan  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_配置文件存在且能读(self):
        cfg = config.load()
        self.assertTrue(cfg, "config/设计点配置.json 读不到或为空")
        self.assertGreaterEqual(len(cfg), 20)

    def test_学号驱动量与任务书一致(self):
        """B、T45、H 必须满足任务书的学号公式（N=67）"""
        cfg = config.load()
        n = 67
        self.assertAlmostEqual(cfg["B"], 4 + 0.04 * n, places=6)
        self.assertAlmostEqual(cfg["T45"], 1600 + 3 * n, places=6)
        self.assertAlmostEqual(cfg["H"], 10 + 0.02 * n, places=6)

    def test_与代码默认值逐项一致(self):
        """配置文件不能和 turbofan.DEFAULT 漂移

        只比配置文件里出现的键；DEFAULT 独有的键（比如 bp_on_lp_shaft）不在此列。
        """
        cfg = config.load()
        diff = []
        for k, v in cfg.items():
            if k not in turbofan.DEFAULT:
                continue
            dv = turbofan.DEFAULT[k]
            if isinstance(v, (int, float)) and isinstance(dv, (int, float)):
                if abs(float(v) - float(dv)) > 1e-9:
                    diff.append(f"{k}: 配置={v} 代码={dv}")
            elif v != dv:
                diff.append(f"{k}: 配置={v!r} 代码={dv!r}")
        self.assertEqual(diff, [], "配置与代码默认值不一致：" + "; ".join(diff))

    def test_覆盖后设计点结果不变(self):
        """把配置文件喂进去，算出的设计点必须与不喂时相同"""
        r0 = turbofan.design_point()
        r1 = turbofan.design_point(config.load())
        self.assertAlmostEqual(r0["性能"]["F"], r1["性能"]["F"], delta=1e-6)
        self.assertAlmostEqual(r0["性能"]["sfc"], r1["性能"]["sfc"], delta=1e-12)

    def test_merge_只覆盖给定键(self):
        base = {"a": 1, "b": 2}
        out = config.merge(base, {"b": 99})
        self.assertEqual(out, {"a": 1, "b": 99})
        self.assertEqual(base, {"a": 1, "b": 2}, "merge 不能改动原字典")

    def test_读不到文件时返回空字典(self):
        """不存在配置时退回内置默认值，而不是抛异常"""
        self.assertEqual(config.load("不存在的路径.json"), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
