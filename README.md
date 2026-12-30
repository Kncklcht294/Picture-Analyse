# LED-Bokeh-Auswertung – README

## 1. Ziel

Das Programm wertet JPG-Bilder einer roten LED aus. Es zählt Pixel, die anhand ihrer Rotfärbung und eines relativen Schwellenwertes als LED-Signal erkannt werden.

Zusätzlich werden mögliche lokale Hotpixel, Hintergrundhelligkeit und Bildsättigung dokumentiert. Diese Zusatzwerte sollen helfen, die Messqualität und mögliche Fehlerquellen später zu beurteilen.

Das Programm verändert die Originalbilder nicht. Filter und Masken werden ausschließlich im Arbeitsspeicher berechnet.

## 2. Voraussetzungen

Benötigte Python-Pakete:

```bash
pip install numpy pillow scipy
```

Verwendete Bibliotheken:

- `Pillow`: Laden der Bilder und Auslesen der RGB-Werte.
- `NumPy`: Pixelberechnungen und Statistik.
- `SciPy`: lokale Medianberechnung und Nachbarschaftsanalyse.

## 3. Einstellungen

Alle wesentlichen Parameter stehen am Anfang der Python-Datei.

| Parameter | Standard | Bedeutung |
|---|---:|---|
| `bild_ordner` | eigener Pfad | Ordner mit den Bildern |
| `csv_datei` | eigener Pfad | Speicherort der CSV |
| `relativer_threshold` | 0,20 | Anteil des Referenzwertes für die LED-Schwelle |
| `referenz_quantil` | 0,999 | Quantil, aus dem die Referenzhelligkeit bestimmt wird |
| `minimaler_rotanteil` | 0,45 | Mindestanteil von Rot am RGB-Gesamtsignal |
| `hotpixel_filter_aktiv` | `True` | Isolierte Hotpixel bei der LED-Zählung ausschließen |
| `hotpixel_fenster` | 3 | Größe der lokalen Nachbarschaft |
| `hotpixel_min_delta` | 40 | Mindesthelligkeitsunterschied zum lokalen Median |
| `hotpixel_mad_faktor` | 6 | Zusätzlicher Grenzwert relativ zur lokalen Streuung |
| `saettigungsgrenze` | 250 | RGB-Kanalwert, ab dem ein Pixel als gesättigt gilt |

Die Parameter sind Startwerte und sollten anhand repräsentativer Originalbilder überprüft werden.


## 3.1 Ordnerstruktur und rekursive Suche

Der angegebene `bild_ordner` ist der feste Hauptordner. Das Programm durchsucht ihn mit `rglob("*")` rekursiv, findet also Bilder sowohl direkt in den Unterordnern als auch in beliebig tief verschachtelten Unterordnern.

In der CSV gibt es dafür eine Spalte `Pfad_ab_Hauptordner`. Sie enthält den relativen Ordnerpfad ohne den festen Hauptordner, zum Beispiel `Abstand_500/Wiederholung_1`. Der Dateiname steht weiterhin separat in `Dateiname`.

Die Ergebnisse werden nach dem ersten Unterordner gruppiert. Zwischen den Gruppen der ersten Unterordnerebene wird in der CSV eine Leerzeile eingefügt. Bilder aus tiefer verschachtelten Ordnern bleiben bei ihrem ersten Unterordner gruppiert. Bilder, die direkt im Hauptordner liegen, erhalten den Pfadwert `(Hauptordner)`.

**Hinweis:** Die Leerzeilen sind eine reine Lesehilfe. Für spätere automatische Auswertungen müssen sie beim Einlesen als Leerzeilen übersprungen werden. Die Pfadspalte bleibt die maßgebliche Zuordnung.

## 4. Bilddaten und RGB-Auswertung

Das Bild wird mit drei Farbkanälen eingelesen:

- R: Rot
- G: Grün
- B: Blau

Jeder Kanal besitzt Werte von 0 bis 255. Es findet **keine Umwandlung in Graustufen** statt.

Die EXIF-Orientierung wird vor der Auswertung berücksichtigt. Die Bilddaten werden nicht geglättet oder dauerhaft verändert.

### 4.1 Rot-Exzess

Für jedes Pixel wird berechnet:

\[
R_{\mathrm{Exzess}}=\max(0,\ R-\max(G,B))
\]

Damit wird nicht nur geprüft, ob ein Pixel hell ist, sondern ob sein Rotkanal stärker ist als sowohl der Grün- als auch der Blaukanal.

Beispiel:

| R | G | B | Rot-Exzess |
|---:|---:|---:|---:|
| 200 | 20 | 10 | 180 |
| 150 | 100 | 80 | 50 |
| 100 | 110 | 90 | 0 |

Der Rot-Exzess ist ein Maß für die Dominanz des Rotkanals, nicht die absolute physikalische Lichtintensität.

### 4.2 Normierter Rotanteil

Zusätzlich wird berechnet:

\[
R_{\mathrm{Anteil}}=
\frac{R}{R+G+B}
\]

Bei einem vollständig schwarzen Pixel wird der Wert auf 0 gesetzt, damit keine Division durch null entsteht.

Ein Pixel erfüllt die Farbbedingung, wenn:

\[
R_{\mathrm{Anteil}}\geq 0{,}45
\]

Der Mindestrotanteil verhindert, dass überwiegend weiße oder andersfarbige helle Pixel allein aufgrund ihrer Helligkeit als LED erkannt werden.

## 5. Relative Schwellenwertbestimmung

### 5.1 Referenzwert

Das absolute Maximum ist empfindlich gegenüber einzelnen extrem hellen Pixeln. Deshalb wird stattdessen ein hohes Quantil des Rot-Exzess-Bildes verwendet.

Standard:

\[
P_{99{,}9}
\]

99,9 % der Pixelwerte liegen bei oder unter diesem Referenzwert.

### 5.2 Threshold

Der eigentliche Grenzwert wird berechnet als:

\[
T=0{,}20\cdot P_{99{,}9}
\]

Ein Pixel wird zunächst als LED-Pixel erkannt, wenn beide Bedingungen erfüllt sind:

\[
R_{\mathrm{Exzess}}>T
\]

und

\[
R_{\mathrm{Anteil}}\geq 0{,}45
\]

Die Pixelanzahl dieser ersten Erkennung wird als `LED_Pixel_vor_Filter` gespeichert.

**Wichtig:** Das Quantil reduziert den Einfluss einzelner extremer Pixel, beseitigt aber nicht den Einfluss von Umgebungslicht. Auch eine relative Schwelle kann sich zwischen Bildern verändern, wenn sich die Helligkeitsverteilung im Bild verändert.

## 6. Lokale Hotpixel-Erkennung

### 6.1 Grundidee

Ein Hotpixel ist hier ein Pixel, das deutlich heller als seine unmittelbare Umgebung ist.

Es wird kein allgemeiner Medianfilter auf das Bild angewendet. Stattdessen dient ein lokaler Median ausschließlich als Vergleichswert.

Für jeden Pixel wird zunächst der Median seiner 3 × 3-Nachbarschaft bestimmt:

\[
M_{\mathrm{lokal}}=\operatorname{Median}(3\times3)
\]

Anschließend wird die absolute Abweichung vom lokalen Median berechnet. Aus deren lokaler Medianverteilung ergibt sich die lokale MAD:

\[
MAD_{\mathrm{lokal}}=
\operatorname{Median}(|I-M_{\mathrm{lokal}}|)
\]

Die MAD wird mit 1,4826 auf eine robuste Standardabweichungsskala umgerechnet.

Ein Pixel ist ein Hotpixel-Kandidat, wenn:

\[
I-M_{\mathrm{lokal}}>
\max(40,\ 6\cdot1{,}4826\cdot MAD_{\mathrm{lokal}})
\]

Die Werte 40 und 6 sind einstellbare Startparameter.

### 6.2 Isolierte Hotpixel

Anschließend wird geprüft, ob ein Kandidat weitere Hotpixel-Kandidaten direkt in seiner 8er-Nachbarschaft besitzt.

- Kandidat ohne benachbarten Kandidaten: isoliert.
- Kandidat mit mindestens einem benachbarten Kandidaten: nicht isoliert.

Nur isolierte Kandidaten werden bei aktivem Filter aus der LED-Maske ausgeschlossen.

Das reduziert das Risiko, zusammenhängende helle Strukturen der LED zu entfernen.

### 6.3 Grenzen der Methode

Die Erkennung identifiziert lokale helle Ausreißer, nicht zweifelsfrei physikalische Sensor-Hotpixel. Auch JPEG-Artefakte, einzelne Reflexe oder sehr kleine reale Lichtstrukturen können als Kandidaten erkannt werden.

Deshalb werden sowohl die Anzahl aller Kandidaten als auch die Anzahl isolierter Kandidaten dokumentiert. Zusätzlich wird erfasst, wie viele isolierte Kandidaten tatsächlich in der vorläufigen LED-Maske lagen.

Der Filter kann über `hotpixel_filter_aktiv` deaktiviert werden. Die Diagnose der Kandidaten wird trotzdem durchgeführt.

## 7. Hintergrundrauschen

Eine echte Hintergrund-ROI wird nicht festgelegt. Das Programm kennt daher nicht mit Sicherheit, welche Bildbereiche ausschließlich Hintergrund darstellen.

Als Hintergrund-Proxy werden alle Pixel verwendet, die:

1. nicht zur vorläufig erkannten LED-Maske gehören und
2. keine isolierten Hotpixel sind.

Für deren Helligkeit (höchster RGB-Kanalwert) werden berechnet:

- Mittelwert
- Median
- Standardabweichung
- 99-%-Quantil

Zusätzlich werden Median und 99-%-Quantil des Rot-Exzesses erfasst.

Diese Werte beschreiben die Helligkeitsverteilung außerhalb der erkannten LED-Fläche. Sie sind eine Näherung für Hintergrundrauschen und Umgebungslicht, keine reine Messung des Sensorrauschens.

Schwache LED-Ausläufer, die den Threshold nicht überschreiten, können ebenfalls in diesen Bereich fallen. Das ist bei der Interpretation zu berücksichtigen.

## 8. Sättigung

Ein Pixel gilt als gesättigt, wenn mindestens einer seiner RGB-Kanäle den eingestellten Grenzwert erreicht oder überschreitet:

\[
\max(R,G,B)\geq250
\]

Dokumentiert werden:

- Anzahl gesättigter Pixel im gesamten Bild
- Anteil gesättigter Pixel am gesamten Bild in Prozent

Gesättigte Pixel enthalten keine zuverlässige Information mehr über die tatsächliche Intensitätsverteilung oberhalb des maximal darstellbaren Wertes.

## 9. CSV-Ausgabe

Die CSV-Datei wird mit Semikolon als Trennzeichen und UTF-8-BOM gespeichert. Das erleichtert das Öffnen in Excel unter Windows.

### Wichtige Spalten

| Spalte | Bedeutung |
|---|---|
| `LED_Pixel_vor_Filter` | erkannte LED-Pixel vor Hotpixel-Ausschluss |
| `LED_Pixel_nach_Filter` | LED-Pixel nach optionalem Ausschluss isolierter Hotpixel |
| `Hotpixel_Kandidaten` | alle lokal auffälligen Pixel |
| `Hotpixel_Isoliert` | Kandidaten ohne benachbarte Kandidaten |
| `Hotpixel_in_LED_Maske` | isolierte Kandidaten, die zunächst als LED erkannt wurden |
| `Hintergrund_Helligkeit_Std` | Standardabweichung der Helligkeit außerhalb der LED-Maske |
| `Hintergrund_Helligkeit_P99` | 99-%-Quantil der Hintergrund-Proxy-Helligkeit |
| `Hintergrund_RotExzess_P99` | 99-%-Quantil des Rot-Exzesses im Hintergrund-Proxy |
| `Saettigung_Pixel` | Anzahl gesättigter Pixel im Gesamtbild |
| `Saettigung_Prozent` | prozentualer Anteil gesättigter Pixel |

Die LED-Pixel vor und nach dem Filter sollten für die Fehlerbetrachtung gemeinsam betrachtet werden.

## 10. Interpretation und methodische Grenzen

Die gezählte Pixelanzahl ist eine thresholdabhängige zweidimensionale Messgröße. Sie ist nicht automatisch mit der physikalischen Fläche der LED oder der tatsächlichen Lichtleistung gleichzusetzen.

Für Vergleiche sollten insbesondere folgende Bedingungen konstant gehalten werden:

- Kamera und Objektiv
- Fokus, Blende, Belichtungszeit und ISO
- Weißabgleich und sonstige kamerainterne Bildverarbeitung
- Bildformat und möglichst identische Verarbeitung der JPEG-Dateien
- Positionierung der LED und Aufnahmebedingungen

Für die Fehlerbetrachtung sind besonders relevant:

1. Veränderung der Hintergrund-Proxy-Statistik zwischen Aufnahmen.
2. Anzahl der Hotpixel-Kandidaten und deren Anteil an der LED-Maske.
3. Unterschied zwischen LED-Pixelanzahl vor und nach dem Filter.
4. Anteil gesättigter Pixel.
5. Empfindlichkeit der Pixelanzahl gegenüber Änderungen des relativen Thresholds.

Die Messung sollte anhand einiger repräsentativer Bilder visuell kontrolliert werden. Insbesondere die Parameter für Rotanteil, Quantil und Hotpixel-Erkennung sind nicht ohne Prüfung als allgemein gültig anzusehen.
