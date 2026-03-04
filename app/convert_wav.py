#!/usr/bin/env python3
"""
WAV Dönüştürücü
SIP/telefon için uygun formata çevirir: 8kHz, mono, 16-bit PCM
"""

import sys
import wave
import struct
import os

def convert_wav_for_sip(input_path: str, output_path: str = None):
    """WAV dosyasını SIP uyumlu formata dönüştürür."""
    if output_path is None:
        base = os.path.splitext(input_path)[0]
        output_path = f"{base}_sip.wav"

    print(f"📂 Kaynak: {input_path}")

    # Kaynak bilgilerini oku
    with wave.open(input_path, 'r') as src:
        channels    = src.getnchannels()
        sample_rate = src.getframerate()
        sampwidth   = src.getsampwidth()
        n_frames    = src.getnframes()
        raw_data    = src.readframes(n_frames)

    print(f"   Kanal: {channels}, Örnekleme: {sample_rate}Hz, "
          f"Bit: {sampwidth*8}, Kare: {n_frames}")

    # Stereo → Mono
    if channels == 2:
        print("   🔄 Stereo → Mono dönüşümü...")
        if sampwidth == 2:
            samples = struct.unpack(f"<{n_frames * 2}h", raw_data)
            mono    = [(samples[i] + samples[i+1]) // 2
                       for i in range(0, len(samples), 2)]
            raw_data = struct.pack(f"<{len(mono)}h", *mono)
        channels = 1

    # 44100/48000 → 8000 Hz resample (basit decimation)
    if sample_rate != 8000 and sampwidth == 2:
        print(f"   🔄 {sample_rate}Hz → 8000Hz resample...")
        ratio   = sample_rate / 8000
        samples = struct.unpack(f"<{len(raw_data)//2}h", raw_data)
        resampled = [samples[int(i * ratio)]
                     for i in range(int(len(samples) / ratio))]
        raw_data    = struct.pack(f"<{len(resampled)}h", *resampled)
        sample_rate = 8000

    # Çıktı dosyasını yaz
    with wave.open(output_path, 'w') as dst:
        dst.setnchannels(channels)
        dst.setsampwidth(sampwidth)
        dst.setframerate(sample_rate)
        dst.writeframes(raw_data)

    duration = len(raw_data) / (sample_rate * channels * sampwidth)
    print(f"✅ Çıktı: {output_path}")
    print(f"   Format: {channels}ch, {sample_rate}Hz, {sampwidth*8}bit")
    print(f"   Süre:   {duration:.1f} saniye")
    return output_path


def check_wav(filepath: str):
    """WAV dosyasının SIP uyumluluğunu kontrol eder."""
    print(f"\n🔍 WAV kontrolü: {filepath}")
    try:
        with wave.open(filepath, 'r') as f:
            ch   = f.getnchannels()
            sr   = f.getframerate()
            sw   = f.getsampwidth()
            nf   = f.getnframes()
            dur  = nf / sr

        ok = ch == 1 and sr == 8000 and sw == 2
        print(f"   Kanal:       {ch}  {'✅' if ch == 1 else '⚠️  (mono olmalı)'}")
        print(f"   Örnekleme:   {sr}Hz  {'✅' if sr == 8000 else '⚠️  (8000Hz olmalı)'}")
        print(f"   Bit derinliği: {sw*8}bit  {'✅' if sw == 2 else '⚠️  (16-bit olmalı)'}")
        print(f"   Süre:        {dur:.1f} saniye")

        if ok:
            print("\n✅ Dosya SIP için uygun!")
        else:
            print("\n⚠️  Dönüşüm gerekli. Şu komutu çalıştırın:")
            print(f"   python3 convert_wav.py {filepath}")
        return ok
    except Exception as e:
        print(f"❌ Hata: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Kullanım:")
        print("  Kontrol:     python3 convert_wav.py check <dosya.wav>")
        print("  Dönüştür:    python3 convert_wav.py convert <dosya.wav> [çıktı.wav]")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "check" and len(sys.argv) >= 3:
        check_wav(sys.argv[2])
    elif cmd == "convert" and len(sys.argv) >= 3:
        out = sys.argv[3] if len(sys.argv) >= 4 else None
        convert_wav_for_sip(sys.argv[2], out)
    else:
        print("❌ Geçersiz komut.")
        sys.exit(1)
