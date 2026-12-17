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
; Only check DeskPaw's target. Never ask Restart Manager to close other apps.
CloseApplications=no
RestartApplications=no
SetupLogging=yes

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
Source: "..\dist\DeskPaw.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\DeskPaw"; Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Check: not IsPortableUpdate
Name: "{autodesktop}\DeskPaw"; Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Tasks: desktopicon; Check: not IsPortableUpdate

[Run]
Filename: "{app}\DeskPaw.exe"; Description: "运行 DeskPaw"; Flags: nowait postinstall unchecked skipifsilent; Check: not IsUpdate
Filename: "{app}\DeskPaw.exe"; WorkingDir: "{app}"; Flags: nowait; Check: RelaunchAfterUpdate

[Code]
const
  OpenExisting = 3;
  DirectoryHandle = $02000000;  { FILE_FLAG_BACKUP_SEMANTICS }
  AddFile = $0002;              { FILE_ADD_FILE on a directory }
  ReplaceFileAccess = $00010002; { DELETE or FILE_WRITE_DATA on a file }
  ShareAll = 7;                  { FILE_SHARE_READ, WRITE and DELETE }
  PetLineBreak = #13#10;

function OpenForCheck(Path: String; Access, Sharing: Cardinal; Security: THandle;
  Creation, Flags: Cardinal; Template: THandle): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseCheckHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

{ OPEN_EXISTING only checks access. Never rename, truncate or delete the old app
  to find out whether the installer can replace it. }
function CheckAccess(Path: String; Access, Sharing, Flags: Cardinal): Integer;
var
  Handle: THandle;
begin
  Handle := OpenForCheck(Path, Access, Sharing, 0, OpenExisting, Flags, 0);
  if Handle = THandle(-1) then
    Result := DLLGetLastError
  else begin
    CloseCheckHandle(Handle);
    Result := 0;
  end;
end;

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
  Folder, Target: String;
  Attempt, WaitSteps, ErrorCode: Integer;
begin
  Result := '';
  Folder := ExpandConstant('{app}');
  Target := ExpandConstant('{app}\DeskPaw.exe');
  if IsUpdate then begin
    if (UpdateMode <> 'installed') and not IsPortableUpdate then begin
      Result := '未知的 DeskPaw 更新方式。';
      Exit;
    end;
    if (ExpandConstant('{param:DIR|}') = '') or not FileExists(Target) then begin
      Result := '未在指定目录找到 DeskPaw.exe，请从原程序重新检查更新。';
      Exit;
    end;
  end;

  if not DirExists(Folder) then Exit;
  ErrorCode := CheckAccess(Folder, AddFile, ShareAll, DirectoryHandle);
  if ErrorCode <> 0 then begin
    Result := '无法写入安装目录，请确认当前账户有写入权限，或选择其他目录。' +
      PetLineBreak + Folder + PetLineBreak + SysErrorMessage(ErrorCode);
    Exit;
  end;

  { Prompt tray users promptly. Silent upgrades start while DeskPaw is exiting. }
  if WizardSilent then WaitSteps := 120 else WaitSteps := 4;
  repeat
    for Attempt := 0 to WaitSteps do begin
      ErrorCode := CheckAccess(Target, ReplaceFileAccess, 0, 0);
      if (ErrorCode = 0) or ((ErrorCode = 2) and not IsUpdate) then begin
        Result := '';
        Exit;
      end;
      if Attempt = 0 then
        Log('DeskPaw: waiting for existing executable, error ' + IntToStr(ErrorCode));
      if Attempt < WaitSteps then Sleep(250);
    end;
    Result := '暂时无法替换 DeskPaw.exe，旧版文件尚未更改。' + PetLineBreak + PetLineBreak +
      '请右键桌宠或任务栏托盘里的爪印，选择“退出”。只关闭管理台或隐藏桌宠，程序仍会运行。' +
      PetLineBreak + '退出后等几秒再重试。若仍失败，请检查文件是否只读、当前账户的修改权限及安全软件的拦截记录。' +
      PetLineBreak + PetLineBreak + Target + PetLineBreak + 'Windows ' + IntToStr(ErrorCode) +
      ' · ' + SysErrorMessage(ErrorCode);
    if WizardSilent then
      Exit;
  until SuppressibleMsgBox(Result, mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY;
end;
