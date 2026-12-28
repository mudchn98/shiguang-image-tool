; ============================================================================
; 拾光 AI 模型包（独立安装器）— Inno Setup 6
; ----------------------------------------------------------------------------
; 用途：当模型许可不允许随主安装包分发，或需要给已安装用户单独补发模型时使用。
; 只往主程序的 {app}\_internal\models 写入模型文件，不动主程序本体，
; 独立注册卸载项；卸载模型包不会影响主程序，反之亦然。
;
; 载荷（由 main_qt.py 的加载顺序决定）：
;   <ModelsDir>\birefnet\model.onnx     主模型（1024 输入）  ← 随包分发
;   <ModelsDir>\u2net\u2net.onnx        兜底模型（320 输入） ← 随包分发
;
; 许可结论：RMBG-1.4 不随安装包/绿色版分发，本包只带 birefnet 与 u2net；
; 即使 ModelsDir 内存在 rmbg 子目录也会被排除。用户自行放入 _internal\models\rmbg 时
; 程序仍会按 birefnet → rmbg → u2net 的顺序加载，该行为保留。
; ============================================================================

#define AppName "拾光 AI 模型包"
#define AppIdGuid "B3D82F64-9C1A-4E57-A2B8-6F0E3C7D19A5"
#define MainAppIdGuid "A7C41D2E-5B93-4F18-8E6A-2D7C9B04F351"

#ifndef AppVersion
#define AppVersion "5.2"
#endif
#ifndef VerQuad
#define VerQuad "5.2.0.0"
#endif
#ifndef ModelsDir
#define ModelsDir "..\models"
#endif
#ifndef OutputDir
#define OutputDir "Output"
#endif

[Setup]
AppId={{{#AppIdGuid}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName}（适配拾光 {#AppVersion}）
AppPublisher=拾光 Shiguang
AppPublisherURL=mailto:shiguang.app@qq.com
AppCopyright=Copyright (C) 2026 拾光 · MIT License
VersionInfoVersion={#VerQuad}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} 安装程序

; 安装目录固定为主程序目录（从主安装器写入的注册表解析）
DefaultDirName={code:GetMainAppDir}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0.17763

OutputDir={#OutputDir}
OutputBaseFilename=拾光-{#AppVersion}-AI模型包
SetupIconFile=..\icon.ico
UninstallDisplayName={#AppName}

Compression=lzma2/max
SolidCompression=yes
; 模型体积大，整包可能超过 2 GB：此时编译加 -DiskSpanning 输出分卷
#ifdef DiskSpanning
DiskSpanning=yes
DiskSliceSize=max
#endif

WizardStyle=modern
ShowLanguageDialog=auto
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif

[Files]
; 只装 birefnet 与 u2net；RMBG-1.4 依许可不随包分发
Source: "{#ModelsDir}\*"; DestDir: "{app}\_internal\models"; \
    Excludes: "rmbg\*,rmbg"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallDelete]
Type: dirifempty; Name: "{app}\_internal\models"
Type: dirifempty; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
const
  ; 主安装器的卸载项键名：{主程序 AppId}_is1
  MainUninstKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{{#MainAppIdGuid}}_is1';

var
  MainDir: String;

{ 主程序目录：优先卸载项 InstallLocation，其次 Software\Shiguang\InstallPath，
  最后退回默认目录（此时由 InitializeSetup 提示先装主程序） }
function GetMainAppDir(Param: String): String;
var
  P: String;
begin
  P := '';
  if not RegQueryStringValue(HKCU, MainUninstKey, 'InstallLocation', P) then
    RegQueryStringValue(HKLM, MainUninstKey, 'InstallLocation', P);
  if (P = '') or (not DirExists(P)) then
  begin
    P := '';
    if not RegQueryStringValue(HKCU, 'Software\Shiguang', 'InstallPath', P) then
      RegQueryStringValue(HKLM, 'Software\Shiguang', 'InstallPath', P);
  end;
  if (P = '') or (not DirExists(P)) then
    P := ExpandConstant('{autopf}\拾光');
  Result := P;
end;

function InitializeSetup(): Boolean;
begin
  MainDir := GetMainAppDir('');
  { one-dir 主程序一定有 _internal 目录，用它判断主程序是否已安装 }
  if DirExists(MainDir + '\_internal') then
    Result := True
  else
  begin
    MsgBox('未检测到拾光主程序：' + #13#10 + MainDir + #13#10 + #13#10 +
           '请先安装拾光 ' + '{#AppVersion}' + ' 主程序，再安装本模型包。',
           mbError, MB_OK);
    Result := False;
  end;
end;
