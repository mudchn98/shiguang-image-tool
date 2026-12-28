# 拾光 Shiguang

轻量级本地图片查看与编辑工具：浏览、拼图、压缩、标注、批处理，内置 AI 抠图与证件照换背景。
纯本地离线运行，不联网、不上传、不依赖服务端。

A lightweight offline image viewer & editor: browse, collage, compress, annotate, batch tools,
local AI cutout and ID-photo background swap. No network, no upload.

## 功能

- 浏览：列表 / 缩略图墙切换、子文件夹浏览、按名称/时间/大小排序、文件名筛选、最近目录、
  路径面包屑、Ctrl+滚轮缩放、拖动平移、双击 1:1/适应、空格全屏、GIF 动图播放
- 拼图：12 种布局（含 L 形、缺角），拖拽排序、间距/圆角/背景色/导出质量可调
- 压缩：JPEG / PNG / WebP / BMP 输出，限制最大尺寸，按首张试压估算体积，单张预览对比
- 编辑：裁剪、旋转、翻转、亮度/对比度/饱和度/锐度、文字/图片水印（可旋转）、
  AI 抠图、证件照一键换背景（白 / 标准蓝 / 红底 + 自定义色）、
  标注（打码 / 矩形框 / 箭头 / 直线 / 画圈）、撤销重做、复制到剪贴板、打印
- 批处理：批量压缩、改尺寸、转格式、证件照，可取消、可导出日志、失败项可重试

## 从源码运行

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows；macOS/Linux 用 source .venv/bin/activate
pip install -r requirements.txt
python main_qt.py                 # 也可： python main_qt.py D:\pics\a.jpg
```

依赖：Python 3.10+、PySide6 ≥ 6.6、Pillow ≥ 10、onnxruntime ≥ 1.16、numpy ≥ 1.24。
仅使用浏览 / 拼图 / 压缩 / 标注时不需要 onnxruntime，AI 功能会按需加载。

## AI 模型准备（可选）

AI 抠图与证件照换背景走本地 ONNX 推理，模型不入库，需要手动放置：

```
models/
  birefnet/model.onnx   BiRefNet-Portrait 主模型，1024 输入，边缘最佳
  u2net/u2net.onnx      U²-Net 兜底模型，320 输入
```

分发口径：**BiRefNet 主模型 + u2net 兜底，RMBG-1.4 不随包分发**（其许可为非商用）。
安装包与绿色版只包含 `birefnet` 与 `u2net`；程序保留 `birefnet → rmbg → u2net` 的本地加载分支，
用户自备 `rmbg/model.onnx` 放入 `_internal/models/rmbg/` 时仍会生效，但该文件不属于本项目分发物。

打包运行时模型放在 `_internal/models/` 下；源码运行时放在 `main_qt.py` 同级 `models/` 下。
模型缺失时「AI 去背景」会提示放置路径，其余功能不受影响。

## 数据与日志位置

- 用户数据目录：`%LOCALAPPDATA%\拾光`（Linux/macOS 回落到 `~/.shiguang`）
- 日志：`%LOCALAPPDATA%\拾光\logs\shiguang.log`，按 2MB × 3 轮转
- 版本标记与首次引导状态：`%LOCALAPPDATA%\拾光\state.json`
- 界面偏好（主题、窗口位置、最近目录、压缩/拼图参数）：Windows 注册表 QSettings

## 支持格式

- 可读：`.jpg .jpeg .png .bmp .webp .tif .tiff .gif .ico`（GIF 以动图播放，编辑页取首帧）
- 可写：`.jpg .jpeg .png .bmp .webp`
- 批处理：`.jpg .jpeg .png .bmp .webp .tif .tiff`

## 已知限制

- 单张图片像素上限 5000 万，超出直接拒绝，避免内存爆炸
- 拼图输出最长边上限 12000px，超出自动等比缩小
- AI 推理依赖本机 CPU，首次加载模型需要数秒；不支持 GPU 加速
- 覆盖已有文件时会保留一份同名 `.bak` 备份；删除文件走系统回收站

## 打包发布

```powershell
pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File build.ps1
```

产物：`dist/拾光5.2/拾光5.2.exe` + `_internal/`，并生成 `SHA256SUMS.txt`。
版本资源见 `version_info.txt`，版本号以 `main_qt.py` 的 `APP_VERSION` 为唯一来源。

## 目录结构

```
main_qt.py                   唯一源码（界面、主题、五个页面、图像算法）
拾光.spec                    PyInstaller one-dir 配置（版本取自 APP_VERSION，模型只含 birefnet/u2net）
build.ps1                    Windows 绿色版打包脚本
version_info.txt             exe 版本资源模板（构建时注入版本号）
installer/                   Inno Setup 6 安装器（主安装器 + 独立模型包 + 构建脚本）
THIRD-PARTY-NOTICES.md       第三方模型许可声明（随包分发）
tests/                       核心逻辑单元测试
requirements.txt             运行依赖
requirements-dev.txt         开发与校验依赖
LICENSE                      MIT
```

## 安装包

```powershell
.\build.ps1                                   # 绿色版 dist\拾光
.\installer\build-installer.ps1 -IncludeModels # 安装包（模型可选组件）
```

安装器默认按用户安装到 `%LOCALAPPDATA%\Programs\拾光`，开始菜单含「版本更新日志」与
「第三方模型许可」入口；详见 [installer/README.md](installer/README.md)。

## 开发校验

```bash
pip install -r requirements-dev.txt
python -m py_compile main_qt.py
ruff check main_qt.py tests
python -m pytest -q
```

## 版权与许可

本项目以 [MIT License](LICENSE) 发布：可自由使用、复制、修改、分发，保留版权与许可声明即可。

第三方组件与模型权重遵循各自许可：PySide6（LGPL）、Pillow（HPND）、onnxruntime（MIT）、
numpy（BSD）。随包分发的模型为 BiRefNet-Portrait（MIT）与 U²-Net（Apache-2.0）；
RMBG-1.4（CC BY-NC 4.0）不随包分发。完整许可见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。

反馈：shiguang.app@qq.com
