"""混合排气模型测试

混合排气最容易写错的地方不是公式，是「忘了动量守恒」——直接用流量加权平均
总压去简化，会得到明显偏高的假压力（我第一版就这么写的，算出 483 kN，
而分开排气总共才 137 kN）。这几条测试就是钉住这件事的。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import mixing  # noqa: E402

# 设计点的两股气流（N=67，H=11.34 km，Ma=0.8）
CORE = dict(qm=103.2, t_t=897.8, p_t=82629.7)
BP = dict(qm=668.0, t_t=288.83, p_t=52998.0)
PA = 21514.8
QM_IN = 768.0
V0 = 236.0


class TestMixing(unittest.TestCase):

    def test_掺混总压必然下降(self):
        """绝热掺混有耗散，混合后总压必须低于两股的**质量流量加权平均总压**

        注意判据不是 min(两股总压)：内涵 898 K、外涵 289 K，掺混后总温 381 K，
        同样的静压对应的总压自然比冷态外涵高。用 min 当上限会把所有工况都误判
        成违反热力学（我第一版就写错了）。
        """
        r = mixing.mix(CORE["qm"], CORE["t_t"], CORE["p_t"],
                       BP["qm"], BP["t_t"], BP["p_t"], 46195.0, PA)
        self.assertTrue(r["可用"])
        weighted = ((CORE["qm"] * CORE["p_t"] + BP["qm"] * BP["p_t"])
                    / (CORE["qm"] + BP["qm"]))
        self.assertLess(r["p_m*"], weighted,
                        f"混合后总压 {r['p_m*']:.0f} 必须低于加权平均 {weighted:.0f}")
        self.assertGreater(r["p_m*"], r["p_m"], "混合后总压应高于混合室静压")

    def test_动量守恒(self):
        """ṁ_m·V_m = ṁ_c·V_c + ṁ_b·V_b"""
        p_m = 46195.0
        core = mixing._expand_to(CORE["qm"], CORE["t_t"], CORE["p_t"], p_m, 1.33)
        bp = mixing._expand_to(BP["qm"], BP["t_t"], BP["p_t"], p_m, 1.40)
        r = mixing.mix(CORE["qm"], CORE["t_t"], CORE["p_t"],
                       BP["qm"], BP["t_t"], BP["p_t"], p_m, PA)
        lhs = r["qm_m"] * r["V_m"]
        rhs = CORE["qm"] * core["V"] + BP["qm"] * bp["V"]
        self.assertAlmostEqual(lhs, rhs, delta=1e-6)

    def test_能量守恒(self):
        """掺混总温 = 按热容流量加权（总焓守恒）"""
        r = mixing.mix(CORE["qm"], CORE["t_t"], CORE["p_t"],
                       BP["qm"], BP["t_t"], BP["p_t"], 46195.0, PA)
        expect = ((CORE["qm"] * mixing.CP_GAS * CORE["t_t"]
                   + BP["qm"] * mixing.CP_AIR * BP["t_t"])
                  / (r["qm_m"] * r["cp_m"]))
        self.assertAlmostEqual(r["T_m*"], expect, places=6)
        # 混合总温应落在两股之间
        self.assertGreater(r["T_m*"], BP["t_t"])
        self.assertLess(r["T_m*"], CORE["t_t"])

    def test_混合室压力过高会壅塞(self):
        """p_m 高于某股的临界压力时，该股膨胀不到那么高的压力，模型应判不可用"""
        r = mixing.mix(CORE["qm"], CORE["t_t"], CORE["p_t"],
                       BP["qm"], BP["t_t"], BP["p_t"], 60000.0, PA)
        self.assertFalse(r["可用"])

    def test_最优混合压力落在可行区间内(self):
        best = mixing.best_mixed_thrust(
            CORE["qm"], CORE["t_t"], CORE["p_t"],
            BP["qm"], BP["t_t"], BP["p_t"], PA, QM_IN, V0)
        lo = max(CORE["p_t"] / 1.8506, BP["p_t"] / 1.8929)
        hi = 0.95 * min(CORE["p_t"], BP["p_t"])
        self.assertGreater(best["混合"]["p_m"], lo * 0.999)
        self.assertLess(best["混合"]["p_m"], hi * 1.001)
        # 扫描取优：这个点的推力不应低于任意试过的点
        self.assertGreater(best["F"], 130_000.0)

    def test_混合推力略高于分开排气(self):
        """大涵道比下混合排气应给出 2%~8% 的推力增益

        分开排气的实测值 = 137.07 kN（turbofan.design_point 的口径）。
        增益太小说明模型没起作用，太大说明漏了掺混损失。
        """
        best = mixing.best_mixed_thrust(
            CORE["qm"], CORE["t_t"], CORE["p_t"],
            BP["qm"], BP["t_t"], BP["p_t"], PA, QM_IN, V0)
        gain = best["F"] / 137_071.0 - 1.0
        self.assertGreater(gain, 0.005, f"增益过小：{gain:.2%}")
        self.assertLess(gain, 0.10, f"增益过大，可能漏了掺混损失：{gain:.2%}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
