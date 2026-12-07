; Inno Setup script: turns dist\PriceChangeExplainer\ into one Windows installer.
; Build the app first (installer\pce.spec), then from the repo folder run
; ISCC.exe (it is in the Inno Setup install folder):
;   ISCC.exe installer\setup.iss
; The finished installer lands in dist\ (which git ignores). It goes on the GitHub Release page.

#define AppName "Price Change Explainer"
#define AppVersion "0.1.0"
#define AppExe "PriceChangeExplainer.exe"

[Setup]
AppId={{6F1D2B7C-3A58-4C2E-9B0D-5E7A41C8F903}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Muhammad Hariz Bin Zulkarnain
; Installs for the current user only, so Windows does not ask for admin rights.
PrivilegesRequired=lowest
DefaultDirName={autopf}\PriceChangeExplainer
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=PriceChangeExplainer-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\PriceChangeExplainer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent

[Code]
// The user's settings and data live in %APPDATA%\PriceChangeExplainer, outside the install folder.
// When uninstalling, ask before deleting them. The default answer is No.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\PriceChangeExplainer');
    if DirExists(DataDir) then
      if MsgBox('Also remove my data and settings?' #13#10 + DataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
