#ifndef AppVersion
  #error AppVersion must be supplied by build.ps1.
#endif

[Setup]
AppId={{6DC91EB8-18AD-49EB-B4F2-3773C73CE2FA}
AppName=aor-python
AppVersion={#AppVersion}
AppPublisher=all-on-rust
AppPublisherURL=https://github.com/ruslanck/all-on-rust
AppSupportURL=https://github.com/ruslanck/all-on-rust/issues
AppUpdatesURL=https://github.com/ruslanck/all-on-rust/releases
DefaultDirName={localappdata}\Programs\aor-python
DefaultGroupName=aor-python
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
ChangesEnvironment=no
ChangesAssociations=no
CloseApplications=no
RestartApplications=no
UninstallDisplayIcon={app}\aor-python.exe
VersionInfoVersion={#AppVersion}.0
VersionInfoDescription=aor-python installer for Windows x64
WizardStyle=modern
OutputDir=dist
OutputBaseFilename=aor-python-setup-{#AppVersion}-windows-x64
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "payload\aor-python.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\notices\*"; DestDir: "{app}\notices"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\aor-python"; Filename: "{app}\aor-python.exe"; WorkingDir: "{userdocs}"
