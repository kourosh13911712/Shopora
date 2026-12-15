; Inno Setup Script for Shopora (English UI, Optional Start Menu Folder, Custom Icon)
#define MyAppName "Shopora"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "Shopora"
#define MyAppExeName "Shopora.exe"

[Setup]
AppId={{8D6E7B92-4B7E-4B1B-9A4E-2A7C5F1B9011}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
DisableProgramGroupPage=no
AlwaysShowGroupOnReadyPage=yes
OutputDir=dist_installer
OutputBaseFilename=Shopora-Setup-{#MyAppVersion}
SetupIconFile=assets\shopora.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startmenuicon"; Description: "Create a Start Menu folder"; GroupDescription: "Start Menu shortcut:"; Flags: checkedonce

[Files]
Source: "dist\Shopora\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\Shopora\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "{#MyAppExeName}"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: startmenuicon
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
