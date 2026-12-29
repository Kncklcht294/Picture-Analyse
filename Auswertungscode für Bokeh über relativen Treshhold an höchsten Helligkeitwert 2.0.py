from pathlib import Path
import csv
import numpy as np
from PIL import Image
from datetime import datetime

# ==========================================
# EINSTELLUNGEN
# ==========================================

# Ordner mit den Originalbildern
bild_ordner = Path("C:/Users/hp/Pictures/Gypt/2026_11_12")

# Speicherort der CSV-Datei
csv_datei = Path("C:/Users/hp/Documents/GYPT/results of pixel to objectdistance 1099 12_11_2026.csv")

# Relativer Threshold (frei einstellbar)
relativer_threshold = 0.20  # 40 Prozent

# ==========================================
# VORBEREITUNG
# ==========================================

bild_formate = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

# Ausgabeordner der CSV automatisch erstellen
csv_datei.parent.mkdir(parents=True, exist_ok=True)

# Alle Bilder finden
bild_dateien = sorted(
    datei for datei in bild_ordner.iterdir()
    if datei.is_file() and datei.suffix.lower() in bild_formate
)

# ==========================================
# CSV-DATEI ERSTELLEN
# ==========================================

try:
    datei = csv_datei.open("w", newline="", encoding="utf-8-sig")

except PermissionError:
    # Falls die Datei gesperrt ist, neue Datei erstellen
    zeitstempel = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_datei = csv_datei.with_name(
        f"auswertung_{zeitstempel}.csv"
    )
    datei = csv_datei.open("w", newline="", encoding="utf-8-sig")

with datei:

    writer = csv.writer(datei, delimiter=";")

    # ==========================================
    # BILDER VERARBEITEN
    # ==========================================

    for bild_datei in bild_dateien:

        try:
            # Bild öffnen und in Graustufen umwandeln
            with Image.open(bild_datei) as bild:
                pixel = np.array(bild.convert("L"))

            # Maximale Helligkeit bestimmen
            max_helligkeit = int(pixel.max())

            # Absoluten Threshold berechnen
            threshold = relativer_threshold * max_helligkeit

            # Schwarz-Weiß-Umwandlung im Arbeitsspeicher
            bw_pixel = np.where(pixel > threshold, 255, 0)

            # Anzahl weißer Pixel zählen
            anzahl_helle_pixel = int(np.count_nonzero(bw_pixel))

            # Ergebnisse in CSV schreiben
            writer.writerow([
                bild_datei.name,
                f"{relativer_threshold * 100:.1f}".replace(".", ","),
                max_helligkeit,
                f"{threshold:.1f}".replace(".", ","),
                anzahl_helle_pixel
            ])

            print(f"Verarbeitet: {bild_datei.name}")

        except Exception as fehler:
            print(f"Fehler bei {bild_datei.name}: {fehler}")

# ==========================================
# FERTIG
# ==========================================

print("--------------------------------")
print(f"{len(bild_dateien)} Bilder gefunden.")
print(f"CSV-Datei: {csv_datei.resolve()}")
print("--------------------------------")
