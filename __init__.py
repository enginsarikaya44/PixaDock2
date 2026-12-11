"""Taşınabilir yüzen taskbar / dock  (Windows, PyQt6)

Kurulum:   pip install PyQt6
Çalıştır:  python pixadock.py

KULLANIM
- Çubuğun boş yerinden tutup sürükle -> çubuğu taşır. Ekranın üst/alt kenarına 24 px yaklaştırırsan
  kenara sıfır yapışır. Yapışıkken kenardan aşağı/yukarı 48 px çekersen tekrar serbest kalır.
- Sağ tık -> Yerleşim (serbest / üste / alta yapıştır), Otomatik gizle, Klasör ekle, kilitle, çıkış...
- Otomatik gizle: çubuk kenara yapışıkken fare çubuktan çıkınca kayarak gizlenir,
  fareyi ekranın o kenarına götürünce geri gelir.
- Çalışma alanını ayır: çubuk üste/alta yapışıkken Windows o şeridi ayırır, maksimize pencereler
  çubuğun altına girmez. Otomatik gizleme açıkken veya serbest modda alan ayrılmaz.
- Bir ikonu basılı tutup sola/sağa sürükle -> sırayı değiştirir.
- Başlat ikonuna tıkla -> Windows tarzı Başlat penceresi (arama, sabitlenmiş uygulamalar,
  tüm uygulamalar, güç menüsü). Uygulamaya sağ tık -> Sabitle / Sabitlemeyi kaldır.
- Pil durumu sağda görünür (pili olmayan masaüstü bilgisayarlarda otomatik gizlenir).

AI kullanım sayaçları için aynı klasöre usage.json koy:
{
  "Claude": [["5h", 62, "2 h 37 min"], ["7d", 90, "11/25/2026"]],
  "Gemini": [["5h", 20, "58 min"],     ["7d", 55, "Wed 2:28 AM"]]
}"""
from .version import __version__
