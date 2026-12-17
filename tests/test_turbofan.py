"""涡扇设计点测试

分两部分：
  A. 物理自洽性 —— 质量、能量、功率、推力四条守恒必须闭合。这类测试和教材
     无关，任何参数下都得过，所以最禁得起改。
  B. 教材 11.3 对照 —— 用混排算例的前半段（到 5 截面为止，混排和分排完全
     相同）验证风扇/高压压气机/涡轮冷却掺混/双轴功率平衡这一段链条。

关于 11.3 的容差为什么放到 1%：
    教材 11.3 印刷自相矛盾——它印的 f=0.0358，用它自己的能量平衡式(11.17)
    反算是 0.0318；它印的 T4.5=1477.77 K，用它自己的功率平衡式(11.19)反算是
    1462 K。这类印刷/OCR 错误没法对齐，所以只对到 1%，并且把教材印的值和
    反算值都写进断言注释，免得以后有人以为是我们算错。

运行：python tests/test_turbofan.py
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import gasdynamics, gases, turbofan  # noqa: E402


class TestTurbofanPhysical(unittest.TestCase):
    """A 部分：守恒闭合（与教材无关，任何参数下都必须成立）"""

    @classmethod
    def setUpClass(cls):
        cls.r = turbofan.design_point()
        cls.c = cls.r["输入"]
        cls.st = cls.r["站位"]
        cls.pf = cls.r["性能"]
        cls.nz = cls.r["喷管"]

    def test_总增压比链(self):
        """p45* = σ_in·π_fan·π_bp·π_hpc·σ_b·p0*，一环都不能少"""
        c = self.c
        p0t = self.r["来流"]["p0*"]
        expect = (
            c["sigma_in"] * c["pi_fan"] * c["pi_bp"] * c["pi_hpc"]
            * c["sigma_b"] * p0t
        )
        self.assertAlmostEqual(self.st["45"]["p*"] / expect, 1.0, places=9)

    def test_压气机温度单调升涡轮温度单调降(self):
        """压气机要升温（压缩功），涡轮要降温（膨胀做功），方向错了必是符号错"""
        seq_up = ["2", "22", "3",
                  "4", "45"]
        temps = [self.st[k]["T*"] for k in seq_up]
        for a, b in zip(temps, temps[1:]):
            self.assertGreater(b, a, "压气机/燃烧室沿途温度必须依次升高")
        seq_dn = ["4a", "5", "4c",
                  "6"]
        temps = [self.st[k]["T*"] for k in seq_dn]
        for a, b in zip(temps, temps[1:]):
            self.assertLess(b, a, "涡轮沿途温度必须依次降低")

    def test_压力沿途单调(self):
        """总压在压气机段升、涡轮段降、喷管内降"""
        self.assertGreater(self.st["4"]["p*"],
                           self.st["3"]["p*"])
        self.assertGreater(self.st["3"]["p*"],
                           self.st["22"]["p*"])
        self.assertLess(self.st["5"]["p*"],
                        self.st["45"]["p*"])
        self.assertLess(self.st["6"]["p*"],
                        self.st["5"]["p*"])

    def test_低压轴功率平衡(self):
        """低压涡轮发出功 × 机械效率 = 风扇(总流量) + 增压级 + 功率提取"""
        c = self.c
        frac_4c = (1 - c["beta_bleed"] - c["delta1"] - c["delta2"]) * (
            1 + self.pf["f"]) + c["delta1"] + c["delta2"]
        turbine_power = frac_4c * gases.CP_GAS * self.pf["ΔT_LPT"] * c["eta_mlp"]
        # 功率提取要按机械效率折算（附件拿到的功是轴功打 η 折扣后的）
        demand = (self.pf["风扇耗功"] * (1 + c["B"])
                  + self.pf["增压级耗功"] + c["ct0"] / c["eta_mlp"])
        self.assertAlmostEqual(turbine_power / demand, 1.0, places=9)

    def test_高压轴功率平衡(self):
        """高压涡轮发出功 × 机械效率 = 高压压气机耗功"""
        c = self.c
        frac_4a = (1 - c["beta_bleed"] - c["delta1"] - c["delta2"]) * (
            1 + self.pf["f"]) + c["delta1"]
        turbine_power = frac_4a * gases.CP_GAS * self.pf["ΔT_HPT"] * c["eta_mhp"]
        self.assertAlmostEqual(turbine_power / self.pf["高压压气机耗功"], 1.0, places=6)

    def test_燃烧室能量平衡(self):
        """查表法的能量方程回代：f 必须把 h(T45) 精确顶上去

        原来校验的是等价比热形式 f·Hu·ηb = (1+f)·cp_g·T45 − cp_a·T4，
        那是简式的能量方程。改查表法后焓随温度变，同一个 f 代回简式会差 2%
        ——那个差正是变比热效应本身，不是错误。
        所以校验也换成查表法的方程：h3a = h2a + f·(ζb·Hu − H3* + h2a)。
        """
        from engine import enthalpy
        c = self.c
        f = self.pf["f"]
        t4 = self.st["4"]["T*"]
        t45 = self.st["45"]["T*"]
        h2a = enthalpy.h_air(t4)
        h3a = enthalpy.h_air(t45)
        h3s = enthalpy.h_star(t45)
        lhs = h2a + f * (c["eta_b"] * gases.HU - h3s + h2a)
        self.assertAlmostEqual(lhs / h3a, 1.0, places=8)

    def test_质量守恒(self):
        """内涵排气 + 外涵排气 = 进气 + 燃油 − 飞机引气"""
        c = self.c
        out = self.nz["内涵排气流量"] + self.nz["外涵排气流量"]
        inn = c["qm"] * (1 + c["B"]) + self.pf["燃油流量"] - c["beta_bleed"] * c["qm"]
        self.assertAlmostEqual(out / inn, 1.0, places=9)

    def test_推力守恒(self):
        """总推力 = 内涵推力 + 外涵推力"""
        self.assertAlmostEqual(
            (self.pf["F_内涵"] + self.pf["F_外涵"]) / self.pf["F"], 1.0, places=9
        )

    def test_耗油率定义(self):
        """sfc = 3600·燃油流量/F"""
        self.assertAlmostEqual(
            self.pf["sfc"] / (3600.0 * self.pf["燃油流量"] / self.pf["F"]), 1.0, places=9
        )

    def test_单位推力两种口径(self):
        """Fs_内涵 = F/qm，Fs_总 = F/(qm(1+B))，两者差一个 (1+B)"""
        c = self.c
        self.assertAlmostEqual(
            self.pf["Fs_内涵"] / (self.pf["F"] / c["qm"]), 1.0, places=9
        )
        self.assertAlmostEqual(
            self.pf["Fs_总"] * (1 + c["B"]) / self.pf["Fs_内涵"], 1.0, places=9
        )

    def test_壅塞喷管速度等于临界声速(self):
        """喷管一旦壅塞，出口速度就是 λ=1 时的临界声速 a_cr = √(2γR/(γ+1))·√T*

        注意系数跟 γ 有关，不是常数：燃气段 γ=1.33 得 18.1013（教材圆整成 18.1），
        外涵是纯空气 γ=1.4 得 18.2983。这里对精确值断言，别拿 18.1 套外涵。
        """
        for name in ("内涵", "外涵"):
            nz = self.nz[name]
            gam = gases.GAMMA_GAS if name == "内涵" else gases.GAMMA_AIR
            self.assertTrue(nz["壅塞"], "大涵道比巡航状态下两个喷管都应为超临界")
            self.assertAlmostEqual(
                nz["V"] / gasdynamics.critical_speed(nz["T*"], gam), 1.0, places=9
            )
            coef = nz["V"] / math.sqrt(nz["T*"])
            self.assertAlmostEqual(
                coef, math.sqrt(2.0 * gam * 287.0 / (gam + 1.0)), places=9
            )

    def test_参数合理区间(self):
        """整机参数落在民用大涵道比涡扇的常识区间内（越界通常意味着某处符号或单位错）"""
        self.assertTrue(0.02 < self.pf["f"] < 0.06, f"油气比 {self.pf['f']} 不合理")
        self.assertTrue(250 < self.pf["Fs_内涵"] < 2000, "单位推力越界")
        self.assertTrue(0.05 < self.pf["sfc"] < 0.12, f"sfc={self.pf['sfc']} 越界")
        t6 = self.st["6"]["T*"]
        self.assertTrue(700 < t6 < 1100, f"低压涡轮出口温度 {t6} 越界")
        t4 = self.st["4"]["T*"]
        self.assertTrue(600 < t4 < 900, f"高压压气机出口温度 {t4} 越界")


class TestTurbofanVsTextbook(unittest.TestCase):
    """B 部分：按教材 11.3 混排算例的给定条件，对照前五个截面

    截至 5 截面为止，混合排气和分别排气的流程完全一样，所以可以拿来标定。
    11.3 的站位是 0-2-22-3-4-4a-4.5-4c-5，本码用的是 0-2-22-3-4-45-4a-5-4c-6，
    对应关系：教材 4 ≡ 本码 45，教材 4.5 ≡ 本码 5，教材 5 ≡ 本码 6。
    """

    @classmethod
    def setUpClass(cls):
        cfg = dict(
            H=11.0, Ma0=1.6, qm=100.0, B=0.40, T45=1800.0,
            pi_fan=3.8, pi_bp=1.0, pi_hpc=4.474,
            sigma_in=0.9335, sigma_b=0.97,
            eta_fan=0.868, eta_bp=1.0, eta_hpc=0.878, eta_b=0.98,
            eta_HPT=0.89, eta_LPT=0.91, eta_mhp=0.98, eta_mlp=0.98,
            delta1=0.05, delta2=0.05, beta_bleed=0.01, ct0=3.0,
        )
        cls.r = turbofan.design_point(cfg)
        cls.st = cls.r["站位"]

    def _check(self, key, t_ref, p_ref, tol=0.005):
        t = self.st[key]["T*"]
        p = self.st[key]["p*"]
        self.assertLess(abs(t - t_ref) / t_ref, tol, f"{key} 总温 {t:.2f} vs 教材 {t_ref}")
        self.assertLess(abs(p - p_ref) / p_ref, tol, f"{key} 总压 {p:.1f} vs 教材 {p_ref}")

    def test_风扇进口(self):
        """教材 T2*=327.57 K、p2*=0.9006e5 Pa"""
        self._check("2", 327.57, 9.006e4)

    def test_风扇出口(self):
        """教材 T22*=502.8 K（书上 11.11 式算出 502.8）、p22*=3.42e5 Pa"""
        self._check("22", 502.8, 3.42e5)

    def test_高压涡轮进口掺混温度(self):
        """教材 T4a=1741.56 K、p4a=1.484e6 Pa —— 验证冷却引气掺混模型"""
        self._check("4a", 1741.56, 1.484e6)

    def test_教材印值本身自相矛盾(self):
        """把教材 11.3 的印刷矛盾钉成测试，防止以后有人拿它来「修」我们的代码

        教材印 f=0.0358。同一节的式(11.17)属于等价比热简式，用它反算是 0.0318；
        本码改查表法后算 0.0311。两者差 2.2%，但**都远小于印刷的 0.0358**。
        所以这条测试只钉一件事：算出来的 f 绝不等于书上印的 0.0358。
        """
        cfg = self.r["输入"]
        f = self.r["性能"]["f"]
        self.assertAlmostEqual(f, 0.0311, delta=0.0006)   # 查表法；简式约 0.0318
        self.assertGreater(abs(f - 0.0358), 0.004,
                           "若哪天算出 0.0358，说明口径被改了，回来查这条注释")
        frac_4a = (1 - cfg["beta_bleed"] - cfg["delta1"] - cfg["delta2"]) * (
            1 + f) + cfg["delta1"]
        t4 = self.st["4"]["T*"]
        t4a = self.st["4a"]["T*"]
        dt = gases.CP_AIR * (t4 - self.st["22"]["T*"]) / (
            gases.CP_GAS * frac_4a * cfg["eta_mhp"])
        t45_book = t4a - dt
        self.assertLess(abs(t45_book - 1462.0), 3.0)
        self.assertGreater(abs(t45_book - 1477.77), 10.0, "若这项不再成立，说明容差逻辑要重看")


if __name__ == "__main__":
    unittest.main(verbosity=2)
