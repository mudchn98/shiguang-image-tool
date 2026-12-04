# 拾光 · 开发交接文档（交给 Trae）

> 交接日期：**2026-11-25**
> 交接版本：**5.3**（`main_qt.py` 第 13 行 `APP_VERSION = "5.3"`，窗口标题「拾光 5.3」）
> 交接方：豆包（本轮开发执行者）
> 接手方：Trae
>
> 标注约定：**「已核对」** = 交接时实际读代码/读文件系统/跑程序确认；**「经验判断」** = 推断，需自己实测再下结论；**「未验证」** = 明确没做过，别当已验收。

---

## 0. 三分钟上手

| 项目 | 值（已核对） |
| --- | --- |
| 源码目录 | `D:\Apps\OneDrive\Obsidian仓库\20 Topics\22 Coding\22-1 拾光-图像软件\源码-5.3\` |
| 归档根目录 | 同上上一级：`...\20 Topics\22 Coding\22-1 拾光-图像软件\` |
| 主程序 | `源码-5.3\main_qt.py`，**单文件 147,137 字节 / 3,4xx 行**，无模块拆分 |
| 版本号位置 | `main_qt.py` L13；窗口标题 `MainWindow.__init__` 与 `title_label` 两处都用 `APP_VERSION` |
| 技术栈 | Python 3.13.16 + PySide6 6.12.0 + Pillow 13.0.0 + numpy 2.5.4 + onnxruntime 1.31.1 |
| AI 模型 | `源码-5.3\models\`：birefnet 467.0 MB / rmbg 168.0 MB / u2net 167.8 MB，合计 802.8 MB |
| 打包方式 | PyInstaller **onedir**（不是 onefile），`拾光5.3.spec` 已可用 |
| 当前运行版 | `D:\Apps\拾光5.3\`（1001.4 MB，exe 6,660,673 字节，用户已在本机跑过） |
| 成品归档 | `v5.x\`：`拾光5.0`~`拾光5.3` 目录 + `拾光5.x.zip` + `拾光5.x-源码.zip` |
| 日志 | `C:\Users\shanndong\拾光日志\拾光_YYYYMMDD.log`（按日切；**启动即写，目录不可写会直接闪退**） |
| 版本标记 | exe 同目录 `.shiguang_ver`，内容为版本字符串，用来决定是否弹「更新内容」窗 |
| 终端 | 本机 **Bash 被禁用，只有 PowerShell 7**；中文写文件务必显式 UTF-8 |
| 联网 | 程序**完全离线**，无任何网络请求；模型全在本地 |

构建命令（已验证可用，在源码目录执行）：

```powershell
Set-Location "D:\Apps\OneDrive\Obsidian仓库\20 Topics\22 Coding\22-1 拾光-图像软件\源码-5.3"

# 方式 A：直接用 spec（推荐，spec 里已含 models/icon/License 与 collect_all onnxruntime）
pyinstaller --noconfirm "拾光5.3.spec"

# 方式 B：命令行等价写法
pyinstaller --noconfirm --onedir --windowed --name "拾光5.3" --icon=icon.ico `
  --add-data "models;models" --add-data "icon.ico;." --add-data "LICENSE;." `
  --collect-all onnxruntime main_qt.py
```

产物在 `dist\拾光5.3\`：`拾光5.3.exe` + `_internal\`（约 1000 MB，其中模型 802.8 MB）。

> **`build.bat` 不要用**：它是 5.1 时期写的，中文名在文件里已成乱码（`ʰ��5.1`），版本也是 5.1。要重建请用上面的命令，或先重写 build.bat（纯 ASCII）。

---

## 1. 产品定位与不可违反的约束

拾光是一款 **免安装的 Windows 图片工具**，单 exe + `_internal` 目录，双击即用；面向非专业用户做日常看图、拼图、压缩、批量处理和简单修图。

用户硬约束（反复强调）：

1. **免安装、单目录分发**：不做安装器、不写注册表、不依赖外部运行时。
2. **文件名必须带版本号**：`拾光5.3.exe` / `拾光5.3.zip`，禁止裸名 `拾光.exe`。
3. **迭代节奏：攒够 5 条再打包一次**，版本号 +0.1；不逐条发版（与 EasyNote 的"立刻发版"不同）。
4. **每次发版必须同步两份文档**：`README.md`（开发视角）与 `WHATSNEW.md`（使用视角，最新在最上）。
5. **三套 AI 模型必须全部打进包**（birefnet / rmbg / u2net），不得为减体积剔除 u2net——它是回退链最后一环。
6. **纯离线**：不联网、不上传图片。
7. 用户**不是程序员**：反馈以"截图 + 现象"为主，需要翻译成代码问题；回答里要区分"确定的"与"需要验证的"，不确定就直接说不确定，"经验判断"必须标明。

---

## 2. 文件都在哪（2026-11-25 已归拢）

### 2.1 归档根目录：`D:\Apps\OneDrive\Obsidian仓库\20 Topics\22 Coding\22-1 拾光-图像软件\`

```
源码-5.3\                 ← 当前源码（可直接构建）
  main_qt.py              主程序（3,4xx 行）
  main_qt.py.bak_glass    5.3 UI 重制前的玻璃拟态原版（回滚用，155,326 字节）
  models\                 birefnet / rmbg / u2net 三套 onnx（802.8 MB）
  icon.ico                106,003 字节，A2 六尺寸
  LICENSE                 MIT（1,083 字节）
  README.md / WHATSNEW.md 当前版本文档
  requirements.txt        PySide6 / Pillow / onnxruntime / numpy / pyinstaller
  拾光5.3.spec            当前可用的 PyInstaller 配置
  拾光5.1.spec            历史 spec（name 仍是 5.1，勿直接用）
  build.bat               5.1 时期脚本，中文乱码，勿用（见 §0）
  ui_dev.py / 启动UI调参.bat  UI 调试小工具（主题调参用，非主程序）
  需求积压清单-5.3.md      5.3 的五条需求与修复记录

源码-历史\
  拾光5.1源码\            5.1 源码快照（玻璃拟态版）
  参考-5.0源码\           5.0 参考源码
  _packsrc-5.1\          5.1 打包源副本
  _archsrc\               归档期临时源码
  github-shiguang-image-tool\   GitHub 仓库克隆（含 .git，最新提交 9769aba，tag v5.2）

其他\
  图标构建\               图标生成脚本 build_icon.py / compare_icon.py、母版 2048px、A2 各尺寸 png 与 ico
  预览截图\              新UI预览（5.3 离屏渲染图，中文为方块）、_shots、_skins
  历史构建\              皮肤测试版（835 MB）、_verify（5.1 验证包，371 MB）
  调试脚本\               31 个一次性脚本/报告（_selftest_*.py、_verify_report.txt 等）
  陌上闲人-图片工具箱-网页版源码-20260916.zip   与拾光无关，误放的参考资料
  图片标注工具-网页版.html                       与拾光无关，误放的参考资料

v1.x / v2.x / v3.x / v4.x / v5.x\    历代成品与源码 zip（v5.x 下按版本分目录）
图标.png / 图标-新A2.png / 图标-新A2.ico / 图标-小尺寸对比.png
UI调参教程.md            主题/配色调参说明
需求积压清单-5.3.md       归档副本（与源码目录同名）
```

### 2.2 已清理的位置

原开发目录 `C:\Users\shanndong\Doubao\chats\2026-10-15\new-chat-1\` 下的源码、dist、build、测试区、打包 zip、各类中间产物**已全部移入归档**，现在该目录只剩 `_venv\`（本机 Python 环境，机器相关，未归档）。

旧的 `20 Topics\26 拾光-图像软件` 已不存在（用户已整体移动到 `22 Coding\22-1`）；`C:\Users\shanndong\OneDrive\Obsidian仓库\...\26 拾光-图像软件` 只是空目录壳（0 个文件），不用管。

### 2.3 不要动的位置

- `D:\Apps\拾光5.3\`：用户正在用的运行版，不要原地重打包覆盖（运行中会被拒；且 `_internal` 被占用）。
- `C:\Users\shanndong\拾光日志\`：运行日志，排障用。
- `D:\库\Documents\xwechat_files\...\拾光5.x.zip`：用户发给别人的聊天文件，不属于项目。

---

## 3. 代码结构（单文件为主）

`main_qt.py` 顶部到 `main()` 之间全部是顺序定义的类与函数，没有包结构。接手时按下面的顺序读，比从头读到尾快。

| 区块 | 关键符号（行号会漂，按名字找） | 作用 |
| --- | --- | --- |
| 路径与常量 | `_data_dir()`、`APP_VERSION`、`LOG_DIR` | exe 目录（frozen）/ 源码目录；版本号；日志目录 |
| 图标查找 | `_app_icon_path()` | 依次查 `_MEIPASS`、exe 目录、源码目录的 `icon.ico` |
| 窗口壳 | `WindowRoot`、`GlassBackground`、`GlassPanel`、`AnimatedButton` | 投影根层 / 背景自绘 / 面板 / 导航按钮 |
| 主题 | `THEME_COLORS`、`tc(key)`、`build_qss(theme)`、`SKINS`、`build_skin_override()` | 双主题色表、内联取色、QSS 生成 |
| 页面 | `ViewerPage`、`CollagePage`、`CompressPage`、`EditPage`、`BatchPage` | 五个功能页，各自 `__init__(app)` |
| 编辑画布 | `CanvasLabel`、`CollapsibleGroupBox` | 画布交互（裁剪框、标注、水印拖动）与折叠分组 |
| 主窗 | `MainWindow` | 标题栏、侧栏、页面栈、状态栏、主题切换、更新弹窗 |
| 入口 | `main()` | QApplication、调色板、启动页 |

### 3.1 窗口壳（5.3 最关键的一段，改窗口外观先读这里）

- `MainWindow` 是 **`FramelessWindowHint` + `WA_TranslucentBackground`** 的无边框窗，没有系统阴影。
- `WindowRoot` 作为 central，四周留 `SHADOW = 8` px；`paintEvent` 由外向内叠极淡黑色圆角块（浅色每层 alpha 6、深色 4）模拟投影。
- `GlassBackground` 自绘圆角（`RADIUS = 12`）+ 1px 边框（浅 `rgba(0,0,0,90)`、深 `rgba(255,255,255,45)`），**不再用 `setMask()`**——setMask 会把窗口内的阴影区裁掉。
- 最大化时 `_set_shadow_margin()` 把边距归零、收起投影，避免屏幕四边露空隙。
- **状态栏必须早于所有页面创建**，并且放在 `main_lay` 末尾（不是 `QMainWindow.setStatusBar` 的默认底部），否则会横贯整窗、盖住投影，表现为一条黑/白长条。

### 3.2 布局

```python
central = WindowRoot()
main_lay = QVBoxLayout(central)        # 四周 margin = 8
  title_bar                            # 自绘标题栏：标题 + 主题纽 + 最小化/最大化/关闭
  body (QHBoxLayout)
    side (QFrame, 160px)               # 浏览/拼图/压缩/编辑/批处理/关于，纯文字胶囊
    right (QStackedWidget)             # 五个页面
  status (QStatusBar)                  # sizeGrip 关闭，背景 transparent
```

### 3.3 页面能力（已按代码核对）

- **浏览 `ViewerPage`**：打开图片/文件夹、列表分段（返回上级 / 子文件夹 / 图片）、双击进目录、上一张/下一张、复制路径、打印、右键菜单（重命名/删除/跳转）。
- **拼图 `CollagePage`**：9 种布局（2×1、3×1、4×1、5×1、2×2、2×3、3×2、L 形、缺角等），间距/圆角/背景色/画质可调，`_generate` 出图 → `_export` 保存 / `_copy_clipboard` 复制。
- **压缩 `CompressPage`**：JPEG/PNG 批量压缩、限制最大尺寸、输出目录、单张预览、体积对比。
- **编辑 `EditPage`**：裁剪、旋转/翻转、亮度/对比度/饱和度/锐度、灰度/反色/模糊/锐化、文字水印与图片水印、AI 去背景、证件照换底（白/标准蓝/红底/自定义）、标注（打码/矩形/箭头/直线/画圈）、撤销/重做、保存、复制到剪贴板。
- **批处理 `BatchPage`**：批量压缩 / 改尺寸 / 转格式 / 证件照，四种任务参数面板 + 运行日志。

### 3.4 主题

`THEME_COLORS` 两张表，键名固定（`bg` / `panel` / `side` / `text` / `sub` / `line` / `accent` / `accent_soft` / `ok` / `warn` / `err` 等）。**内联绘制代码全部按 key 取色（`tc("accent")`），所以键名不能改，只能换值**。

| 语义 | 深色 | 浅色 |
| --- | --- | --- |
| 窗口底 | `#16181c` | `#f5f6f8` |
| 卡片 | `#1e2126` | `#ffffff` |
| 侧栏 | `#1a1c20` | `#eef0f4` |
| 主色 | `#5b8ff9` | `#2f6fec` |

QSS 由 `build_qss(theme)` 用 `.format(**p)` 注入颜色，**不要手写 `qlineargradient`**——5.3 的视觉语言是"纯色 + 细线 + 圆角 12/8/10"，全程无渐变、无玻璃光晕。

`SKINS` / `build_skin_override()` 是 5.1 时期的实验皮肤代码，**当前无调用点（死代码）**，为控风险保留，看到不要以为还有多皮肤功能。

### 3.5 AI 抠图与证件照换底（`EditPage`）

`_infer_subject_mask(rgb_img)` 是唯一入口，AI 去背景与证件照换背景共用：

```
优先级：models\birefnet\model.onnx（1024，输出 logits → 外部 sigmoid，边缘最好）
     → models\rmbg\model.onnx（1024，输出已归一化，min-max）
     → models\u2net\u2net.onnx（320，同 min-max 回退）
```

- 模型根目录：`getattr(sys, "_MEIPASS", 源码目录)` + `models\...`。
- 三者都用 ImageNet 归一化（mean 0.485/0.456/0.406，std 0.229/0.224/0.225）。
- 会话缓存 `_rembg_session` 按模型路径复用，切模型才重建。
- 换底前 `_shrink_mask(px=1, feather=0.8)` 收缩蒙版外圈 + 轻羽化，切掉原底色残留环（5.2 专门修过毛边问题，别去掉）。
- 模型缺失抛 `FileNotFoundError`，界面会提示。

---

## 4. 版本演进（知道"为什么长这样"）

| 版本 | 主题（已核对部分来自归档文件名/WHATSNEW，早期版本未逐版核实） |
| --- | --- |
| v1.x ~ v2.x | 早期单页/基础功能（归档仅存目录与少量 zip） |
| v3.x | Tkinter→PySide6 过渡期、Fluent 风格尝试（`拾光3.2~3.9` exe 与源码 zip 在 `v3.x\`） |
| v4.x | Material3 / Fluent / Fusion 多轮 UI 试版，拼图页与浏览页反复迭代（`v4.x\` 有 30+ 个分支 zip） |
| 5.0 | 定型为 PySide6 三页结构，进入 v5 系列 |
| 5.1 | **Glassmorphism 2.0**：深/浅双主题、玻璃面板、径向光晕、无边框圆角（`v5.x\拾光5.1\`） |
| 5.2 | 证件照一键换底色；分割模型升级 BiRefNet-Portrait，RMBG-1.4 兜底；修换底毛边；主题精简为深/浅双套 |
| 5.3 | **全站 UI 重制为蓝白扁平**（去掉渐变/光晕）；窗口投影 + 清晰边缘线；修拼图页点击、修状态栏长条、修退出 traceback；换 A2 图标；关于框补 ONNX Runtime + 改 MIT；u2net 首次打进包 |

用户节奏：**逐条反馈，攒 5 条集中打包一次，版本 +0.1**。5.3 的五条已全部完成并交付。

---

## 5. 发版清单（照抄）

1. 改代码。
2. 改 `APP_VERSION`（L13），以及更新弹窗文案（`MainWindow.__init__` 里 `QMessageBox.information` 那段，见 §6）——文案要按新版本重写，不能沿用旧的。
3. `README.md` 与 `WHATSNEW.md` 各加新版本一节（WHATSNEW 最新在最上，使用视角）。
4. 语法自检：`python -m py_compile main_qt.py`。
5. 构建：改 `拾光5.3.spec` 里的 `name='拾光5.3'` 与 COLLECT 的 `name` 为新版本号，然后 `pyinstaller --noconfirm "拾光5.3.spec"`；或直接用 §0 的命令行等价写法。
6. 把 `README.md` / `WHATSNEW.md` 复制进 `dist\<新版本>\`（PyInstaller 不会自动带）。
7. **删除 `dist\<新版本>\.shiguang_ver`**（自测启动会生成它；留着会让用户首次运行不弹更新说明）。
8. 实机自测：双击 exe，确认窗口标题、图标、首次更新弹窗、深/浅主题、五个页面能进。
9. 打 zip：`Compress-Archive -Path dist\<新版本> -DestinationPath <归档>\v5.x\<新版本>.zip`，实测 zip 约 782 MB（模型已量化，压缩率有限）。
10. 源码 zip：`main_qt.py` + `README.md` + `WHATSNEW.md` + `LICENSE` + `icon.ico` + `requirements.txt` + spec，约 145 KB。
11. 归档：`v5.x\<新版本>\` 目录 + `<新版本>.zip` + `<新版本>-源码.zip`，并更新 `v5.x\README.md`、`v5.x\WHATSNEW.md`。
12. 可选：把新版本复制到 `D:\Apps\拾光<版本>\` 作为用户运行版（用户自己也会这么做）。

---

## 6. 版本更新弹窗机制

- 启动时读 `_data_dir()\.shiguang_ver`，与实际 `APP_VERSION` 比较，不一致就弹窗并写回。
- `_data_dir()`：打包后 = exe 所在目录，源码运行 = `main_qt.py` 所在目录。
- 弹窗文案目前**写死在代码里**（`QMessageBox.information`，5.3 五条）。加新版本必须同时改这里，否则用户看到的还是旧内容。
- **自测陷阱**：任何一次启动都会写这个文件。如果你用源码/离屏跑过，注意把生成在 `dist` 里的那份删掉再打包。

---

## 7. 历史踩坑清单（踩过一次别再踩）

1. **启动即崩 = 日志目录无权限**：`LOG_DIR` 是模块级 `logging.FileHandler`，在任何窗口创建之前执行；`~\拾光日志` 不可写就 `PermissionError` 直接退出（表现为"双击闪一下就没了"）。排查先看这个目录权限。
2. **`setMask()` 会裁掉窗口内阴影**：5.3 起圆角由 `_bg` 自绘，不要再加 setMask。
3. **`QStatusBar` 挂 `QMainWindow` 底部会盖住投影**：深色成纯黑长条、浅色成白长条，右下角还带 resize grip。必须放进中央布局并 `setSizeGripEnabled(False)`。
4. **状态栏创建晚于页面 → `AttributeError: 'MainWindow' object has no attribute 'status'`**：页面构造函数里会调 `set_status`，所以状态栏必须最先建。
5. **`--add-data "x;."` 在 onedir 下实际进 `_internal\`**：包根只有 exe；`icon.ico`、`LICENSE`、`models` 都在 `_internal` 里，`_MEIPASS` 指向它。
6. **中文 exe 名可以打包**，但 GitHub Release 附件的中文名会被剔除，发布只能用 ASCII 文件名 + 中文 label。
7. **GitHub 网络**：本机 `api.github.com` 可达，但 `github.com:443` 与 `git push` 常连不上（`ls-remote` 21s 超时）；`raw.githubusercontent.com` TLS 失败。**用户已明确表示本轮不推送**（曾因用工具连 GitHub 被批评），未经用户明确授权不要推。
8. **`_venv` 的 `pyvenv.cfg` 曾指向沙箱基座**，报 `did not find executable` 时把 `home` 改指 `C:\Program Files\Python313`。
9. **离屏渲染（`QT_QPA_PLATFORM=offscreen`）中文是方块**，只能核对配色与布局，不能判断文字观感；且会写 `.shiguang_ver`。
10. **离屏/源码运行也会建日志目录**，测试时把 `USERPROFILE`/`HOME` 临时指到项目内目录可避开权限限制。
11. **UI 重制的回滚点**：`main_qt.py.bak_glass`（玻璃拟态原版 155,326 字节），直接覆盖即可回退到 5.2 外观。
12. **`build.bat` 已损坏**（5.1 版、中文乱码），不要执行。
13. **`THEME_COLORS` 键名被内联代码依赖**，改色只改值；QSS 里不要混入 `qlineargradient`。
14. **删 `SKINS` 要谨慎**：虽然无调用点，但 `build_qss` 外的 `build_skin_override()` 仍可能被 `_apply_theme` 之外的历史代码引用（经验判断，改前全局搜索一次）。

---

## 8. 测试基线

- 交接时 **没有自动化测试**（无 pytest/unittest 目录），全部靠实机与离屏截图核对。
- 5.3 交接实测：`py_compile` 0 error；打包后 exe 启动 10 s 不闪退；真实桌面截图核对侧栏文字左对齐、状态栏在内容区内、投影与边缘线可见。
- 已验证的功能路径：启动、切页（浏览/拼图/压缩/编辑/批处理）、拼图页点空白添加、深浅主题切换、关于框、退出。
- **未验证（重要）**：编辑页 AI 去背景/证件照换底在本轮的完整点击链路（沿用 5.2 已验证逻辑，本轮只动外观）；批处理实际跑批；深色主题在真实窗口下的投影强度是否合适；压缩页的边界值。

---

## 9. 接手后优先顺序

**第一优先：把 5.3 实机验收补完**
1. 启动 `D:\Apps\拾光5.3\拾光5.3.exe` 或 `v5.x\拾光5.3\拾光5.3.exe`，确认标题「拾光 5.3」、图标为新 A2、首次弹更新窗。
2. 深/浅主题各切一次，看投影与边缘线在浅色叠浅色、深色叠浅色两种场景是否都能分清。
3. 五个页面各点一遍；编辑页跑一次真实图片的"AI 去背景"和"证件照换蓝底"，确认模型加载不报错（首次推理 CPU 上约数秒）。
4. 拼图页点列表空白处，确认弹添加对话框。

**第二优先：补工程化**
- 目前是 3,4xx 行单文件。若要长期维护，建议先拆模块（ui/ pages/ services/），但**用户最在意"能用、别回退"**，拆分前先做一次完整功能截图基线。
- 补一个最小冒烟脚本（`py_compile` + 离屏启动 + 页面构造），避免以后每次改动都靠肉眼。
- 重写 `build.bat`（ASCII、参数化版本号）与 `spec`（name 用变量，不要写死 5.3）。

**第三优先：功能与体验**
- 用户历史反馈集中在：抠图边缘质量、拼图布局辨识度、状态栏提示、窗口视觉层次。
- 5.3 之后未提出的新需求：无（攒 5 条机制下，新需求会逐条进入清单）。

---

## 10. 交接时明确未验证 / 需确认

- 深色主题真实窗口下的投影强度：只截图看过一次，用户未在深色下明确表态"合适"。
- 编辑页 AI 抠图/换底：本轮没跑真实推理（模型与逻辑沿用 5.2，5.2 已验收）。
- 批处理四种任务的实际跑批结果：本轮未跑。
- 用户桌面/开始菜单图标的 Windows 图标缓存是否已刷新：需要重启资源管理器或重建快捷方式才见效，交接方无法确认。
- 5.3 的 zip（782.4 MB / 820,379,981 字节）已核对条目完整（570 条，含三模型与文档），但**未做解压后二次启动验证**（只验证了 dist 目录本身）。

---

## 11. 交接资产清单（本机实际存在）

| 路径 | 说明 |
| --- | --- |
| `...\22-1 拾光-图像软件\源码-5.3\` | 当前源码 + 802.8 MB 模型 + spec + 图标 + MIT |
| `...\源码-历史\` | 5.1 源码、5.0 参考源码、5.1 打包源、GitHub 克隆（含 .git） |
| `...\其他\图标构建\` | 图标生成脚本与母版（改图标从这里重跑） |
| `...\其他\预览截图\` | 5.3 离屏预览、历史截图 |
| `...\其他\历史构建\` | 皮肤测试版（835 MB）、_verify 验证包（371 MB） |
| `...\其他\调试脚本\` | 31 个一次性脚本与报告 |
| `...\v5.x\` | 5.0~5.3 成品目录、zip、源码 zip、README/WHATSNEW |
| `...\v4.x\`、`v3.x\`、`v2.x\`、`v1.x\` | 历代成品与源码 zip |
| `...\图标*.png/ico`、`UI调参教程.md`、`需求积压清单-5.3.md` | 图标资源与文档 |
| `D:\Apps\拾光5.3\` | 用户运行版（1001.4 MB） |
| `C:\Users\shanndong\Doubao\chats\2026-10-15\new-chat-1\_venv\` | 本机 Python 环境（未归档，机器相关） |

---

## 12. 与用户协作的方式（很重要）

- 用户在淄博文旅系统工作，**不是程序员**：反馈以截图和现象为主，需要翻译成技术问题。
- 他要求回答里区分 **"确定" / "需进一步验证"**；不确定必须直说；"经验判断"必须标注。
- 交付前**自己先启动看过**，再让他测试；他会自己双击 exe 验证。
- 他反复在意的：**别闪退、别丢功能、别让窗口看起来廉价**（投影/边缘线/对齐是他亲自盯着改了三轮的点）。
- 打包节奏：**不是每条都发版**，攒 5 条一起；文件名必须带版本号；README + WHATSNEW 必须同步。
