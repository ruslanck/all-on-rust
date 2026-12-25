#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{8E2BF8B4-54F1-4D96-BA3A-515EEDBECB48}
AppName=Py2Rust One-click
AppVersion={#AppVersion}
AppPublisher=all-on-rust
AppPublisherURL=https://github.com/ruslanck/all-on-rust
AppSupportURL=https://github.com/ruslanck/all-on-rust/issues
DefaultDirName={localappdata}\Programs\Py2Rust One-click
DefaultGroupName=Py2Rust One-click
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17134
ChangesEnvironment=no
ChangesAssociations=no
Uninstallable=yes
UninstallDisplayIcon={app}\aor-py2rust.exe
OutputDir=dist
OutputBaseFilename=py2rust-oneclick-setup-{#AppVersion}-windows-x64
Compression=lzma2/fast
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
InfoBeforeFile=INSTALL-NETWORK.txt
SetupLogging=yes
CloseApplications=no
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "prepare_tools.py"; Flags: dontcopy noencryption
Source: "downloads.json"; Flags: dontcopy noencryption
#include "tools-files.iss"

[Icons]
Name: "{group}\Py2Rust One-click"; Filename: "{app}\aor-py2rust.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Py2Rust One-click"; Filename: "{app}\aor-py2rust.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\aor-py2rust.exe"; WorkingDir: "{app}"; Description: "Open Py2Rust One-click"; Flags: nowait postinstall skipifsilent

[Code]
var
  ToolDownloadPage: TDownloadWizardPage;
  StartedAt: Int64;
  ToolsPrepared: Boolean;

function AorTickCount: Int64;
  external 'GetTickCount64@kernel32.dll stdcall';

function DownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  { Abort a transfer taking more than 20 minutes in total; Setup's normal
    HTTPS connection timeout and Cancel button also remain enabled. }
  Result := (AorTickCount - StartedAt) < 1200000;
end;

procedure InitializeWizard;
begin
  ToolDownloadPage := CreateDownloadPage('Downloading verified tools',
    'Python and the Rust compiler come directly from their official servers. Internet is required once.', @DownloadProgress);
  ToolDownloadPage.ShowBaseNameInsteadOfUrl := True;
  ToolsPrepared := False;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Tmp, Bootstrap, ToolPayload, TarPath, Quote, PyExe: String;
  ExitCode: Integer;
begin
  Result := '';
  if ToolsPrepared then
    Exit;
  Tmp := ExpandConstant('{tmp}');
  Bootstrap := Tmp + '\bootstrap-python';
  ToolPayload := Tmp + '\toolpayload';
  TarPath := ExpandConstant('{sys}\tar.exe');
  Quote := '"';
  try
    if not FileExists(TarPath) then
      RaiseException('Windows tar.exe was not found. Windows 10 version 1803 or later is required.');
    { Only these two private setup temporary folders are ever removed. }
    if DirExists(Bootstrap) then
      if not DelTree(Bootstrap, True, True, True) then
        RaiseException('Cannot clear the previous temporary Python download.');
    if DirExists(ToolPayload) then
      if not DelTree(ToolPayload, True, True, True) then
        RaiseException('Cannot clear the previous temporary tool extraction.');
    ToolDownloadPage.Clear;
#include "downloads-add.iss"
    ToolDownloadPage.Show;
    StartedAt := AorTickCount;
    try
      ToolDownloadPage.Download;
    finally
      ToolDownloadPage.Hide;
    end;
    { All four files were verified against compiled-in SHA-256 values by
      DownloadPage before any bytes are extracted or executed. }
    ExtractTemporaryFile('prepare_tools.py');
    ExtractTemporaryFile('downloads.json');
    if not ForceDirectories(Bootstrap) then
      RaiseException('Cannot create a temporary extraction directory.');
    WizardForm.StatusLabel.Caption := 'Preparing verified Python and Rust tools...';
    if not Exec(TarPath, '-xf ' + Quote + Tmp + '\python-3.12.10-embed-amd64.zip' + Quote +
        ' -C ' + Quote + Bootstrap + Quote, Tmp, SW_HIDE, ewWaitUntilTerminated, ExitCode) then
      RaiseException('Unable to start the Windows archive extractor.');
    if ExitCode <> 0 then
      RaiseException('Python archive extraction failed (exit ' + IntToStr(ExitCode) + ').');
    PyExe := Bootstrap + '\python.exe';
    if not FileExists(PyExe) then
      RaiseException('Verified Python executable is missing after extraction.');
    if not Exec(PyExe, '-I ' + Quote + Tmp + '\prepare_tools.py' + Quote + ' ' + Quote + Tmp + Quote +
        ' ' + Quote + ToolPayload + Quote, Tmp, SW_HIDE, ewWaitUntilTerminated, ExitCode) then
      RaiseException('Unable to start the verified Python tool assembler.');
    if ExitCode <> 0 then
      RaiseException('Tool assembly failed (exit ' + IntToStr(ExitCode) + '). Check available disk space and retry.');
    { The external [Files] entries copy only exact verified files into the app
      and register them for ordinary Inno rollback/uninstall. }
    ToolsPrepared := True;
  except
    Result := 'Could not prepare the official Python/Rust tools. Check Internet access and at least 2 GB free disk space, then retry Setup.' + #13#10 + GetExceptionMessage;
  end;
end;
