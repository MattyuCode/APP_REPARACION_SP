; APP_REPARACION_SP - Instalador Inno Setup
; ============================================================
; Compilar SOLUCIONES PLUS y luego este instalador:
;   pyinstaller --onefile --noconsole --icon=ico.ico --add-data "ico.ico;." --collect-data customtkinter --name APP_REPARACION_SP reparacion.py
;   "C:\Program Files\Inno Setup 7\ISCC.exe" APP_REPARACION_SP.iss
;   (o abrir este archivo en Inno Setup y presionar Compile)
; Resultado: installer\APP_REPARACION_SP_Setup.exe
;
; Si en vez del onefile usas el build onedir (SolucionesPlus.spec),
; cambia la linea de [Files] por:
;   Source: "dist\SolucionesPlus\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "config.ini"
; y el Filename de [Icons]/[Run] por {app}\SolucionesPlus.exe

#define MyAppName "Reparaciones SP"
#define MyAppExe "APP_REPARACION_SP.exe"
#define MyAppVersion "1.0.0"

[Setup]
AppId={{3C251289-80EC-4AD6-9EAB-E7359A89F772}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=SOLUCIONES PLUS
DefaultDirName={localappdata}\Programs\SolucionesPlus
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer
OutputBaseFilename=APP_REPARACION_SP_Setup
SetupIconFile=ico.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
Name: "{app}\Fotos"

[Files]
; Ejecutable (onefile). Recompilalo antes de compilar el instalador si cambiaste el codigo.
;Source: "dist\{#MyAppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\APP_REPARACION_SP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "config.ini"    
; Configuracion: se instala solo la primera vez; al reinstalar/actualizar NO se sobrescribe
; la que ya edito el usuario en {app}\config.ini (host, clave MySQL, carpeta de fotos).
Source: "config.ini.example"; DestDir: "{app}"; DestName: "config.ini"; Flags: onlyifdoesntexist


 

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
