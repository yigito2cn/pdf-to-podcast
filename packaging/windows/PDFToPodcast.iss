#define AppName "PDF to Podcast"
#define AppVersion "1.0.0"
#define AppPublisher "Yigit Ozcan"
#define AppCopyright "Copyright (C) 2026 Yigit Ozcan"
#define AppExeName "PDFToPodcast.exe"
#define WorkerExeName "PDFToPodcastWorker.exe"
#define ProjectRoot AddBackslash(SourcePath) + "..\.."
#define AppBundleDir ProjectRoot + "\packaging\windows\dist\PDFToPodcast"
#define InstallerOutputDir ProjectRoot + "\packaging\windows\installer"

[Setup]
AppId={{4B3E8D19-7796-4F03-BB3D-55D9AF6CB05C}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\PDF to Podcast
DefaultGroupName={#AppName}
OutputDir={#InstallerOutputDir}
OutputBaseFilename=PDFToPodcastSetup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
Uninstallable=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#AppPublisher}
VersionInfoCopyright={#AppCopyright}
VersionInfoDescription=PDF to Podcast installer
VersionInfoProductName={#AppName}

[Tasks]
Name: "desktopicon"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek seçenekler:"

[Files]
Source: "{#AppBundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{#AppName} uygulamasını başlat"; Flags: postinstall nowait skipifsilent

[Code]
var
  ApiKeyPage: TWizardPage;
  GeminiApiKeyEdit: TNewEdit;
  GroqApiKeyEdit: TNewEdit;
  ApiKeyHelpLabel: TNewStaticText;
  GroqApiKeyLink: TNewStaticText;

procedure OpenGeminiApiKeyPage(Sender: TObject);
var
  ErrorCode: Integer;
begin
  ShellExec(
    'open',
    'https://aistudio.google.com/apikey',
    '',
    '',
    SW_SHOWNORMAL,
    ewNoWait,
    ErrorCode
  );
end;

procedure OpenGroqApiKeyPage(Sender: TObject);
var
  ErrorCode: Integer;
begin
  ShellExec(
    'open',
    'https://console.groq.com/keys',
    '',
    '',
    SW_SHOWNORMAL,
    ewNoWait,
    ErrorCode
  );
end;

procedure InitializeWizard;
var
  GeminiLabel: TNewStaticText;
  GroqLabel: TNewStaticText;
begin
  ApiKeyPage := CreateCustomPage(
    wpWelcome,
    'API anahtarları',
    'Gemini anahtarı zorunlu; Groq anahtarı isteğe bağlıdır.'
  );

  ApiKeyHelpLabel := TNewStaticText.Create(ApiKeyPage);
  ApiKeyHelpLabel.Parent := ApiKeyPage.Surface;
  ApiKeyHelpLabel.Left := 0;
  ApiKeyHelpLabel.Top := 0;
  ApiKeyHelpLabel.Width := ApiKeyPage.SurfaceWidth;
  ApiKeyHelpLabel.Height := ScaleY(52);
  ApiKeyHelpLabel.AutoSize := False;
  ApiKeyHelpLabel.WordWrap := True;
  ApiKeyHelpLabel.Caption :=
    'Google AI Studio''da API anahtarı oluşturup buraya yapıştırın. ' +
    'Anahtarlar Windows kullanıcı hesabınız için şifrelenerek saklanır; ' +
    'kurulum dosyasına yazılmaz.';

  ApiKeyHelpLabel := TNewStaticText.Create(ApiKeyPage);
  ApiKeyHelpLabel.Parent := ApiKeyPage.Surface;
  ApiKeyHelpLabel.Left := 0;
  ApiKeyHelpLabel.Top := ScaleY(57);
  ApiKeyHelpLabel.Width := ApiKeyPage.SurfaceWidth;
  ApiKeyHelpLabel.Height := ScaleY(22);
  ApiKeyHelpLabel.Caption := 'Google AI Studio: https://aistudio.google.com/apikey';
  ApiKeyHelpLabel.Font.Color := clBlue;
  ApiKeyHelpLabel.OnClick := @OpenGeminiApiKeyPage;

  GeminiLabel := TNewStaticText.Create(ApiKeyPage);
  GeminiLabel.Parent := ApiKeyPage.Surface;
  GeminiLabel.Left := 0;
  GeminiLabel.Top := ScaleY(94);
  GeminiLabel.Width := ApiKeyPage.SurfaceWidth;
  GeminiLabel.Caption := 'Gemini API anahtarı (zorunlu)';

  GeminiApiKeyEdit := TNewEdit.Create(ApiKeyPage);
  GeminiApiKeyEdit.Parent := ApiKeyPage.Surface;
  GeminiApiKeyEdit.Left := 0;
  GeminiApiKeyEdit.Top := ScaleY(116);
  GeminiApiKeyEdit.Width := ApiKeyPage.SurfaceWidth;
  GeminiApiKeyEdit.PasswordChar := '*';

  GroqLabel := TNewStaticText.Create(ApiKeyPage);
  GroqLabel.Parent := ApiKeyPage.Surface;
  GroqLabel.Left := 0;
  GroqLabel.Top := ScaleY(151);
  GroqLabel.Width := ScaleX(280);
  GroqLabel.Caption := 'Groq API anahtarı (isteğe bağlı; boş bırakabilirsiniz)';

  GroqApiKeyLink := TNewStaticText.Create(ApiKeyPage);
  GroqApiKeyLink.Parent := ApiKeyPage.Surface;
  GroqApiKeyLink.Left := ScaleX(280);
  GroqApiKeyLink.Top := ScaleY(151);
  GroqApiKeyLink.Width := ApiKeyPage.SurfaceWidth - GroqApiKeyLink.Left;
  GroqApiKeyLink.Caption := 'Groq Console';
  GroqApiKeyLink.Font.Color := clBlue;
  GroqApiKeyLink.OnClick := @OpenGroqApiKeyPage;

  GroqApiKeyEdit := TNewEdit.Create(ApiKeyPage);
  GroqApiKeyEdit.Parent := ApiKeyPage.Surface;
  GroqApiKeyEdit.Left := 0;
  GroqApiKeyEdit.Top := ScaleY(173);
  GroqApiKeyEdit.Width := ApiKeyPage.SurfaceWidth;
  GroqApiKeyEdit.PasswordChar := '*';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID <> ApiKeyPage.ID then
    Exit;

  if Trim(GeminiApiKeyEdit.Text) = '' then
  begin
    MsgBox(
      'Devam etmek için Gemini API anahtarını girin. Google AI Studio bağlantısını açıp ücretsiz bir anahtar oluşturabilirsiniz.',
      mbError,
      MB_OK
    );
    Result := False;
    Exit;
  end;

  if (Pos(#10, GeminiApiKeyEdit.Text) > 0) or
     (Pos(#13, GeminiApiKeyEdit.Text) > 0) or
     (Pos(#10, GroqApiKeyEdit.Text) > 0) or
     (Pos(#13, GroqApiKeyEdit.Text) > 0) then
  begin
    MsgBox('API anahtarlarını tek satır halinde yapıştırın.', mbError, MB_OK);
    Result := False;
  end;
end;

function IsFFmpegOnPath: Boolean;
var
  ResultCode: Integer;
begin
  Result :=
    Exec(
      ExpandConstant('{cmd}'),
      '/C where.exe ffmpeg.exe >nul 2>nul',
      '',
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    ) and (ResultCode = 0);
end;

function InstallFFmpegWithWinGet: Boolean;
var
  ResultCode: Integer;
  Started: Boolean;
begin
  Result := IsFFmpegOnPath;
  if Result then
    Exit;

  if not Exec(
    'winget.exe',
    'install --id Gyan.FFmpeg.Shared --exact --silent ' +
    '--accept-source-agreements --accept-package-agreements',
    '',
    SW_HIDE,
    ewWaitUntilTerminated,
    ResultCode
  ) then
  begin
    MsgBox(
      'FFmpeg kurulamadı. Windows Paket Yöneticisi (winget) bulunamadı. ' +
      'Windows App Installer''ı güncelleyin ve kurulumu yeniden başlatın.',
      mbError,
      MB_OK
    );
    Result := False;
    Exit;
  end;

  Started := ResultCode = 0;
  if not Started then
  begin
    MsgBox(
      'FFmpeg otomatik kurulamadı. İnternet bağlantısını kontrol edip kurulumu yeniden deneyin.',
      mbError,
      MB_OK
    );
    Result := False;
    Exit;
  end;

  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  CredentialFile: string;
  ResultCode: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;

  if not InstallFFmpegWithWinGet then
    RaiseException('FFmpeg kurulumu tamamlanmadı.');

  CredentialFile := ExpandConstant('{tmp}\pdf-to-podcast-api-keys.txt');
  if not SaveStringToFile(
    CredentialFile,
    Trim(GeminiApiKeyEdit.Text) + #13#10 + Trim(GroqApiKeyEdit.Text),
    False
  ) then
    RaiseException('API anahtarları için geçici kurulum dosyası oluşturulamadı.');

  try
    if not Exec(
      ExpandConstant('{app}\{#WorkerExeName}'),
      '--store-credentials "' + CredentialFile + '"',
      ExpandConstant('{app}'),
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    ) then
      RaiseException('API anahtarları güvenli olarak kaydedilemedi.');

    if ResultCode <> 0 then
      RaiseException('API anahtarları güvenli olarak kaydedilemedi.');
  finally
    DeleteFile(CredentialFile);
  end;
end;
