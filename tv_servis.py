import asyncio, json, os, sys, ssl, socket, time, threading, urllib.request, urllib.error
import websockets
D = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(D, "tv_config.json")))
KEYF = os.path.join(D, "tv_key.json"); STF = os.path.join(D, "tv_state.json"); LOG = os.path.join(D, "tv_servis.log")
HOST = CFG["host"]; NTFY = "https://ntfy.sh/"
PERMS = ["LAUNCH","LAUNCH_WEBAPP","APP_TO_APP","CLOSE","TEST_OPEN","TEST_PROTECTED","CONTROL_AUDIO","CONTROL_DISPLAY","CONTROL_INPUT_MEDIA_PLAYBACK","CONTROL_INPUT_TV","CONTROL_POWER","CONTROL_TV_SCREEN","READ_APP_STATUS","READ_CURRENT_CHANNEL","READ_INPUT_DEVICE_LIST","READ_NETWORK_STATE","READ_RUNNING_APPS","WRITE_NOTIFICATION_TOAST","READ_POWER_STATE","READ_SETTINGS","READ_INSTALLED_APPS","CONTROL_TV_STANDBY","CONTROL_TV_POWER"]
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
    for ip in ("255.255.255.255", "192.168.1.255"):
        for port in (9, 7):
            try: s.sendto(pk, (ip, port))
            except Exception as e: log("wol hata", ip, port, e)
    s.close()

TITLES = {}
class Svc:
    ws = None; n = 0; lock = None
    async def connect(self):
        sc = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); sc.check_hostname = False; sc.verify_mode = ssl.CERT_NONE
        ws = await websockets.connect(f"wss://{HOST}:3001", ssl=sc, open_timeout=6, ping_interval=None)
        reg = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.1", "permissions": PERMS}}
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
    async def call(self, uri, payload=None, timeout=8):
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
                    if deneme: raise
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

async def durum(extra=None):
    d = await S.info(); d["t"] = int(time.time()); d["kilit"] = lstate()["kilit"]; d["engel"] = lstate()["engel"]
    if extra: d.update(extra)
    await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], d)

async def handle(o):
    c = o.get("c", ""); log("komut", o)
    try:
        if c == "mesaj": await S.call("ssap://system.notifications/createToast", {"message": str(o.get("m", ""))[:200]})
        elif c == "ses":
            a = str(o.get("a", o.get("m", "0")))
            if a[:1] in "+-":
                i = await S.info(); n = max(0, min(100, int(i.get("ses") or 0) + int(a)))
            else: n = max(0, min(100, int(a)))
            await S.call("ssap://audio/setVolume", {"volume": n})
        elif c == "sessiz": await S.call("ssap://audio/setMute", {"mute": str(o.get("a", "ac")) != "kapa"})
        elif c == "kapat": await S.call("ssap://system/turnOff")
        elif c == "ac": await asyncio.get_event_loop().run_in_executor(None, wol)
        elif c == "uyari": await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": [{"label": "Tamam"}]})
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
            await S.call("ssap://system.launcher/launch", {"id": APPS.get(ad, ad)})
        elif c == "uygkapat":
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            await S.call("ssap://system.launcher/close", {"id": APPS.get(ad, ad)})
        elif c == "kilit":
            st = lstate(); a = str(o.get("a", o.get("m", ""))).strip().lower()
            if a == "ac": st["kilit"] = True
            elif a in ("kapa", "kapat"): st["kilit"] = False
            elif a.startswith("uyg") or o.get("engel"):
                l = o.get("engel") or a.split()[1:]
                st["engel"] = [x for x in l if x in APPS]
            sstate(st)
        elif c == "durum": pass
        else: log("bilinmeyen komut", c); return
        if c == "ac": await asyncio.sleep(1)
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
                if m.get("event") == "message":
                    loop.call_soon_threadsafe(q.put_nowait, parse(m.get("message", "")))
        except Exception as e:
            log("dinleme", type(e).__name__, e); time.sleep(5)

async def watcher():
    while True:
        await asyncio.sleep(1.5)
        st = lstate()
        if not st["kilit"]: continue
        try:
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            app = f.get("appId", "")
            if ID2AD.get(app) in st["engel"]:
                await S.call("ssap://system.launcher/close", {"id": app})
                await S.call("ssap://system.notifications/createToast", {"message": "Su an kapali"})
                await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
                log("engellendi", app)
        except Exception: await asyncio.sleep(5)

async def main():
    q = asyncio.Queue(); loop = asyncio.get_event_loop()
    threading.Thread(target=listener, args=(loop, q), daemon=True).start()
    asyncio.create_task(watcher())
    log("servis basladi", CFG["komut"])
    while True:
        o = await q.get()
        await handle(o)

asyncio.run(main())
import asyncio, json, os, sys, ssl, socket, time, threading, urllib.request, urllib.error
import websockets
D = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(D, "tv_config.json")))
KEYF = os.path.join(D, "tv_key.json"); STF = os.path.join(D, "tv_state.json"); LOG = os.path.join(D, "tv_servis.log")
HOST = CFG["host"]; NTFY = "https://ntfy.sh/"
PERMS = ["LAUNCH","LAUNCH_WEBAPP","APP_TO_APP","CLOSE","TEST_OPEN","TEST_PROTECTED","CONTROL_AUDIO","CONTROL_DISPLAY","CONTROL_INPUT_MEDIA_PLAYBACK","CONTROL_INPUT_TV","CONTROL_POWER","CONTROL_TV_SCREEN","READ_APP_STATUS","READ_CURRENT_CHANNEL","READ_INPUT_DEVICE_LIST","READ_NETWORK_STATE","READ_RUNNING_APPS","WRITE_NOTIFICATION_TOAST","READ_POWER_STATE","READ_SETTINGS","READ_INSTALLED_APPS","CONTROL_TV_STANDBY","CONTROL_TV_POWER"]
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
    for ip in ("255.255.255.255", "192.168.1.255"):
        for port in (9, 7):
            try: s.sendto(pk, (ip, port))
            except Exception as e: log("wol hata", ip, port, e)
    s.close()

TITLES = {}
class Svc:
    ws = None; n = 0; lock = None
    async def connect(self):
        sc = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); sc.check_hostname = False; sc.verify_mode = ssl.CERT_NONE
        ws = await websockets.connect(f"wss://{HOST}:3001", ssl=sc, open_timeout=6, ping_interval=None)
        reg = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.1", "permissions": PERMS}}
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
    async def call(self, uri, payload=None, timeout=8):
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
                    if deneme: raise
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
    if extra: d.update(extra)
    await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], d)

async def handle(o):
    c = o.get("c", ""); log("komut", o)
    try:
        if c == "mesaj": await S.call("ssap://system.notifications/createToast", {"message": str(o.get("m", ""))[:200]})
        elif c == "ses":
            a = str(o.get("a", o.get("m", "0")))
            if a[:1] in "+-":
                i = await S.info(); n = max(0, min(100, int(i.get("ses") or 0) + int(a)))
            else: n = max(0, min(100, int(a)))
            await S.call("ssap://audio/setVolume", {"volume": n})
        elif c == "sessiz": await S.call("ssap://audio/setMute", {"mute": str(o.get("a", "ac")) != "kapa"})
        elif c == "kapat": await S.call("ssap://system/turnOff")
        elif c == "ac": await asyncio.get_event_loop().run_in_executor(None, wol)
        elif c == "uyari": await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": [{"label": "Tamam"}]})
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
            await S.call("ssap://system.launcher/launch", {"id": APPS.get(ad, ad)})
        elif c == "uygkapat":
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            await S.call("ssap://system.launcher/close", {"id": APPS.get(ad, ad)})
        elif c == "kilit":
            st = lstate(); a = str(o.get("a", o.get("m", ""))).strip().lower()
            if a == "ac": st["kilit"] = True
            elif a in ("kapa", "kapat"): st["kilit"] = False
            elif a.startswith("uyg") or o.get("engel"):
                l = o.get("engel") or a.split()[1:]
                st["engel"] = [x for x in l if x in APPS]
            sstate(st)
        elif c == "durum": pass
        else: log("bilinmeyen komut", c); return
        if c == "ac": await asyncio.sleep(1)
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
                if m.get("event") == "message":
                    loop.call_soon_threadsafe(q.put_nowait, parse(m.get("message", "")))
        except Exception as e:
            log("dinleme", type(e).__name__, e); time.sleep(5)

async def watcher():
    while True:
        await asyncio.sleep(1.5)
        st = lstate()
        if not st["kilit"]: continue
        try:
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            app = f.get("appId", "")
            if ID2AD.get(app) in st["engel"]:
                await S.call("ssap://system.launcher/close", {"id": app})
                await S.call("ssap://system.notifications/createToast", {"message": "Su an kapali"})
                await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
                log("engellendi", app)
        except Exception: await asyncio.sleep(5)

async def izleyici():
    while True:
        await asyncio.sleep(4 if (SON[0] and SON[0][0]) else 10)
        try:
            d = await S.info(); k = (d.get("acik"), d.get("ses"), d.get("sessiz"), d.get("uyg"))
            if SON[0] is not None and k != SON[0]: await durum({"son": "degisim"})
            elif SON[0] is None: SON[0] = k
        except Exception: pass

async def main():
    q = asyncio.Queue(); loop = asyncio.get_event_loop()
    threading.Thread(target=listener, args=(loop, q), daemon=True).start()
    asyncio.create_task(watcher())
    asyncio.create_task(izleyici())
    log("servis basladi", CFG["komut"])
    while True:
        o = await q.get()
        await handle(o)

asyncio.run(main())
import asyncio, json, os, sys, ssl, socket, time, threading, urllib.request, urllib.error
import websockets
D = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(D, "tv_config.json")))
KEYF = os.path.join(D, "tv_key.json"); STF = os.path.join(D, "tv_state.json"); LOG = os.path.join(D, "tv_servis.log")
HOST = CFG["host"]; NTFY = "https://ntfy.sh/"
PERMS = ["LAUNCH","LAUNCH_WEBAPP","APP_TO_APP","CLOSE","TEST_OPEN","TEST_PROTECTED","CONTROL_AUDIO","CONTROL_DISPLAY","CONTROL_INPUT_MEDIA_PLAYBACK","CONTROL_INPUT_TV","CONTROL_POWER","CONTROL_TV_SCREEN","READ_APP_STATUS","READ_CURRENT_CHANNEL","READ_INPUT_DEVICE_LIST","READ_NETWORK_STATE","READ_RUNNING_APPS","WRITE_NOTIFICATION_TOAST","READ_POWER_STATE","READ_SETTINGS","READ_INSTALLED_APPS","CONTROL_TV_STANDBY","CONTROL_TV_POWER"]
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
    for ip in ("255.255.255.255", "192.168.1.255"):
        for port in (9, 7):
            try: s.sendto(pk, (ip, port))
            except Exception as e: log("wol hata", ip, port, e)
    s.close()

TITLES = {}
class Svc:
    ws = None; n = 0; lock = None
    async def connect(self):
        sc = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); sc.check_hostname = False; sc.verify_mode = ssl.CERT_NONE
        ws = await websockets.connect(f"wss://{HOST}:3001", ssl=sc, open_timeout=6, ping_interval=None)
        reg = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.1", "permissions": PERMS}}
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
    async def call(self, uri, payload=None, timeout=8):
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
                    if deneme: raise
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
    if extra: d.update(extra)
    await asyncio.get_event_loop().run_in_executor(None, post, CFG["durum"], d)

async def handle(o):
    c = o.get("c", ""); log("komut", o)
    try:
        if c == "mesaj": await S.call("ssap://system.notifications/createToast", {"message": str(o.get("m", ""))[:200]})
        elif c == "ses":
            a = str(o.get("a", o.get("m", "0")))
            if a[:1] in "+-":
                i = await S.info(); n = max(0, min(100, int(i.get("ses") or 0) + int(a)))
            else: n = max(0, min(100, int(a)))
            await S.call("ssap://audio/setVolume", {"volume": n})
        elif c == "sessiz": await S.call("ssap://audio/setMute", {"mute": str(o.get("a", "ac")) != "kapa"})
        elif c == "kapat": await S.call("ssap://system/turnOff")
        elif c == "ac": await asyncio.get_event_loop().run_in_executor(None, wol)
        elif c == "uyari": await S.call("ssap://system.notifications/createAlert", {"message": str(o.get("m", ""))[:300], "buttons": [{"label": "Tamam"}]})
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
        elif c == "ekrankapat": await S.call("ssap://com.webos.service.tvpower/power/turnOffScreen")
        elif c == "ekranac": await S.call("ssap://com.webos.service.tvpower/power/turnOnScreen")
        elif c == "ana": await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
        elif c in ("uygulama", "uyg"):
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            await S.call("ssap://system.launcher/launch", {"id": APPS.get(ad, ad)})
        elif c == "uygkapat":
            ad = str(o.get("a", o.get("m", ""))).strip().lower()
            await S.call("ssap://system.launcher/close", {"id": APPS.get(ad, ad)})
        elif c == "kilit":
            st = lstate(); a = str(o.get("a", o.get("m", ""))).strip().lower()
            if a == "ac": st["kilit"] = True
            elif a in ("kapa", "kapat"): st["kilit"] = False
            elif a.startswith("uyg") or o.get("engel"):
                l = o.get("engel") or a.split()[1:]
                st["engel"] = [x for x in l if x in APPS]
            sstate(st)
        elif c == "durum": pass
        else: log("bilinmeyen komut", c); return
        if c == "ac": await asyncio.sleep(1)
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
                if m.get("event") == "message":
                    loop.call_soon_threadsafe(q.put_nowait, parse(m.get("message", "")))
        except Exception as e:
            log("dinleme", type(e).__name__, e); time.sleep(5)

async def watcher():
    while True:
        await asyncio.sleep(1.5)
        st = lstate()
        if not st["kilit"]: continue
        try:
            f = await S.call("ssap://com.webos.applicationManager/getForegroundAppInfo")
            app = f.get("appId", "")
            if ID2AD.get(app) in st["engel"]:
                await S.call("ssap://system.launcher/close", {"id": app})
                await S.call("ssap://system.notifications/createToast", {"message": "Su an kapali"})
                await S.call("ssap://system.launcher/launch", {"id": "com.webos.app.home"})
                log("engellendi", app)
        except Exception: await asyncio.sleep(5)

async def izleyici():
    while True:
        await asyncio.sleep(4 if (SON[0] and SON[0][0]) else 10)
        try:
            d = await S.info(); k = (d.get("acik"), d.get("ses"), d.get("sessiz"), d.get("uyg"))
            if SON[0] is not None and k != SON[0]: await durum({"son": "degisim"})
            elif SON[0] is None: SON[0] = k
        except Exception: pass

async def main():
    q = asyncio.Queue(); loop = asyncio.get_event_loop()
    threading.Thread(target=listener, args=(loop, q), daemon=True).start()
    asyncio.create_task(watcher())
    asyncio.create_task(izleyici())
    log("servis basladi", CFG["komut"])
    while True:
        o = await q.get()
        await handle(o)

asyncio.run(main())
