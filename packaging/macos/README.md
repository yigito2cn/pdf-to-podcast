# macOS app packaging

`Build-Mac.sh` creates a drag-and-drop `.dmg` containing `PDF to Podcast.app`
and an Applications shortcut. Build on a Mac with Python 3.12 and Tkinter:

```bash
brew install python@3.12 python-tk@3.12
bash packaging/macos/Build-Mac.sh
```

The resulting disk image is written to
`packaging/macos/dist/PDFToPodcast-macOS-<architecture>.dmg`. Build separately
on Apple Silicon and Intel Macs; PyInstaller produces an architecture-specific
application. The GitHub Actions workflow builds both images and publishes them
as workflow artifacts.

The app bundles Python and project dependencies. FFmpeg remains a system
prerequisite because it is not redistributed in the disk image. Install it
with Homebrew (`brew install ffmpeg`). At the end of processing, the app
creates `podcast.mp4` and extracts its audio as `podcast.mp3`; both are
available in the output folder and copied to the selected cloud folder when
configured. API keys entered in the packaged app are stored in the user's
macOS Keychain.
The app's **Hakkında & Destek** tab includes the copyright notice, support
email, and a GitHub repository link. The Groq key creation page is linked next
to its optional API key field.

The app is unsigned and not notarized. macOS may require Control-click >
**Open** on first launch. A Developer ID certificate and Apple notarization
credentials are required to remove that warning.
