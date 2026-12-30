; Build with: iscc /DAppVersion=1.0.0 packaging\installer.iss
#ifndef AppVersion
  #error Pass the version with /DAppVersion=x.y.z
#endif
#define AppName "APOD Wallpaper"

[Setup]
AppId={{7C1B0E54-3B0E-4C39-9C55-5E1C2A8D6F41}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=APOD Wallpaper contributors
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
; Installs for the current user, so no administrator rights are needed.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=APODWallpaper.Running
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=APOD-Wallpaper-Setup-{#AppVersion}
SetupIconFile=..\src\apod_wallpaper\assets\icon.ico
UninstallDisplayIcon={app}\{#AppName}.exe
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[InstallDelete]
; Remove files from the previous version that this one no longer has.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\{#AppName}\entries"
Type: filesandordirs; Name: "{localappdata}\{#AppName}\thumbs"
Type: files; Name: "{localappdata}\{#AppName}\log.txt*"

[Code]
{ Clears saved pictures and the start-up entry. The picture in use as the wallpaper is kept, so
  uninstalling doesn't leave the desktop blank. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder, Wallpaper: String;
  Found: TFindRec;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#AppName}');
  RegQueryStringValue(HKEY_CURRENT_USER, 'Control Panel\Desktop', 'WallPaper', Wallpaper);
  Folder := ExpandConstant('{localappdata}\{#AppName}\images\');
  if FindFirst(Folder + '*', Found) then
  try
    repeat
      if (Found.Attributes and FILE_ATTRIBUTE_DIRECTORY = 0)
        and (CompareText(Folder + Found.Name, Wallpaper) <> 0) then
        DeleteFile(Folder + Found.Name);
    until not FindNext(Found);
  finally
    FindClose(Found);
  end;
  RemoveDir(Folder);
  RemoveDir(ExpandConstant('{localappdata}\{#AppName}'));
end;
