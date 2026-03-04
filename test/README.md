# SIPp Test Kılavuzu
# ==================

## SIPp Kurulum

```bash
# Ubuntu/Debian
sudo apt install sipp

# macOS
brew install sipp

# Docker ile (kurulum gerekmez)
docker pull ctaloi/sipp
alias sipp='docker run --rm --network host ctaloi/sipp'
```

---

## Test 1 – Inbound (SIPp → WAV Servisi)

SIPp bir çağrı başlatır, WAV servisi yanıtlar, WAV oynatır ve BYE ile kapatır.

```bash
sipp <DOCKER_HOST_IP>:5080 \
  -sf inbound_test.xml \
  -m 1 \
  -l 1 \
  -trace_msg \
  -trace_err
```

**Beklenen akış:**
```
SIPp                          WAV Servis
 |------- INVITE ------------>|
 |<------ 100 Trying ---------|
 |<------ 200 OK -------------|
 |------- ACK --------------->|
 |     (WAV oynatılıyor)       |
 |<------ BYE ----------------| ← WAV bitince
 |------- 200 OK ------------>|
 ✅ PASSED
```

---

## Test 2 – Outbound (WAV Servisi → SIPp)

SIPp UAS modunda dinler, REST API ile servisten çağrı tetiklenir.

**Terminal 1 – SIPp'i dinleme modunda başlat:**
```bash
sipp \
  -sf outbound_test.xml \
  -p 5060 \
  -m 1 \
  -l 1 \
  -trace_msg
```

**Terminal 2 – REST API ile çağrı tetikle:**
```bash
curl -X POST http://<DOCKER_HOST_IP>:8080/call \
     -H "Content-Type: application/json" \
     -d '{"destination": "sip:1001@<SIPP_IP>:5060"}'
```

**Beklenen akış:**
```
WAV Servis                    SIPp (UAS)
 |------- INVITE ------------>|
 |<------ 100 Trying ---------|
 |<------ 180 Ringing --------|
 |<------ 200 OK -------------|
 |------- ACK --------------->|
 |     (WAV oynatılıyor)       |
 |------- BYE --------------->| ← WAV bitince
 |<------ 200 OK -------------|
 ✅ PASSED
```

---

## Test 3 – Yük Testi (opsiyonel)

Aynı anda 10 çağrı, toplam 50 çağrı:

```bash
sipp <DOCKER_HOST_IP>:5080 \
  -sf inbound_test.xml \
  -m 50 \
  -l 10 \
  -r 2 \
  -trace_stat \
  -stf sonuc.csv
```

| Parametre | Açıklama |
|-----------|----------|
| `-m 50`   | Toplam 50 çağrı |
| `-l 10`   | Aynı anda max 10 çağrı |
| `-r 2`    | Saniyede 2 çağrı başlat |
| `-stf`    | İstatistikleri CSV'ye yaz |

---

## Sonuç Okuma

SIPp ekranında kontrol edilecekler:

| Alan | Beklenen |
|------|----------|
| `Successful calls` | > 0 |
| `Failed calls` | 0 |
| `Response time` | WAV süresi kadar |
| `Call rate` | Sabit / düşmeyen |

---

## Sık Karşılaşılan Hatalar

**`No route to host`** → Firewall: `ufw allow 5080/udp`

**`408 Timeout`** → EXTERNAL_IP yanlış, docker-compose.yml'de düzeltin

**`488 Not Acceptable`** → SDP codec uyuşmazlığı, WAV dosyası 8kHz/mono olmalı

**SIPp hemen kapanıyor** → `-m 1` yerine `-m 1 -timeout 60` deneyin
