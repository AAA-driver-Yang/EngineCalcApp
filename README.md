# EngineCalcApp · 发动机原理课程设计

用 Python 计算大涵道比双轴涡扇和单轴涡喷的热力性能。可在图形界面调整参数、查看各站位总温和总压，也可用命令行复算设计点、扫描非设计点并导出数据。适合课程设计、教材算例复核和趋势分析。

[下载 Windows x64 版](https://github.com/AAA-driver-Yang/EngineCalcApp/releases/download/1.1.0/EngineCalcApp-v1.1.0-win64.zip) · [发行说明](https://github.com/AAA-driver-Yang/EngineCalcApp/releases/tag/1.1.0) · [参数、公式与算例](docs/计算说明.md) · [MIT 许可](LICENSE)

## 先跑一次默认算例

**Windows 用户**可下载上面的 v1.1.0 压缩包，完整解压后双击 `EngineCalcApp\EngineCalcApp.exe`。请保留同目录的 `_internal` 文件夹。GitHub 的 Source code 压缩包只含源码。可用 PowerShell 核对下载文件与 [SHA256SUMS.txt](release/SHA256SUMS.txt) 中的摘要。

```powershell
Get-FileHash .\EngineCalcApp-v1.1.0-win64.zip -Algorithm SHA256
```

按 **Ctrl+1** 打开双轴涡扇页，选“分开排气”，按 **F5** 计算。再按 **Ctrl+2** 查看单轴涡喷教材算例。两页工况不同，表中的推力不宜直接用于机型优劣比较。

| 默认算例 | 高度 / 马赫数 | 净推力 | 耗油率 kg/(N·h) | 复核量 |
|---|---|---:|---:|---|
| 双轴涡扇，分开排气 | 11.34 km / 0.80 | 27.39 kN | 0.06967 | 总增压比 41.99 |
| 单轴涡喷，教材 11.2 | 0 km / 0 | 36.41 kN | 0.1028 | 喷口速度 542.6 m/s |

涡扇结果是课程给定工况下的**设计点额定净推力**。涡喷教材印值为 36 495 N，程序计算约 36 411.6 N，相对偏差 −0.23%。

![双轴涡扇参数、站位和性能明细](docs/ui_v11_turbofan.png)

<details>
<summary>查看单轴涡喷界面和教材印值对照</summary>

![单轴涡喷界面](docs/ui_v11_turbojet.png)

</details>

## 从源码运行

以下命令在仓库根目录的 Windows PowerShell 中执行。建议使用带 Tcl/Tk 的 Python 3.12 或 3.13。计算和 CSV 导出只用 Python 标准库，出图、截图和生成 Word 报告的依赖见 [requirements.txt](requirements.txt)。

```powershell
py -3 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
& $py -m pip install -r requirements.txt
& $py gui.py
```

新开 PowerShell 窗口后，重新设置 `$py` 和 `$env:PYTHONUTF8` 即可。若未安装 `py` 启动器，第一行可用 `python -m venv .venv`。界面需要桌面环境，中文图表使用黑体、微软雅黑或宋体。

### 常用命令

```powershell
& $py cli.py design
& $py cli.py turbojet
& $py cli.py offdesign --h 11.34 --ma 0.8 --t45 1500
& $py cli.py offdesign
& $py cli.py sens
& $py cli.py export
& $py scripts/gen_all_figs.py
```

| 入口 | 计算内容和输出 |
|---|---|
| `design` / `turbojet` | 在终端打印涡扇或涡喷设计点及站位参数 |
| `offdesign` | 指定高度、马赫数或温度时计算单点，省略的量沿用设计点。三者都省略时输出节流、速度和高度特性 |
| `sens` | 涵道比、燃烧室出口总温、压比组合、部件效率、引气五组敏感性 |
| `export` | 向 `out/` 写入 9 个 CSV，包含设计点、敏感性和速度、高度特性 |
| `scripts/gen_all_figs.py` | 按内置基准在 `out/figs/` 生成 24 张 PNG。界面“生成全部图”生成其中 20 张 |

**换一组参数**时，复制 [设计点配置.json](config/设计点配置.json)，修改副本中的实际数值，再运行以下命令。只改“最后两位”不会触发公式换算。

```powershell
Copy-Item .\config\设计点配置.json .\my.json
# 编辑并保存 my.json 后运行
& $py cli.py design --config .\my.json
& $py cli.py offdesign --config .\my.json --t45 1500
```

`--config` 只作用于本次 `design` 或 `offdesign`。独立运行 `sens`、`export` 和全量出图脚本使用内置基准。要导出调整后的方案，在涡扇页读取参数、按 F5 并确认计算成功，再点击导出。已有同名输出会被覆盖。

**Windows 发行包的输出位置**　v1.1.0 的涡扇批量导出目录是 `EngineCalcApp\_internal\out\`，图片在其 `figs\` 子目录。压缩包已带有 9 个基准 CSV。修改参数后请重新导出并核对 `01_设计点.csv` 中的推力，避免把随包数据当成新结果。

**版本差异**　当前源码支持涡扇页和命令行互读分组及平铺 JSON，非设计点命令会显示求解警告。已发布的 v1.1.0 保持原有行为，建议用同一版本的界面保存和读取参数。

## 结果怎么读

- 涡扇默认内涵空气流量为 20 kg/s，外涵为 133.6 kg/s，总流量为 153.6 kg/s。`F` 已扣除进口动量，`Fs_总` 按总空气流量计算。
- 比较同一台发动机不同油门时用 `offdesign`。`sens` 中的温度扫描会重新确定喷口面积，代表一组不同设计方案。
- 非设计点采用简化部件特性。深度节流可能在收敛后仍触发堵塞或转速警告。无警告仅表示通过程序内的检查，不能据此确定实机运行边界。
- 混合排气只作设计点方案对比。涡喷仅支持设计点。更多内容见[计算说明](docs/计算说明.md)。

## 验证与打包

```powershell
& $py -m unittest discover -s tests -p "test_*.py"
& $py scripts/selfcheck.py
```

测试覆盖教材算例、设计点守恒、非设计点回代、混合排气、参数读取、命令行和界面。没有可用桌面时界面用例可能跳过，请查看测试输出中的 `skipped`。回代可以验证求解器在基准点的一致性，实机精度仍需独立数据验证。

如需在 Windows 上自行打包，可在同一虚拟环境运行以下命令。产物位于 `dist/EngineCalcApp/`，分发时保留整个目录。

```powershell
& $py -m pip install pyinstaller
& $py -m PyInstaller EngineCalcApp.spec
```

## 仓库导航

| 目录 | 用途 |
|---|---|
| [engine](engine/) | 大气、热物性、喷管、涡扇与涡喷循环、混合排气和非设计点求解 |
| [config](config/) · [tests](tests/) | 基准参数及回归测试 |
| [plots](plots/) · [scripts](scripts/) | 绘图、批量生成和校验脚本 |
| [report](report/) | 报告脚本与不同阶段的报告存档。[另存报告的方法](docs/计算说明.md#生成报告) |
| [release](release/) | v1.1.0 使用说明、版本记录和压缩包校验值 |

项目代码采用 [MIT 许可证](LICENSE)。引用教材、课程材料或第三方数据时请注明各自来源。
