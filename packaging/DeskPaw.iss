#define AppName "DeskPaw"
#define AppVersion GetVersionNumbersString(AddBackslash(SourcePath) + "..\dist\DeskPaw.exe")

[Setup]
AppId=GreenHuo.DeskPaw
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=GreenHuo
DefaultDirName={autopf}\DeskPaw
DefaultGroupName=DeskPaw
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=DeskPaw-Setup-x64
SetupIconFile=..\deskpaw\assets\deskpaw.ico
UninstallDisplayIcon={app}\DeskPaw.exe
Uninstallable=not IsPortableUpdate
CreateUninstallRegKey=not IsPortableUpdate
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
Source: "..\dist\DeskPaw.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\DeskPaw"; Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Check: not IsPortableUpdate
Name: "{autodesktop}\DeskPaw"; Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Tasks: desktopicon; Check: not IsPortableUpdate

[Run]
Filename: "{app}\DeskPaw.exe"; Description: "运行 DeskPaw"; Flags: nowait postinstall skipifsilent; Check: not IsUpdate
Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Flags: nowait; Check: RelaunchAfterUpdate

[Code]
function UpdateMode: String;
begin
  Result := Lowercase(ExpandConstant('{param:DESKPAWUPDATE|}'));
end;

function IsUpdate: Boolean;
begin
  Result := UpdateMode <> '';
end;

function IsPortableUpdate: Boolean;
begin
  Result := UpdateMode = 'portable';
end;

function RelaunchAfterUpdate: Boolean;
begin
  Result := IsUpdate and (ExpandConstant('{param:DESKPAWRELAUNCH|0}') = '1');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target: String;
  Probe: TFileStream;
  Attempt: Integer;
begin
  Result := '';
  if not IsUpdate then Exit;
  if (UpdateMode <> 'installed') and not IsPortableUpdate then begin
    Result := '未知的 DeskPaw 更新方式。';
    Exit;
  end;
  Target := ExpandConstant('{app}\DeskPaw.exe');
  if (ExpandConstant('{param:DIR|}') = '') or not FileExists(Target) then begin
    Result := '未在指定目录找到 DeskPaw.exe，请从原程序重新检查更新。';
    Exit;
  end;

  { Both the desktop and its PyInstaller bootloader must have released the file. }
  for Attempt := 1 to 120 do begin
    try
      Probe := TFileStream.Create(Target, fmOpenReadWrite or fmShareExclusive);
      Probe.Free;
      Exit;
    except
      Sleep(250);
    end;
  end;
  Result := '无法更新 DeskPaw.exe。请关闭小八，确认目录可写后重试。';
end;
