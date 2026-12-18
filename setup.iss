[Setup]
AppId=PromptDesk.LocalLibrary
AppName=PromptDesk
AppVersion=3.0.2
DefaultDirName={localappdata}\Programs\PromptDesk\app
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableWelcomePage=no
WizardStyle=modern
SetupIconFile=desk.ico
UninstallDisplayIcon={app}\PromptDesk.exe
OutputDir=dist
OutputBaseFilename=PromptDesk-3.0.2-Windows-x64-Setup
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=no
[Files]
Source: "licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "dist\PromptDesk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userdesktop}\我的提示词库"; Filename: "{app}\PromptDesk.exe"; WorkingDir: "{app}"
Name: "{userprograms}\PromptDesk"; Filename: "{app}\PromptDesk.exe"; WorkingDir: "{app}"
[Run]
Filename: "{app}\PromptDesk.exe"; Description: "Launch PromptDesk"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var Cmd: string;
begin
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PromptDesk', Cmd) then
      if Pos(Lowercase(ExpandConstant('{app}\PromptDesk.exe')), Lowercase(Cmd)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PromptDesk');
end;
