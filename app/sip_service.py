#!/usr/bin/env python3
"""
SIP WAV Player Service
FreePBX Trunk olarak calisir - gelen cagrılari karsılar, WAV oynatir ve kapatir.
"""

import os, sys, time, wave, threading, logging, signal
from pathlib import Path
import pjsua2 as pj
from flask import Flask, request, jsonify

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
log = logging.getLogger("sip-wav")

# ─── Config ──────────────────────────────────────────────────────────────────
SIP_DOMAIN      = os.getenv("SIP_DOMAIN",      "192.168.0.35")
SIP_PORT        = int(os.getenv("SIP_PORT",    "5060"))
SIP_LOCAL_PORT  = int(os.getenv("SIP_LOCAL_PORT", "5060"))
EXTERNAL_IP     = os.getenv("EXTERNAL_IP",     "")
RTP_PORT_START  = int(os.getenv("RTP_PORT_START", "10000"))
RTP_PORT_END    = int(os.getenv("RTP_PORT_END",   "10100"))
WAV_FILE        = os.getenv("WAV_FILE",        "/audio/story.wav")
API_PORT        = int(os.getenv("API_PORT",    "8080"))

app = Flask(__name__)
sip_app_ref = None


# ─── PJSIP Log Writer ────────────────────────────────────────────────────────
class PjsipLogWriter(pj.LogWriter):
    def write(self, entry):
        msg = entry.msg.strip()
        lvl = entry.level
        if lvl <= 1:   log.error(f"[PJSIP] {msg}")
        elif lvl <= 2: log.warning(f"[PJSIP] {msg}")
        elif lvl <= 3: log.info(f"[PJSIP] {msg}")
        else:          log.debug(f"[PJSIP] {msg}")


# ─── WavPlayerCall ───────────────────────────────────────────────────────────
class WavPlayerCall(pj.Call):
    def __init__(self, account, call_id=pj.PJSUA_INVALID_ID):
        super().__init__(account, call_id)
        self.player_id = pj.INVALID_ID
        self.wav_file  = WAV_FILE

    def onCallState(self, prm):
        ci = self.getInfo()
        log.info(f"CAGRIDU: [{ci.state}] {ci.stateText} | remote={ci.remoteUri} | reason={ci.lastReason}")
        if ci.state == pj.PJSIP_INV_STATE_DISCONNECTED:
            log.info(f"CAGRIDU KAPANDI: {ci.lastReason}")
            self._cleanup()

    def onCallMediaState(self, prm):
        ci = self.getInfo()
        log.info(f"MEDYA: onCallMediaState tetiklendi, medya sayisi={len(ci.media)}")
        for i, mi in enumerate(ci.media):
            log.info(f"  medya[{i}]: type={mi.type} status={mi.status} "
                     f"(AUDIO={pj.PJMEDIA_TYPE_AUDIO} ACTIVE={pj.PJSUA_CALL_MEDIA_ACTIVE})")
            if mi.type == pj.PJMEDIA_TYPE_AUDIO and mi.status == pj.PJSUA_CALL_MEDIA_ACTIVE:
                log.info("MEDYA AKTIF - WAV oynatiliyor...")
                self._play_wav()
                return
        log.warning("MEDYA AKTIF DEGIL - RTP baglantisi kurulamadi")

    def _play_wav(self):
        try:
            if not Path(self.wav_file).exists():
                log.error(f"WAV bulunamadi: {self.wav_file}")
                self._hangup()
                return
            player = pj.AudioMediaPlayer()
            player.createPlayer(self.wav_file, pj.PJMEDIA_FILE_NO_LOOP)
            self.player_id = player
            call_med = self.getAudioMedia(-1)
            player.startTransmit(call_med)
            duration = self._get_wav_duration(self.wav_file)
            log.info(f"WAV oynatiliyor: {self.wav_file} ({duration:.1f}s)")
            t = threading.Timer(duration + 0.5, self._hangup)
            t.daemon = True
            t.start()
        except Exception as e:
            log.error(f"WAV hata: {e}", exc_info=True)
            self._hangup()

    def _hangup(self):
        try:
            ci = self.getInfo()
            if ci.state != pj.PJSIP_INV_STATE_DISCONNECTED:
                log.info("WAV bitti - kapatiliyor")
                prm = pj.CallOpParam()
                prm.statusCode = pj.PJSIP_SC_OK
                self.hangup(prm)
        except Exception as e:
            log.debug(f"Hangup hatasi (normal): {e}")

    def _cleanup(self):
        try:
            if self.player_id and self.player_id != pj.INVALID_ID:
                del self.player_id
                self.player_id = pj.INVALID_ID
        except Exception:
            pass
        try:
            ci = self.getInfo()
            self.account.removeCall(ci.id)
        except Exception:
            pass

    @staticmethod
    def _get_wav_duration(filepath):
        try:
            with wave.open(filepath, "r") as f:
                return f.getnframes() / float(f.getframerate())
        except Exception:
            return 30.0


# ─── SipAccount ──────────────────────────────────────────────────────────────
class SipAccount(pj.Account):
    def __init__(self):
        super().__init__()
        self._calls = {}  # call_id -> WavPlayerCall (GC'den korur)

    def onRegState(self, prm):
        ai = self.getInfo()
        log.info(f"KAYIT: {ai.regStatus} ({ai.regStatusText})")

    def onIncomingCall(self, prm):
        log.info(f"GELEN CAGRI: call_id={prm.callId}")
        call = WavPlayerCall(self, prm.callId)
        self._calls[prm.callId] = call  # GC'den koru

        try:
            ci = call.getInfo()
            log.info(f"  From: {ci.remoteUri}")
        except Exception:
            pass
        cp = pj.CallOpParam()
        cp.statusCode = pj.PJSIP_SC_OK
        try:
            call.answer(cp)
            log.info("CAGRI YANITLANDI")
        except Exception as e:
            log.error(f"Yanit hatasi: {e}", exc_info=True)

    def removeCall(self, call_id):
        self._calls.pop(call_id, None)


# ─── SipApp ──────────────────────────────────────────────────────────────────
class SipApp:
    def __init__(self):
        self.ep          = pj.Endpoint()
        self.account     = None
        self._log_writer = PjsipLogWriter()

    def start(self):
        log.info("SIP servisi baslatiliyor...")
        log.info(f"  SIP_DOMAIN     = {SIP_DOMAIN}")
        log.info(f"  SIP_LOCAL_PORT = {SIP_LOCAL_PORT}")
        log.info(f"  EXTERNAL_IP    = {EXTERNAL_IP or '(bos)'}")
        log.info(f"  RTP ports      = {RTP_PORT_START}-{RTP_PORT_END}")
        log.info(f"  WAV_FILE       = {WAV_FILE}")

        ep_cfg = pj.EpConfig()
        ep_cfg.logConfig.level        = 4
        ep_cfg.logConfig.consoleLevel = 4
        ep_cfg.logConfig.writer       = self._log_writer
        ep_cfg.uaConfig.maxCalls      = 32
        ep_cfg.medConfig.rtpPortStart = RTP_PORT_START
        ep_cfg.medConfig.rtpPortCount = RTP_PORT_END - RTP_PORT_START

        self.ep.libCreate()
        self.ep.libInit(ep_cfg)

        tp_cfg = pj.TransportConfig()
        tp_cfg.port = SIP_LOCAL_PORT
        if EXTERNAL_IP:
            tp_cfg.publicAddress = EXTERNAL_IP
            log.info(f"Bridge NAT: publicAddress={EXTERNAL_IP}")
        else:
            log.warning("EXTERNAL_IP bos - bridge modda RTP sorunu olabilir!")

        self.ep.transportCreate(pj.PJSIP_TRANSPORT_UDP, tp_cfg)
        log.info(f"UDP transport: port={SIP_LOCAL_PORT}")
        self.ep.libStart()
        log.info("PJSIP baslatildi")

        try:
            self.ep.audDevManager().setNullDev()
            log.info("Null ses cihazi ayarlandi")
        except Exception as e:
            log.warning(f"Null dev hatasi: {e}")

        acc_cfg = pj.AccountConfig()
        acc_cfg.idUri                   = f"sip:{SIP_DOMAIN}"
        acc_cfg.regConfig.registerOnAdd = False
        acc_cfg.regConfig.timeoutSec    = 0

        import os
        ext_ip = os.getenv("EXTERNAL_IP", "")
        local_port = int(os.getenv("SIP_LOCAL_PORT", "5060"))
        if ext_ip:
            acc_cfg.sipConfig.contactForced = f"sip:{ext_ip}:{local_port}"
            log.info(f"Contact override: sip:{ext_ip}:{local_port}")

        self.account = SipAccount()
        self.account.create(acc_cfg)
        log.info(f"Hesap hazir - FreePBX: {SIP_DOMAIN}:{SIP_PORT}")

    def make_call(self, destination: str) -> dict:
        if not self.account:
            return {"error": "SIP hesabi hazir degil"}
        if not destination.startswith("sip:"):
            dest_uri = f"sip:{destination}@{SIP_DOMAIN}"
        else:
            dest_uri = destination
        try:
            call = WavPlayerCall(self.account)
            prm  = pj.CallOpParam(True)
            call.makeCall(dest_uri, prm)
            log.info(f"Outbound cagri: {dest_uri}")
            return {"status": "calling", "destination": dest_uri}
        except Exception as e:
            log.error(f"Cagri hatasi: {e}", exc_info=True)
            return {"error": str(e)}

    def stop(self):
        log.info("SIP servisi durduruluyor...")
        try:
            if self.account:
                self.account.delete()
            self.ep.libDestroy()
        except Exception as e:
            log.debug(f"Kapatma hatasi: {e}")


# ─── Flask API ───────────────────────────────────────────────────────────────
@app.route("/health")
def health():
    return jsonify({"status": "ok", "wav": WAV_FILE,
                    "domain": SIP_DOMAIN, "ext_ip": EXTERNAL_IP or "not set"})

@app.route("/call", methods=["POST"])
def make_call():
    data = request.get_json(force=True, silent=True) or {}
    dst  = data.get("destination", "").strip()
    if not dst:
        return jsonify({"error": "destination zorunlu"}), 400
    if sip_app_ref is None:
        return jsonify({"error": "SIP hazir degil"}), 503
    result = sip_app_ref.make_call(dst)
    return jsonify(result), (200 if "error" not in result else 500)

@app.route("/reload-wav", methods=["POST"])
def reload_wav():
    global WAV_FILE
    data = request.get_json(force=True, silent=True) or {}
    p    = data.get("path", "").strip()
    if not p:
        return jsonify({"error": "path zorunlu"}), 400
    if not Path(p).exists():
        return jsonify({"error": f"Bulunamadi: {p}"}), 404
    WAV_FILE = p
    log.info(f"WAV degistirildi: {WAV_FILE}")
    return jsonify({"status": "ok", "wav": WAV_FILE})


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    global sip_app_ref

    if not Path(WAV_FILE).exists():
        log.warning(f"WAV yok: {WAV_FILE}")

    sip_app     = SipApp()
    sip_app_ref = sip_app
    sip_app.start()

    def shutdown(signum, frame):
        sip_app.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT,  shutdown)

    flask_thread = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=API_PORT, debug=False),
        daemon=True
    )
    flask_thread.start()
    log.info(f"REST API: http://0.0.0.0:{API_PORT}")

    try:
        while True:
            time.sleep(0.5)
            sip_app.ep.libHandleEvents(10)
    except KeyboardInterrupt:
        sip_app.stop()


if __name__ == "__main__":
    main()
