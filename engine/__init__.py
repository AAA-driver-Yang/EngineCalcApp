"""engine 包 —— 民用涡喷/涡扇发动机热力计算

模块地图：
    gases.py        气体物性常数（定比热容法，教材第 11 章口径）
    atmos.py        标准大气 + 来流总参数（11.1~11.8 式）
    gasdynamics.py  一维等熵气动函数 q(λ)、f(λ)、临界压比、流量系数 K（11.31~11.33 式）
    turbojet.py     单轴涡喷设计点热力计算（对应教材 11.2 节，golden case）
"""

__all__ = ["gases", "atmos", "gasdynamics", "turbojet"]
