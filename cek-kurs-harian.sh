#!/bin/bash
# Cek kurs USD/IDR harian; bila bergerak >= Rp300 dari kurs toko, repricing + commit + push + verifikasi live.
# Dipakai cron harian. Keluaran: ringkasan untuk laporan.
set -e
cd ~/workspace/digistore-ai
KURS_LAMA=$(grep -o 'RATE_IDR_USD=[0-9]*' index.html | head -1 | cut -d= -f2)
KURS_BARU=$(curl -s -m 20 'https://open.er-api.com/v6/latest/USD' | python3 -c "import json,sys; print(round(json.load(sys.stdin)['rates']['IDR']))")
if [ -z "$KURS_BARU" ]; then echo "GAGAL ambil kurs (API tidak merespons). Kurs toko tetap Rp$KURS_LAMA."; exit 0; fi
SELISIH=$((KURS_BARU - KURS_LAMA))
ABS=${SELISIH#-}
echo "Kurs toko: Rp$KURS_LAMA | Kurs pasar hari ini: Rp$KURS_BARU | Selisih: Rp$SELISIH"
if [ "$ABS" -lt 300 ]; then
  echo "Perubahan kecil (<Rp300). Tidak ada repricing."
  exit 0
fi
echo "Perubahan >= Rp300 — repricing ke Rp$KURS_BARU..."
python3 reprice-kurs.py "$KURS_BARU" --commit | tail -5
git add index.html reprice-kurs.py
git commit -q -m "Kurs dollar ikut pasar: Rp$KURS_LAMA -> Rp$KURS_BARU per USD (update harian otomatis)" || echo "tidak ada yang di-commit"
git push -q && echo "Push OK"
sleep 45
echo "Verifikasi live:"
curl -s -o /dev/null -w 'pages.dev: %{http_code}\n' https://digistore-ai.pages.dev/
curl -s https://digistore-ai.pages.dev/ | grep -o "RATE_IDR_USD=[0-9]*" | head -1
curl -s -o /dev/null -w 'toko.digipus-ai.my.id: %{http_code}\n' https://toko.digipus-ai.my.id/
curl -s https://toko.digipus-ai.my.id/ | grep -o "RATE_IDR_USD=[0-9]*" | head -1
echo "SELESAI: toko dihitung ulang ke kurs Rp$KURS_BARU/USD."
