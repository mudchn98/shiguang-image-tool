# 拾光 Windows 安装器方案（Inno Setup 6）

面向现有免安装 one-dir 包（`拾光5.2.exe` + `_internal`）补一个 Windows 安装器。
本目录文件：

| 文件 | 作用 |
| --- | --- |
| `shiguang.iss` | 主安装器脚本（安装 / 升级 / 卸载 / 快捷方式 / models 可选组件） |
| `shiguang-models.iss` | 独立 AI 模型包（许可不允许随包分发时的备用形态） |
| `build-installer.ps1` | Windows 构建脚本（版本号提取 → 载荷校验 → ISCC 编译 → 产物校验） |

本轮未改动 `main_qt.py`，未提交、未推送远程仓库。

---

## 1. 结论速览

- 工具选 **Inno Setup 6**：单文件脚本、免费、原生支持「整目录树 + 组件 + 任务 + 就地升级」，把 one-dir 产物原样落盘即可，不需要改程序里的任何路径逻辑。
- 默认 **按用户安装** 到 `%LOCALAPPDATA%\Programs\拾光`，无需管理员权限；这也是让 `.shiguang_ver` 可写、首启更新弹窗只弹一次的最省事路径。
- `_internal` 整棵树原样安装到 `{app}\_internal`，`sys._MEIPASS` 语义不变，`models` 仍解析到 `{app}\_internal\models\{birefnet,rmbg,u2net}`（实际随包只有 birefnet、u2net）。
- **模型是独立可选组件**：编译时用 `-IncludeModels` 开关决定是否随包；另外提供独立模型包，便于许可结论变化后不重发主安装包。
- 安装器**从不写** `.shiguang_ver`，只在卸载时删除它；升级后该文件必然缺失 → 首启必定弹出新版本更新说明，形成「装完 → 启动 → 看更新」闭环。
- **模型分发范围已定**：只随包分发 BiRefNet-Portrait（MIT）与 U²-Net（Apache-2.0）；RMBG-1.4 按许可不随安装包/绿色版分发，打包链路（PyInstaller 暂存目录与安装器 `Excludes`）双重剔除，程序保留其本地加载分支。
- 本机（Linux 沙箱）无法产出 Windows 产物：PyInstaller 不支持交叉编译，ISCC 只有 Windows 版。脚本已写好并做过静态自检，`第 5、6 节` 列出了必须在 Windows 实机执行的步骤。

---

## 2. 为什么是 Inno Setup

| 方案 | 适配 one-dir 目录树 | 可选组件 / 快捷方式 | 就地升级 | 成本 |
| --- | --- | --- | --- | --- |
| **Inno Setup 6** | 原生 `recursesubdirs` | 原生 | 固定 `AppId` 即原地升级 | 一个 `.iss` 脚本 |
| NSIS | 需要 `File /r` 手写 | 需写脚本 | 需自管注册表 | 维护成本更高 |
| MSIX | 打包后路径虚拟化，`_data_dir()` 写 exe 目录会失败 | 受限 | 需签名证书 | 与离线免安装定位冲突 |
| WiX / MSI | 需逐文件生成组件，one-dir 上千文件不现实 | 复杂 | 依赖 ICE 规则 | 明显过重 |

Inno 的产物是单个（或分卷的）`setup.exe`，符合「下载即装、离线可用」的产品定位。

---

## 3. 产物流向

```
仓库 / CI（Windows）
  dist\拾光\                        ← PyInstaller one-dir
    拾光.exe                         ← 固定名（沿用 拾光5.2.exe 亦可）
    _internal\{PySide6, shiboken6, onnxruntime, *.pyd, icon.ico ...}
    _internal\models\{birefnet,u2net}
          │
          │  installer\build-installer.ps1 → ISCC
          ▼
  installer\Output\拾光-5.2-安装包.exe
          │  安装
          ▼
  {app} = %LOCALAPPDATA%\Programs\拾光\      （/ALLUSERS 时为 C:\Program Files\拾光）
    拾光.exe
    _internal\...                             ← 运行时、Qt 插件、onnxruntime
    _internal\models\...                      ← 仅当勾选「AI 抠图模型」组件
    WHATSNEW.md、LICENSE
    .shiguang_ver                             ← 程序自己生成，安装器不写
```

---

## 4. 关键设计

### 4.1 安装位置与 `.shiguang_ver` 可写性

程序里 `_data_dir()` 返回 **exe 所在目录**（打包后），首启更新弹窗据此读写 `.shiguang_ver`：

```python
def _data_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))
```

写失败被 `try/except` 静默吞掉，后果是**每次启动都弹更新说明**。因此安装位置必须让程序能写 exe 目录：

| 安装模式 | 目录 | 免 UAC | `.shiguang_ver` 可写 | 弹窗行为 |
| --- | --- | --- | --- | --- |
| 默认（`PrivilegesRequired=lowest`） | `{autopf}` → `%LOCALAPPDATA%\Programs\拾光` | 是 | 是 | 每个版本只弹一次 |
| 全机（命令行 `/ALLUSERS`） | `C:\Program Files\拾光` | 否 | 靠 `[Dirs] Permissions: users-modify` 放宽 `{app}` 的 ACL | 每台机器只弹一次 |
| 手动解压到只读目录 | 任意 | — | 否 | 每次启动都弹（已知限制） |

取舍说明：全机模式下给 `{app}` 加 `users-modify` 会降低该目录的防篡改能力，属于「不改代码换取兼容」的折中；仅在该模式下生效，默认按用户安装不涉及。若后续愿意改代码，把 `.shiguang_ver` 的兜底位置改成 `%LOCALAPPDATA%\拾光` 即可彻底取消这条 ACL 要求（本轮按要求不改 `main_qt.py`）。

### 4.2 `_internal` 与 models 的放置

- 主 `[Files]` 一条 `Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs`，把 `_internal` 整棵树原样落盘，**不重排目录**，保证 `sys._MEIPASS` 下 PySide6 插件、onnxruntime DLL 的默认查找都能命中。
- 该条用 `Excludes: "_internal\models\*,_internal\models"` 排除模型，模型只由组件条目安装，避免「不勾选也装进去」。
- 模型条目：`DestDir: "{app}\_internal\models"; Components: models`，带 `Excludes: "rmbg\*,rmbg"`，**只要 birefnet 与 u2net**；程序的加载顺序仍是 `birefnet → rmbg → u2net`，用户自己放进 `rmbg` 时依旧生效。
- 许可声明 `THIRD-PARTY-NOTICES.md` 由主安装器装到 `{app}`，开始菜单有查看入口；独立模型包不重复安装该文件（避免卸载模型包时误删主程序的许可声明）。
- 不做文件关联、不写 `PATH`、不注册服务，保持纯绿色运行特征。

### 4.3 模型作为独立可选组件

编译期只有一个开关（`#define IncludeModels`，由 `build-installer.ps1` 的 `-IncludeModels` 传入）。许可结论已定为「只随包分发 BiRefNet + U²-Net」，三种形态仍然保留：

| 形态 | 命令 | 产物 | 适用 |
| --- | --- | --- | --- |
| A 不含模型 | `build-installer.ps1` | `拾光-5.2-安装包.exe` | 最小体积，AI 功能由用户自行补模型 |
| B 随包可选组件（建议默认） | `build-installer.ps1 -IncludeModels` | 同上，组件页多出「AI 抠图模型（BiRefNet + U²-Net）」 | 本项目的标准分发形态 |
| C 独立模型包 | `build-installer.ps1 -BuildModelPack` | `拾光-5.2-AI模型包.exe` | 主程序轻量化，模型单独下发 |

三种形态的模型内容一致：**只有 `birefnet` 与 `u2net`**。

实现细节：

- `[Components]`：`main` 为 `fixed`，`models` 只出现在 `Types: full` 与自定义里，可取消勾选。
- **选择记忆**：`HKCU\Software\Shiguang\Setup\Models`（1/0）。升级时在 `CurPageChanged(wpSelectComponents)` 用 `WizardSelectComponents('!models')` 还原上次的取消状态，避免「用户主动不要模型，升级又被装回来」。
- 不勾选时 `{app}\_internal\models` 根本不存在，程序启动后 AI 抠图/证件照换底会走「模型缺失」提示，其余功能不受影响。
- **RMBG-1.4 的处置**：打包链路两处硬性剔除——`build-installer.ps1` 先把模型暂存到 `%TEMP%\shiguang-models-stage`（只复制 birefnet、u2net，检测到 rmbg 会告警并跳过），供 PyInstaller `--add-data` 与安装器共用；安装器 `[Files]` 再对模型条目加 `Excludes: "rmbg\*,rmbg"` 兜底，即使载荷里残留 rmbg 也不会被安装。
- **用户自行放入 rmbg**：程序内保留 `birefnet → rmbg → u2net` 的本地加载分支，用户把自备的 `rmbg\model.onnx` 放进 `{app}\_internal\models\rmbg\` 即生效；该目录不是安装清单的一部分，因此升级、重装、卸载都不会删除它（卸载后可能残留该用户目录，属预期）。
- 许可结论落地后，只需改构建命令，**不用改 `.iss`**；若改为「永久不带模型」，把 `shiguang-models.iss` 作为唯一模型出口即可。
- **形态切换的后果**：B（带模型）升级到 A（不带模型）时，旧卸载程序会先删掉它装过的模型文件，AI 功能随之中断，需要模型就再装 C；A→B 则会把模型补齐。这是 Inno 就地升级的正常行为，不是残留。

### 4.4 快捷方式

| 位置 | 名称 | 目标 |
| --- | --- | --- |
| 开始菜单 `拾光` 组 | `拾光` | `{app}\拾光.exe`（`WorkingDir={app}`） |
| 开始菜单 `拾光` 组 | `版本更新日志` | `notepad.exe "{app}\WHATSNEW.md"` |
| 开始菜单 `拾光` 组 | `第三方模型许可` | `notepad.exe "{app}\THIRD-PARTY-NOTICES.md"` |
| 开始菜单 `拾光` 组 | `卸载 拾光` | `{uninstallexe}` |
| 桌面（任务 `desktopicon`，默认勾选） | `拾光` | 同主程序 |

组目录 `DefaultGroupName=拾光`、`DisableProgramGroupPage=yes`（不让用户改组名，减少卸载残留），图标统一用 `icon.ico`。

### 4.5 版本升级

- `AppId={{A7C41D2E-5B93-4F18-8E6A-2D7C9B04F351}` 固定不变，安装包版本递增即「就地升级」：Inno 会先静默跑旧卸载程序清理旧文件，再装新文件，目标目录由 `UsePreviousAppDir=yes` 沿用。
- 版本号唯一来源是 `main_qt.py` 的 `APP_VERSION`，`build-installer.ps1` 用正则提取，同时生成 `VersionInfoVersion=5.2.0.0`，避免脚本与程序版本漂移。
- **主程序文件名**：安装版建议固定为 `拾光.exe`（`build-installer.ps1` 里 PyInstaller `--name 拾光`），快捷方式、`UninstallDisplayIcon`、升级目标都不随版本变化。若要继续沿用免安装包的 `拾光5.2.exe`，用 `-ExeName 拾光5.2.exe` 或让脚本自动识别（`拾光*.exe` 取最新），安装器同样工作；此时升级到 5.3 由旧卸载程序删掉旧 exe，不会双 exe 并存，手工拷贝过残留则删 `{app}\拾光*.exe` 后重装。
- **降级保护**：`InitializeSetup` 读已安装版本的 `DisplayVersion`，若高于本次版本则弹确认框（`CompareVer` 按四段比较）。
- 升级后的联动：`.shiguang_ver` 由旧卸载程序删除 → 新版本首启 `old_ver != cur_ver` 成立 → 弹出更新说明。这也是 `[UninstallDelete]` 里必须包含它的原因。**注意**：同版本重装（修复安装）同样会删标记，因此会再弹一次说明，属可接受行为。
- 发版时要同步三处人写内容：`APP_VERSION`、`WHATSNEW.md`、`main_qt.py` 里 `QMessageBox.information` 的 5.x 文案（本轮不改代码）。

### 4.6 卸载

| 内容 | 行为 |
| --- | --- |
| `{app}` 下程序与 `_internal`（含随包装的模型） | 删除（Inno 按安装清单逐文件删，再清空目录） |
| `{app}\.shiguang_ver` | `[UninstallDelete]` 删除 |
| 快捷方式、开始菜单组、`Software\Shiguang` 注册表键 | 自动删除 |
| `%USERPROFILE%\拾光日志` | **保留**，卸载结束时弹一次确认框询问是否删除（静默卸载不弹，避免卡住自动化） |
| 独立模型包 | 独立卸载项，需单独卸载；顺序建议「先模型包、后主程序」 |

### 4.7 代码签名（可选）

若购买证书，在 Inno 里加：

```ini
[Setup]
SignTool=signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 $f
SignedUninstaller=yes
```

并在 Inno 的 `Tools → Configure Sign Tools` 里登记 `signtool` 命令行。未签名时 Windows SmartScreen 会提示「未知发布者」，属预期。

### 4.8 第三方模型许可声明

- 仓库根新增 `THIRD-PARTY-NOTICES.md`，随主安装包装到 `{app}`，开始菜单「第三方模型许可」用记事本打开。
- 内容包含：随包模型清单（包内路径 / 上游仓库 / 许可）、BiRefNet 的 MIT 全文与归属（Copyright (c) 2024 Zheng Peng）、U²-Net 的 Apache-2.0 全文与归属（Copyright 2020 Xuebin Qin）、以及 RMBG-1.4 不随包分发的说明与其许可（CC BY-NC 4.0）提示。
- 许可文本按原文逐字收录（Apache-2.0 取自官方全文，含附录），未作改写；上游 LICENSE 或署名若有更新，需同步修改本文件。
- 绿色版（免安装包）同样要求带上该文件与 `LICENSE`、`WHATSNEW.md`，仓库根 `README.md` 的目录结构已列出。

---

## 5. 构建步骤（Windows 实机）

### 5.1 一次性准备

1. 安装 **Inno Setup 6.3+**（`winget install JRSoftware.InnoSetup`）。
2. 简体中文语言文件：Inno 官方包不带，从 Inno 官网「Translations」下载 `ChineseSimplified.isl`，放到
   `C:\Program Files (x86)\Inno Setup 6\Languages\`。
   —— 缺失也能编译，脚本会自动回退英文界面（`#if FileExists(...)` 判断）。
3. Python 3.10+ 虚拟环境并安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

4. 模型文件放到仓库根的 `models\{birefnet,u2net}\`（不入库）。若本地 `models\rmbg\` 里还留着 RMBG-1.4，构建脚本会提示并跳过，不会打进安装包或绿色版。

### 5.2 出包

```powershell
# A. 主安装器，不含模型（最小体积）
.\installer\build-installer.ps1 -Build

# B. 主安装器，模型作为可选组件（当前标准形态：BiRefNet + U²-Net）
.\installer\build-installer.ps1 -Build -IncludeModels

# C. 主安装器 + 独立模型包
.\installer\build-installer.ps1 -Build -BuildModelPack

# 载荷已存在时省略 -Build；载荷体积超 2 GB 时加分卷
.\installer\build-installer.ps1 -IncludeModels -DiskSpanning
```

脚本会依次：解析 `APP_VERSION` → （可选）暂存模型（只保留 birefnet、u2net，rmbg 跳过）→ PyInstaller 重建 `dist\拾光` → 校验 `拾光*.exe` / `_internal` / 模型 → 调 ISCC → 打印产物大小与 SHA256。

产物在 `installer\Output\`：

- `拾光-5.2-安装包.exe`（`-DiskSpanning` 时附带 `-1.bin` … 分卷）
- `拾光-5.2-AI模型包.exe`（`-BuildModelPack` 时）

需要显式指定时可用：`-PayloadDir`、`-ExeName`、`-ModelsDir`、`-OutputDir`、`-InnoCompiler`。

### 5.3 手工编译（不用脚本）

```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  /DAppVersion=5.2 /DVerQuad=5.2.0.0 `
  "/DAppExe=拾光.exe" `
  "/DPayloadDir=D:\build\dist\拾光" `
  /DIncludeModels=1 `
  .\installer\shiguang.iss
```

不传 `-D` 时脚本使用文件内默认值（`5.2` / `..\dist\拾光` / 不含模型），也可直接用 Inno 的 IDE 打开 `shiguang.iss` 按 F9 编译。

---

## 6. 本机已完成 / 必须在 Windows 执行

| 事项 | 现状 |
| --- | --- |
| 安装器脚本、模型包脚本、构建脚本、本方案 | 已产出（Linux 沙箱内编写并静态自检） |
| PyInstaller 出 `dist\拾光` | **需 Windows**（不支持交叉编译） |
| ISCC 编译出 `setup.exe` | **需 Windows**（ISCC 仅 Windows 版） |
| 安装 / 卸载 / 升级实测 | **需 Windows 实机或干净虚拟机** |
| 数字签名、时间戳 | **需 Windows + 证书** |
| 修改 `main_qt.py` | 本轮明确不做（rmbg 加载分支原样保留） |

---

## 7. 验收清单（干净 Win10/11 虚拟机）

1. 标准（非管理员）账户双击安装：无 UAC 提示，路径为 `%LOCALAPPDATA%\Programs\拾光`。
2. 开始菜单组 4 项（主程序 / 版本更新日志 / 第三方模型许可 / 卸载）+ 桌面快捷方式存在，图标正确；两个文档都能用记事本打开。
3. 启动正常：无 Qt 插件报错、`Microsoft YaHei UI` 字体生效、无 `_internal` 路径缺失提示。
4. 首启弹出「更新内容」对话框；关闭后 `{app}\.shiguang_ver` 内容为 `5.2`；**再次启动不再弹**。
5. 勾选模型安装时：`{app}\_internal\models\birefnet\model.onnx` 与 `...\u2net\u2net.onnx` 存在，AI 抠图与证件照换底可用；**`_internal\models\rmbg` 不存在**；取消勾选时整个 models 目录不存在，功能给出「模型缺失」提示但不崩溃。
6. 手工把自备的 `rmbg\model.onnx` 放进 `{app}\_internal\models\`，重启后 AI 功能改用 RMBG（`%USERPROFILE%\拾光日志` 里能看到加载路径）；再次覆盖安装 / 卸载，该目录不被删除。
7. `{app}\THIRD-PARTY-NOTICES.md` 存在，含 MIT 与 Apache-2.0 全文、BiRefNet / U²-Net 归属，以及 RMBG-1.4 不分发说明。
8. 覆盖安装升级（把版本号改成 5.3 再装）：目标目录不变，旧 exe 被替换，启动后弹 5.3 说明；`HKCU\Software\Shiguang\Setup\Models` 中上次取消的模型不会被装回来。
9. 程序运行中执行升级：`CloseApplications` 能识别并关闭/提示关闭该程序。
10. 卸载：程序、`_internal`、快捷方式、开始菜单、`Software\Shiguang` 全部清理；`.shiguang_ver` 删除；`%USERPROFILE%\拾光日志` 弹框询问后按选择处理。
11. `/ALLUSERS` 全机安装到 `Program Files` 后，普通用户启动仍**只弹一次**更新说明（验证 ACL 已放宽）。

---

## 8. 已知限制与后续建议

- **`.shiguang_ver` 位置**：仍绑定 exe 目录。若将来支持「装到只读目录」或「多用户共用一台机器且每人都要看更新说明」，建议代码侧加兜底：写 exe 目录失败则改用 `%LOCALAPPDATA%\拾光\.shiguang_ver`。
- **exe 命名两条路**：安装版用固定 `拾光.exe` 最省心；免安装包继续用 `拾光5.2.exe` 时安装器也能装（自动识别 / `-ExeName`），代价是快捷方式目标随版本变动。两者都已在脚本里覆盖，等发版口径确定后建议只留一种。
- **README 目录结构**：仓库根 `README.md` 仍描述「免安装双击即用」，安装版上线后应补一段「安装版目录」说明。
- **模型许可边界**：`birefnet` 与 `u2net` 随包分发（MIT / Apache-2.0），`rmbg` 不随包；若后续调整模型来源（例如换用其它权重或量化版本），需同步更新 `THIRD-PARTY-NOTICES.md` 并复核上游 LICENSE。
- **无自动更新**：纯本地离线产品不做联网检查，升级=用户下载新安装包覆盖安装，靠首启弹窗告知变化。
- **ARM64**：`ArchitecturesAllowed=x64` 会拒绝在 ARM64 Windows 上安装；如需要，另出一份 arm64 载荷并把 `x64` 改为 `arm64`。
