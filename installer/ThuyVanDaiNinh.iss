; =============================================================================
; Inno Setup 6 Script — Thủy Văn Đại Ninh
; Tao bo cai dat Windows chuan (Setup_ThuyVanDaiNinh.exe):
;   - Ho tro DPI scaling Windows 10/11 (WizardStyle=modern), khong bi cat nut
;   - Tao Shortcut Unicode tieng Viet bang Win32 goc (0 PowerShell, 0 taskkill)
;   - Khong dung PyInstaller --onefile lam trinh cai dat -> giam toi da canh bao Kaspersky
;   - Cai mac dinh vao C:\ThuyVanDaiNinh (khong doi quyen Admin)
;   - Luu du lieu Sandbox tai %LOCALAPPDATA%\ThuyVanDaiNinh
; =============================================================================

#ifndef MyAppVersion
  #define MyAppVersion "2.3.0"
#endif

#define MyAppName "Thủy Văn Đại Ninh"
#define MyAppPublisher "Thủy Điện Đại Ninh — EVN Sync"
#define MyAppURL "https://github.com/thanhbb86/thuyvan_daininh"
#define MyAppExeName "ThuyVanDaiNinh.exe"

[Setup]
AppId={{B4E9A5D2-7C11-4F8A-9E3B-6D2F1A8E9C41}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName=C:\ThuyVanDaiNinh
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist_installer
OutputBaseFilename=ThuyVanDaiNinh_Setup_v{#MyAppVersion}
SetupIconFile=..\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.pyd
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany=Thuy Dien Dai Ninh - EVN Sync
VersionInfoDescription=Trinh cai dat Thuy Van Dai Ninh
VersionInfoProductName=Thuy Van Dai Ninh
VersionInfoProductVersion={#MyAppVersion}.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
SetupWindowTitle=Cài đặt — {#MyAppName} v{#MyAppVersion}
WelcomeLabel1=Chào mừng đến với trình cài đặt {#MyAppName}
WelcomeLabel2=Chương trình sẽ cài đặt {#MyAppName} phiên bản {#MyAppVersion} lên máy tính của bạn.%n%n• Giao diện IObit UI Kit v16 (Sáng / Tối)%n• Xác thực Google Service Account bền bỉ 24/7%n• Hỗ trợ tự động cập nhật tại chỗ qua GitHub Releases%n• Dữ liệu & cấu hình lưu an toàn tại %LOCALAPPDATA%\ThuyVanDaiNinh
SelectDirLabel3=Trình cài đặt sẽ cài {#MyAppName} vào thư mục sau (khuyên dùng trực tiếp trên ổ C:).
ReadyLabel1=Trình cài đặt đã sẵn sàng cài đặt {#MyAppName} lên máy tính của bạn.
FinishedHeadingLabel=Hoàn tất cài đặt {#MyAppName}
FinishedLabelNoIcons=Đã cài đặt xong {#MyAppName} lên máy tính của bạn.
FinishedLabel=Đã cài đặt xong {#MyAppName}. Bạn có thể mở ứng dụng từ biểu tượng ngoài màn hình Desktop hoặc Start Menu.
ClickFinish=Nhấn Hoàn tất (Finish) để đóng trình cài đặt.

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng (Shortcut) ngoài màn hình Desktop"; GroupDescription: "Tùy chọn lối tắt:"
Name: "autostart"; Description: "Tự động khởi động cùng Windows (chạy ẩn dưới khay hệ thống)"; GroupDescription: "Tùy chọn hệ thống:"; Flags: unchecked

[Files]
Source: "..\dist\ThuyVanDaiNinh\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "service_account.json,credentials.json,token.json,*.tmp"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName} — Giám sát & Đồng bộ EVN"
Name: "{group}\Gỡ cài đặt {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName} — Giám sát & Đồng bộ EVN"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ThuyVanDaiNinhSyncApp"; ValueData: """{app}\{#MyAppExeName}"" --minimized"; Flags: uninsdeletevalue; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "ThuyDienDaiNinhSyncApp"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Mở ứng dụng {#MyAppName} ngay sau khi cài đặt"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  DataDir, SrcSA, DstSA, SrcCfg, DstCfg: String;
begin
  if CurStep = ssPostInstall then
  begin
    DataDir := ExpandConstant('{localappdata}\ThuyVanDaiNinh');
    ForceDirectories(DataDir);

    // Tu dong sao chep service_account.json neu nguoi dung dat canh file Setup_ThuyVanDaiNinh.exe
    SrcSA := ExpandConstant('{src}\service_account.json');
    DstSA := DataDir + '\service_account.json';
    if FileExists(SrcSA) and (not FileExists(DstSA)) then
    begin
      CopyFile(SrcSA, DstSA, False);
    end;

    // Seed config.json mac dinh vao AppData neu chua co
    DstCfg := DataDir + '\config.json';
    if not FileExists(DstCfg) then
    begin
      SrcCfg := ExpandConstant('{app}\_internal\config.json');
      if FileExists(SrcCfg) then
        CopyFile(SrcCfg, DstCfg, False);
    end;

    // Xoa khoa Uninstall cu cua ban Python Setup truoc day (neu ton tai) de tranh trung trong Apps & Features
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\ThuyVanDaiNinh');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    // Xoa khoa Autostart phong truong hop nguoi dung tu bat trong tab Cai dat cua app
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ThuyVanDaiNinhSyncApp');
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ThuyDienDaiNinhSyncApp');

    DataDir := ExpandConstant('{localappdata}\ThuyVanDaiNinh');
    if DirExists(DataDir) then
    begin
      if MsgBox('Bạn có muốn xóa luôn dữ liệu cấu hình, khóa Service Account và tệp xuất trong ' + DataDir + ' không?' + #13#10 + '(Chọn No để giữ lại cấu hình cho lần cài đặt sau.)', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
