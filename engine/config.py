"""配置加载 —— 把 config/*.json 摊平成计算核吃的参数字典

为什么要单独一层：
    设计点参数原本散在 engine/turbofan.py 的 DEFAULT 里，想改一个数得翻代码。
    这里把参数集中到 JSON，改配置就改全项目；同时保留「不给配置就用内置默认值」
    的路径，保证单元测试不依赖文件是否存在。
"""

import json
import os

# 配置文件放在仓库根的 config/ 下
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(_ROOT, "config")
DEFAULT_CONFIG = os.path.join(CONFIG_DIR, "设计点配置.json")

# JSON 里按中文分组写，读进来要摊平成一层的键值对
_GROUPS = ("原始数据", "飞行条件", "流量", "循环参数", "总压恢复", "部件效率", "冷却与引气")


def _flatten(raw: dict) -> dict:
    """把分组结构摊平成 {"B": 6.68, "pi_fan": 1.7, ...}

    下划线开头的键是给人看的注释，跳过。
    """
    out = {}
    for group, val in raw.items():
        if group.startswith("_") or not isinstance(val, dict):
            continue
        for k, v in val.items():
            if k.startswith("_"):
                continue
            out[k] = v
    return out


def load(path: str | None = None) -> dict:
    """读配置，返回摊平后的参数字典

    path 为 None 时读 config/设计点配置.json；文件不存在就返回空字典，
    让调用方退回模块内置的 DEFAULT。
    """
    p = path or DEFAULT_CONFIG
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fp:
        return _flatten(json.load(fp))


def merge(base: dict, override: dict | None) -> dict:
    """覆盖式合并：override 里有的键盖掉 base，没有的保留"""
    out = dict(base)
    if override:
        out.update(override)
    return out


if __name__ == "__main__":
    cfg = load()
    print(f"配置文件：{DEFAULT_CONFIG}")
    print(f"读到 {len(cfg)} 项：")
    for k, v in cfg.items():
        print(f"  {k:<14s} = {v}")
