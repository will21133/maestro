; Inno Setup script for the Windows installer. Installs for the current user, without administrator rights.
;   iscc /DVersion=0.2.0 packaging\maestro.iss
#ifndef Version
  #error Pass the version: /DVersion=x.y.z
#endif

[Setup]
AppId={{6F0C3C1E-7E0B-4B52-9B7B-3C2B3A0E9D51}
AppName=Maestro
AppVersion={#Version}
AppVerName=Maestro {#Version}
AppPublisher=will21133
AppPublisherURL=https://github.com/will21133/maestro
DefaultDirName={localappdata}\Programs\Maestro
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=Maestro-{#Version}-Windows-x64-setup
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\Maestro.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Maestro\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Maestro"; Filename: "{app}\Maestro.exe"
Name: "{autodesktop}\Maestro"; Filename: "{app}\Maestro.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Maestro.exe"; Description: "{cm:LaunchProgram,Maestro}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\maestro-cli.exe"; Parameters: "quit"; Flags: runhidden; RunOnceId: "quit"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { an earlier version may still run in the background }
  if FileExists(ExpandConstant('{app}\maestro-cli.exe')) then
    Exec(ExpandConstant('{app}\maestro-cli.exe'), 'quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
