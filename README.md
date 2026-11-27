# STM Viewer

**简体中文** | [English](README.en.md) | [日本語](README.ja.md)

STM Viewer 是一个用于分析 Nanonis `.sxm` 扫描的 Windows 桌面工具。在同一窗口里可以校正扫描标尺、测量剖面，并通过二维 FFT 检查和滤除周期性条纹。

- **标定 · Calibration** — 直接输入已知的 X/Y/Z 压电系数，或在扫描图上选取参考三角形，预览拟合误差后一步应用 X/Y 标定。
- **测量 · Measurement** — 在图上拖出一条线，直接读取长度和沿线剖面，在剖面图上标记峰位即可计算平均峰间距。
- **频谱与滤波 · FFT** — 在扫描图和二维频谱间切换，在频谱上框选要屏蔽的频率，再切回扫描图比较滤波效果。

![STM Viewer 主界面，显示二硒化钨扫描图和剖面测量线](docs/screenshots/stm-viewer.png)

## 快速开始

1. 安装带 Tcl/Tk 的 Python 3.14，在项目根目录用 PowerShell 运行以下命令。直接从源码运行只需 Python 标准库和 Tkinter。

   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\python.exe -m stm_calibration
   ```

2. 在左侧 `Scan files` 点 `Open folder…`，选择存放 `.sxm` 文件的目录。程序会打开列表中的第一份扫描。可选择 `examples` 试用二硒化钨扫描。 [示例数据与授权](examples/)
3. 在右侧 `Display settings` 选择 `Channel`、`Direction` 和 `Processing`。滚轮缩放，拖动平移，点 `Fit` 恢复适合窗口的视图。

创建虚拟环境后，也可以双击 `launch_gui.cmd`，或运行 `.\.venv\Scripts\python.exe .\stm_gui.py`。

## 标定（Calibration）

**已知压电系数**时，打开 `Calibration → Manual`，按 nm/V 填入要调整的 X、Y、Z 系数，再点 `Apply`。X/Y 调整扫描标尺，Z 仅调整高度通道的读数。点 `Restore original` 可恢复文件中的原始系数。

**已知参考几何**时，可用三角形拟合 X/Y 系数。

1. 在扫描图视图中打开 `Calibration → Triangle`，点 `Pick points`，依次点击 A、B、C。B 是两条参考边相交的顶点。
2. 在 `BA length (nm)` 和 `BC length (nm)` 输入参考边长，在 `Angle (°)` 输入 B 处的参考夹角。
3. 点 `Preview` 查看建议的 X/Y 系数，以及两条边长和夹角的拟合误差。确认后点 `Apply X/Y`。

三角标定基于文件的原始标尺，需要扫描尺寸、旋转角和原始 X/Y 系数。标定只应用于查看器中的当前扫描，原始 `.sxm` 文件保留原样。

## 测量（Measurement）

1. 在 `Analyze` 选择 `Scan`，点 `Open Cross Section Module`。
2. 在扫描图内按住鼠标左键，从起点拖到终点。侧栏的 `Line length` 显示线段长度，弹出的 `Cross Section` 窗口显示当前通道的沿线剖面。
3. 拖动线段可平移测量位置，拖动端点可改变长度和方向。用 `Delete crossline` 清除测量线。
4. 要测量平均峰间距，在剖面窗口点 `Mark peaks`，在曲线上标记至少两个峰。按 Enter 或双击结束标记，再点 `Calculate mean spacing`，即可读取沿线相邻峰位的平均间距。

线长和峰间距使用当前标定后的扫描标尺。扫描缺少物理尺寸时，距离以像素为单位。

![Cross Section 窗口，显示沿线高度剖面、标记的峰和平均峰间距](docs/screenshots/cross-section.png)

## 二维 FFT 与频域滤波

1. 在 `Analyze` 选择 `FFT`。频谱基于当前通道、扫向和 `Processing` 设置，幅度以相对于频谱峰值的 dB 显示。启用 `Coordinates` 后，鼠标悬停可读取频率坐标。
2. 勾选 `MASK`，点 `Ellipse` 或 `Rectangle`，在频谱上拖出遮罩。拖动遮罩内部可移动，拖动选中遮罩的角点可调整范围。软件会同时屏蔽选中频率及其共轭频率。
3. 切回 `Scan` 查看逆变换后的扫描图。取消勾选 `MASK` 可暂时绕过 FFT 滤波，重新勾选即可恢复效果。用 `Undo` 撤销上一步遮罩编辑，或用 `Clear masks` 清除当前通道和扫向的全部遮罩。

## 浏览、处理与导出

- **扫描文件与元数据** — 按名称或通配符过滤文件列表，点 `Refresh` 刷新。双击 `Scan metadata` 中的一行可查看完整值。
- **背景处理** — `Raw` 跳过去背景处理，`Line mean` 和 `Line fit` 分别减去逐行均值和逐行拟合的直线。默认的 `Plane fit` 去除整图倾斜，`Paraboloid fit` 去除二次曲面背景。
- **显示设置** — 可切换配色、显示比例尺和坐标，或使用 `Align to lab coordinates` 按实验室坐标显示扫描。色阶可用 `Auto range` 自动调整，也可输入 `Lower` 和 `Upper` 或拖动直方图滑块。
- **PNG 导出** — 点 `Export PNG…` 导出当前扫描图或 FFT 频谱图，保留原始像素尺寸，并使用当前配色和色阶。

## 安装与开发

如需安装到虚拟环境并从其他目录启动，可在项目根目录运行：

```powershell
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\stm-calibration.exe
```

| 路径 | 内容 |
| --- | --- |
| [stm_calibration/core/](stm_calibration/core/) | SXM 读取、扫描处理、FFT、坐标转换和三角标定 |
| [stm_calibration/ui/](stm_calibration/ui/) | Tkinter 主窗口和分析面板 |
| [stm_calibration/assets/](stm_calibration/assets/) | 随应用分发的窗口图标 |
| [tests/](tests/) | 单元测试 |
| [pyproject.toml](pyproject.toml) | Python 打包配置和安装后的启动入口 |

在项目根目录运行测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

## 许可证

项目代码采用 [MIT 许可证](LICENSE)。示例扫描数据采用 CC BY 4.0，来源和署名见[示例数据说明](examples/README.md)。
