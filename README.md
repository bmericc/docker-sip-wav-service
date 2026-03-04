# SIP WAV Player Servisi

FreePBX'e **SIP Trunk** olarak bağlanan, gelen çağrıları otomatik yanıtlayan
ve WAV dosyası oynatıp kapatan bağımsız Docker servisi.

---

## 📁 Proje Yapısı

```
sip-wav-service/
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── sip_service.py     ← Ana servis
│   ├── convert_wav.py     ← WAV format dönüştürücü
│   └── requirements.txt
├── audio/
│   └── story.wav          ← WAV dosyanızı buraya koyun
├── config/
│   └── freepbx-trunk-config.txt
└── logs/
```

---

## 🚀 Kurulum

### 1. WAV Dosyasını Hazırlayın

SIP/telefon için **8kHz, mono, 16-bit PCM** formatı gereklidir.

```bash
# Mevcut WAV'ı kontrol edin
python3 app/convert_wav.py check hikaye.wav

# Gerekirse dönüştürün
python3 app/convert_wav.py convert hikaye.wav audio/story.wav

# ffmpeg varsa (önerilen):
ffmpeg -i hikaye.wav -ar 8000 -ac 1 -acodec pcm_s16le audio/story.wav
```

### 2. Ortam Değişkenlerini Ayarlayın

`docker-compose.yml` dosyasındaki `environment` bölümünü güncelleyin:

```yaml
environment:
  SIP_DOMAIN:     "192.168.1.100"  # FreePBX IP adresiniz
  SIP_PORT:       "5060"
  SIP_USERNAME:   "wavplayer"      # FreePBX'te oluşturacağınız trunk user
  SIP_PASSWORD:   "secret123"      # Güçlü bir şifre belirleyin
  SIP_LOCAL_PORT: "5080"
  WAV_FILE:       "/audio/story.wav"
```

### 3. Docker İmajı Derleyin ve Başlatın

```bash
# İmajı derle (ilk seferinde ~10-15 dakika sürer - PJSIP derleme)
docker compose build

# Servisi başlat
docker compose up -d

# Logları izle
docker compose logs -f
```

---

## 📡 FreePBX Trunk Ayarları

**Connectivity → Trunks → Add Trunk → Add SIP (chan_pjsip) Trunk**

| Alan | Değer |
|------|-------|
| Trunk Name | sip-wav-player |
| Username | wavplayer |
| Secret | secret123 |
| SIP Server | `<Docker Host IP>` |
| SIP Server Port | 5080 |
| DTMF Mode | RFC 4733 |
| Registration | None |

> Detaylı adımlar: `config/freepbx-trunk-config.txt`

---

## 🔥 Firewall

Docker host'ta şu portları açın:

```bash
# UFW kullanıyorsanız:
ufw allow 5080/udp    # SIP
ufw allow 8080/tcp    # REST API
ufw allow 10000:10100/udp  # RTP medya

# iptables:
iptables -A INPUT -p udp --dport 5080 -j ACCEPT
iptables -A INPUT -p tcp --dport 8080 -j ACCEPT
iptables -A INPUT -p udp --dport 10000:10100 -j ACCEPT
```

---

## 🌐 REST API

### Sağlık Kontrolü
```bash
curl http://localhost:8080/health
```

### Outbound Çağrı Başlat
```bash
curl -X POST http://localhost:8080/call \
     -H "Content-Type: application/json" \
     -d '{"destination": "1001"}'

# SIP URI ile:
curl -X POST http://localhost:8080/call \
     -d '{"destination": "sip:1001@192.168.1.100"}'
```

### WAV Dosyasını Değiştir (Restart gerektirmez)
```bash
curl -X POST http://localhost:8080/reload-wav \
     -H "Content-Type: application/json" \
     -d '{"path": "/audio/yeni_hikaye.wav"}'
```

---

## 🛠 Sorun Giderme

```bash
# Container loglarını gör
docker compose logs -f sip-wav-player

# Container içine gir
docker exec -it sip-wav-player bash

# SIP portunu test et
nc -vzu <docker-host-ip> 5080

# Kayıt durumunu kontrol et
curl http://localhost:8080/health
```

---

## 📋 Notlar

- `network_mode: host` SIP NAT sorunlarını önler (önerilen)
- WAV formatı mutlaka **8kHz / mono / 16-bit** olmalıdır
- PJSIP derleme süreci ilk `docker build`'da uzun sürer; sonraki build'lar cache'li çalışır
