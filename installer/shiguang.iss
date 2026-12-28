; ============================================================================
; 拾光（Shiguang）Windows 安装器 — Inno Setup 6
; ----------------------------------------------------------------------------
; 用 build-installer.ps1 调用；也可用 Inno Setup 编译器直接打开本文件编译，
; 此时使用下面的默认 define（AppVersion=5.2 / 不含 AI 模型）。
;
; 编译前必须存在的载荷（PyInstaller one-dir 产物）：
;   <PayloadDir>\拾光.exe             ← 主程序（固定名推荐；沿用 拾光5.2.exe 也可，由 -DAppExe 传入）
;   <PayloadDir>\_internal\...        ← Python 运行时 + PySide6/Qt 插件 + onnxruntime
;   <PayloadDir>\_internal\models\... ← 仅当 IncludeModels=1 时需要
;
; 模型分发范围（许可结论）：只随包分发 birefnet 与 u2net 两个模型。
; RMBG-1.4 不随安装包/绿色版分发，即使载荷里存在也会被本脚本排除；
; 程序保留 rmbg 本地加载分支，用户自行放入 _internal\models\rmbg 时生效。
;
; 与程序的约定（不要在本脚本里破坏）：
;   * 模型按 {app}\_internal\models\{birefnet,rmbg,u2net} 解析（sys._MEIPASS）。
;   * 程序的状态（首启标记 / 日志）写在 %LOCALAPPDATA%\拾光，不依赖安装目录写权限；
;     安装器不创建、不修改该目录，仅卸载时询问是否清理日志。
;   * 旧版本曾用 {app}\.shiguang_ver，安装器只在卸载时顺带删除这个遗留文件。
; ============================================================================

#define AppName "拾光"
#define AppIdGuid "A7C41D2E-5B93-4F18-8E6A-2D7C9B04F351"

; 版本号唯一来源为 main_qt.py 的 APP_VERSION；build-installer.ps1 会解析并传入。
; 下面的默认值只用于在 Inno IDE 里直接按 F9 手动试编译，正式出包请用构建脚本。
#ifndef AppVersion
#define AppVersion "5.2"
#endif
#ifndef VerQuad
#define VerQuad "5.2.0.0"
#endif
#ifndef AppExe
; 固定名便于快捷方式/升级稳定；沿用带版本号的 拾光5.2.exe 时由构建脚本传入
#define AppExe "拾光.exe"
#endif
#ifndef PayloadDir
#define PayloadDir "..\dist\拾光"
#endif
#ifndef OutputDir
#define OutputDir "Output"
#endif
; 0 = 安装包不带 AI 模型（模型许可待确认时的安全默认）
; 1 = 模型作为可选组件随包分发（默认勾选，用户可取消）
#ifndef IncludeModels
#define IncludeModels 0
#endif

[Setup]
; AppId 是升级身份：同一 GUID 会原地升级，改掉会变成并存的两个程序
AppId={{{#AppIdGuid}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=拾光 Shiguang
AppPublisherURL=mailto:shiguang.app@qq.com
AppSupportURL=mailto:shiguang.app@qq.com
AppCopyright=Copyright (C) 2026 拾光 · MIT License
VersionInfoVersion={#VerQuad}
VersionInfoProductName={#AppName}
VersionInfoCompany=拾光 Shiguang
VersionInfoDescription={#AppName} {#AppVersion} 安装程序

; 默认按用户安装：写入 %LOCALAPPDATA%\Programs，无需管理员即可完成安装。
; 需要全机安装时用命令行 /ALLUSERS（或右键以管理员身份运行后加 /ALLUSERS）。
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes

; 载荷为 64 位（PySide6 / onnxruntime 官方 wheel 仅 x64、arm64）
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0.17763

OutputDir={#OutputDir}
OutputBaseFilename=拾光-{#AppVersion}-安装包
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} {#AppVersion}

Compression=lzma2/max
SolidCompression=yes
; 载荷超过 2 GB（例如整包带模型）时需要分卷，编译时加 -DiskSpanning
#ifdef DiskSpanning
DiskSpanning=yes
DiskSliceSize=max
#endif

WizardStyle=modern
ShowLanguageDialog=auto
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousGroup=yes
SetupLogging=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
; Inno 官方包不自带简体中文语言文件；存在时自动启用
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif

[Types]
Name: "full"; Description: "完整安装（推荐）"
Name: "compact"; Description: "精简安装（不含可选组件）"
Name: "custom"; Description: "自定义安装"; Flags: iscustom

[Components]
Name: "main"; Description: "{#AppName} 主程序"; Types: full compact custom; Flags: fixed
#if IncludeModels
; 模型是独立可选组件：取消勾选则完全不落盘，程序启动后 AI 功能给出“模型缺失”提示。
; 只含 BiRefNet-Portrait 与 U²-Net 两个模型（RMBG-1.4 依许可要求不随包分发）。
Name: "models"; Description: "AI 抠图模型（BiRefNet 主模型 + U²-Net 兜底，本地 ONNX，体积较大）"; Types: full
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; 程序状态已改写到 %LOCALAPPDATA%\拾光，安装目录不再需要写权限；
; 这里保留 users-modify 仅为兼容旧版本遗留的 .shiguang_ver 写入。
Name: "{app}"; Permissions: users-modify; Check: IsAdminInstallMode

[Files]
; 主程序与运行时：排除 models 子目录，避免与 models 组件重复
Source: "{#PayloadDir}\*"; DestDir: "{app}"; \
    Excludes: "_internal\models\*,_internal\models"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
; 说明文档与许可（版本日志供开始菜单查看；程序状态不写在这里）
Source: "..\WHATSNEW.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
#if IncludeModels
; 只装 birefnet 与 u2net：RMBG-1.4 依许可不随包分发（载荷里即便有也排除）
Source: "{#PayloadDir}\_internal\models\*"; DestDir: "{app}\_internal\models"; \
    Excludes: "rmbg\*,rmbg"; \
    Components: models; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{autoprograms}\{#AppName}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autoprograms}\{#AppName}\版本更新日志"; Filename: "{sys}\notepad.exe"; Parameters: """{app}\WHATSNEW.md"""
Name: "{autoprograms}\{#AppName}\第三方模型许可"; Filename: "{sys}\notepad.exe"; Parameters: """{app}\THIRD-PARTY-NOTICES.md"""
Name: "{autoprograms}\{#AppName}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; 供独立模型包/运维脚本定位安装目录（HKA = 管理员模式 HKLM，否则 HKCU）
Root: HKA; Subkey: "Software\Shiguang"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Shiguang"; ValueType: string; ValueName: "Version"; ValueData: "{#AppVersion}"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#AppName}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清理旧版本遗留在安装目录的标记；程序日志在 %LOCALAPPDATA%\拾光，卸载时询问
Type: files; Name: "{app}\.shiguang_ver"
Type: dirifempty; Name: "{app}\_internal\models"
Type: dirifempty; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
const
  ; 与上方 AppId 一致：Inno 的卸载项键名是 {AppId}_is1
  UninstKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{{#AppIdGuid}}_is1';

var
  PrevVersion: String;
  PrevModels: Cardinal;      // 2 = 未记录；0 = 上次没装模型；1 = 上次装了模型
  ModelsSelected: Cardinal;  // 本次是否勾选 models 组件
  ModelsRestored: Boolean;

{ 取版本号第 Idx 段（0 起）的数字值，缺失按 0 计 }
function VerPart(const V: String; Idx: Integer): Integer;
var
  I, N: Integer;
  S: String;
begin
  N := 0;
  S := '';
  for I := 1 to Length(V) do
  begin
    if V[I] = '.' then
    begin
      Inc(N);
      if N > Idx then
        Break;
    end
    else if (N = Idx) and (V[I] >= '0') and (V[I] <= '9') then
      S := S + V[I];
  end;
  Result := StrToIntDef(S, 0);
end;

{ 返回 1 / 0 / -1，仅比较前四段 }
function CompareVer(const A, B: String): Integer;
var
  I, X, Y: Integer;
begin
  Result := 0;
  for I := 0 to 3 do
  begin
    X := VerPart(A, I);
    Y := VerPart(B, I);
    if X > Y then
    begin
      Result := 1;
      Exit;
    end;
    if X < Y then
    begin
      Result := -1;
      Exit;
    end;
  end;
end;

function InitializeSetup(): Boolean;
var
  V: Cardinal;
begin
  Result := True;
  ModelsSelected := 1;
  ModelsRestored := False;
  PrevVersion := '';
  PrevModels := 2;

  { 读已安装版本，用于降级提醒 }
  if not RegQueryStringValue(HKCU, UninstKey, 'DisplayVersion', PrevVersion) then
    RegQueryStringValue(HKLM, UninstKey, 'DisplayVersion', PrevVersion);

  if CompareVer(PrevVersion, '{#AppVersion}') > 0 then
    if MsgBox('检测到已安装更高版本：拾光 ' + PrevVersion + #13#10 +
              '继续安装将降级覆盖为 {#AppVersion}，是否继续？',
              mbConfirmation, MB_YESNO) = IDNO then
      Result := False;

  { 读上次的模型组件选择，保证升级时不会把用户主动取消的模型又装回来 }
  if RegQueryDWordValue(HKCU, 'Software\Shiguang\Setup', 'Models', V) then
    PrevModels := V;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
#if IncludeModels
  if CurPageID = wpSelectComponents then
  begin
    if WizardIsComponentSelected('models') then
      ModelsSelected := 1
    else
      ModelsSelected := 0;
  end;
#endif
end;

procedure CurPageChanged(CurPageID: Integer);
begin
#if IncludeModels
  { 仅在组件页首次显示时还原上次选择，之后不再干预用户的勾选 }
  if (CurPageID = wpSelectComponents) and (not ModelsRestored) then
  begin
    ModelsRestored := True;
    if PrevModels = 0 then
      WizardSelectComponents('!models');
  end;
#endif
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
#if IncludeModels
    RegWriteDWordValue(HKCU, 'Software\Shiguang\Setup', 'Models', ModelsSelected);
#else
    RegWriteDWordValue(HKCU, 'Software\Shiguang\Setup', 'Models', 0);
#endif
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  if UninstallSilent then
    Exit;
  DataDir := ExpandConstant('{localappdata}\拾光');
  if DirExists(DataDir) then
    if MsgBox('是否同时删除用户数据目录（日志与界面偏好）？' + #13#10 + DataDir,
              mbConfirmation, MB_YESNO) = IDYES then
      DelTree(DataDir, True, True, True);
end;
