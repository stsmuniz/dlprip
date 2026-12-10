; Instalador do DLPRIP para Windows (Inno Setup 6).
; Gerado por packaging\build_windows.ps1, que passa a versão e as pastas:
;   ISCC.exe /DAppVersion=1.0.0-rc.2 /DFileVersion=1.0.0.0 /DSourceDir=dist\DLPRIP /DOutputDir=dist packaging\dlprip.iss
;
; Instala por usuário (%LOCALAPPDATA%\Programs\DLPRIP), sem pedir administrador; o assistente
; oferece instalar para todos os usuários (Program Files), o que pede elevação.

#ifndef AppVersion
  #error Passe a versão: /DAppVersion=X.Y.Z[-pré-release]
#endif
#ifndef FileVersion
  #define FileVersion "0.0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\DLPRIP"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

#define AppName "DLPRIP"
#define AppExe "DLPRIP.exe"
#define AppPublisher "Salustiano Muniz"
#define AppUrl "https://stsmuniz.github.io/dlprip/"

[Setup]
; Identidade fixa: atualizações reconhecem a instalação anterior. Nunca alterar.
AppId={{4AC2F777-FEFF-4515-BF6E-F46DC01D69C6}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL=https://github.com/stsmuniz/dlprip/issues
AppUpdatesURL=https://github.com/stsmuniz/dlprip/releases
AppCopyright=Copyright (c) 2026 {#AppPublisher}. Licença MIT.
VersionInfoVersion={#FileVersion}
VersionInfoProductVersion={#FileVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=Instalador do {#AppName}

DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

LicenseFile=..\LICENSE
InfoBeforeFile=instalador_aviso.txt
SetupIconFile=..\src\dlprip\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern

; fecha o app (Restart Manager) antes de atualizar ou desinstalar
CloseApplications=yes
RestartApplications=no

OutputDir={#OutputDir}
OutputBaseFilename={#AppName}-{#AppVersion}-windows-x64-setup
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; versões anteriores podem ter arquivos que deixaram de existir (ex.: módulos Python removidos)
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\tools"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; temporários de downloads interrompidos; configurações e logs ficam (ver [Code])
Type: filesandordirs; Name: "{localappdata}\{#AppName}\Cache"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  DataDir := ExpandConstant('{localappdata}\{#AppName}');
  if UninstallSilent or not DirExists(DataDir) then
    Exit;
  if MsgBox('Remover também as configurações e os logs do {#AppName}?' + #13#10 + #13#10 +
            'Pasta: ' + DataDir + #13#10 + #13#10 +
            'As músicas baixadas não são afetadas.',
            mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    DelTree(DataDir, True, True, True);
end;
