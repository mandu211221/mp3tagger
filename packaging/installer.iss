; 음악 태그·자막 편집기 Windows 설치 프로그램 (Inno Setup 6.7+)
; 빌드: 저장소 루트에서  ISCC.exe packaging\installer.iss
; (먼저 build_exe.bat 로 dist\Mp3Tagger 를 만들어 두어야 합니다)
; 이 파일은 UTF-8(BOM)으로 저장해야 한글이 깨지지 않는다.

#define MyAppName "Mp3Tagger"
#define MyAppVersion "2026.6"
#define MyAppKorean "음악 태그·자막 편집기"
#define MyAppPublisher "mandu211221"
#define MyAppExeName "Mp3Tagger.exe"
#define MyAppId "{{F3F7652C-144C-42B5-A0FA-353093402BF3}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppKorean}
AppVersion={#MyAppVersion}
AppVerName={#MyAppKorean} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoProductName={#MyAppKorean}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoDescription={#MyAppKorean} {#MyAppVersion} 설치 프로그램
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppKorean}
DisableProgramGroupPage=yes
; 관리자 권한 없이 현재 사용자 폴더(%LOCALAPPDATA%\Programs\Mp3Tagger)에 설치한다.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename={#MyAppName}-Setup-{#MyAppVersion}
SetupIconFile=..\assets\mp3tagger.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppKorean} {#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "..\dist\Mp3Tagger\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppKorean}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppKorean}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppKorean}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppKorean}}"; Flags: nowait postinstall skipifsilent
