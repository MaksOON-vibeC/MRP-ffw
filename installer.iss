; ---------------------------------------------------------------
; Matreshka Helper — скрипт установщика Inno Setup 6 (Milestone 5)
; Установка в профиль пользователя ({localappdata}) без прав администратора,
; чтобы автообновление и сохранение data/ работали без UAC.
; Компиляция: "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
; ---------------------------------------------------------------

#define MyAppName "Matreshka Helper"
#define MyAppVersion "1.2.4"
#define MyAppExeName "MatreshkaHelper.exe"
#define MyAppPublisher "Matreshka Forum Helper"

[Setup]
; Стабильный AppId — обновления установщика заменяют предыдущую версию.
AppId={{B7E4C9A2-5D31-4F6B-9C8A-1A2B3C4D5E6F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\MatreshkaHelper
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=MatreshkaHelper_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Установка без прав администратора (per-user).
PrivilegesRequired=lowest

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: checkedonce

[Files]
Source: "dist\MatreshkaHelper.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Ярлык в меню «Пуск».
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
; Опциональный ярлык на Рабочем столе (галочка включена по умолчанию).
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; Правило брандмауэра Windows для доступа к локальной сети (требует прав
; администратора; без них правило просто не добавится и установку не мешает).
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Matreshka Helper"" dir=in action=allow program=""{app}\{#MyAppExeName}"" enable=yes profile=private"; Flags: runhidden
; Чекбокс «Запустить Matreshka Helper» после установки.
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Удаляем правило брандмауэра при удалении программы.
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Matreshka Helper"""; Flags: runhidden