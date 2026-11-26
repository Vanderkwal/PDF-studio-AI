# PDF Studio

Een kleine webapp (Gradio) om PDF's **volledig lokaal** om te zetten naar:

- **tekst** (Markdown + .txt) met [Marker](https://github.com/datalab-to/marker), ook voor scans en screenshots in een PDF;
- een **doorzoekbare PDF** met [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) (onzichtbare tekstlaag over scans en afbeeldingen);
- of **beide**: eerst OCRmyPDF, daarna Marker in snelle modus.

Gemaakt voor het verwerken van grote hoeveelheden studentenwerk (bv. verslagen met screenshots van contracten) zonder dat er iets naar de cloud gaat.

## Hoe het werkt

- `pdf-studio.py` start een webpagina op **poort 7880**.
- Elke taak krijgt een eigen map in `~/OCR/klaar/<datum uur>/` met `in/`, `pdf/`, `tekst/` en een `.zip` met alle resultaten.
- Het zware werk draait in een **apart werkproces** (`pdf-studio.py --werk …`), zodat de webpagina gesloten mag worden; voortgang komt in `~/OCR/log.txt`.
- Marker gebruikt de GPU. Vóór de start worden geladen Ollama-modellen uit het videogeheugen gehaald, en Marker weigert te starten als er al een andere GPU-taak loopt (`GPU_JOBS` in de code).
- OCRmyPDF probeert eerst `--redo-ocr` (bestaande tekst blijft, alleen afbeeldingen worden ingelezen) en valt bij weigering terug op `--force-ocr`.

## Vereisten

Getest op Ubuntu met een NVIDIA RTX 3060 (12 GB).

| Onderdeel | Installatie |
|---|---|
| Python-omgeving voor de webpagina (Gradio ≥ 4.40) | `pip install -r requirements-studio.txt` |
| Aparte conda-omgeving `marker` (Python 3.11) | `pip install -r requirements-marker.txt` |
| OCRmyPDF + talen | `sudo apt install ocrmypdf tesseract-ocr-nld tesseract-ocr-eng tesseract-ocr-fra` |
| Optioneel: Ollama | alleen om modellen uit het VRAM te halen |

Marker 2.x vraagt een aparte vLLM-server; daarom is hier **marker-pdf < 2** gekozen. Het pad naar Marker staat bovenaan in de code (`MARKER = ~/miniconda3/envs/marker/bin/marker`).

## Starten

```bash
python pdf-studio.py          # daarna http://localhost:7880
```

Als vaste dienst: pas gebruikersnaam en paden aan in `pdf-studio.service`, en dan

```bash
sudo cp pdf-studio.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now pdf-studio
```

Tip: zet `GRADIO_TEMP_DIR` op een map op de grote schijf (zie het servicebestand). Gradio kopieert uploads en downloads naar die map; in `/tmp` loopt die anders snel vol.

## Bekende beperkingen

- Beveiligde PDF's (met "wijzigen: nee") weigert OCRmyPDF; Marker (alleen lezen) lukt meestal wel.
- `--force_ocr` in Marker is grondig maar traag (± 8 s per pagina op een RTX 3060).
- Eén taak tegelijk.
