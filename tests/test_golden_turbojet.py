"""golden case 测试 —— 用教材 11.2 的单轴涡喷算例标定整条计算链

为什么要这一步：
    教材 11.2 给了从「地面静止、qm=65 kg/s、π_c=8.75、T3*=1188 K」一路算到
    F=36 495 N、sfc=0.1028 的完整过程。这是白送的标定件——如果连它都对不上，
    后面涡扇、非设计点、特性线全是空中楼阁。

容差为什么是 0.5%：
    教材在中间步骤做了圆整，最主要的一处是把 T2*=607.3 K 写成 607 K，
    这一个圆整会一路传到 π_T（3.7235 vs 3.7328）和推力（36 495 vs 36 415）。
    我们保留 607.3 不圆整，所以结果比教材更精确，偏差全部在 0.05%~0.3%。
    0.5% 的容差足以捕捉真正的错误（少压力项会差 25%、忘换 γ 会差 10% 以上），
    又不会因为圆整误报。

运行：python tests/test_golden_turbojet.py
"""

import math
import os
import sys
import unittest

# 让脚本能直接从 tests/ 目录跑起来，不用先 pip install 本包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import gases, gasdynamics, turbojet  # noqa: E402


class TestGoldenTurbojet(unittest.TestCase):
    """教材 11.2 算例逐项复现"""

    @classmethod
    def setUpClass(cls):
        cls.r = turbojet.design_point()
        cls.st = cls.r["站位"]
        cls.pf = cls.r["性能"]

    # ------------------------------------------------------------- 站位参数
    def test_进气道出口(self):
        """教材 T1*=288.15 K、p1*=σ_in·p0*=101 325 Pa"""
        self.assertAlmostEqual(self.st["T1*"], 288.15, places=2)
        self.assertAlmostEqual(self.st["p1*"], 101_325.0, delta=1.0)

    def test_压气机出口(self):
        """教材 p2*=8.75×101 325=886 594 Pa、T2*=607 K"""
        self.assertAlmostEqual(self.st["p2*"], 886_594.0, delta=50.0)
        # 教材圆整成 607，我们保留 607.3
        self.assertAlmostEqual(self.st["T2*"], 607.0, delta=1.0)

    def test_燃烧室出口(self):
        """教材 p3*=σ_b·p2*=802 367 Pa、T3*=1188 K"""
        self.assertAlmostEqual(self.st["p3*"], 802_367.0, delta=60.0)
        self.assertAlmostEqual(self.st["T3*"], 1188.0, places=6)

    def test_涡轮出口(self):
        """教材 ΔT_T=289 K、T4*=899 K、π_T=3.7235、p4*=215 481 Pa"""
        self.assertAlmostEqual(self.pf["ΔT_T"], 289.0, delta=1.0)
        self.assertAlmostEqual(self.st["T4*"], 899.0, delta=1.0)
        self.assertAlmostEqual(self.pf["π_T"], 3.7235, delta=0.02)
        self.assertAlmostEqual(self.st["p4*"], 215_481.0, delta=600.0)

    def test_喷管壅塞判据(self):
        """教材：p5*=200 397 Pa、π_b=1.978 > π_cr=1.85 → 超临界"""
        self.assertAlmostEqual(self.st["p5*"], 200_397.0, delta=600.0)
        self.assertAlmostEqual(self.pf["π_b"], 1.978, delta=0.01)
        self.assertTrue(self.pf["壅塞"], "教材判定喷管超临界，这里必须也是壅塞")
        self.assertAlmostEqual(self.pf["λ5"], 1.0, places=9)

    def test_喷管出口静压与速度(self):
        """教材 p5=108 291 Pa、V5=542.6 m/s"""
        self.assertAlmostEqual(self.st["p5"], 108_291.0, delta=400.0)
        self.assertAlmostEqual(self.st["V5"], 542.6, delta=1.0)

    def test_喷口面积(self):
        """教材 A5=0.2417 m²"""
        self.assertAlmostEqual(self.pf["A5"], 0.2417, delta=0.0015)

    # ------------------------------------------------------------- 性能
    def test_推力(self):
        """教材 F=36 495 N、单位推力 Fs=561.5 N·s/kg"""
        self.assertAlmostEqual(self.pf["F"], 36_495.0, delta=200.0)
        self.assertAlmostEqual(self.pf["Fs"], 561.5, delta=3.0)

    def test_耗油率(self):
        """教材 sfc=0.1028 kg/(N·h)"""
        self.assertAlmostEqual(self.pf["sfc"], 0.1028, delta=0.002)

    def test_油气比(self):
        """教材 f=0.01653（查表法：燃气等温焓差）

        本码用附录焓表复算得 0.01650，差 0.18%，来源是 h_a(607) 的插值
        （本码 615.4 vs 教材 614.5）。**不许为了对上印刷值去反拟合系数**——
        那是凑数，不是计算。
        """
        self.assertAlmostEqual(self.pf["f"], 0.01653, delta=2e-4)

    # ------------------------------------------------------------- 自洽性
    def test_两种推力算法互相印证(self):
        """动量+压力形式 与 教材 f(λ) 函数形式，必须给出同一个数

        两种推导路径完全不同，能对上是很强的自检：
        少写 (p5−p0)A5 压力项、或者把 qm_g 写成 qm，都会立刻暴露。
        """
        self.assertAlmostEqual(
            self.pf["F_动量法"], self.pf["F_函数法"], delta=1e-6
        )

    def test_燃气段确实换了gamma(self):
        """守住「燃气段必须用 γ=1.33」这条底线

        如果错误地沿用空气 γ=1.4，β_cr 会是 0.5283 而不是 0.5404，
        喷管出口静压会低约 2%，V5 会偏 1% 左右。
        """
        self.assertAlmostEqual(gasdynamics.beta_cr(gases.GAMMA_GAS), 0.5404, places=4)
        self.assertAlmostEqual(gasdynamics.beta_cr(1.4), 0.5283, places=4)
        # 教材把 π_cr 取 1.85（两位），精确值是 1.850604，容差取 2e-4 而不是 places=4
        self.assertAlmostEqual(
            gasdynamics.critical_pressure_ratio(gases.GAMMA_GAS), 1.8505, delta=2e-4
        )

    def test_流量系数K(self):
        """教材 K=0.0397（γ'=1.33、R=287）"""
        self.assertAlmostEqual(gasdynamics.k_flow(gases.GAMMA_GAS), 0.0397, places=4)

    def test_冲量函数f(self):
        """教材 λ5=1 时 f(λ5)=1.2591（精确值 1.259048，教材保留四位）"""
        self.assertAlmostEqual(
            gasdynamics.f_lambda(1.0, gases.GAMMA_GAS), 1.2591, delta=5e-4
        )

    def test_临界声速系数18点1(self):
        """教材用 V5 = 18.1·√T5*，那个 18.1 就是 a_cr/√T* = sqrt(2γR/(γ+1))"""
        val = gasdynamics.critical_speed(1.0, gases.GAMMA_GAS)  # T*=1 时即系数
        self.assertAlmostEqual(val, 18.1, places=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
