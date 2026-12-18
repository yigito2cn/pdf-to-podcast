<img src="assets/pdf-to-podcast-banner.png" alt="PDF to Podcast" width="100%">

# PDF to Podcast

PDF sayfalarindan temiz metin, Read Aloud PDF ve podcast sesi ureten,
kota durumunda kaldigi yerden devam edebilen Python pipeline'i.

## Ozellikler

- Secilen fiziksel PDF sayfalarindan metin cikarma
- Mekanik on temizlik ve Gemini metin temizligi
- Gemini kullanilamazsa Groq metin fallback'i
- Temiz metin ve Read Aloud PDF uretimi
- Gemini podcast WAV'i ve her TTS isinin sonunda ayri Edge TTS MP3 ciktisi
- WAV ve MP3 dosyalari icin VLC uyumlu SRT altyazilari
- Ses ciktilari icin altyazisi gomulu MP4 surumleri
- WAV ciktisindan MP3 olusturma
- Chunk bazli cache, atomik state ve kota sonrasi resume
- Tamamlanan seslerden otomatik kismi podcast
- `work/<is-adi>` ve `output/<pdf-adi>` dizinleri
- Yeni is, is gecmisi ve ciktilar icin sekmeli masaustu arayuzu

## Gereksinimler

- Python 3.12 veya uyumlu yeni bir Python 3 surumu
- FFmpeg (`ffmpeg` ve `ffprobe` PATH uzerinde olmali)
- Gemini API anahtari
- Opsiyonel Groq API anahtari

## Kurulum

### Windows (kurulum dosyasi)

Windows kullanicilari icin `PDFToPodcastSetup.exe` normal bir kurulum
sihirbazi sunar. Kurulumda zorunlu Gemini API anahtari ve istege bagli Groq
API anahtari istenir; anahtarlar kullanici hesabina ozel Windows sifrelemesiyle
saklanir. Python veya paketleri ayri kurmak gerekmez. FFmpeg yoksa kurulum
Windows Paket Yoneticisi ile otomatik kurar. Kurulum bitince Masaustu veya
Baslat menusundeki PDF to Podcast kisayolunu acin.

Kurulum dosyasini indirin:
[PDFToPodcastSetup.exe (GitHub Releases)](https://github.com/yigito2cn/pdf-to-podcast/releases/latest)
Ilk calistirmada Windows SmartScreen yayinlayici dogrulamasi olmadigini
bildirebilir; bu uygulama icin yayinci sertifikasi henuz kullanilmiyor.

### macOS (uygulama paketi)

GitHub Actions'taki **Build macOS app** workflow'unun artifacts bolumunden
Mac'inizin islemcisine uygun DMG'yi indirin: Apple Silicon (M serisi) veya
Intel. DMG'yi acin ve **PDF to Podcast.app** simgesini **Applications**
kisayoluna surukleyin. Ardindan Applications klasorunden uygulamayi acin.
Ilk acilista imzasiz uygulama uyarisinda Control-tiklayip **Open** secmeniz
gerekebilir.

Ses ve MP4 uretimi icin FFmpeg gerekir. Homebrew kuruluysa Terminal'de
`brew install ffmpeg` komutunu bir kez calistirin. Gemini anahtari uygulamada
girilir ve macOS Keychain'de saklanir; Groq anahtari istege baglidir ve
anahtar olusturma sayfasina uygulama icinden ulasilabilir. **Hakkinda &
Destek** sekmesinde copyright ve sorun bildirmek icin e-posta adresi bulunur. DMG
imzali/notarize edilmis degildir; Apple gelistirici sertifikasi olmadigi icin
macOS ilk acilista guvenlik uyarisi gosterebilir. Kaynaktan kurulum adimlari
asagidadir.

### Kaynaktan gelistirme kurulumu

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install -r .\requirements.txt
Copy-Item .\.env.example .\.env
```

Yeni `.env` dosyasina kendi API anahtarlarinizi yazin. `.env` Git tarafindan
yok sayilir ve kesinlikle repoya eklenmemelidir.

## Kurulum (macOS - yeni baslayanlar icin)

Terminal komutu yazmadan kurulum yapmak icin:

1. [Bu branch'in ZIP dosyasini indirin](https://github.com/yigito2cn/pdf-to-podcast/archive/refs/heads/feature/sentence-safe-hybrid-tts.zip)
   ve ZIP dosyasina cift tiklayarak cikartin. Proje klasorunu Belgeler gibi
   kolay bulacaginiz bir yere tasiyin.
2. Klasor icindeki [Install_Mac.command](Install_Mac.command) dosyasina
   cift tiklayin. macOS guvenlik uyarisi verirse dosyaya Control-tiklayin,
   **Ac** secin ve onaylayin. Guvenlik ayarlarini kapatmayin.
3. Acilan Terminal penceresindeki yonlendirmeleri izleyin. Ilk kez
   Command Line Tools penceresi acilirsa **Install**'a basin ve bitmesini
   bekleyin. Mac yonetici parolasi sorulursa yazarken karakterlerin
   gorunmemesi normaldir.
4. Kurulum araci Homebrew, Python 3.12, Tkinter, FFmpeg ve proje
   kutuphanelerini otomatik kurar. Bu sirasinda internet baglantisi gereklidir;
   pencereyi kapatmayin.
5. Google AI Studio sayfasi acilinca Google hesabinizla giris yapin,
   **Create API key** secin ve anahtari kopyalayin. Terminal penceresine
   yapistirmayin. Terminal'e donup Enter'a bastiktan sonra GUI'deki
   **Gemini API anahtari** alanina yapistirin. Groq anahtari istege baglidir;
   ilk kullanimda bos birakabilirsiniz.
6. GUI'de PDF'nizi, sayfa araligini ve cikti klasorunu secip **Isi Baslat**'a
   basin. Google Drive kullanacaksaniz once
   [Google Drive for desktop](https://www.google.com/drive/download/) uygulamasini
   kurup hesabinizla giris yapin ve GUI'de Drive icindeki hedef klasoru secin.
   Drive kullanmiyorsaniz herhangi bir yerel klasor secmeniz yeterlidir.
7. Sonraki acilislar icin proje klasorundeki
   [Start_Mac.command](Start_Mac.command) dosyasina cift tiklayin.

API anahtari ve Google Drive oturumu hesap guvenligi nedeniyle kullanici
tarafindan olusturulup girilmelidir. API anahtari GUI'de maskeli alana yazilir;
Terminal'e, kaynak dosyalara veya `.env` dosyasina eklemek gerekmez.
Kurulum veya baslatici hata verirse ekrandaki hata aciklamasini okuyun,
README'deki **Testler** ve **Guvenlik** bolumlerine bakin ve
`Install_Mac.command` dosyasini yeniden acin.

Windows kurulum dosyasini gelistirici olarak olusturmak icin
[Windows paketleme kilavuzuna](packaging/windows/README.md) bakin.
macOS DMG dosyalarini olusturmak icin
[macOS paketleme kilavuzuna](packaging/macos/README.md) bakin.

Sorular, hata bildirimleri ve destek icin
[yigit.ozcan1992@outlook.com](mailto:yigit.ozcan1992@outlook.com) adresine
e-posta gonderebilirsiniz.

PDF dosyanizi yerel `input` klasorune koyun:

```powershell
New-Item -ItemType Directory -Force .\input
```

## Kullanim

Sekmeli arayuzu baslatmak:

```powershell
python .\podcast_gui.py
```

Arayuzden PDF ve sayfa araligini secip API anahtarlarini, hedef ses suresini,
Turkce sesi ve bulut kopyalama ana klasorunu belirleyebilirsiniz. Islem
tamamlandiktan sonra Ciktilar sekmesindeki Cloud klasorunu ac dugmesiyle
kopyalanan klasoru acabilirsiniz. Is gecmisinden kayitli bir isi surdurebilir;
tamamlanan temiz metni, Read Aloud PDF'yi ve podcast dosyalarini acabilirsiniz.
API anahtarlari komut satirina veya proje dosyalarina yazilmaz.

Tum pipeline'i calistirmak:

```powershell
python .\podcast_from_pdf.py `
    --pdf ".\input\kitap.pdf" `
    --start-page 8 `
    --end-page 334
```

Bir calistirmada yaklasik 20 dakikalik yeni ses hedeflemek:

```powershell
python .\podcast_from_pdf.py `
    --pdf ".\input\kitap.pdf" `
    --start-page 8 `
    --end-page 334 `
    --target-minutes 20
```

Mevcut isin yalniz TTS asamasina devam etmek:

```powershell
python .\podcast_from_pdf.py `
    --stage tts `
    --job-dir ".\work\8-334" `
    --target-minutes 20
```

Gemini kotasi dolsa bile TTS asamasinin sonunda Edge TTS ayri bir
`<pdf-adi>_<baslangic>-<bitis>_edge.mp3` olusturmayi dener. Edge TTS de yarida kesilirse dogrulanmis
MP3 parcalari korunur; ayni komut yeniden calistirildiginda mevcut cache
kullanilir. Edge TTS internet erisimi gerektirdiginden baglanti hatalarinda
MP3 olusturulamayabilir; hata job durumuna ve islem gunlugune yazilir.

Ses ve kismi ses dosyalarinin yaninda VLC'nin
otomatik bulabilecegi ayni taban adli `.srt` altyazilari da olusturulur.
Zamanlama ses sureleri ve algilanan konusma duraklarina gore ayarlanir;
duraksiz bolumlerde hece agirlikli tahmin kullanildigindan kesin hizalama
garantisi yoktur.
Ses dosyalarinin `.mp4` surumleri siyah arka plan, ses ve secilebilir gomulu
altyazi akisi icerir; VLC'de altyazi parcasini secerek goruntulenebilir.

## Ciktilar

Ornegin `insan_olmak.pdf` icin 9-15 sayfalari:

```text
work/<is-adi>/                                  # state, chunk ve cache
output/insan_olmak/insan_olmak_9-15_clean_text.txt
output/insan_olmak/insan_olmak_9-15_readaloud.pdf
output/insan_olmak/insan_olmak_9-15_gemini.wav
output/insan_olmak/insan_olmak_9-15_edge.mp3
output/insan_olmak/insan_olmak_9-15_gemini_edge.wav  # hibrit ses varsa
```

Eski islerde durum dosyasinda kayitli temiz metin korunur ve devam icin yeni
ada kopyalanir; eski dosyalar silinmez. Ayni ada ve sayfa araligina sahip
farkli PDF'lerin ciktilari carpisirsa is durdurulur; PDF'ye farkli ad verin.
Bulut kopyasi secilen ana klasorun altinda kitap klasoru ve onun altinda sayfa
araligi klasoru olusturur. Ornegin:

```text
G:\Drive'ım\Podcasts\Insan olmak\insan-olmak-engin-gectan\52-56\
```

Yalnizca o PDF ve sayfa araligina ait dosyalar kopyalanir. Ayni aralik yeniden
kopyalanirsa mevcut hedef klasor kullanilir; baska araliklar ayni kitap
klasorunde ayri kalir. `.env` ve kimlik bilgisi dosyalari kopyalanmaz.

Bu dizinler kullanici verisi ve uretilmis buyuk dosyalar icerdigi icin GitHub'a
yuklenmez.

## Testler

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Yardim

Ayrintili Turkce kullanim kilavuzu icin
[HELP_PODCAST_FROM_PDF.md](HELP_PODCAST_FROM_PDF.md) dosyasina bakin.

Teknik gecmis ve proje notlari
[README_PROJECT_HANDOFF.md](README_PROJECT_HANDOFF.md) dosyasindadir.

## Guvenlik

- `.env`, API anahtarlari, giris PDF'leri ve uretilmis sesler repoya eklenmez.
- Komut satirinda API anahtari vermek shell gecmisinde anahtar birakabilir.
- Yanlislikla paylasilan anahtarlari saglayici panelinden iptal edip yenileyin.