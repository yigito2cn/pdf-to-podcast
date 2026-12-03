# Windows package build

The Windows installer is built from a 64-bit Windows machine with Python 3.12
and Inno Setup 6.

Run `Build-Windows.ps1` from PowerShell. It creates an isolated build
environment, installs the pinned application dependencies and PyInstaller,
builds the GUI and worker executables, then compiles the Inno Setup installer.
The output files are:

- `dist\PDFToPodcast\PDFToPodcast.exe` — GUI executable and its runtime files.
- `installer\PDFToPodcastSetup.exe` — per-user Windows installer.

The installer installs FFmpeg with WinGet when it is not already on `PATH`.
FFmpeg is installed from its WinGet package instead of being redistributed in
the application bundle. No system-wide Python installation is needed on the
target computer; Python and application dependencies are bundled with the
executables.

The API key page masks both inputs and links to Google AI Studio and Groq
Console. The required Gemini key and optional Groq key are briefly written to
the installer's private temporary directory so the worker can protect them
with Windows DPAPI for the installing Windows user.
The temporary file is removed by the worker and installer. User job data and
protected credentials are stored outside the install directory under
`%LOCALAPPDATA%\PDF to Podcast` and are intentionally retained on uninstall.

The app's **Hakkında & Destek** tab displays copyright information and the
public support email address.
