; Inno Setup betiği. Derleme: iscc /DAppVersion=0.1.0 packaging\windows\installer.iss  (PyInstaller çıktısı build\dist\anarcocad)
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{7B2B49F7-DF85-47E9-9470-C1228D3F01E8}
AppName=AnarcoCAD
AppVersion={#AppVersion}
AppPublisher=Kayin Atakli
AppPublisherURL=https://github.com/katakli/anarcocad
AppSupportURL=https://github.com/katakli/anarcocad/issues
AppCopyright=Copyright (C) 2026 Kayin Atakli
DefaultDirName={autopf}\AnarcoCAD
DefaultGroupName=AnarcoCAD
UninstallDisplayIcon={app}\anarcocad.exe
OutputDir=..\..\build
OutputBaseFilename=anarcocad-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; Flags: unchecked
Name: "assoc_dxf"; Description: ".dxf dosyalarını AnarcoCAD ile aç"; Flags: unchecked
Name: "assoc_dwg"; Description: ".dwg dosyalarını AnarcoCAD ile aç"; Flags: unchecked

[Files]
Source: "..\..\build\dist\anarcocad\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\AnarcoCAD"; Filename: "{app}\anarcocad.exe"
Name: "{autodesktop}\AnarcoCAD"; Filename: "{app}\anarcocad.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.dxf\OpenWithProgids"; ValueType: string; ValueName: "AnarcoCAD.Drawing"; ValueData: ""; Tasks: assoc_dxf; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.dwg\OpenWithProgids"; ValueType: string; ValueName: "AnarcoCAD.Drawing"; ValueData: ""; Tasks: assoc_dwg; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\AnarcoCAD.Drawing"; ValueType: string; ValueData: "AnarcoCAD çizimi"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\AnarcoCAD.Drawing\DefaultIcon"; ValueType: string; ValueData: "{app}\anarcocad.exe,0"
Root: HKA; Subkey: "Software\Classes\AnarcoCAD.Drawing\shell\open\command"; ValueType: string; ValueData: """{app}\anarcocad.exe"" ""%1"""

[Run]
Filename: "{app}\anarcocad.exe"; Description: "AnarcoCAD'i başlat"; Flags: nowait postinstall skipifsilent

[Messages]
turkish.FinishedLabel=Kurulum tamamlandı.%n%nDWG dosyaları için Open Design Alliance'ın ücretsiz "ODA File Converter" programını ayrıca kurun (AnarcoCAD ile birlikte dağıtılamaz); uygulama onu otomatik tanır. DXF dosyaları ODA olmadan çalışır.
