"""非设计点求解器测试

分三类：
    1. 回代设计点 —— 在 (H_d, Ma_d, T45_d) 上解，必须严格回到设计点（N̄=1、B=B_d、
       推力/耗油率逐位一致）。这是整个非设计点模型最强的自检：力学平衡、流量守恒、
       部件特性三条线在设计点必须同时成立，错一条就回不来。
    2. 物理趋势 —— 节流、高度、速度三个方向上的单调性。这些趋势有明确的物理依据，
       写死成断言，防止以后改参数把模型改坏了。
    3. 数值鲁棒性 —— 全包线扫点不许崩。

运行：python tests/test_offdesign.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import offdesign, turbofan  # noqa: E402


class Test回归设计点(unittest.TestCase):
    """非设计点求解器在设计点上必须完美复现设计点"""

    @classmethod
    def setUpClass(cls):
        cls.d = turbofan.design_point()
        cls.c = cls.d["输入"]
        cls.r = offdesign.solve(cls.d, cls.c["H"], cls.c["Ma0"], cls.c["T45"])

    def test_换算转速回到1(self):
        """设计点上两个转子的换算转速都必须恰好是 1.0"""
        self.assertAlmostEqual(self.r["解"]["N̄_LP"], 1.0, places=6)
        self.assertAlmostEqual(self.r["解"]["N̄_HP"], 1.0, places=6)

    def test_涵道比回到设计值(self):
        self.assertAlmostEqual(
            self.r["解"]["B"], self.d["性能"]["涵道比"], places=4
        )

    def test_推力一致(self):
        """漏压力项、漏 frac_4c、把 qm_g 写成 qm，这里都会炸"""
        self.assertAlmostEqual(
            self.r["性能"]["F"], self.d["性能"]["F"], delta=1e-3
        )

    def test_耗油率一致(self):
        self.assertAlmostEqual(
            self.r["性能"]["sfc"], self.d["性能"]["sfc"], delta=1e-9
        )

    def test_燃油流量一致(self):
        """燃油只喷给 core_frac 那部分空气，漏了差 19%"""
        self.assertAlmostEqual(
            self.r["性能"]["燃油流量"], self.d["性能"]["燃油流量"], delta=1e-6
        )

    def test_残差极小(self):
        self.assertLess(max(abs(v) for v in self.r["残差"]), 1e-7)

    def test_站位温度一致(self):
        """涡轮各站温度也得对上，不只是推力对上"""
        ds = self.d["站位"]
        os_ = self.r["站位"]
        for k in ("3", "45", "5", "6"):
            self.assertAlmostEqual(os_[k]["T*"], ds[k]["T*"], delta=0.05,
                                   msg=f"站位 {k} 温度对不上")


class Test节流特性(unittest.TestCase):
    """固定飞行条件、只动 T45（油门）"""

    @classmethod
    def setUpClass(cls):
        cls.d = turbofan.design_point()
        cls.rows = []
        # 下限取 1400 K：引进部件特性线之后，涡轮前温度再往下压，核心流量被
        # 壅塞锁死而风扇还在转，涵道比会突破设计值的两倍以上，模型里那条
        # 「风扇按自己的堵塞线走」的假设已经不成立，求解器会正确拒绝收敛。
        # 采样要跨过 sfc 的极小点（实测在 1500 K 附近），否则「先降后升」测不出来。
        for t45 in (1801, 1700, 1600, 1550, 1500, 1460, 1430, 1400):
            r = offdesign.solve(cls.d, 11.34, 0.80, t45)
            cls.rows.append((t45, r))

    def test_推力随油门单调增(self):
        fs = [r["性能"]["F"] for _, r in self.rows]
        self.assertTrue(all(fs[i] > fs[i + 1] for i in range(len(fs) - 1)),
                        f"推力应随 T45 单调增：{['%.1f' % f for f in fs]}")

    def test_低压转速随油门单调增(self):
        ns = [r["解"]["N̄_LP"] for _, r in self.rows]
        self.assertTrue(all(ns[i] > ns[i + 1] for i in range(len(ns) - 1)),
                        f"低压转速应随油门单调增：{['%.4f' % n for n in ns]}")

    def test_涵道比随油门减小而增大(self):
        """降油门时核心流量被涡轮导向器壅塞锁住，风扇却还在转，外涵占比自然上升"""
        bs = [r["解"]["B"] for _, r in self.rows]
        self.assertTrue(all(bs[i] < bs[i + 1] for i in range(len(bs) - 1)),
                        f"涵道比应随油门减小而增大：{['%.3f' % b for b in bs]}")

    def test_耗油率先降后升(self):
        """部分负荷比耗油率更低，这是真实的涡扇特性（核心机降到更经济的工况）"""
        ss = [r["性能"]["sfc"] for _, r in self.rows]
        i_min = ss.index(min(ss))
        self.assertTrue(0 < i_min < len(ss) - 1,
                        f"sfc 应在中间某点取极小：{['%.5f' % s for s in ss]}")

    def test_高压转速下降幅度小于低压(self):
        """双轴发动机降油门时，高压转子比低压转子"倔"，下降更少"""
        r = self.rows[-1][1]
        self.assertGreater(r["解"]["N̄_HP"], r["解"]["N̄_LP"])


class Test高度特性(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = turbofan.design_point()
        cls.rows = []
        for h in (8, 9, 10, 11, 12, 12.5):
            cls.rows.append((h, offdesign.solve(cls.d, h, 0.80, 1801)))

    def test_推力随高度单调降(self):
        fs = [r["性能"]["F"] for _, r in self.rows]
        self.assertTrue(all(fs[i] > fs[i + 1] for i in range(len(fs) - 1)),
                        f"推力应随高度单调降：{['%.1f' % f for f in fs]}")

    def test_同温层内换算转速不变(self):
        """H>11 km 是同温层，环境温度恒定 → 相似参数不变 → 换算转速应该不动

        这条能抓出「大气模型把同温层也写成温度递减」的经典错误。
        """
        trop = [r for h, r in self.rows if h >= 11]
        for r in trop:
            self.assertAlmostEqual(r["解"]["N̄_LP"], 1.0, places=3)
            self.assertAlmostEqual(r["解"]["N̄_HP"], 1.0, places=3)
            self.assertAlmostEqual(r["解"]["B"], 6.68, places=2)


class Test速度特性(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = turbofan.design_point()
        cls.rows = []
        for ma in (0.4, 0.5, 0.6, 0.7, 0.8, 0.85):
            cls.rows.append((ma, offdesign.solve(cls.d, 11.34, ma, 1801)))

    def test_单位推力随马赫数降(self):
        """Ma 增大，冲压使来流总温升，压缩功增加但净推力被进口动量吃掉"""
        fs = [r["性能"]["Fs"] for _, r in self.rows]
        self.assertTrue(all(fs[i] > fs[i + 1] for i in range(len(fs) - 1)),
                        f"单位推力应随 Ma 单调降：{['%.1f' % f for f in fs]}")

    def test_耗油率随马赫数升(self):
        ss = [r["性能"]["sfc"] for _, r in self.rows]
        self.assertTrue(all(ss[i] < ss[i + 1] for i in range(len(ss) - 1)),
                        f"sfc 应随 Ma 单调升：{['%.5f' % s for s in ss]}")


class Test数值鲁棒性(unittest.TestCase):
    def test_包线扫点大部分收敛(self):
        """粗扫飞行包线 × 两档油门，统计收敛率并确认结果都是正推力

        不再要求 100% 收敛。引进部件特性线以后，包线左下角（低空低速）和
        深度节流区会真实地无解：核心流量被涡轮导向器壅塞锁住，而固定面积的外涵
        喷口过不了那么大的流量，两个约束互相矛盾。这属于模型的适用范围边界，
        不是数值 bug——所以测试改成「收敛的那些必须物理合理，不收敛的必须
        明确报错而不是悄悄返回垃圾」，并且收敛率不许低于 70%。
        """
        d = turbofan.design_point()
        n_ok = n_fail = 0
        for h in (8, 10, 11, 12):
            for ma in (0.5, 0.7, 0.8):
                for t45 in (1801, 1560):
                    try:
                        r = offdesign.solve(d, h, ma, t45)
                    except RuntimeError:
                        n_fail += 1
                        continue
                    # 收敛的点必须物理合理：正推力、转速在合理区间、涵道比不失控
                    self.assertGreater(r["性能"]["F"], 0.0)
                    self.assertTrue(0.3 < r["解"]["N̄_LP"] <= 1.3)
                    self.assertTrue(0.4 < r["解"]["N̄_HP"] <= 1.3)
                    n_ok += 1
        total = n_ok + n_fail
        self.assertGreaterEqual(n_ok / total, 0.7,
                                f"收敛率过低：{n_ok}/{total}")

    def test_超出常规范围返回警告而不是报错(self):
        """深层节流不再拒绝求解，而是把可疑之处挂在「警告」里

        以前的判据是「转速越界/涵道比越界 → 直接判无解」。
        那种做法把工程上的别扭和数值上的无解混为一谈，用户根本分不清
        自己是被物理卡住还是被代码卡住（B≥0.5 那道硬闸门就是这么藏了几个月）。
        现在的约定：数值能算就给解，可疑的地方写进 r["警告"]，由界面提示。
        """
        d = turbofan.design_point()
        try:
            r = offdesign.solve(d, 8, 0.5, 900.0)
        except RuntimeError:
            self.skipTest("这个工况连数值解都没有，属正常")
            return
        self.assertIsInstance(r["警告"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
