#!/usr/bin/env python3
"""PDF Studio: webpagina rond Marker (PDF -> tekst) en OCRmyPDF (doorzoekbare PDF). Poort 7880.

Starten als webpagina:   python pdf-studio.py
Intern (werkproces):     python pdf-studio.py --werk <jobmap> <modus> <grondig 0/1> <talen>
"""
import os, sys, signal, shutil, subprocess, zipfile, time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
BASIS = HOME / "OCR"
KLAAR = BASIS / "klaar"
LOG = BASIS / "log.txt"
MARKER = HOME / "miniconda3" / "envs" / "marker" / "bin" / "marker"
GPU_JOBS = "chatterbox-boek.py|clonepub-boek.py|vertaal-epub.py"

MODI = {
    "Tekst (Marker)": "tekst",
    "Doorzoekbare PDF (OCRmyPDF)": "pdf",
    "Beide: eerst doorzoekbare PDF, dan tekst (aanrader, sneller)": "beide",
}
TAALCODES = {"Nederlands": "nld", "Engels": "eng", "Frans": "fra"}


# ================================================================= werkproces
def zeg(*t):
    print(*t, flush=True)


def gpu_vrijmaken():
    try:
        uit = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=20).stdout
        for regel in uit.splitlines()[1:]:
            if regel.strip():
                subprocess.run(["ollama", "stop", regel.split()[0]], capture_output=True, timeout=20)
    except Exception:
        pass


def ocrmypdf(bron, doel, talen):
    basis = ["ocrmypdf", "-l", talen, "--output-type", "pdf", "--jobs", "4"]
    r = subprocess.run(basis + ["--redo-ocr", str(bron), str(doel)], capture_output=True, text=True)
    if r.returncode == 0:
        return True
    # Sommige PDF's (formulieren, digitale handtekening) weigeren --redo-ocr: dan elke pagina als beeld inlezen.
    zeg(f"      (gewone methode lukte niet, probeer grondige methode)")
    r = subprocess.run(basis + ["--force-ocr", str(bron), str(doel)], capture_output=True, text=True)
    if r.returncode == 0:
        return True
    fout = (r.stderr.strip().splitlines() or ["onbekende fout"])[-1]
    zeg(f"      ✗ mislukt: {fout}")
    return False


def marker(invoer, ruw, grondig):
    cmd = [str(MARKER), str(invoer), "--output_dir", str(ruw), "--disable_image_extraction", "--workers", "1"]
    if grondig:
        cmd.append("--force_ocr")
    env = dict(os.environ, TRITON_DEFAULT_FP_FUSION="1", PYTHONWARNINGS="ignore")
    return subprocess.run(cmd, env=env).returncode == 0


def werk(job, modus, grondig, talen):
    job = Path(job)
    inmap, pdfmap, tekstmap, ruw = job / "in", job / "pdf", job / "tekst", job / "marker-ruw"
    pdfs = sorted(inmap.glob("*.pdf"))
    zeg(f"{len(pdfs)} PDF('s) — map: {job}")
    t0 = time.time()

    bron_voor_marker = inmap
    if modus in ("pdf", "beide"):
        pdfmap.mkdir(exist_ok=True)
        zeg("\n== Doorzoekbare PDF maken (OCRmyPDF) ==")
        for i, p in enumerate(pdfs, 1):
            zeg(f"[{i}/{len(pdfs)}] {p.name}")
            if ocrmypdf(p, pdfmap / p.name, talen):
                zeg("      ✓ klaar")
        bron_voor_marker = pdfmap

    if modus in ("tekst", "beide"):
        if not MARKER.exists():
            zeg(f"✗ Marker niet gevonden op {MARKER}"); return
        tekstmap.mkdir(exist_ok=True)
        grondig = grondig and modus == "tekst"   # na OCRmyPDF zit de tekst er al in: snelle modus volstaat
        zeg(f"\n== Tekst maken (Marker, {'grondig: elke pagina inlezen' if grondig else 'snel'}) ==")
        zeg("Modellen laden duurt even; daarna verschijnt een voortgangsbalk.")
        gpu_vrijmaken()
        marker(bron_voor_marker, ruw, grondig)
        for md in sorted(ruw.glob("*/*.md")):
            shutil.copy(md, tekstmap / md.name)
            shutil.copy(md, tekstmap / (md.stem + ".txt"))
        zeg(f"      ✓ {len(list(tekstmap.glob('*.md')))} tekstbestand(en)")
        shutil.rmtree(ruw, ignore_errors=True)

    with zipfile.ZipFile(job / f"resultaten {job.name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(list(pdfmap.glob("*.pdf")) + list(tekstmap.glob("*"))):
            z.write(f, f"{f.parent.name}/{f.name}")
    zeg(f"\nKLAAR in {(time.time() - t0) / 60:.1f} min. Resultaten staan onderaan de pagina en in {job}")


if len(sys.argv) > 1 and sys.argv[1] == "--werk":
    werk(sys.argv[2], sys.argv[3], sys.argv[4] == "1", sys.argv[5])
    sys.exit(0)


# ================================================================= webpagina
import gradio as gr

for d in (BASIS, KLAAR):
    d.mkdir(parents=True, exist_ok=True)
JOB = {"proc": None, "map": None}


def bezig():
    p = JOB["proc"]
    return p is not None and p.poll() is None


def gpu_bezet():
    return subprocess.run(["pgrep", "-f", GPU_JOBS], capture_output=True).returncode == 0


def starten(bestanden, modus_label, grondig, talen):
    if bezig():
        return "Er loopt al een taak. Wacht tot ze klaar is of stop ze eerst."
    if not bestanden:
        return "Sleep eerst één of meer PDF's in het vak."
    modus = MODI[modus_label]
    if modus != "pdf" and gpu_bezet():
        return ("⚠️ Er loopt nog een luisterboek- of vertaaltaak die de grafische kaart gebruikt. "
                "Wacht tot die klaar is, of kies alleen **Doorzoekbare PDF** (dat gebruikt de kaart niet).")
    if not talen:
        return "Kies minstens één taal."
    job = KLAAR / datetime.now().strftime("%Y-%m-%d %H.%M.%S")
    (job / "in").mkdir(parents=True)
    for b in bestanden:
        bron = Path(b if isinstance(b, str) else b.name)
        shutil.copy(bron, job / "in" / bron.name)
    taalcode = "+".join(TAALCODES[t] for t in talen)
    if LOG.exists():
        LOG.replace(LOG.with_name("log-vorige.txt"))
    JOB["map"] = job
    JOB["proc"] = subprocess.Popen(
        [sys.executable, "-u", __file__, "--werk", str(job), modus, "1" if grondig else "0", taalcode],
        stdout=open(LOG, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    return f"Gestart met {len(bestanden)} PDF('s). Je mag deze pagina sluiten; het loopt door."


def stoppen():
    if bezig():
        os.killpg(JOB["proc"].pid, signal.SIGTERM)
        return "Gestopt."
    return "Er loopt niets."


def status():
    regels = []
    if LOG.exists():
        for r in LOG.read_text(errors="ignore").splitlines():
            r = r.split("\r")[-1].rstrip()
            if r and not any(x in r for x in ("Warning", "warning", "warn_once", "#define", "In file included",
                                               "from /", "~~~", "Downloading")):
                regels.append(r)
    kop = "⏳ Bezig…" if bezig() else "✅ Geen taak actief"
    job = JOB["map"] or max(KLAAR.glob("*"), default=None)
    files = []
    if job and not bezig():
        files = [str(p) for p in sorted(job.glob("*.zip")) + sorted((job / "pdf").glob("*.pdf"))
                 + sorted((job / "tekst").glob("*.md"))]
    return kop + "\n\n" + "\n".join(regels[-25:]), files


with gr.Blocks(title="PDF Studio") as demo:
    gr.Markdown("# 📄 PDF Studio\nPDF's van studenten omzetten naar **tekst** (voor Gemma) of naar een "
                "**doorzoekbare PDF** (ook de tekst in screenshots en scans). Alles blijft op de Victus.")
    with gr.Row():
        with gr.Column(scale=3):
            pdfs = gr.File(label="1. Sleep hier één of meer PDF's", file_types=[".pdf"], file_count="multiple")
        with gr.Column(scale=2):
            modus = gr.Radio(list(MODI), value=list(MODI)[2], label="2. Wat wil je terugkrijgen?")
            grondig = gr.Checkbox(value=True, label="Grondig: elke pagina opnieuw inlezen "
                                  "(alleen bij 'Tekst'; vangt screenshots op tekstpagina's, ±8 s per pagina)")
            talen = gr.CheckboxGroup(list(TAALCODES), value=["Nederlands", "Engels"], label="3. Talen in de documenten")
            with gr.Row():
                start = gr.Button("▶ Start", variant="primary")
                stop = gr.Button("■ Stop")
            melding = gr.Markdown()
    gr.Markdown("## Voortgang")
    log = gr.Textbox(lines=14, show_label=False)
    klaar = gr.File(label="Resultaten van de laatste taak (de .zip bevat alles)", file_count="multiple")

    start.click(starten, [pdfs, modus, grondig, talen], melding)
    stop.click(stoppen, None, melding)
    gr.Timer(3).tick(status, None, [log, klaar])
    demo.load(status, None, [log, klaar])

demo.queue().launch(server_name="0.0.0.0", server_port=7880, allowed_paths=[str(KLAAR)])
