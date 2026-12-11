"""Qt'siz .lnk (kısayol) dosyası çözümleyici: hedef ve ikon konumunu okur."""
import os
import struct


# ---- Kısayol (.lnk) ikonları: Windows .lnk için ok işaretli ikon döndürüyor; dosyayı çözüp ikonu hedeften alıyoruz ----
_ANSI = "mbcs" if os.name == "nt" else "latin-1"

def _cstr_a(data, start):
    end = data.find(b"\0", start)
    return data[start:end if end >= 0 else len(data)].decode(_ANSI, "replace")

def _cstr_w(data, start):
    i = start
    while i + 1 < len(data) and (data[i] or data[i + 1]): i += 2
    return data[start:i].decode("utf-16-le", "replace")

def parse_lnk(path):
    """Minimal .lnk (MS-SHLLINK) çözümleyici.
    Dönen: {'target', 'icon', 'index', 'args', 'cwd'} ya da None.
    target: kısayolun gerçek hedefi (LinkInfo, yoksa göreli yol, yoksa ortam değişkenli hedef bloğu);
    icon/index: kısayolda özel ikon konumu varsa; args/cwd: komut satırı argümanları ve çalışma klasörü."""
    try:
        with open(path, "rb") as f: data = f.read()
        if len(data) < 76 or struct.unpack_from("<I", data, 0)[0] != 0x4C: return None
        flags = struct.unpack_from("<I", data, 20)[0]
        icon_index = struct.unpack_from("<i", data, 56)[0]
        pos = 76
        if flags & 0x01:                                   # HasLinkTargetIDList
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        target = None
        if flags & 0x02:                                   # HasLinkInfo
            li = pos
            li_size, li_hdr, li_flags, _vol, base_off, _net, suf_off = struct.unpack_from("<IIIIIII", data, li)
            if li_flags & 0x01 and base_off:
                base = _cstr_a(data, li + base_off); suffix = _cstr_a(data, li + suf_off) if suf_off else ""
                if li_hdr >= 0x24:
                    ub, us = struct.unpack_from("<II", data, li + 28)
                    if ub: base = _cstr_w(data, li + ub)
                    if us: suffix = _cstr_w(data, li + us)
                target = base + suffix
            pos = li + li_size
        uni = bool(flags & 0x80)
        def read_str(p):
            n = struct.unpack_from("<H", data, p)[0]; p += 2
            if uni: return data[p:p + 2 * n].decode("utf-16-le", "replace"), p + 2 * n
            return data[p:p + n].decode(_ANSI, "replace"), p + n
        strings = {}
        for bit, key in ((0x04, "name"), (0x08, "rel"), (0x10, "work"), (0x20, "args"), (0x40, "icon")):
            if flags & bit:
                strings[key], pos = read_str(pos)
        # ExtraData blokları: EnvironmentVariableDataBlock (0xA0000001) hedefi, LinkInfo olmayan kısayollarda burada olur
        env_target = None
        while pos + 8 <= len(data):
            size = struct.unpack_from("<I", data, pos)[0]
            if size < 8: break
            if struct.unpack_from("<I", data, pos + 4)[0] == 0xA0000001 and size >= 0x314:
                env_target = (_cstr_w(data[pos + 268:pos + 788], 0) or _cstr_a(data[pos + 8:pos + 268], 0)) or None
            pos += size
        if not target and strings.get("rel"):
            cand = os.path.normpath(os.path.join(os.path.dirname(path), strings["rel"].replace("\\", os.sep)))
            if os.path.exists(cand): target = cand
        if not target and env_target: target = env_target
        if target and "%" in target: target = os.path.expandvars(target)
        icon = os.path.expandvars(strings["icon"]) if strings.get("icon") else None
        cwd = os.path.expandvars(strings["work"]) if strings.get("work") else ""
        return {"target": target, "icon": icon, "index": icon_index, "args": strings.get("args", ""), "cwd": cwd}
    except Exception:
        return None
