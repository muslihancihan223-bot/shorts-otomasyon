name: Gunluk Shorts Uret ve Yukle

on:
  workflow_dispatch:      # Manuel calistirma butonu (test icin)
  schedule:
    - cron: "0 11 * * *"  # Her gun 14:00 TR saati
    - cron: "0 17 * * *"  # Her gun 20:00 TR saati

jobs:
  make-short:
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - name: Kodu indir
        uses: actions/checkout@v4

      - name: Python kur
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: ffmpeg ve fontlari kur
        run: sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg fonts-dejavu-core

      - name: Python paketlerini kur
        run: pip install -q -r requirements.txt

      - name: Video uret ve yukle
        env:
          CLIENT_ID: ${{ secrets.CLIENT_ID }}
          CLIENT_SECRET: ${{ secrets.CLIENT_SECRET }}
          REFRESH_TOKEN: ${{ secrets.REFRESH_TOKEN }}
          PEXELS_API_KEY: ${{ secrets.PEXELS_API_KEY }}
        run: python make_video.py

      - name: Videoyu artefakt olarak sakla (kontrol icin)
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: video
          path: output.mp4
          if-no-files-found: ignore
          retention-days: 3
