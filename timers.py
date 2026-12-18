"""Zamanlayıcı mantığı (Qt'siz): geri sayım, Pomodoro ve kronometre.

Saat dışarıdan verilebilir (testler için). Arayüz düzenli aralıklarla `tick()` çağırır; dönen olaylar
("done" = süre doldu, "phase" = Pomodoro aşaması değişti) ses ve bildirim için kullanılır.
"""
import time

MODES = ("countdown", "pomodoro", "stopwatch")
PRESETS = (1, 3, 5, 10, 15, 25, 45, 60)                 # dakika
MAX_MINUTES = 24 * 60
POMODORO_DEFAULT = {"work": 25, "short": 5, "long": 15, "rounds": 4}


def fmt_clock(seconds):
    """'4:05', '12:00', '1:02:03' — negatif değerler sıfır sayılır, kesirler yukarı yuvarlanır (geri sayım 0:00'da biter)."""
    s = max(0, int(-(-seconds // 1)))
    h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def fmt_stopwatch(seconds):
    """Kronometre: '0:07.4', '12:30.0', '1:02:03' (bir saatten sonra onda bir saniye gösterilmez)."""
    s = max(0.0, seconds)
    if s >= 3600: return fmt_clock(int(s))
    m, sec = divmod(s, 60)
    return f"{int(m)}:{int(sec):02d}.{int((sec * 10) % 10)}"


def short_badge(seconds):
    """Çubuk simgesindeki kısa rozet: '25' (dakika, yukarı yuvarlanır), son dakikada '45s'."""
    s = max(0, int(-(-seconds // 1)))
    if s < 60: return f"{s}s"
    return str(-(-s // 60))


def parse_minutes(text):
    """Kullanıcının yazdığı süre: '25', '1:30' (dk:sn), '1,5' / '1.5' (dakika). Geçersizse None; saniye döner."""
    t = (text or "").strip().replace(",", ".")
    if not t: return None
    try:
        if ":" in t:
            parts = t.split(":")
            if len(parts) != 2: return None
            m, s = int(parts[0] or 0), int(parts[1] or 0)
            if m < 0 or not 0 <= s < 60: return None
            total = m * 60 + s
        else:
            total = int(round(float(t) * 60))
    except ValueError:
        return None
    if total <= 0 or total > MAX_MINUTES * 60: return None
    return total


def normalize_pomodoro(d):
    out = dict(POMODORO_DEFAULT)
    if isinstance(d, dict):
        for k, (lo, hi) in (("work", (1, 180)), ("short", (1, 60)), ("long", (1, 120)), ("rounds", (1, 12))):
            try: out[k] = max(lo, min(hi, int(d.get(k, out[k]))))
            except (TypeError, ValueError): pass
    return out


class TimerModel:
    """Tek bir etkin zamanlayıcı: mod, toplam süre, kalan/geçen süre ve Pomodoro aşaması."""

    def __init__(self, clock=time.monotonic, pomodoro=None):
        self.clock = clock
        self.pomo = normalize_pomodoro(pomodoro)
        self.mode = "countdown"
        self.duration = 5 * 60                  # geri sayım / geçerli Pomodoro aşamasının süresi (sn)
        self.running = False
        self._start = None                      # çalışmaya başladığı an
        self._acc = 0.0                         # duraklatmalardan önce biriken süre
        self.phase = "work"                     # Pomodoro: work | short | long
        self.round = 1                          # Pomodoro: kaçıncı çalışma turu
        self.finished = False                   # geri sayım bitti, kullanıcı henüz kapatmadı

    # ---- durum ----
    def elapsed(self):
        return self._acc + ((self.clock() - self._start) if self.running and self._start is not None else 0.0)

    def remaining(self):
        return max(0.0, self.duration - self.elapsed())

    def progress(self):
        """0..1 arası tamamlanma (kronometrede None)."""
        if self.mode == "stopwatch" or self.duration <= 0: return None
        return min(1.0, self.elapsed() / self.duration)

    def active(self):
        """Çubukta gösterilecek bir şey var mı (çalışıyor ya da duraklatılmış)?"""
        return self.running or self._acc > 0 or self.finished

    def display(self):
        if self.mode == "stopwatch": return fmt_stopwatch(self.elapsed())
        return fmt_clock(self.remaining())

    # ---- denetim ----
    def set_mode(self, mode):
        if mode not in MODES or mode == self.mode: return
        self.reset(); self.mode = mode
        if mode == "pomodoro": self.phase, self.round, self.duration = "work", 1, self.pomo["work"] * 60

    def set_duration(self, seconds):
        """Geri sayım süresini ayarlar (çalışmıyorken)."""
        self.reset(); self.mode = "countdown"; self.duration = max(1, int(seconds))

    def set_pomodoro(self, d):
        self.pomo = normalize_pomodoro(d)
        if self.mode == "pomodoro" and not self.active(): self.duration = self.pomo[self.phase] * 60

    def start(self):
        if self.running: return
        if self.finished or (self.mode != "stopwatch" and self.remaining() <= 0): self.reset()
        self.finished = False; self.running = True; self._start = self.clock()

    def pause(self):
        if not self.running: return
        self._acc = self.elapsed(); self.running = False; self._start = None

    def toggle(self):
        (self.pause if self.running else self.start)()

    def reset(self):
        self.running = False; self._start = None; self._acc = 0.0; self.finished = False
        if self.mode == "pomodoro": self.duration = self.pomo[self.phase] * 60

    def reset_pomodoro(self):
        """Pomodoro'yu ilk çalışma turuna döndürür."""
        self.phase, self.round = "work", 1; self.reset()

    def skip_phase(self):
        """Pomodoro'da sıradaki aşamaya geçer (çalışıyorsa çalışmaya devam eder)."""
        if self.mode != "pomodoro": return
        was = self.running; self._advance_phase()
        if was: self.start()

    def _advance_phase(self):
        if self.phase == "work":
            self.phase = "long" if self.round >= self.pomo["rounds"] else "short"
        else:
            self.round = 1 if self.phase == "long" else self.round + 1
            self.phase = "work"
        self.running = False; self._start = None; self._acc = 0.0; self.finished = False
        self.duration = self.pomo[self.phase] * 60

    def tick(self):
        """Süre dolduysa durumu ilerletir. Dönen: None | 'done' (geri sayım bitti) | 'phase' (Pomodoro aşaması değişti)."""
        if not self.running or self.mode == "stopwatch": return None
        if self.remaining() > 0: return None
        if self.mode == "countdown":
            self._acc = float(self.duration); self.running = False; self._start = None; self.finished = True
            return "done"
        self._advance_phase(); self.start()          # Pomodoro: bir sonraki aşama kendiliğinden başlar
        return "phase"

    def dismiss(self):
        """'Süre doldu' durumunu kapatır; süre yeniden başlatılmaya hazır olur."""
        if self.finished: self.reset()
