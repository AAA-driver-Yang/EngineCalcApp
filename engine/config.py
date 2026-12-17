"""配置加载 —— 把 config/*.json 摊平成计算核吃的参数字典

为什么要单独一层：
    设计点参数原本散在 engine/turbofan.py 的 DEFAULT 里，想改一个数得翻代码。
    设计点命令和非设计点命令读取 JSON，同时保留「不给配置就用内置默认值」
    的路径，保证单元测试不依赖文件是否存在。
"""

import json
import math
import os

# 配置文件放在仓库根的 config/ 下
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(_ROOT, "config")
DEFAULT_CONFIG = os.path.join(CONFIG_DIR, "设计点配置.json")


def _flatten(raw: dict) -> dict:
    """把分组结构摊平成 {"B": 6.68, "pi_fan": 1.7, ...}

    下划线开头的键是给人看的注释，跳过。
    """
    if not isinstance(raw, dict):
        raise ValueError("配置文件顶层应为 JSON 对象")
    out = {}
    for group, val in raw.items():
        if group.startswith("_"):
            continue
        # 仓库配置按组存储，界面保存的参数直接位于顶层。
        items = val.items() if isinstance(val, dict) else [(group, val)]
        for k, v in items:
            if k.startswith("_") or k == "最后两位":
                continue
            if k in out:
                raise ValueError(f"参数重复：{k}")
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
    with open(p, encoding="utf-8-sig") as fp:
        return _flatten(json.load(fp))


def load_turbofan(path: str | None = None) -> dict:
    """校验涡扇输入，避免指定了错误文件却仍按默认值计算。"""
    from .turbofan import DEFAULT

    if path is None and not os.path.exists(DEFAULT_CONFIG):
        return {}
    cfg = load(path)
    if not cfg:
        raise ValueError(f"文件不存在或没有涡扇参数：{path or DEFAULT_CONFIG}")
    for key, value in cfg.items():
        if key not in DEFAULT:
            raise ValueError(f"未知的涡扇参数：{key}")
        if key == "bp_on_lp_shaft":
            if not isinstance(value, bool):
                raise ValueError(f"{key} 应为 true 或 false")
        elif type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{key} 应为有限数值")
    return cfg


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
