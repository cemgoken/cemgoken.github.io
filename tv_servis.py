import asyncio, json, os, sys, ssl, socket, time, threading, urllib.request, urllib.error
import websockets
D = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(D, "tv_config.json")))
KEYF = os.path.join(D, "tv_key.json"); STF = os.path.join(D, "tv_state.json"); LOG = os.path.join(D, "tv_servis.log")
HOST = CFG["host"]; NTFY = "https://ntfy.185-87-253-64.sslip.io/"
PERMS = ["LAUNCH","LAUNCH_WEBAPP","APP_TO_APP","CLOSE","TEST_OPEN","TEST_PROTECTED","CONTROL_AUDIO","CONTROL_DISPLAY","CONTROL_INPUT_MEDIA_PLAYBACK","CONTROL_INPUT_TV","CONTROL_POWER","CONTROL_TV_SCREEN","READ_APP_STATUS","READ_CURRENT_CHANNEL","READ_INPUT_DEVICE_LIST","READ_NETWORK_STATE","READ_RUNNING_APPS","WRITE_NOTIFICATION_TOAST","READ_POWER_STATE","READ_SETTINGS","READ_INSTALLED_APPS","CONTROL_TV_STANDBY","CONTROL_TV_POWER","CONTROL_INPUT_TEXT","CONTROL_MOUSE_AND_KEYBOARD","CONTROL_INPUT_JOYSTICK"]
FP = [False]
APPS = {"youtube":"youtube.leanback.v4","netflix":"netflix","prime":"amazon","disney":"com.disney.disneyplus-prod","hbo":"com.wbd.stream","tod":"tr.tv.tod.smarttv","tvplus":"com.tvplus.app","spotify":"spotify-beehive","tarayici":"com.webos.app.browser","appletv":"com.apple.appletv","iptv":"com.iptvsmarters.pro.original","oyun":"com.twin.app.gamingportal","ana":"com.webos.app.home","canli":"com.webos.app.livetv"}
ID2AD = {v:k for k,v in APPS.items()}

def log(*a):
    s = time.strftime("%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    try:
        with open(LOG, "a") as f: f.write(s + "\n")
    except Exception: pass
    print(s, flush=True)

def lstate():
    try: return json.load(open(STF))
    except Exception: return {"kilit": False, "engel": ["youtube","tarayici"]}
def sstate(s): json.dump(s, open(STF, "w"))

def post(topic, obj):
    try:
        req = urllib.request.Request(NTFY + topic, data=json.dumps(obj, ensure_ascii=False).encode(), headers={"Title": "tv-durum"})
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e: log("post hata", e)

def foto(u):
    cx = ssl.create_default_context(); cx.check_hostname = False; cx.verify_mode = ssl.CERT_NONE
    b = urllib.request.urlopen(u, timeout=15, context=cx).read()
    req = urllib.request.Request(NTFY + CFG["durum"], data=b, method="PUT", headers={"Filename": "tv.jpg", "Title": "tv-goruntu"})
    urllib.request.urlopen(req, timeout=30).read()

def guncelle():
    try:
        b = urllib.request.urlopen("https://cemgoken.github.io/tv_servis.py?t=%d" % time.time(), timeout=20).read()
        compile(b, "tv_servis.py", "exec")
        open(os.path.join(D, "tv_servis.py.yeni"), "wb").write(b)
        os.replace(os.path.join(D, "tv_servis.py.yeni"), os.path.join(D, "tv_servis.py"))
        return True
    except Exception as e:
        log("guncelle hata", e); return False

def wol():
    mac = bytes.fromhex(CFG["mac"].replace(":", "").replace("-", ""))
    pk = b"\xff"*6 + mac*16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    ben = yerel_ip(); ag = ben.rsplit(".", 1)[0] if ben else HOST.rsplit(".", 1)[0]
    for ip in ("255.255.255.255", ag + ".255"):
        for port in (9, 7):
            try: s.sendto(pk, (ip, port))
            except Exception as e: log("wol hata", ip, port, e)
    s.close()

class Kapali(Exception): pass

async def port_acik(ip, port, sure=2.0):
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(ip, port), sure)
        w.close(); return True
    except Exception: return False

BULT = [0.0]
async def tv_bul():
    # TV'nin adresi degismis olabilir: agda 3000+3001 acik cihazi bul, kaydet
    global HOST
    ben = yerel_ip()
    if not ben: return False
    ag = ben.rsplit(".", 1)[0]; sem = asyncio.Semaphore(50)
    async def bak(ip):
        async with sem:
            return ip if await port_acik(ip, 3001, 1.5) and await port_acik(ip, 3000, 1.5) else None
    l = [x for x in await asyncio.gather(*[bak("%s.%d" % (ag, n)) for n in range(2, 255) if "%s.%d" % (ag, n) != ben]) if x]
    if len(l) == 1 and l[0] != HOST:
        log("TV yeni adreste", HOST, "->", l[0]); HOST = l[0]; CFG["host"] = HOST
        try:
            y = os.path.join(D, "tv_config.json.yeni"); json.dump(CFG, open(y, "w")); os.replace(y, os.path.join(D, "tv_config.json"))
        except Exception as e: log("ayar yazilamadi", e)
        S.ws = None; DIAL[0] = None; PTR[0] = None
    return bool(l)

async def tv_ara():
    while True:
        await asyncio.sleep(5)
        try:
            if S.ws is None and time.time() > BULT[0] and not await port_acik(HOST, 3001):
                BULT[0] = time.time() + 60; await tv_bul()
        except Exception as e: log("tv ara", str(e)[:60])

ACT = [None]
async def ac_dene():
    for i in range(12):
        await asyncio.get_event_loop().run_in_executor(None, wol)
        await asyncio.sleep(4)
        if await port_acik(HOST, 3001) or (i % 3 == 2 and await tv_bul()):
            log("ac: TV agda", (i + 1) * 4, "sn"); await asyncio.sleep(2); await durum({"son": "ac"}); return
    log("ac: TV 50 sn icinde agda gorunmedi (TV Wi-Fi'a bagli mi?)")
    await durum({"hata": "TV agda gorunmuyor"})

TITLES = {}
class Svc:
    ws = None; n = 0; lock = None
    async def connect(self):
        if not await port_acik(HOST, 3001): raise Kapali("TV kapali ya da agda yok")
        sc = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); sc.check_hostname = False; sc.verify_mode = ssl.CERT_NONE
        ws = await websockets.connect(f"wss://{HOST}:3001", ssl=sc, open_timeout=6, ping_interval=None)
        reg = {"forcePairing": FP[0], "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.1", "permissions": PERMS}}
        try: reg["client-key"] = json.load(open(KEYF))["key"]
        except Exception: pass
        await ws.send(json.dumps({"type": "register", "id": "reg", "payload": reg}))
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), 30))
            if m.get("type") == "registered":
                nk = m["payload"].get("client-key")
                if nk: json.dump({"key": nk}, open(KEYF, "w"))
                break
            if m.get("type") == "error": await ws.close(); raise RuntimeError(m.get("error"))
        self.ws = ws; self.n = 0
    async def call(self, uri, payload=None, timeout=8, tekrar=True):
        if self.lock is None: self.lock = asyncio.Lock()
        async with self.lock:
            for deneme in (0, 1):
                try:
                    if self.ws is None: await self.connect()
                    self.n += 1; i = f"r{self.n}"
                    await self.ws.send(json.dumps({"type": "request", "id": i, "uri": uri, "payload": payload or {}}))
                    while True:
                        m = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
                        if m.get("id") == i: return m.get("payload", m)
                except Exception as e:
                    try: await self.ws.close()
                    except Exception: pass
                    self.ws = None
                    if deneme or not tekrar or isinstance(e, Kapali): raise
    async def info(self):
        try:
            v = await self.call("ssap://audio/getVolume")
            f = await self.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            vol = v.get("volumeStatus", v)
            app = f.get("appId", "")
            if app and app not in TITLES and not TITLES.get("_ok"):
                try:
                    lp = await self.call("ssap://com.webos.applicationManager/listLaunchPoints")
                    for x in lp.get("launchPoints", []): TITLES[x.get("id")] = x.get("title")
                    TITLES["_ok"] = 1
                except Exception: pass
            ad = TITLES.get(app) or ID2AD.get(app) or app
            if app == "com.webos.app.home": ad = "Ana ekran"
            return {"acik": True, "ses": vol.get("volume", v.get("volume")), "sessiz": vol.get("muteStatus", v.get("muted")), "uyg": app, "uygAd": ad}
        except Exception:
            self.ws = None
            return {"acik": False}

S = Svc()

def parse(t):
    t = t.strip()
    try:
        o = json.loads(t)
        if isinstance(o, dict): return o
    except Exception: pass
    p = t.split(None, 1); c = p[0].lower() if p else ""; a = p[1] if len(p) > 1 else ""
    return {"c": c, "m": a, "a": a}

SON = [None]
async def durum(extra=None):
    d = await S.info(); SON[0] = (d.get("acik"), d.get("ses"), d.get("sessiz"), d.get("uyg")); d["t"] = int(time.time()); d["kilit"] = lstate()["kilit"]; d["engel"] = lstate()["engel"]
    ip = yerel_ip()
    if ip: YEREL[0] = "http://%s:8765/%s" % (ip, YTOK)
    d["yerel"] = YEREL[0]
    if extra: d.update(extra)
    await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], d)

CEVAP = [0]
def cevap_var(t0):
    try:
        r = urllib.request.urlopen(NTFY + CFG["komut"][:-1] + "c/json?poll=1&since=%d" % t0, timeout=5).read()
        return bool(r.strip())
    except Exception: return False

async def cevap_bekle(t0):
    for _ in range(20):
        await asyncio.sleep(0.3)
        if await asyncio.get_event_loop().run_in_executor(None, cevap_var, t0): return

async def uyari_izle(prev):
    t0 = int(time.time())
    son = time.time() + 600
    while time.time() < son:
        await asyncio.sleep(2)
        try:
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            if f.get("appId") == "com.webos.app.browser":
                await cevap_bekle(t0)
                try: await S.call("ssap://system.launcher/close", {"id": "com.webos.app.browser"})
                except Exception: pass
                CEVAP[0] = 0
                if prev and prev != "com.webos.app.browser":
                    try: await S.call("ssap://system.launcher/launch", {"id": prev})
                    except Exception: pass
                return
        except Exception: pass
    CEVAP[0] = 0

async def resim_don(prev, s):
    await asyncio.sleep(max(5, min(s, 60)))
    try: await S.call("ssap://system.launcher/close", {"id": "com.webos.app.browser"})
    except Exception: pass
    IZIN["id"] = None
    if prev and prev != "com.webos.app.browser":
        try: await S.call("ssap://system.launcher/launch", {"id": prev})
        except Exception: pass

# ---- TV+ kumandasi: ekrani gorerek ilerler, korlemesine tus basmaz ----
TVP = "com.tvplus.app"; TVP_PROFIL = 2   # "Kim izliyor?" ekraninda kacinci profil
TVPB = {"arama": 90, "ana": 130, "canli": 170, "film": 210, "dizi": 250, "cocuk": 290, "spor": 330, "belgesel": 370, "hbo": 410, "apple": 450}
TVPT = ["abc\u00e7def", "g\u011fh\u0131ijk", "lmno\u00f6pq", "rs\u015ftu\u00fcv", "wxyz123", "4567890"]
TVPL = [None]; TVPS = [None]; TVPG = set()
class TvpHata(Exception): pass

def jpg_kucuk(b):
    # JPEG'in yalniz ortalama renklerini cozer: her 8x8 (ya da 16x16) kare icin bir renk. PIL gerekmez.
    i = 2; qt = {}; ht = {}; ri = 0; n = len(b)
    while i < n:
        if b[i] != 0xFF: i += 1; continue
        m = b[i + 1]
        if m == 0xFF: i += 1; continue
        if m in (0x01, 0xD8) or 0xD0 <= m <= 0xD7: i += 2; continue
        L = b[i + 2] << 8 | b[i + 3]; s = b[i + 4:i + 2 + L]; i += 2 + L
        if m == 0xDB:
            k = 0
            while k < len(s):
                if s[k] >> 4: qt[s[k] & 15] = s[k + 1] << 8 | s[k + 2]; k += 129
                else: qt[s[k] & 15] = s[k + 1]; k += 65
        elif m == 0xC4:
            k = 0
            while k < len(s):
                tc = s[k]; cn = s[k + 1:k + 17]; k += 17; t = [(16, 0)] * 65536; code = 0
                for ln in range(1, 17):
                    for _ in range(cn[ln - 1]):
                        a = code << (16 - ln); w = 1 << (16 - ln)
                        t[a:a + w] = [(ln, s[k])] * w; k += 1; code += 1
                    code <<= 1
                ht[tc] = t
        elif m in (0xC0, 0xC1):
            H = s[1] << 8 | s[2]; W = s[3] << 8 | s[4]; cp = [[s[6 + 3 * j], s[7 + 3 * j] >> 4, s[7 + 3 * j] & 15, s[8 + 3 * j]] for j in range(s[5])]
        elif m == 0xC2: raise ValueError("progressive")
        elif m == 0xDD: ri = s[0] << 8 | s[1]
        elif m == 0xDA:
            td = {s[1 + 2 * j]: s[2 + 2 * j] for j in range(s[0])}; break
    hm = max(x[1] for x in cp); vm = max(x[2] for x in cp)
    mw = -(-W // (8 * hm)); mh = -(-H // (8 * vm))
    seg = []; a = i; k = i
    while True:
        k = b.find(b"\xff", k)
        if k < 0 or k + 1 >= n: seg.append(b[a:]); break
        if b[k + 1] == 0: k += 2; continue
        seg.append(b[a:k])
        if 0xD0 <= b[k + 1] <= 0xD7: a = k = k + 2; continue
        break
    pl = [[[0] * (mw * x[1]) for _ in range(mh * x[2])] for x in cp]
    ayar = [(j, x[1], x[2], ht[td[x[0]] >> 4], ht[16 | td[x[0]] & 15], qt[x[3]], pl[j]) for j, x in enumerate(cp)]
    mc = 0; tot = mw * mh
    for sg in seg:
        d = sg.replace(b"\xff\x00", b"\xff") + b"\0" * 8; p = 0; pr = [0] * len(cp); son = min(tot, mc + (ri or tot)); fb = int.from_bytes
        while mc < son:
            my, mx = divmod(mc, mw)
            for j, h, v, dc, ac, q, P in ayar:
                for vy in range(v):
                    for vx in range(h):
                        o = p >> 3; w = fb(d[o:o + 5], "big") << (p & 7) & 0xFFFFFFFFFF
                        ln, t = dc[w >> 24]; p += ln
                        if t:
                            x = (w << ln & 0xFFFFFFFFFF) >> (40 - t); p += t
                            if x < 1 << (t - 1): x -= (1 << t) - 1
                            pr[j] += x
                        P[my * v + vy][mx * h + vx] = pr[j] * q / 8 + 128
                        k = 1
                        while k < 64:
                            o = p >> 3; ln, r = ac[(fb(d[o:o + 3], "big") >> (8 - (p & 7))) & 0xFFFF]; p += ln + (r & 15)
                            if r == 0: break
                            k += (r >> 4) + 1
            mc += 1
    Y, B, R = pl; sx = cp[1][1] / hm; sy = cp[1][2] / vm; bw = mw * cp[0][1]; bh = mh * cp[0][2]
    def renk(x, y):  # x,y: 0-1 oran
        cx = min(bw - 1, int(x * W / 8 * cp[0][1] / hm)); cy = min(bh - 1, int(y * H / 8 * cp[0][2] / vm))
        ux = int(cx * cp[1][1] / cp[0][1]); uy = int(cy * cp[1][2] / cp[0][2])
        yy = Y[cy][cx]; cb = B[uy][ux] - 128; cr = R[uy][ux] - 128
        return (yy + 1.402 * cr, yy - .344 * cb - .714 * cr, yy + 1.772 * cb)
    return renk

def tvp_sari(c): return c[0] > 150 and c[1] > 120 and c[2] < 90 and c[0] - c[2] > 90

async def tvp_foto():
    r = await S.call("ssap://tv/executeOneShot", {"path": "/tmp/k.jpg", "method": "DISPLAY", "format": "JPG", "width": 960, "height": 540})
    def al():
        cx = ssl.create_default_context(); cx.check_hostname = False; cx.verify_mode = ssl.CERT_NONE
        return jpg_kucuk(urllib.request.urlopen(r["imageUri"], timeout=10, context=cx).read())
    return await asyncio.get_event_loop().run_in_executor(None, al)

def tvp_coz(r):
    p = lambda x, y: r(x / 960, y / 540); s = {"kisi": False, "menu": False, "sayfa": None, "harf": None, "devam": False, "canli": 0, "cikis": False, "oyn": False}
    s["kisi"] = all(sum(tvp_sari(p(x + d, y)) for d in (-8, 0, 8) for y in (372, 380, 388)) >= 4 for x in (248, 364, 480))
    s["cikis"] = tvp_sari(p(372, 357)) and tvp_sari(p(464, 357)) and sum(p(700, 357)) < 90
    ys = [y for y in range(12, 530, 8) if (lambda c: c[0] - c[2] > 60)(p(3, y))]
    if ys and len(ys) == (ys[-1] - ys[0]) // 8 + 1 and len(ys) <= 10:
        o = (ys[0] + ys[-1]) / 2; ad = min(TVPB, key=lambda k: abs(TVPB[k] - o))
        if abs(TVPB[ad] - o) <= 16:
            s["sayfa"] = ad; y = TVPB[ad]; s["menu"] = sum((lambda c: c[0] - c[2] > 22)(p(x, y + d)) for x in (22, 28, 52, 60) for d in (-4, 4)) >= 4
    if s["sayfa"] == "arama" and not s["menu"]:
        for i, y in enumerate((86, 121, 157, 194, 230, 265)):
            for j, x in enumerate((93, 126, 157, 189, 221, 253, 285)):
                if tvp_sari(p(x - 7, y - 8)): s["harf"] = (i, j)
        for j, x in enumerate((95, 185, 250)):
            if tvp_sari(p(x, 302)): s["harf"] = (6, j)
    if not s["sayfa"] and not s["kisi"] and not s["cikis"]:
        s["devam"] = tvp_sari(p(44, 344)) and tvp_sari(p(180, 344))
        s["canli"] = 1 if tvp_sari(p(724, 328)) and tvp_sari(p(804, 328)) else 2 if tvp_sari(p(832, 328)) and tvp_sari(p(921, 328)) else 0
        l = [sum(p(x, y)) / 3 for x in range(36, 580, 16) for y in (490, 506, 522)]; s["oyn"] = sum(l) / len(l) < 24   # film sayfasinda altta afisler var, oynaticida bos
    return s

async def tvp_bak(): return tvp_coz(await tvp_foto())

async def tvp_tus(ad, bekle=0.35, n=1):
    for _ in range(n): await ptr("type:button\nname:" + ad + "\n\n"); await asyncio.sleep(bekle)

async def tvp_onde(): return (await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")).get("appId") == TVP

async def tvp_yayin():
    # acik yayin: "playing" / "paused" / None. Ilk oynatici ana sayfa tanitimi oldugu icin sayilmaz
    l = [x for x in ((await S.call("ssap://com.webos.media/getForegroundAppInfo")).get("foregroundAppInfo") or []) if x.get("appId") == TVP]
    if len(l) < 2: return None
    d = [x.get("playState") for x in l]
    return "playing" if "playing" in d else "paused" if "paused" in d else "loaded"

async def tvp_ac():
    if not await tvp_onde():
        try: await S.call("ssap://com.webos.service.tvpower/power/turnOnScreen", None, 3, False)
        except Exception: pass
        IZIN.update({"id": TVP, "seen": False, "t": time.time()})
        await S.call("ssap://system.launcher/launch", {"id": TVP})
        for i in range(24):
            await asyncio.sleep(0.5)
            if await tvp_onde(): break
            if i == 9:   # arka planda takili kalmis: kapat, bekle, yeniden ac
                try: await S.call("ssap://system.launcher/close", {"id": TVP})
                except Exception: pass
                await asyncio.sleep(4); await S.call("ssap://system.launcher/launch", {"id": TVP})
        else: raise TvpHata("TV+ a\u00e7\u0131lmad\u0131")
    t = time.time()
    while time.time() - t < 30:
        if not await tvp_onde(): raise TvpHata("TV+ kapand\u0131")
        s = await tvp_bak()
        if s["kisi"]:
            await asyncio.sleep(0.6); await tvp_tus("LEFT", 0.3, 5); await tvp_tus("RIGHT", 0.4, TVP_PROFIL - 1); await tvp_tus("ENTER", 2.5); continue
        if s["cikis"]: await tvp_tus("ENTER", 1); continue
        if s["sayfa"] or s["devam"] or await tvp_yayin(): return s
        await asyncio.sleep(0.6)
    raise TvpHata("TV+ ekran\u0131 tan\u0131nmad\u0131, bir kez Geri'ye bas")

async def tvp_git(ad):
    await tvp_ac(); l = list(TVPB)
    for tur in range(2):
        for _ in range(8):
            s = await tvp_bak()
            if s["menu"]: break
            if not await tvp_onde(): raise TvpHata("TV+ kapand\u0131")
            await tvp_tus("ENTER" if s["cikis"] else "BACK", 1.2)
        else: raise TvpHata("Men\u00fc a\u00e7\u0131lmad\u0131")
        for _ in range(8):
            if not s["menu"] or s["sayfa"] == ad: break
            n = l.index(ad) - l.index(s["sayfa"]); await tvp_tus("DOWN" if n > 0 else "UP", 0.3, abs(n)); await asyncio.sleep(0.4); s = await tvp_bak()
        if not s["menu"] or s["sayfa"] != ad: continue
        await tvp_tus("ENTER", 1.2)
        for _ in range(10):
            s = await tvp_bak()
            if s["sayfa"] == ad and not s["menu"]: return s
            await asyncio.sleep(0.4)
    raise TvpHata("B\u00f6l\u00fcm a\u00e7\u0131lmad\u0131")

async def tvp_oynuyor():
    # yayin acik mi; film sayfasindaki fragman yayin sayilmaz
    d = await tvp_yayin()
    return d if d and (await tvp_bak())["oyn"] else None

async def tvp_harf(hedef, h=None):
    # secili harfi gorerek hedefe gider; kacan tusu telafi eder
    yukari = False
    for i in range(12):
        if i or h is None: h = (await tvp_bak())["harf"]   # ilk adimda onceki harfin yeri biliniyor
        if h == hedef: return
        if h is None:
            # bosluktan yukari cikinca imlec arama kutusuna kacar; orada OK "a" harfine goturur
            if yukari: yukari = False; await tvp_tus("ENTER", 0.4)
            else: await asyncio.sleep(0.4)
            continue
        yukari = h[0] == 6
        if h[0] == 6 and hedef[0] == 6: await tvp_tus("RIGHT" if hedef[1] > h[1] else "LEFT", 0.2, abs(hedef[1] - h[1])); continue
        if h[0] == 6: await tvp_tus("UP", 0.3); continue
        if hedef[0] == 6:
            k = (0, 3, 5)[hedef[1]]
            if h[1] != k: await tvp_tus("RIGHT" if k > h[1] else "LEFT", 0.2, abs(k - h[1])); continue
            await tvp_tus("DOWN", 0.2, 6 - h[0]); continue
        await tvp_tus("DOWN" if hedef[0] > h[0] else "UP", 0.22, abs(hedef[0] - h[0]))
        await tvp_tus("RIGHT" if hedef[1] > h[1] else "LEFT", 0.22, abs(hedef[1] - h[1]))
    raise TvpHata("Harf se\u00e7ilemedi")

async def tvp_ara(t):
    t = "".join(ch if ch == " " or any(ch in s for s in TVPT) else {"\u00e2": "a", "\u00ee": "i", "\u00fb": "u"}.get(ch, " ") for ch in t.replace("I", "\u0131").replace("\u0130", "i").lower())
    t = " ".join(t.split())[:40]
    if not t: await tvp_git("arama"); return
    s = await tvp_git("arama")
    for i in range(12):
        if s["harf"]: break
        if i == 1: await tvp_tus("BACK", 0.8); s = await tvp_bak()   # ilk kullanim ipucu varsa kapanir
        if s["menu"]: await tvp_tus("RIGHT", 0.6)
        await tvp_tus("UP", 0.2, 2); await tvp_tus("ENTER", 0.5); s = await tvp_bak()
    await tvp_harf((6, 1)); await tvp_tus("ENTER", 0.6); son = None
    for ch in t:
        y = (6, 0) if ch == " " else next((i, r.index(ch)) for i, r in enumerate(TVPT) if ch in r)
        await tvp_harf(y, son); await tvp_tus("ENTER", 0.4); son = y
    await asyncio.sleep(1.5)
    for _ in range(9):   # sonuclara gec: telefondaki OK ilk sonucu acar
        if not (await tvp_bak())["harf"]: break
        await tvp_tus("RIGHT", 0.35)

async def tvp_kimlik(): return {x.get("mediaId") for x in ((await S.call("ssap://com.webos.media/getForegroundAppInfo")).get("foregroundAppInfo") or [])}

async def tvp_oynatici(zorla=False):
    await tvp_ac()
    if not zorla and await tvp_oynuyor():
        if (await tvp_bak())["devam"]: await tvp_tus("ENTER", 1.5)
        return
    await tvp_git("canli"); await asyncio.sleep(1.2); await tvp_tus("ENTER", 1)
    for _ in range(16):
        if await tvp_yayin() == "playing": await asyncio.sleep(1); return
        await asyncio.sleep(0.5)
    raise TvpHata("Yay\u0131n a\u00e7\u0131lmad\u0131")

async def tvp_onayla():
    await asyncio.sleep(1.3); TVPS[0] = None
    try: await tvp_tus("PLAY", 0)
    except Exception as e: log("tvp onayla", str(e)[:60])

async def tvp_is(a, m):
    if a in ("geri", "ileri"):
        if not await tvp_onde() or not (await tvp_oynuyor() if TVPS[0] is None else True): raise TvpHata("\u00d6nce bir kanal ya da film a\u00e7")
        if TVPS[0]: TVPS[0].cancel()
        await tvp_tus("REWIND" if a == "geri" else "FASTFORWARD", 0.22, max(1, min(30, int(m or 1))))
        TVPS[0] = asyncio.create_task(tvp_onayla()); return
    if a == "oynat":
        d = await tvp_oynuyor() if await tvp_onde() else None
        if not d: raise TvpHata("\u00d6nce bir kanal ya da film a\u00e7")
        if d == "playing": await tvp_tus("PAUSE", 0.3); return
        if (await tvp_bak())["devam"]: await tvp_tus("ENTER", 0.5); return
        await tvp_tus("PLAY", 1)
        if await tvp_yayin() == "paused": await tvp_tus("ENTER", 0.3)
        return
    if a == "ac": await tvp_ac()
    elif a == "bol":
        if m not in TVPB: raise TvpHata("B\u00f6l\u00fcm yok")
        await tvp_git(m)
    elif a == "ara": await tvp_ara(m)
    elif a == "kanal":
        if m not in ("+", "-") and not m.isdigit(): raise TvpHata("Kanal yok")
        for zorla in (False, True):
            await tvp_oynatici(zorla); eski = await tvp_kimlik()
            if m in ("+", "-"): await tvp_tus("CHANNELUP" if m == "+" else "CHANNELDOWN", 0.3)
            else:
                for r in m[:4]: await tvp_tus(r, 0.4)
            for _ in range(12):
                await asyncio.sleep(0.4)
                if await tvp_kimlik() - eski: return
            # yayin degismedi: film aciktir, Canli TV'ye gecip bir kez daha dene
    elif a == "canliya":
        if not await tvp_onde() or not (await tvp_oynuyor() if TVPS[0] is None else True): raise TvpHata("\u00d6nce bir kanal a\u00e7")
        if (await tvp_bak())["devam"]: await tvp_tus("ENTER", 1.5)
        await tvp_tus("UP", 1.2); s = await tvp_bak()
        if s["canli"] == 1: await tvp_tus("RIGHT", 0.7); s = await tvp_bak()
        if s["canli"] == 2: await tvp_tus("ENTER", 0.5)
        else: await tvp_tus("BACK", 0.3); raise TvpHata("Zaten canl\u0131")
    else: raise TvpHata("Bilinmeyen TV+ komutu")

async def tvp(o):
    if TVPL[0] is None: TVPL[0] = asyncio.Lock()
    a = str(o.get("a", "")); m = str(o.get("m", "")).strip()
    async with TVPL[0]:
        t = time.time()
        try: await tvp_is(a, m); log("tvp", a, m, "%.1f sn" % (time.time() - t)); ek = {"tvp": a, "tvpt": int(time.time())}
        except TvpHata as e: log("tvp olmadi", a, m, e); ek = {"tvphata": str(e), "tvpt": int(time.time())}
        except Exception as e: log("tvp hata", a, m, type(e).__name__, str(e)[:80]); ek = {"tvphata": "TV cevap vermedi", "tvpt": int(time.time())}
    if a not in ("geri", "ileri"): await durum(ek)
    elif "tvphata" in ek: await durum(ek)

async def handle(o):
    c = o.get("c", ""); log("komut", o)
    try:
        if c in ("uygulama", "web", "ytac", "kanal", "tus", "tiklaxy", "tikla", "uyari", "ana"):
            try: await S.call("ssap://com.webos.service.tvpower/power/turnOnScreen", None, 3, False)
            except Exception: pass
        if c == "mesaj": await S.call("ssap://system.notifications/createToast", {"message": str(o.get("m", ""))[:200]})
        elif c == "ses":
            a = str(o.get("a", o.get("m", "0")))
            if a[:1] in "+-":
                i = await S.info(); n = max(0, min(100, int(i.get("ses") or 0) + int(a)))
            else: n = max(0, min(100, int(a)))
            await S.call("ssap://audio/setVolume", {"volume": n})
        elif c == "sessiz": await S.call("ssap://audio/setMute", {"mute": str(o.get("a", "ac")) != "kapa"})
        elif c == "kapat": await S.call("ssap://system/turnOff")
        elif c == "ac":
            if ACT[0] is None or ACT[0].done(): ACT[0] = asyncio.create_task(ac_dene())
        elif c == "uyari":
            bl = [str(x)[:20] for x in (o.get("b") or []) if str(x).strip()][:2]
            if not bl: await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": [{"label": "Tamam"}]})
            elif len(bl) == 1: await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": [{"label": bl[0]}]})
            else:
                prev = (await S.info()).get("uyg")
                bt = []
                for lbl in bl:
                    u = NTFY + CFG["komut"][:-1] + "c/publish?title=TV+cevabi&message=" + urllib.parse.quote(lbl)
                    bt.append({"label": lbl, "onClick": "luna://com.webos.applicationManager/open", "params": {"target": u}})
                CEVAP[0] = time.time() + 600
                await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": bt})
                asyncio.create_task(uyari_izle(prev))
        elif c == "goruntu":
            r = await S.call("ssap://tv/executeOneShot")
            u = r.get("imageUri")
            if not u: raise RuntimeError("goruntu yok")
            await asyncio.get_event_loop().run_in_executor(None, foto, u)
        elif c == "guncelle":
            ok = await asyncio.get_event_loop().run_in_executor(None, guncelle)
            await durum({"son": "guncelle", "guncelle": ok}); 
            if ok: log("yeniden basliyor"); os.execv(sys.executable, [sys.executable, os.path.join(D, "tv_servis.py")])
            return
        elif c == "kanal":
            a = str(o.get("a", o.get("m", ""))).strip()
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            if f.get("appId") != "com.webos.app.livetv":
                await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.livetv"}); await asyncio.sleep(3)
            if a in ("+", "yukari", "up"): await S.call("ssap://tv/channelUp")
            elif a in ("-", "asagi", "down"): await S.call("ssap://tv/channelDown")
            elif a.isdigit(): await S.call("ssap://tv/openChannel", {"channelNumber": a})
            else: raise RuntimeError("kanal ne?")
            await asyncio.sleep(1)
        elif c == "ekrankapat": await S.call("ssap://com.webos.service.tvpower/power/turnOffScreen")
        elif c == "ekranac": await S.call("ssap://com.webos.service.tvpower/power/turnOnScreen")
        elif c == "ana": await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
        elif c in ("uygulama", "uyg"):
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            hid = APPS.get(ad, ad)
            IZIN.update({"id": hid, "seen": False, "t": time.time()})
            await S.call("ssap://system.launcher/launch", {"id": hid})
        elif c == "uygkapat":
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            hid = APPS.get(ad, ad)
            if hid != "com.webos.app.home":
                try: await S.call("ssap://system.launcher/close", {"id": hid})
                except Exception: pass
            await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
        elif c == "kilit":
            st = lstate(); a = str(o.get("a", o.get("m", ""))).strip().lower()
            if a == "ac": st["kilit"] = True
            elif a in ("kapa", "kapat"): st["kilit"] = False
            elif a.startswith("uyg") or o.get("engel"):
                l = o.get("engel") or a.split()[1:]
                st["engel"] = [x for x in l if x in APPS]
            sstate(st)
        elif c == "yaz":
            await ime("ssap://com.webos.service.ime/insertText", {"text": str(o.get("m", o.get("a", ""))), "replace": 0})
        elif c == "sil":
            await ime("ssap://com.webos.service.ime/deleteCharacters", {"count": int(o.get("a", o.get("m", 1)) or 1)})
        elif c == "hdmi":
            await ptr("type:button\nname:INPUT_HUB\n\n")
        elif c == "giris":
            hd = {"tv": "com.webos.app.livetv", "ps5": "com.webos.app.hdmi4"}.get(str(o.get("a", o.get("m", ""))).lower())
            if hd:
                await S.call("ssap://system.launcher/launch", {"id": hd})
        elif c == "enter":
            await ime("ssap://com.webos.service.ime/sendEnterKey")
        elif c == "ytana":
            try: res = await asyncio.get_event_loop().run_in_executor(None, yt_ana)
            except Exception as e: log("yt ana", str(e)[:80]); res = {"canli": [], "yeni": [], "fav": []}
            tt = int(time.time()); yy = res.get("yeni", [])
            for p in range(0, max(len(yy), 1), 15): await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], {"yh": {"yeni": yy[p:p + 15], "p": p, "fav": res.get("fav", []) if p == 0 else None, "ar": res.get("ar", []) if p == 0 else None}, "q": "#ana", "t": tt})
            await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], {"yh": {"canli": res.get("canli", [])}, "q": "#ana", "t": tt})
        elif c == "ytkod":
            try: ok = await ytl_pair(str(o.get("m", o.get("a", ""))))
            except Exception as e: ok = False; log("ytkod", type(e).__name__, str(e)[:60])
            log("ytkod sonuc", ok)
            await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], {"ytkod": bool(ok), "t": int(time.time())})
        elif c == "araekle" or c == "arasil":
            q = str(o.get("m", o.get("a", ""))).strip()[:60]
            l = [x for x in ara_oku() if x != q]
            if c == "araekle" and q: l.append(q)
            ara_yaz(l); _ANA[0] = 0
        elif c == "ytkanal":
            try: abo = await asyncio.get_event_loop().run_in_executor(None, yt_subs)
            except Exception as e: log("ytkanal", str(e)[:80]); abo = []
            fy = [f["id"] for f in fav_oku()]
            n = len(abo)
            for i in range(0, max(n, 1), 35):
                dd = {"yk": [[a["id"], a["ad"][:28]] for a in abo[i:i + 35]], "i": i, "n": n, "q": "#kan", "t": int(time.time())}
                if i == 0: dd["yf"] = fy
                await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], dd)
        elif c == "ytkey":
            p = str(o.get("m", o.get("a", ""))).split("|")
            if len(p) == 3:
                json.dump({"client_id": p[0], "client_secret": p[1], "refresh_token": p[2]}, open(OAUTH_F, "w", encoding="utf-8"))
                _AT[0] = 0; _SUBS[0] = 0; _ANA[0] = 0
                await durum({"ytkey": "ok"})
        elif c == "favekle":
            a = str(o.get("m", o.get("a", ""))); cid, _, ad = a.partition("|")
            l = fav_oku()
            if cid and not any(f["id"] == cid for f in l): l.append({"id": cid, "ad": ad[:40]}); fav_yaz(l); _ANA[0] = 0
        elif c == "favsil":
            cid = str(o.get("m", o.get("a", ""))).strip()
            fav_yaz([f for f in fav_oku() if f["id"] != cid]); _ANA[0] = 0
        elif c == "ytsor":
            q = str(o.get("m", o.get("a", ""))).strip()
            try: res = await asyncio.get_event_loop().run_in_executor(None, yt_ara_canli, q)
            except Exception as e: log("yt arama", str(e)[:80]); res = []
            await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], {"yt": res, "q": q, "t": int(time.time())})
        elif c == "ytac":
            vid = str(o.get("m", o.get("a", ""))).strip()
            if vid:
                IZIN.update({"id": "youtube.leanback.v4", "seen": False, "t": time.time()})
                if os.path.exists(YTL_F):
                    bekle = False
                    try:
                        f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
                        if f.get("appId") != "youtube.leanback.v4":
                            await S.call("ssap://system.launcher/launch", {"id": "youtube.leanback.v4"}); bekle = True
                    except Exception: pass
                    t0 = time.time()
                    try: lr = await ytl_play(vid, bekle)
                    except Exception as e: lr = type(e).__name__ + " " + str(e)[:60]
                    log("ytac lounge", vid, lr, "%.1f sn" % (time.time() - t0))
                    if lr is True:
                        async def gosterge():
                            await asyncio.sleep(4 if bekle else 3)
                            try: await ptr("type:button\nname:UP\n\n")
                            except Exception: pass
                        asyncio.create_task(gosterge())
                        return
                try: dr = await asyncio.get_event_loop().run_in_executor(None, dial_ac, vid)
                except Exception as e: dr = str(e)[:60]
                log("ytac dial", vid, dr)
                if dr in (200, 201): return
                r = await S.call("ssap://system.launcher/launch", {"id": "youtube.leanback.v4", "contentId": vid, "params": {"contentTarget": "v=" + vid}})
                log("ytac", vid, str(r)[:80])
        elif c == "ytara":
            await yt_yaz(str(o.get("m", o.get("a", ""))))
        elif c == "tvp":
            TVPG.add(g := asyncio.create_task(tvp(o))); g.add_done_callback(TVPG.discard); return
        elif c == "tus":
            if TVPL[0] is not None and TVPL[0].locked(): return   # TV+ islemi surerken araya tus girmesin
            await ptr("type:button\nname:" + str(o.get("a", o.get("m", ""))).upper() + "\n\n")
        elif c == "fare":
            v = str(o.get("a", o.get("m", ""))).split()
            await ptr("type:move\ndx:%d\ndy:%d\ndown:0\n\n" % (int(float(v[0])), int(float(v[1]))))
        elif c == "tiklaxy":
            v = str(o.get("a", o.get("m", ""))).split(); await git_xy(float(v[0]), float(v[1])); await ptr("type:click\n\n")
        elif c == "kalib":
            KALIB[0] = float(str(o.get("a", o.get("m", "1"))).replace(",", ".")); kalib_yaz()
        elif c == "tikla":
            await ptr("type:click\n\n")
        elif c == "kaydir":
            v = str(o.get("a", o.get("m", ""))).split()
            await ptr("type:scroll\ndx:%d\ndy:%d\n\n" % (int(float(v[0])), int(float(v[1]))))
        elif c == "eslestir":
            FP[0] = True
            try: os.remove(KEYF)
            except Exception: pass
            try: await S.ws.close()
            except Exception: pass
            S.ws = None; PTR[0] = None
            try: await S.call("ssap://system.notifications/createToast", {"message": "Eslestirme: Evet de"}, 40)
            finally: FP[0] = False
        elif c == "web":
            t = str(o.get("m", o.get("a", ""))).strip()
            u = t if t.startswith("http") else ("https://" + t if ("." in t and " " not in t) else "https://www.google.com/search?q=" + urllib.parse.quote(t))
            IZIN.update({"id": "com.webos.app.browser", "seen": False, "t": time.time()})
            await S.call("ssap://system.launcher/open", {"target": u})
        elif c == "resim":
            u = str(o.get("u", ""))
            if not u.startswith("https://ntfy.185-87-253-64.sslip.io/file/"): raise RuntimeError("resim adresi gecersiz")
            prev = (await S.info()).get("uyg")
            IZIN.update({"id": "com.webos.app.browser", "seen": False, "t": time.time()})
            await S.call("ssap://system.launcher/open", {"target": "https://cemgoken.github.io/goster.html#" + urllib.parse.quote(u, safe="")})
            asyncio.create_task(resim_don(prev, int(o.get("s", 12))))
        elif c == "durum": pass
        else: log("bilinmeyen komut", c); return
        if c == "ac": await asyncio.sleep(1)
        if c in ("fare", "kaydir", "tikla"): return
        await durum({"son": c})
    except Exception as e:
        log("hata", c, e); await durum({"hata": str(e)[:80]})

def listener(loop, q):
    since = int(time.time())
    while True:
        try:
            r = urllib.request.urlopen(NTFY + CFG["komut"] + f"/json?since={since}", timeout=90)
            for line in r:
                try: m = json.loads(line)
                except Exception: continue
                since = max(since, m.get("time", since))
                if m.get("event") == "message" and time.time() - m.get("time", 0) > 90: log("eski komut atlandi", str(m.get("message", ""))[:60]); continue
                if m.get("event") == "message":
                    at = m.get("attachment")
                    if at and at.get("url"):
                        loop.call_soon_threadsafe(q.put_nowait, {"c": "resim", "u": at["url"], "s": int("".join(ch for ch in str(m.get("title", "")).split("-")[-1] if ch.isdigit()) or 12)})
                    else:
                        loop.call_soon_threadsafe(q.put_nowait, parse(m.get("message", "")))
        except Exception as e:
            log("dinleme", type(e).__name__, e); time.sleep(5)

KALIB = [1.0]
KDOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kalib.json")
def kalib_oku():
    try: KALIB[0] = float(json.load(open(KDOSYA))["k"])
    except Exception: pass
def kalib_yaz():
    try: json.dump({"k": KALIB[0]}, open(KDOSYA, "w"))
    except Exception: pass
kalib_oku()

async def git_xy(x, y):
    x = max(0.0, min(1.0, x)); y = max(0.0, min(1.0, y))
    await ptr("type:move\ndx:1\ndy:1\ndown:0\n\n"); await asyncio.sleep(0.3)
    for _ in range(14):
        await ptr("type:move\ndx:-200\ndy:-200\ndown:0\n\n"); await asyncio.sleep(0.01)
    tx = x * 1920 * KALIB[0]; ty = y * 1080 * KALIB[0]
    n = int(max(abs(tx), abs(ty)) // 200) + 1
    for _ in range(n):
        await ptr("type:move\ndx:%d\ndy:%d\ndown:0\n\n" % (round(tx / n), round(ty / n))); await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    POS[0] = (x, y)

POS = [None]
async def git_rel(x, y):
    x = max(0.0, min(1.0, x)); y = max(0.0, min(1.0, y))
    if POS[0] is None: await git_xy(x, y); return
    dx = (x - POS[0][0]) * 1920 * KALIB[0]; dy = (y - POS[0][1]) * 1080 * KALIB[0]
    n = int(max(abs(dx), abs(dy)) // 200) + 1
    for _ in range(n): await ptr("type:move\ndx:%d\ndy:%d\ndown:0\n\n" % (round(dx / n), round(dy / n)))
    POS[0] = (x, y)

async def handle_birlestir(o, q):
    if o.get("c") != "fare": await handle(o); return
    def topla(n):
        v = str(n.get("a", n.get("m", ""))).split(); return float(v[0]), float(v[1])
    diger = []
    try: dx, dy = topla(o)
    except Exception: return
    while not q.empty():
        n = q.get_nowait()
        if n.get("c") == "fare":
            try: a, b = topla(n); dx += a; dy += b
            except Exception: pass
        else: diger.append(n)
    await handle({"c": "fare", "a": "%d %d" % (round(dx), round(dy))})
    for n in diger: await handle(n)

YEREL = [""]
YTOK = CFG["komut"].split("-")[2] if CFG["komut"].count("-") >= 2 else "x"
YEREL_HTML = r'''<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><title>TV Fare</title>
<style>*{box-sizing:border-box}html,body{margin:0;height:100%;background:#0b0f14;color:#9fb0c4;font-family:-apple-system,system-ui,sans-serif;overflow:hidden;touch-action:none;-webkit-user-select:none;user-select:none}
#tp{height:34px;display:flex;align-items:center;justify-content:center;font-size:12px;letter-spacing:.08em}
#pad{position:absolute;left:10px;right:10px;top:40px;bottom:76px;border:1px dashed #2a3748;background:repeating-linear-gradient(45deg,#121821,#121821 8px,#161d28 8px,#161d28 16px);display:flex;align-items:center;justify-content:center;font-size:13px;text-align:center;padding:0 20px}
#bar{position:absolute;left:10px;right:10px;bottom:10px;height:58px;display:flex;gap:8px}
button{flex:1;border:1px solid #2a3748;background:#171f2b;color:#e6edf5;font-size:15px;font-weight:600;border-radius:0;font-family:inherit}button:active{background:#22405c}#ek{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none}</style></head>
<body><div id="tp">BAGLANIYOR</div><div id="pad"><img id="ek" alt=""></div>
<div id="bar"><button data-t="BACK">Geri</button><button data-t="HOME">Ana</button><button data-t="ENTER">Tamam</button><button id="gm">H&#305;z &minus;</button><button id="gp">H&#305;z +</button></div>
<script>
var T="__TOK__",ws,ok=false,tp=document.getElementById("tp");
function bag(){ws=new WebSocket("ws://"+location.hostname+":8766");ws.onopen=function(){ws.send(JSON.stringify({t:T}));ok=true;tp.textContent="BAGLI"};ws.onclose=function(){ok=false;tp.textContent="BAGLANIYOR";setTimeout(bag,1500)};ws.onerror=function(){try{ws.close()}catch(e){}}}
bag();
function s(o){if(ok&&ws.readyState===1)ws.send(JSON.stringify(o))}
var P=document.getElementById("pad"),lx=0,ly=0,ax=0,ay=0,t0=0,mv=0,n=0,sc=0,pend=false;
function fl(){pend=false;var X=Math.trunc(ax),Y=Math.trunc(ay);if(X||Y){s({c:"fare",x:X,y:Y});ax-=X;ay-=Y}}
function q(){if(!pend){pend=true;requestAnimationFrame(fl)}}
P.addEventListener("touchstart",function(e){e.preventDefault();n=e.touches.length;lx=e.touches[0].clientX;ly=e.touches[0].clientY;if(n==1){t0=Date.now();mv=0}else{mv=99}},{passive:false});
P.addEventListener("touchmove",function(e){e.preventDefault();var t=e.touches[0],dx=t.clientX-lx,dy=t.clientY-ly;lx=t.clientX;ly=t.clientY;mv+=Math.abs(dx)+Math.abs(dy);
if(e.touches.length>=2){sc+=dy;var k=Math.trunc(sc/6);if(k){s({c:"kaydir",x:0,y:k*5});sc-=k*6}}
else{var sp=Math.hypot(dx,dy),g=1+(2*G-1)*Math.pow(Math.min(sp/30,1),2);ax+=dx*g;ay+=dy*g;q()}},{passive:false});
P.addEventListener("touchend",function(e){e.preventDefault();if(e.touches.length==0){if(n==1&&mv<8&&Date.now()-t0<300)tik(lx,ly);sc=0;n=0}},{passive:false});
var G=3.5;try{var gs=parseFloat(localStorage.getItem("g"));if(gs>0)G=gs}catch(e){}
function gset(m){G=Math.max(1,Math.min(20,G*m));try{localStorage.setItem("g",G)}catch(e){}tp.textContent="HIZ "+G.toFixed(1)}
document.getElementById("gm").onclick=function(){gset(0.8)};document.getElementById("gp").onclick=function(){gset(1.25)};
var md=false;
P.addEventListener("mousedown",function(e){md=true;lx=e.clientX;ly=e.clientY;mv=0;t0=Date.now()});
var HP=null,hp=0;P.addEventListener("mousemove",function(e){if(md){mv+=Math.abs(e.clientX-lx)+Math.abs(e.clientY-ly)}var p=norm(e.clientX,e.clientY);if(p){HP=p;clearTimeout(hp);hp=setTimeout(function(){s({c:"git",x:HP[0],y:HP[1]})},140)}});
window.addEventListener("mouseup",function(){if(!md)return;md=false;if(mv<8&&Date.now()-t0<300)tik(lx,ly)});
P.addEventListener("wheel",function(e){e.preventDefault();s({c:"kaydir",x:0,y:Math.max(-60,Math.min(60,-Math.round(e.deltaY/4)))||(e.deltaY>0?-10:10)})},{passive:false});
Array.prototype.forEach.call(document.querySelectorAll("#bar button[data-t]"),function(b){b.addEventListener("click",function(){s({c:"tus",a:b.getAttribute("data-t")})})});
function norm(cx,cy){var r=E.getBoundingClientRect(),iw=E.naturalWidth||16,ih=E.naturalHeight||9,k=Math.min(r.width/iw,r.height/ih),w=iw*k,h=ih*k,x0=r.left+(r.width-w)/2,y0=r.top+(r.height-h)/2,x=(cx-x0)/w,y=(cy-y0)/h;if(x<0||x>1||y<0||y>1)return null;return [+x.toFixed(4),+y.toFixed(4)]}
function tik(cx,cy){var p=norm(cx,cy);if(!p){s({c:"tikla"});return}s({c:"tiklaxy",x:p[0],y:p[1]})}
var E=document.getElementById("ek");function yen(){E.src="/"+T+"/ekran.jpg?"+Date.now()}E.onload=function(){setTimeout(yen,document.hidden?1500:60)};E.onerror=function(){setTimeout(yen,1000)};yen();
</script></body></html>'''
async def ekran_al():
    try: r = await S.call("ssap://tv/executeOneShot", {"path": "/tmp/k.jpg", "method": "DISPLAY", "format": "JPG", "width": 640, "height": 360})
    except Exception: r = await S.call("ssap://tv/executeOneShot")
    u = r.get("imageUri")
    if not u: raise RuntimeError("goruntu yok")
    def al():
        cx = ssl.create_default_context(); cx.check_hostname = False; cx.verify_mode = ssl.CERT_NONE
        return urllib.request.urlopen(u, timeout=5, context=cx).read()
    return await asyncio.get_event_loop().run_in_executor(None, al)
def yerel_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect((CFG.get("host", "192.168.1.1"), 80)); ip = s.getsockname()[0]; s.close(); return ip
    except Exception: return ""
async def yerel_http(r, w):
    try:
        ln = await asyncio.wait_for(r.readline(), 5)
        while True:
            h = await asyncio.wait_for(r.readline(), 5)
            if h in (b"\r\n", b"\n", b""): break
        p = ln.decode("latin1").split(" ")
        yol = p[1] if len(p) > 1 else "/"
        yy = yol.split("?")[0].strip("/"); ct = b"text/html; charset=utf-8"
        if yy == YTOK: body = YEREL_HTML.replace("__TOK__", YTOK).encode("utf-8"); st = b"200 OK"
        elif yy == YTOK + "/ekran.jpg": body = await ekran_al(); st = b"200 OK"; ct = b"image/jpeg"
        else: body = b"yok"; st = b"404 Not Found"
        w.write(b"HTTP/1.1 " + st + b"\r\nContent-Type: " + ct + b"\r\nCache-Control: no-store\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
        await w.drain()
    except Exception: pass
    finally:
        try: w.close()
        except Exception: pass
async def yerel_ws(ws, path=None):
    ok = False
    try:
        async for raw in ws:
            try: o = json.loads(raw)
            except Exception: continue
            if not ok:
                if o.get("t") == YTOK: ok = True
                continue
            c = o.get("c", "")
            try:
                if c in ("tikla", "tiklaxy", "tus"):
                    try: await S.call("ssap://com.webos.service.tvpower/power/turnOnScreen", None, 3, False)
                    except Exception: pass
                if c == "git": await git_xy(float(o["x"]), float(o["y"]))
                elif c == "fare": POS[0] = None; await ptr("type:move\ndx:%d\ndy:%d\ndown:0\n\n" % (int(o["x"]), int(o["y"])))
                elif c == "kaydir": await ptr("type:scroll\ndx:%d\ndy:%d\n\n" % (int(o.get("x", 0)), int(o["y"])))
                elif c == "tikla": await ptr("type:click\n\n")
                elif c == "tiklaxy": await git_xy(float(o["x"]), float(o["y"])); await ptr("type:click\n\n")
                elif c == "tus": await ptr("type:button\nname:" + str(o.get("a", "")).upper() + "\n\n")
            except Exception as e: log("yerel", c, e)
    except Exception: pass
async def yerel_baslat():
    ip = yerel_ip()
    if not ip: return
    try:
        await asyncio.start_server(yerel_http, "0.0.0.0", 8765)
        await websockets.serve(yerel_ws, "0.0.0.0", 8766)
        YEREL[0] = "http://%s:8765/%s" % (ip, YTOK); log("yerel", YEREL[0])
    except Exception as e: log("yerel baslatilamadi", e)

KB = ["abcdefg", "hijklmn", "opqrstu", "vwxyz-'"]
TRM = str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00c7\u011e\u0130\u00d6\u015e\u00dc", "cgiosuCGIOSU")

async def yt_yaz(t):
    r = c0 = 0
    async def tus(d):
        await ptr("type:button\nname:" + d + "\n\n"); await asyncio.sleep(0.2)
    async def git(hr, hc):
        nonlocal r, c0
        while r < hr:
            await tus("DOWN"); r += 1
            if r == 4: c0 = 1 if c0 <= 1 else (3 if c0 <= 3 else 5)
        while r > hr:
            await tus("UP"); r -= 1
        st = 2 if r == 4 else 1
        while c0 != hc:
            if hc > c0: await tus("RIGHT"); c0 += st
            else: await tus("LEFT"); c0 -= st
    for ch in t.translate(TRM).lower():
        if ch == " ": hr, hc = 4, 1
        else:
            hr = next((i for i, w in enumerate(KB) if ch in w), None)
            if hr is None: continue
            hc = KB[hr].index(ch)
        await git(hr, hc); await tus("ENTER")
    await git(4, 5); await tus("ENTER")

def tarih(s):
    import re
    m = re.search(r"(\d+)\s*(saniye|dakika|saat|gün|hafta|ay|yıl)", s or "")
    if not m: return ""
    b = {"saniye": 1, "dakika": 60, "saat": 3600, "gün": 86400, "hafta": 604800, "ay": 2592000, "yıl": 31536000}[m.group(2)]
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - int(m.group(1)) * b))

def yt_ara_canli(q):
    import re
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        a = ex.submit(yt_ara, q, "EgJAAQ%3D%3D"); b = ex.submit(yt_ara, q)
        kel = [w for w in q.lower().split() if len(w) > 1]
        try: ca = [x for x in a.result() if x.get("s") == "CANLI" and any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", (x["t"] + " " + x["k"]).lower()) for w in kel)]
        except Exception: ca = []
        no = b.result()
    gor = set(x["i"] for x in ca)
    return (ca + [x for x in no if x["i"] not in gor and x.get("s") == "CANLI"] + [x for x in no if x["i"] not in gor and x.get("s") != "CANLI"])[:15]

def yt_ara(q, sp=""):
    req = urllib.request.Request("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q) + "&hl=tr&gl=TR" + ("&sp=" + sp if sp else ""), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36", "Accept-Language": "tr-TR,tr;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    h = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    i = h.find("{", h.find("ytInitialData"))
    d, _ = json.JSONDecoder().raw_decode(h[i:])
    out = []
    def gez(x):
        if len(out) >= 10: return
        if isinstance(x, dict):
            v = x.get("videoRenderer")
            if v and v.get("videoId"):
                try:
                    t = "".join(r.get("text", "") for r in v["title"]["runs"])
                    k = "".join(r.get("text", "") for r in v.get("ownerText", {}).get("runs", []))
                    s = v.get("lengthText", {}).get("simpleText", "CANLI")
                    cid = v.get("ownerText", {}).get("runs", [{}])[0].get("navigationEndpoint", {}).get("browseEndpoint", {}).get("browseId", "")
                    out.append({"i": v["videoId"], "t": t[:70], "k": k[:30], "s": s, "c": cid, "d": tarih(v.get("publishedTimeText", {}).get("simpleText", ""))})
                except Exception: pass
            else:
                for y in x.values(): gez(y)
        elif isinstance(x, list):
            for y in x: gez(y)
    gez(d)
    return out

FAV_DOSYA = os.path.join(D, "tv_fav.json")

def fav_oku():
    try: return json.load(open(FAV_DOSYA, encoding="utf-8"))
    except Exception: return []

def fav_yaz(l):
    json.dump(l, open(FAV_DOSYA, "w", encoding="utf-8"), ensure_ascii=False)

ARA_F = os.path.join(D, "tv_ara.json")
def ara_oku():
    try: return json.load(open(ARA_F, encoding="utf-8"))
    except Exception: return []
def ara_yaz(l):
    json.dump(l, open(ARA_F, "w", encoding="utf-8"), ensure_ascii=False)
def ara1(q):
    try: return yt_ara(q)
    except Exception as e: log("kayitli arama", str(e)[:60]); return []

import urllib.parse
OAUTH_F = os.path.join(D, "tv_oauth.json")
_AT = [0.0, ""]
_SUBS = [0.0, []]
_ANA = [0.0, None]

def yt_token():
    if time.time() < _AT[0] - 60: return _AT[1]
    o = json.load(open(OAUTH_F, encoding="utf-8"))
    data = urllib.parse.urlencode({"client_id": o["client_id"], "client_secret": o["client_secret"], "refresh_token": o["refresh_token"], "grant_type": "refresh_token"}).encode()
    r = json.loads(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=15).read())
    _AT[0] = time.time() + int(r.get("expires_in", 3000)); _AT[1] = r["access_token"]
    return _AT[1]

def yt_subs():
    if time.time() < _SUBS[0]: return _SUBS[1]
    if not os.path.exists(OAUTH_F): return []
    out = []; tok = yt_token(); pg = ""
    for _ in range(6):
        u = "https://www.googleapis.com/youtube/v3/subscriptions?part=snippet&mine=true&maxResults=50&order=relevance" + (("&pageToken=" + pg) if pg else "")
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "Bearer " + tok}), timeout=15).read())
        for it in r.get("items", []):
            sn = it["snippet"]; out.append({"id": sn["resourceId"]["channelId"], "ad": sn["title"][:40]})
        pg = r.get("nextPageToken", "")
        if not pg: break
    _SUBS[0] = time.time() + 900; _SUBS[1] = out
    return out

_SURE = {}
def sureler(ids):
    import re
    eks = [i for i in ids if i not in _SURE]
    for p in range(0, len(eks), 50):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=contentDetails&id=" + ",".join(eks[p:p + 50]), headers={"Authorization": "Bearer " + yt_token()}), timeout=10).read())
            for it in r.get("items", []):
                m = re.match(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", it.get("contentDetails", {}).get("duration", ""))
                if not m: continue
                g, h, mi, s = [int(x or 0) for x in m.groups()]
                h += 24 * g
                if h + mi + s == 0: continue
                _SURE[it["id"]] = ("%d:%02d:%02d" % (h, mi, s)) if h else ("%d:%02d" % (mi, s))
        except Exception as e: log("sure", str(e)[:60])

def yt_ana():
    if _ANA[1] and time.time() < _ANA[0]: return _ANA[1]
    import xml.etree.ElementTree as ET, re
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - 3 * 86400))
    from concurrent.futures import ThreadPoolExecutor
    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36", "Accept-Language": "tr-TR,tr;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"}
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}
    def bir(f):
        cid, ad = f["id"], f.get("ad", "")
        yeni, canli = [], None
        try:
            root = ET.fromstring(urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid, headers=ua), timeout=10).read())
            ka = (root.find("a:title", ns).text or ad)[:30]
            for e in root.findall("a:entry", ns)[:15]:
                yeni.append({"i": e.find("y:videoId", ns).text, "t": (e.find("a:title", ns).text or "")[:48], "k": ka, "d": e.find("a:published", ns).text[:10], "c": cid})
        except Exception as e: log("rss", cid, str(e)[:60])
        if yeni and yeni[0]["d"] < cutoff: return yeni, canli
        try:
            h = urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/channel/" + cid + "/live", headers=ua), timeout=10).read().decode("utf-8", "replace")
            m = re.search(r'<link rel="canonical" href="https://www.youtube.com/watch\?v=([\w-]{11})"', h)
            dt = re.search(r'"dateText":\{"simpleText":"([^"]*)"', h)
            yeni_basladi = (not dt) or any(w in dt.group(1) for w in ("önce", "ago"))
            if m and ('"isLive":true' in h or '"isLiveNow":true' in h) and '"isUpcoming":true' not in h and yeni_basladi:
                t = re.search(r'<meta name="title" content="([^"]*)"', h) or re.search(r'<meta property="og:title" content="([^"]*)"', h)
                canli = {"i": m.group(1), "t": (t.group(1) if t else "Canli yayin")[:60], "k": ad[:30], "s": "CANLI", "c": cid}
        except Exception: pass
        return yeni, canli
    fav = fav_oku()[:40]
    yeni, canli = [], []
    with ThreadPoolExecutor(8) as ex:
        for y, c in ex.map(bir, fav):
            yeni += y
            if c: canli.append(c)
    yeni.sort(key=lambda x: x["d"], reverse=True)
    ar = ara_oku()
    if ar:
        with ThreadPoolExecutor(4) as ex:
            sl = list(ex.map(ara1, ar))
        kaynak = []
        for L in sl:
            kaynak.append([x for x in L if x.get("s") != "CANLI"])
        kaynak.append(yeni)
        mix, gor = [], set()
        while any(kaynak) and len(mix) < 60:
            for L in kaynak:
                if L:
                    x = L.pop(0)
                    if x["i"] not in gor: gor.add(x["i"]); mix.append(x)
        yeni = mix
    gor = set(x["i"] for x in yeni)
    yeni.sort(key=lambda x: x.get("d", ""), reverse=True)
    yeni = [dict(x) for x in yeni[:50]]
    for x in yeni:
        if x.get("d"): x["d"] = x["d"][5:]
    sureler([x["i"] for x in yeni if not x.get("s")])
    for x in yeni:
        if not x.get("s"): x["s"] = _SURE.get(x["i"], "")
    def kisa(x): return {k: (v[:48] if k == "t" else v) for k, v in x.items() if k in ("i", "t", "k", "d", "s")}
    cg, cl = set(), []
    for x in canli:
        if x["i"] not in cg: cg.add(x["i"]); cl.append(kisa(x))
    res = {"canli": cl[:15], "yeni": [kisa(x) for x in yeni[:50]], "fav": [f["id"] for f in fav_oku()], "ar": ar}
    _ANA[0] = time.time() + 120; _ANA[1] = res
    return res

_SUBV = [0.0, []]
def rss(cid, n):
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())
    ka = (root.find("a:title", ns).text or "")[:30]
    return [{"i": e.find("y:videoId", ns).text, "t": (e.find("a:title", ns).text or "")[:48], "k": ka, "d": e.find("a:published", ns).text[:10], "c": cid} for e in root.findall("a:entry", ns)[:n]]
def abone_tazele():
    from concurrent.futures import ThreadPoolExecutor
    try: abo = yt_subs()
    except Exception as e: log("abone", str(e)[:60]); return
    def bir(a):
        try: return rss(a["id"], 3)
        except Exception: return []
    out = []
    with ThreadPoolExecutor(12) as ex:
        for l in ex.map(bir, abo): out += l
    _SUBV[0] = time.time(); _SUBV[1] = out; _ANA[0] = 0
def abone_dongu():
    while True:
        try: abone_tazele()
        except Exception as e: log("abone dongu", str(e)[:60])
        time.sleep(600)

DIAL = [None]
def dial_ac(vid):
    if not DIAL[0]:
        msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: urn:dial-multiscreen-org:service:dial:1\r\n\r\n").encode()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
        loc = None
        try:
            s.sendto(msg, (HOST, 1900))
            while not loc:
                dd, a = s.recvfrom(4096)
                if a[0] == HOST:
                    for ln in dd.decode("latin1").split("\r\n"):
                        if ln.lower().startswith("location:"): loc = ln.split(":", 1)[1].strip()
        except Exception: pass
        s.close()
        if not loc: loc = "http://%s:1543/" % HOST
        au = urllib.request.urlopen(loc, timeout=4).headers.get("Application-URL")
        if not au: return "app-url yok"
        DIAL[0] = au.rstrip("/") + "/YouTube"
    req = urllib.request.Request(DIAL[0], data=("v=" + vid).encode(), method="POST", headers={"Content-Type": "text/plain; charset=utf-8"})
    try: return urllib.request.urlopen(req, timeout=8).status
    except urllib.error.HTTPError as e: return "http %d" % e.code

YTL_F = os.path.join(D, "tv_ytl.json")
async def ytl_pair(code):
    from pyytlounge import YtLoungeApi
    async with YtLoungeApi("TV Kumanda") as api:
        ok = await api.pair(code.replace(" ", ""))
        if ok: json.dump(api.store_auth_state(), open(YTL_F, "w"))
        return ok
async def ytl_play(vid, bekle=False):
    from pyytlounge import YtLoungeApi
    if not os.path.exists(YTL_F): return "eslesme yok"
    async with YtLoungeApi("TV Kumanda") as api:
        api.load_auth_state(json.load(open(YTL_F)))
        if bekle:
            son = time.time() + 15; yenilendi = False
            while time.time() < son:
                try:
                    if await api.is_available(): break
                except Exception:
                    if not yenilendi:
                        yenilendi = True
                        try: await api.refresh_auth()
                        except Exception: pass
                await asyncio.sleep(0.6)
        try:
            if not await api.connect(): raise RuntimeError("baglanamadi")
        except Exception:
            await api.refresh_auth()
            if not await api.connect(): return "baglanamadi"
        r = await api.play_video(vid)
        try: json.dump(api.store_auth_state(), open(YTL_F, "w"))
        except Exception: pass
        return r

IME_BAD = [0.0]

async def ime(uri, payload=None):
    if time.time() < IME_BAD[0]: return
    try: await S.call(uri, payload, 2, False)
    except Exception as e:
        IME_BAD[0] = time.time() + 6; log("ime yok", str(e)[:60])

PTR = [None]
async def ptr(msg):
    for _ in range(2):
        try:
            if PTR[0] is None:
                r = await S.call("ssap://com.webos.service.networkinput/getPointerInputSocket")
                cx = ssl.create_default_context(); cx.check_hostname = False; cx.verify_mode = ssl.CERT_NONE
                PTR[0] = await websockets.connect(r["socketPath"], ssl=cx if r["socketPath"].startswith("wss") else None)
            await PTR[0].send(msg); return
        except Exception:
            try: await PTR[0].close()
            except Exception: pass
            PTR[0] = None
    raise RuntimeError("fare baglantisi yok")
IZIN = {"id": None, "seen": False, "t": 0}
async def watcher():
    while True:
        await asyncio.sleep(1.5)
        st = lstate()
        if not st["kilit"]: continue
        try:
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            app = f.get("appId", "")
            if IZIN["id"]:
                if app == IZIN["id"]:
                    IZIN["seen"] = True; continue
                if IZIN["seen"] or time.time() - IZIN["t"] > 20: IZIN["id"] = None
                else: continue
            if ID2AD.get(app) in st["engel"] and not (app == "com.webos.app.browser" and time.time() < CEVAP[0]):
                await S.call("ssap://system.launcher/close", {"id": app})
                await S.call("ssap://system.notifications/createToast", {"message": "Kilidi kaldırmak için lütfen cemgoken ile iletişime geçin 😎"})
                await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
                log("engellendi", app)
        except Exception: await asyncio.sleep(5)

async def izleyici():
    while True:
        await asyncio.sleep(4 if (SON[0] and SON[0][0]) else 10)
        try:
            ip = yerel_ip()
            if ip and ip not in YEREL[0]: log("telefon adresi", ip); await durum({"son": "adres"})
            d = await S.info(); k = (d.get("acik"), d.get("ses"), d.get("sessiz"), d.get("uyg"))
            if SON[0] is not None and k != SON[0]: await durum({"son": "degisim"})
            elif SON[0] is None: SON[0] = k
        except Exception: pass

async def main():
    q = asyncio.Queue(); loop = asyncio.get_event_loop()
    threading.Thread(target=listener, args=(loop, q), daemon=True).start()
    asyncio.create_task(watcher())
    asyncio.create_task(izleyici())
    asyncio.create_task(tv_ara())
    asyncio.create_task(yerel_baslat())
    log("servis basladi", CFG["komut"])
    while True:
        o = await q.get()
        await handle_birlestir(o, q)

asyncio.run(main())
