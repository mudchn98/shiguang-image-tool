; 拾光 5.4 安装包脚本
#define MyAppName "拾光"
#define MyAppVersion "5.4"
#define MyAppExeName "拾光5.4.exe"

[Setup]
AppId={{A0FF55BA-000A-498E-B14C-FF57B39665B6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=拾光
DefaultDirName={localappdata}\Programs\拾光5.4
DefaultGroupName=拾光
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=拾光5.4-安装包
SetupIconFile=..\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName=拾光 5.4
VersionInfoVersion=5.4.0.0
VersionInfoCompany=拾光
VersionInfoDescription=拾光 5.4 安装程序
VersionInfoProductName=拾光
VersionInfoProductVersion=5.4.0.0
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE
ShowLanguageDialog=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"; Flags: checkedonce

[Files]
Source: "..\dist\拾光5.4\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\拾光 5.4"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\拾光 5.4"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 拾光 5.4"; Flags: nowait postinstall skipifsilent
