#define AppName "Price Change Explainer"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppExe "PriceChangeExplainer.exe"
#define DataFolder "PriceChangeExplainer"

[Setup]
AppId={{6F1D2B7C-3A58-4C2E-9B0D-5E7A41C8F903}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Muhammad Hariz Bin Zulkarnain
PrivilegesRequired=lowest
DefaultDirName={autopf}\PriceChangeExplainer
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=PriceChangeExplainer-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\PriceChangeExplainer\*"; Excludes: "sample_data"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\dist\PriceChangeExplainer\sample_data\*"; DestDir: "{app}\sample_data"; Attribs: readonly; Flags: recursesubdirs ignoreversion overwritereadonly uninsremovereadonly

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\{#DataFolder}');
    if DirExists(DataDir) then
      if SuppressibleMsgBox('Also remove my data?' + #13#10#13#10 +
                            'Your settings, saved answers and run log are in ' + DataDir + '.' + #13#10 +
                            'Choose No to keep them for the next time you install the app.',
                            mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
