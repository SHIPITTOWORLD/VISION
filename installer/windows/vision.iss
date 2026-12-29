[Setup]
AppId={{FBAABF06-A7A6-4DB8-A872-514DCE4CC30C}
AppName=VISION
AppVersion=0.6.1
AppPublisher=SHIPITTOWORLD
AppPublisherURL=https://github.com/SHIPITTOWORLD/VISION
DefaultDirName={localappdata}\Programs\VISION
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
AppMutex=Local\VisionConsoleRunning
UninstallDisplayIcon={app}\VISION.exe
SetupIconFile=..\..\vision\static\vision.ico
OutputDir=..\..\out
OutputBaseFilename=VISION-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
[InstallDelete]
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages\vision_computer-0.6.0.dist-info"
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages\vision_computer-0.5.0.dist-info"
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages\vision_computer-0.4.0.dist-info"
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages\vision_computer-0.3.0.dist-info"
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages\vision_computer-0.2.0.dist-info"
[Files]
Source: "..\..\payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userprograms}\VISION"; Filename: "{app}\VISION.exe"
Name: "{userdesktop}\VISION"; Filename: "{app}\VISION.exe"
[Run]
Filename: "{app}\VISION.exe"; Flags: nowait skipifsilent
