<p align="center"><img src="assets/pixadock-logo-acik-zemin.png" alt="PixaDock" width="420"></p>

<p align="center"><a href="README.md">English</a> · <b>Türkçe</b></p>

# PixaDock

PixaDock, Windows için ekranın istediğin yerine taşıyabildiğin, yüzen bir görev çubuğudur. Kısayollarını, çalan müziği, hava durumunu, saati ve hızlı ayarları tek bir şık çubukta toplar; koyu ve açık tema, ölçek, çoklu monitör ile Türkçe ve İngilizce arayüz sunar.

![PixaDock çubuğu](assets/screenshots/cubuk.png)

## Özellikler

Çubuğun çoğu ayarı sağ tık menüsünden, **Çubuk ayarları** panelinden (simgeler, bilgi alanları, davranış) ve **Görünüm ve tema…** panelinden yönetilir.

| Alan | Ne yapar |
|---|---|
| Çubuk | Sürükleyerek taşınır; ekranın üstüne/altına yapışır, otomatik gizlenebilir. İkonlar sürükleyerek yeniden sıralanır. |
| Kısayollar | Klasör, dosya ve uygulama eklenir (menüden ya da sürükle-bırak). Masaüstü `.lnk` kısayolu gerçek hedefine bağlanır; masaüstündeki silinse de çalışır. |
| Başlat menüsü | Arama, sabitlenmiş uygulamalar, tüm uygulamalar, güç menüsü. Kenar ve köşelerden yeniden boyutlandırılır. |
| Hızlı ayarlar | Wi-Fi ve Bluetooth'u açıp kapatma, ağ adı ve sinyal, ses seviyesi ve çıkış cihazı, parlaklık, Rahatsız Etmeyin. |
| Bilgi alanları | Hava durumu (şehir aramalı), saat ve takvim, pil, gamepad pili, çalan medya, AI kullanım sayaçları. |
| Sistem göstergesi | Çubukta CPU ve RAM; tıklayınca işlemci, bellek ve ağ hızının son 60 saniyelik grafikleri. |
| Zamanlayıcı | Geri sayım, Pomodoro ve kronometre. Simgede kalan dakika görünür; süre dolunca sesli uyarı. |
| Hesap makinesi | Basit yerleşik hesap makinesi: tuş takımı ya da klavye, yüzde, parantez, sonuca tıklayınca kopyalama. |
| Ekran görüntüsü | Tıklayınca bölge seçilir (panoya kopyalanır); sağ tıkla tüm ekran PNG olarak kaydedilir. |
| Oyun ve tam ekran | Oyun ya da video tam ekrandayken çubuk gizlenir; oyun modu arka plan yoklamalarını duraklatır. |
| Animasyonlar | Simgeler üzerine gelince büyür, tıklayınca zıplar; kapatılabilir. |
| Görünüm | Koyu/açık/sistem teması, vurgu rengi, saydamlık, Akrilik/Mica efekti, %70–200 ölçek. |
| Ekranlar | İsteğe bağlı olarak her ekranda ayrı çubuk; konum ve yapışma ekran başına tutulur. |
| Çalışma alanı | İsteğe bağlı (varsayılan kapalı): yapışık çubuğun kenarında şerit ayrılır, maksimize pencereler altına girmez. |
| Dil | Türkçe ve İngilizce; değişiklik yeniden başlatınca uygulanır. |
| Ayar taşıma | Ayarlar tek bir `.zip` paketine dışa aktarılır, başka bilgisayarda içe aktarılır. |
| Güncelleme | Günde bir denetim; `.exe` sürümünde indirir, SHA-256 doğrular ve kurar. |

## Ekran görüntüleri

Görüntüler programın kendisinden, örnek verilerle alındı. Windows'ta yazı tipi ve dosya ikonları biraz farklı görünür.

| | |
|---|---|
| ![Başlat menüsü](assets/screenshots/baslat-menusu.png) Başlat menüsü | ![Hızlı ayarlar](assets/screenshots/hizli-ayarlar.png) Hızlı ayarlar |
| ![Hava durumu ve takvim](assets/screenshots/takvim-ve-hava-durumu.png) Hava durumu ve takvim | ![Görünüm ve ayarlar](assets/screenshots/gorunum-paneli.png) Görünüm ve ayarlar |
| ![Açık tema](assets/screenshots/acik-tema.png) Açık tema | ![İngilizce arayüz](assets/screenshots/ingilizce-arayuz.png) İngilizce arayüz |
| ![Zamanlayıcı, hesap makinesi ve sistem göstergesi](assets/screenshots/araclar.png) Zamanlayıcı, hesap makinesi ve sistem göstergesi | |

## Tanıtım videosu

40 saniyelik tanıtım: çubuk, Başlat menüsü, hızlı ayarlar, hava durumu ve takvim, tema ve dil değişimi. İzlemek için görsele tıkla.

[![PixaDock tanıtım videosu](assets/video/tanitim-poster-tr.jpg)](assets/video/pixadock-tanitim-tr.mp4)

## Kurulum

PixaDock Windows 10 ve Windows 11'de çalışır.

1. `PixaDock-Setup.exe` dosyasını indir ve çift tıkla.
2. Windows SmartScreen "Windows bilgisayarınızı korudu" uyarısı gösterirse **Ek bilgi** → **Yine de çalıştır**'a tıkla. Program imzasız olduğu için bu uyarı normaldir.
3. Kurulum dilini seç, kurulum klasörünü onayla ve **Kur**'a tıkla.
4. İstersen "Windows açılınca başlat" ve "Masaüstü kısayolu" kutularını işaretle.
5. **Son**'a tıkla; PixaDock hemen açılır.

Çubuğu tutup sürükleyerek taşıyabilir, dişli simgesinden tema, dil ve diğer ayarları değiştirebilirsin. Eski bir sürüm (Taskbar Dock) kuruluysa kurulum onu otomatik olarak günceller; ayarların korunur.

**Kaldırma:** Ayarlar → Uygulamalar → PixaDock → Kaldır.

**Kaynak koddan çalıştırma (isteğe bağlı):** Python 3.10 veya üstü kurulu olmalı. Bu klasörde şunları çalıştır:

```
pip install PyQt6
python pixadock.py
```

**Kurulum dosyasını kendin oluşturmak için:** Python 3.10+ ve [Inno Setup 6](https://jrsoftware.org/isdl.php) kur, `build.bat` dosyasını çalıştır. `PixaDock-Setup.exe`, `installer_output` klasöründe oluşur.

Geliştirici notları (modül haritası, testler, çeviri, sürüm yayınlama): [DEVELOPMENT.md](DEVELOPMENT.md).
