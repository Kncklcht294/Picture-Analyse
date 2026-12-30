from pathlib import Path
import csv
from datetime import datetime

import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import median_filter, convolve


# ============================================================
# EINSTELLUNGEN
# ============================================================

# Hauptordner mit den Originalbildern.
# Alle Unterordner werden automatisch und rekursiv durchsucht.
bild_ordner = Path(r"C:/Users/hp/Pictures/Gypt/")
ignorierte_ordner = {"Ordnername1", "Ordnername2"}

# Speicherort der CSV-Datei
csv_datei = Path(
    r"C:/Users/hp/Documents/GYPT/results of all Experiment until end of 26"
)

# Relative Schwelle auf Basis des 99,9-%-Quantils des Rot-Exzess-Signals
relativer_threshold = 0.20
referenz_quantil = 0.999

# Mindestanteil von Rot am gesamten RGB-Signal (0 bis 1)
minimaler_rotanteil = 0.45

# Lokale Hotpixel-Erkennung
hotpixel_filter_aktiv = True
hotpixel_fenster = 3                 # 3 = 3 x 3 Nachbarschaft
hotpixel_min_delta = 40.0            # Mindestabstand zum lokalen Median (8-bit-Werte)
hotpixel_mad_faktor = 6.0            # Empfindlichkeit relativ zur lokalen MAD

# Sättigung: Pixel gelten ab diesem Kanalwert als gesättigt
saettigungsgrenze = 250

# Unterstützte Bildformate
bild_formate = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


# ============================================================
# HILFSFUNKTIONEN
# ============================================================

def format_deutsch(wert, nachkommastellen=3):
    """Formatiert Zahlen mit Dezimalkomma; NaN/Inf werden leer ausgegeben."""
    if wert is None or not np.isfinite(wert):
        return ""
    return f"{wert:.{nachkommastellen}f}".replace(".", ",")


def lokale_hotpixel_erkennung(helligkeit):
    """
    Erkennt lokale helle Ausreißer anhand des Abstands zum lokalen Median.

    Rückgabe:
        kandidaten: alle lokal auffälligen Pixel
        isoliert: Kandidaten ohne direkt benachbarten Kandidaten
    """
    groesse = hotpixel_fenster
    if groesse < 3 or groesse % 2 == 0:
        raise ValueError("hotpixel_fenster muss ungerade und mindestens 3 sein.")

    lokaler_median = median_filter(helligkeit, size=groesse, mode="nearest")
    absolute_abweichung = np.abs(helligkeit - lokaler_median)
    lokale_mad = median_filter(absolute_abweichung, size=groesse, mode="nearest")

    # MAD wird mit 1,4826 auf eine robuste Standardabweichungs-Skala umgerechnet.
    lokale_streuung = 1.4826 * lokale_mad
    erlaubte_abweichung = np.maximum(
        hotpixel_min_delta,
        hotpixel_mad_faktor * lokale_streuung
    )

    kandidaten = (helligkeit - lokaler_median) > erlaubte_abweichung

    # Kandidaten mit mindestens einem weiteren Kandidaten in der 8er-Nachbarschaft
    # gelten nicht als isoliert. Der Mittelpunkt des Faltungsfensters ist 0.
    nachbarschaft = np.ones((3, 3), dtype=np.uint8)
    nachbarschaft[1, 1] = 0
    nachbar_kandidaten = convolve(
        kandidaten.astype(np.uint8),
        nachbarschaft,
        mode="constant",
        cval=0
    )

    isoliert = kandidaten & (nachbar_kandidaten == 0)
    return kandidaten, isoliert


def statistik(werte):
    """Liefert Mittelwert, Median, Standardabweichung und 99-%-Quantil."""
    if werte.size == 0:
        return np.nan, np.nan, np.nan, np.nan

    return (
        float(np.mean(werte)),
        float(np.median(werte)),
        float(np.std(werte)),
        float(np.quantile(werte, 0.99))
    )


# ============================================================
# BILDVERARBEITUNG
# ============================================================

def verarbeite_bild(bild_pfad):
    with Image.open(bild_pfad) as bild:
        # EXIF-Drehung berücksichtigen; RGB erhält drei 8-bit-Farbkanäle.
        rgb = np.asarray(
            ImageOps.exif_transpose(bild).convert("RGB"),
            dtype=np.uint8
        )

    rot = rgb[:, :, 0].astype(np.float32)
    gruen = rgb[:, :, 1].astype(np.float32)
    blau = rgb[:, :, 2].astype(np.float32)

    # Rot-Exzess: Rot wird mit dem stärkeren der beiden anderen Kanäle verglichen.
    rot_exzess = np.maximum(0.0, rot - np.maximum(gruen, blau))

    # Normierter Rotanteil. Bei vollständig schwarzen Pixeln bleibt der Wert 0.
    rgb_summe = rot + gruen + blau
    rotanteil = np.divide(
        rot,
        rgb_summe,
        out=np.zeros_like(rot),
        where=rgb_summe > 0
    )

    # Robuste Referenz für den relativen Threshold.
    referenzwert = float(np.quantile(rot_exzess, referenz_quantil))
    threshold = relativer_threshold * referenzwert

    if referenzwert > 0:
        led_maske_vor_filter = (
            (rot_exzess > threshold) &
            (rotanteil >= minimaler_rotanteil)
        )
    else:
        led_maske_vor_filter = np.zeros(rot_exzess.shape, dtype=bool)

    # Lokale Ausreißer anhand der Helligkeit erkennen.
    # Die Originaldaten werden nicht verändert oder geglättet.
    helligkeit = np.max(rgb, axis=2).astype(np.float32)
    hotpixel_kandidaten, hotpixel_isoliert = lokale_hotpixel_erkennung(helligkeit)

    anzahl_led_vor_filter = int(np.count_nonzero(led_maske_vor_filter))
    anzahl_hotpixel = int(np.count_nonzero(hotpixel_kandidaten))
    anzahl_hotpixel_isoliert = int(np.count_nonzero(hotpixel_isoliert))
    hotpixel_in_led = int(np.count_nonzero(hotpixel_isoliert & led_maske_vor_filter))

    if hotpixel_filter_aktiv:
        led_maske = led_maske_vor_filter & ~hotpixel_isoliert
    else:
        led_maske = led_maske_vor_filter.copy()

    anzahl_led_nach_filter = int(np.count_nonzero(led_maske))

    # Hintergrund-Proxy: alle Pixel außerhalb der vorläufig erkannten LED,
    # wobei isolierte Hotpixel aus den Hintergrundstatistiken herausgenommen werden.
    hintergrund_maske = ~led_maske_vor_filter & ~hotpixel_isoliert
    hintergrund_helligkeit = helligkeit[hintergrund_maske]
    hintergrund_rot_exzess = rot_exzess[hintergrund_maske]

    bg_mean, bg_median, bg_std, bg_p99 = statistik(hintergrund_helligkeit)
    bg_rot_median = (
        float(np.median(hintergrund_rot_exzess))
        if hintergrund_rot_exzess.size else np.nan
    )
    bg_rot_p99 = (
        float(np.quantile(hintergrund_rot_exzess, 0.99))
        if hintergrund_rot_exzess.size else np.nan
    )

    # Sättigung: mindestens ein RGB-Kanal erreicht die definierte Grenze.
    saettigungsmaske = np.any(rgb >= saettigungsgrenze, axis=2)
    anzahl_saettigung = int(np.count_nonzero(saettigungsmaske))
    pixel_gesamt = int(rgb.shape[0] * rgb.shape[1])
    saettigung_prozent = 100.0 * anzahl_saettigung / pixel_gesamt

    return {
        "breite_px": int(rgb.shape[1]),
        "hoehe_px": int(rgb.shape[0]),
        "pixel_gesamt": pixel_gesamt,
        "referenzwert_rot_exzess": referenzwert,
        "threshold": threshold,
        "led_pixel_vor_filter": anzahl_led_vor_filter,
        "led_pixel_nach_filter": anzahl_led_nach_filter,
        "hotpixel_kandidaten": anzahl_hotpixel,
        "hotpixel_isoliert": anzahl_hotpixel_isoliert,
        "hotpixel_in_led_maske": hotpixel_in_led,
        "hotpixel_filter_aktiv": hotpixel_filter_aktiv,
        "hintergrund_pixel": int(hintergrund_helligkeit.size),
        "bg_helligkeit_mittel": bg_mean,
        "bg_helligkeit_median": bg_median,
        "bg_helligkeit_std": bg_std,
        "bg_helligkeit_p99": bg_p99,
        "bg_rot_exzess_median": bg_rot_median,
        "bg_rot_exzess_p99": bg_rot_p99,
        "saettigung_pixel": anzahl_saettigung,
        "saettigung_prozent": saettigung_prozent,
    }


# ============================================================
# HAUPTPROGRAMM / CSV-EXPORT
# ============================================================

def main():
    if not bild_ordner.exists() or not bild_ordner.is_dir():
        raise FileNotFoundError(f"Bildordner nicht gefunden: {bild_ordner}")

     # Bilder rekursiv sammeln und ignorierte Unterordner überspringen
    ignorierte_ordner = {"Test", "Alt", "Ausschuss"}
    
        bild_dateien = [
        datei for datei in bild_ordner.rglob("*")
        if datei.is_file()
        and datei.suffix.lower() in bild_formate
        and not any(
            teil in ignorierte_ordner
            for teil in datei.relative_to(bild_ordner).parts[1:-1]
        )
    ]    
   
    # Nach dem ersten Unterordner gruppieren. So bleiben auch Bilder aus
    # tiefer verschachtelten Ordnern in der Gruppe ihres ersten Unterordners.
    def gruppenschluessel(datei):
        relativ = datei.relative_to(bild_ordner)
        return relativ.parts[0] if len(relativ.parts) > 1 else "(Hauptordner)"

    bild_dateien.sort(
        key=lambda datei: (gruppenschluessel(datei).casefold(),
                           datei.relative_to(bild_ordner).as_posix().casefold())
    )

    ausgabe_datei = csv_datei
    ausgabe_datei.parent.mkdir(parents=True, exist_ok=True)

    try:
        datei = ausgabe_datei.open("w", newline="", encoding="utf-8-sig")
    except PermissionError:
        zeitstempel = datetime.now().strftime("%Y%m%d_%H%M%S")
        ausgabe_datei = ausgabe_datei.with_name(
            f"{ausgabe_datei.stem}_{zeitstempel}{ausgabe_datei.suffix}"
        )
        datei = ausgabe_datei.open("w", newline="", encoding="utf-8-sig")

    spalten = [
        "Pfad_ab_Hauptordner",
        "Dateiname",
        "Breite_px",
        "Hoehe_px",
        "Pixel_gesamt",
        "Relativer_Threshold",
        "Referenzquantil",
        "Referenzwert_RotExzess",
        "Absoluter_Threshold_RotExzess",
        "Minimaler_Rotanteil",
        "LED_Pixel_vor_Filter",
        "LED_Pixel_nach_Filter",
        "Hotpixel_Kandidaten",
        "Hotpixel_Isoliert",
        "Hotpixel_in_LED_Maske",
        "Hotpixel_Filter_aktiv",
        "Hintergrund_Pixel",
        "Hintergrund_Helligkeit_Mittel",
        "Hintergrund_Helligkeit_Median",
        "Hintergrund_Helligkeit_Std",
        "Hintergrund_Helligkeit_P99",
        "Hintergrund_RotExzess_Median",
        "Hintergrund_RotExzess_P99",
        "Saettigung_Pixel",
        "Saettigung_Prozent",
        "Status",
    ]

    erfolgreich = 0
    fehler = 0
    letzte_gruppe = None

    with datei:
        writer = csv.DictWriter(datei, fieldnames=spalten, delimiter=";")
        writer.writeheader()

        for bild_pfad in bild_dateien:
            gruppe = gruppenschluessel(bild_pfad)
            if letzte_gruppe is not None and gruppe != letzte_gruppe:
                # Eine echte Leerzeile als optische Trennung der ersten Unterordner.
                writer.writer.writerow([])
            letzte_gruppe = gruppe

            relativ = bild_pfad.relative_to(bild_ordner)
            relativer_pfad = relativ.parent.as_posix()
            if relativer_pfad == ".":
                relativer_pfad = "(Hauptordner)"

            try:
                ergebnis = verarbeite_bild(bild_pfad)

                zeile = {
                    "Pfad_ab_Hauptordner": relativer_pfad,
                    "Dateiname": bild_pfad.name,
                    "Breite_px": ergebnis["breite_px"],
                    "Hoehe_px": ergebnis["hoehe_px"],
                    "Pixel_gesamt": ergebnis["pixel_gesamt"],
                    "Relativer_Threshold": format_deutsch(relativer_threshold),
                    "Referenzquantil": format_deutsch(referenz_quantil, 4),
                    "Referenzwert_RotExzess": format_deutsch(
                        ergebnis["referenzwert_rot_exzess"]
                    ),
                    "Absoluter_Threshold_RotExzess": format_deutsch(
                        ergebnis["threshold"]
                    ),
                    "Minimaler_Rotanteil": format_deutsch(minimaler_rotanteil),
                    "LED_Pixel_vor_Filter": ergebnis["led_pixel_vor_filter"],
                    "LED_Pixel_nach_Filter": ergebnis["led_pixel_nach_filter"],
                    "Hotpixel_Kandidaten": ergebnis["hotpixel_kandidaten"],
                    "Hotpixel_Isoliert": ergebnis["hotpixel_isoliert"],
                    "Hotpixel_in_LED_Maske": ergebnis["hotpixel_in_led_maske"],
                    "Hotpixel_Filter_aktiv": ergebnis["hotpixel_filter_aktiv"],
                    "Hintergrund_Pixel": ergebnis["hintergrund_pixel"],
                    "Hintergrund_Helligkeit_Mittel": format_deutsch(
                        ergebnis["bg_helligkeit_mittel"]
                    ),
                    "Hintergrund_Helligkeit_Median": format_deutsch(
                        ergebnis["bg_helligkeit_median"]
                    ),
                    "Hintergrund_Helligkeit_Std": format_deutsch(
                        ergebnis["bg_helligkeit_std"]
                    ),
                    "Hintergrund_Helligkeit_P99": format_deutsch(
                        ergebnis["bg_helligkeit_p99"]
                    ),
                    "Hintergrund_RotExzess_Median": format_deutsch(
                        ergebnis["bg_rot_exzess_median"]
                    ),
                    "Hintergrund_RotExzess_P99": format_deutsch(
                        ergebnis["bg_rot_exzess_p99"]
                    ),
                    "Saettigung_Pixel": ergebnis["saettigung_pixel"],
                    "Saettigung_Prozent": format_deutsch(
                        ergebnis["saettigung_prozent"]
                    ),
                    "Status": "OK",
                }

                writer.writerow(zeile)
                erfolgreich += 1
                print(f"Verarbeitet: {bild_pfad.name}")

            except Exception as fehler_text:
                fehler += 1
                writer.writerow({
                    "Pfad_ab_Hauptordner": relativer_pfad,
                    "Dateiname": bild_pfad.name,
                    "Status": f"FEHLER: {fehler_text}",
                })
                print(f"Fehler bei {bild_pfad.name}: {fehler_text}")

    print("--------------------------------")
    print(f"{len(bild_dateien)} Bilder gefunden.")
    print(f"Erfolgreich verarbeitet: {erfolgreich}")
    print(f"Fehler: {fehler}")
    print(f"CSV-Datei: {ausgabe_datei.resolve()}")
    print("--------------------------------")


if __name__ == "__main__":
    main()
