; The Windows installer. tools\package.py runs this with the version filled in.
; It installs for the current user only, so it never asks for an administrator.

[Setup]
AppId={{6E0F5A53-3C0B-4C57-9A55-7B0B5D1F2C84}
AppName=Tapedeck
AppVersion={#Version}
AppVerName=Tapedeck {#Version}
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Tapedeck
DisableProgramGroupPage=yes
DisableWelcomePage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\tapedeck\icon.ico
UninstallDisplayIcon={app}\Tapedeck.exe
UninstallDisplayName=Tapedeck
WizardStyle=modern dynamic
CloseApplications=force
RestartApplications=no
Compression=lzma2/normal
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=Tapedeck-{#Version}-setup

[Tasks]
Name: desktopicon; Description: "Desktop shortcut"; Flags: unchecked

[InstallDelete]
; Leftovers from the version being replaced
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Tapedeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\Tapedeck"; Filename: "{app}\Tapedeck.exe"
Name: "{autodesktop}\Tapedeck"; Filename: "{app}\Tapedeck.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Tapedeck.exe"; Description: "Open Tapedeck"; Flags: nowait postinstall skipifsilent
