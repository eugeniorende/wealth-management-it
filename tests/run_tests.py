#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_tests.py — test suite del plugin wealth-management-it.

Uso (dalla radice del plugin o da qualunque directory):
    python tests/run_tests.py

Filosofia: nessuna dipendenza oltre a quelle del plugin (numpy, openpyxl).
Ogni test è veloce e verifica una proprietà ROBUSTA (invariante, valore chiuso,
regressione di un bug reale), non l'output cosmetico. La suite protegge i
refactor: se passa, la meccanica di calcolo non è cambiata.
"""

import contextlib
import copy
import csv
import glob
import importlib.util
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

RISULTATI = []  # (nome, ok, dettaglio)


def asset(skill, nome):
    return os.path.join(SKILLS, skill, "assets", nome)


def carica_modulo(path):
    """Importa uno script (anche con trattini nel nome) come modulo; la sua cartella entra nel path
    per il tempo dell'import, così trova motore_bootstrap come quando viene lanciato."""
    spec = importlib.util.spec_from_file_location(
        os.path.basename(path).replace("-", "_").replace(".py", ""), path)
    mod = importlib.util.module_from_spec(spec)
    cartella = os.path.dirname(os.path.abspath(path))
    sys.path.insert(0, cartella)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(cartella)
    return mod


def run_script(path, *args, cwd=None, env=None):
    """Esegue uno script e ritorna (returncode, output). L'output è letto come UTF-8 (gli script lo
    forzano su stdout), così il test non dipende dalla console: su Windows sarebbe cp1252."""
    r = subprocess.run([sys.executable, path, *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                       cwd=cwd or os.path.dirname(path), env=env)
    return r.returncode, r.stdout + r.stderr


def run_script_split(path, *args, cwd=None, env=None):
    """Come run_script, ma con stdout e stderr separati: (returncode, stdout, stderr)."""
    r = subprocess.run([sys.executable, path, *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                       cwd=cwd or os.path.dirname(path), env=env)
    return r.returncode, r.stdout, r.stderr


def euro(testo, etichetta):
    """Estrae il primo importo in formato italiano ('€ 1.234' o '€ 1.234,56') che segue l'etichetta."""
    m = re.search(re.escape(etichetta) + r"[^€\n]*€\s*([\d.,]+)", testo)
    if not m:
        raise AssertionError(f"etichetta '{etichetta}' non trovata nell'output")
    return float(m.group(1).replace(".", "").replace(",", "."))


class Salta(Exception):
    """Il test non si può eseguire in questo ambiente (es. LibreOffice assente)."""


def test(nome):
    def deco(fn):
        def wrapped():
            try:
                fn()
                RISULTATI.append((nome, True, ""))
            except Salta as e:
                RISULTATI.append((nome, None, str(e)))
            except SystemExit as e:  # errore() di uno script importato in-process: è un test fallito, non la fine della suite
                RISULTATI.append((nome, False, f"SystemExit: {e}"))
            except Exception as e:  # noqa: BLE001 — un test fallito non ferma la suite
                RISULTATI.append((nome, False, f"{type(e).__name__}: {e}"))
        wrapped.__test__ = True
        wrapped.__nome__ = nome
        return wrapped
    return deco


# ═══════════════════════════ IGIENE DEL REPO ═══════════════════════════

@test("igiene: marketplace.json valido e coerente col plugin.json")
def t_marketplace():
    mk = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
    pl = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    assert mk.get("name") and mk.get("owner", {}).get("name"), "marketplace: name/owner mancanti"
    assert len(mk.get("plugins", [])) >= 1, "marketplace: nessun plugin elencato"
    voce = mk["plugins"][0]
    assert voce["name"] == pl["name"], "marketplace e plugin.json dichiarano nomi diversi"
    assert voce.get("source") == "./", "il plugin del marketplace deve puntare a './'"
    assert voce.get("version") == pl["version"], \
        f"versioni diverse: marketplace {voce.get('version')!r}, plugin.json {pl['version']!r}"


@test("igiene: plugin.json valido, SKILL.md < 500 righe, nessun tag cite nei deliverable")
def t_igiene():
    d = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    assert re.match(r"^\d+\.\d+\.\d+$", d.get("version", "")), "version non semver"
    assert isinstance(d.get("author"), dict) and d["author"].get("name"), \
        "author deve essere un oggetto {name, ...} (claude plugin validate lo richiede)"
    assert str(d.get("repository", "")).startswith("https://github.com/"), \
        "repository mancante o non è un URL GitHub"
    for skill in sorted(os.listdir(SKILLS)):
        p = os.path.join(SKILLS, skill, "SKILL.md")
        if os.path.exists(p):
            n = sum(1 for _ in open(p, encoding="utf-8"))
            assert n < 500, f"{skill}/SKILL.md ha {n} righe (limite 500)"
    for base, _, files in os.walk(ROOT):
        for f in files:
            if f.endswith(".md"):
                testo = open(os.path.join(base, f), encoding="utf-8").read()
                assert "antml:cite" not in testo, f"tag cite in {f}"


@test("igiene CI: i workflow che usano una pipe nei run girano con pipefail")
def t_pipefail():
    # Senza "shell: bash" GitHub usa `bash -e {0}`, senza pipefail: in
    # `comando | tee log` l'exit code è quello di tee e un fallimento passa verde.
    cartella = os.path.join(ROOT, ".github", "workflows")
    for nome in sorted(os.listdir(cartella)):
        righe = open(os.path.join(cartella, nome), encoding="utf-8").read().splitlines()
        con_pipe, blocco = [], None
        for riga in righe:
            rientro = len(riga) - len(riga.lstrip())
            if blocco is not None and riga.strip() and rientro <= blocco:
                blocco = None
            m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", riga)
            if m:
                if m.group(2)[:1] in ("|", ">"):
                    blocco = len(m.group(1))
                    continue
                comando = m.group(2)
            elif blocco is not None:
                comando = riga
            else:
                continue
            if re.search(r"(?<!\|)\|(?!\|)", comando):
                con_pipe.append(comando.strip())
        if con_pipe:
            testo = "\n".join(righe)
            assert re.search(r"^defaults:\s*\n\s+run:\s*\n\s+shell:\s*bash\s*$", testo, re.M), \
                f"{nome}: pipe senza pipefail ({con_pipe[0]!r}); aggiungere defaults.run.shell: bash"


@test("igiene: il README dichiara un solo conteggio dei test, uguale ai decoratori @test del runner")
def t_conteggio_test():
    # Lo storico (CHANGELOG.md, dalla 0.11.0 fuori dal README) cita i conteggi di allora
    # («Suite: 24 test»): ogni «N test» del README deve essere il numero dei decoratori
    # @test di questo file. Il conteggio vive in «## Test».
    sorgente = open(os.path.abspath(__file__), encoding="utf-8").read()
    decoratori = len(re.findall(r"^@test\(", sorgente, re.M))
    registrati = sum(1 for v in globals().values() if getattr(v, "__test__", False))
    assert decoratori == registrati, f"decoratori {decoratori} ≠ test registrati {registrati}"
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    conteggi = [int(n) for n in re.findall(r"\b(\d+) test\b", readme)]
    assert conteggi, "il README deve dichiarare il numero dei test (sezione «Test»)"
    assert all(n == decoratori for n in conteggi), \
        f"il README dice {sorted(set(conteggi))} test, i decoratori @test sono {decoratori}"
    assert len(conteggi) == 1, f"un solo conteggio dei test nel README, trovati {len(conteggi)}"


@test("igiene CI: i workflow mensile e di release usano una versione di Python della matrice di tests.yml")
def t_python_workflow():
    cartella = os.path.join(ROOT, ".github", "workflows")
    testi = {n: open(os.path.join(cartella, n), encoding="utf-8").read() for n in sorted(os.listdir(cartella))}
    m = re.search(r"python-version:\s*\[([^\]]+)\]", testi["tests.yml"])
    assert m, "tests.yml: matrice python-version non trovata"
    matrice = set(re.findall(r"[\d.]+", m.group(1)))
    assert "3.11" in matrice, "la matrice deve includere il minimo dichiarato nel README (3.11)"
    for nome, testo in testi.items():
        for v in re.findall(r'python-version:\s*"([\d.]+)"', testo):
            assert v in matrice, f"{nome}: Python {v} fuori dalla matrice {sorted(matrice)} di tests.yml"


@test("igiene CI: il check «test» chiesto dal ruleset riassume la matrice e Windows e fallisce se uno fallisce")
def t_check_ruleset():
    # Il ruleset di main e develop (24/10/2026) chiede i check «test» e «validate». I job della matrice si chiamano
    # «suite (3.11)» e «suite (3.14)»: senza un job che si chiami esattamente «test» la PR resterebbe bloccata
    # anche con la CI verde, e con un «test» saltato (needs falliti, senza !cancelled()) passerebbe con la CI rossa.
    ci = open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8").read()
    jobs = re.findall(r"^  ([\w-]+):\n", ci.split("\njobs:\n")[1], re.M)
    assert {"suite", "test-windows", "test", "validate"} <= set(jobs), jobs
    test = ci.split("\n  test:\n")[1].split("\n\n")[0]
    assert "if: ${{ !cancelled() }}" in test and "needs: [suite, test-windows]" in test, test
    righe = [r.strip() for r in test.split("run: |")[1].strip().splitlines()]
    # l'ultimo comando decide l'esito: entrambi i job devono essere «success», in AND e senza vie d'uscita
    assert righe[-1] == '[ "${{ needs.suite.result }}" = success ] && [ "${{ needs.test-windows.result }}" = success ]', righe
    assert not any("||" in r or r == "true" for r in righe), righe
    suite = ci.split("\n  suite:\n")[1].split("\n\n  #")[0]
    assert "matrix:" in suite and "RICHIEDI_LIBREOFFICE" in suite, "la matrice con LibreOffice è il job suite"
    # T17: il cruscotto si verifica in Chromium, obbligatorio nel job suite
    assert "RICHIEDI_BROWSER" in suite and "playwright==1.55.0" in suite, "Playwright fissato e obbligatorio nel job suite"
    assert "playwright install --with-deps chromium" in suite, "Chromium installato da Playwright nel job suite"


@test("igiene CI: le action dei workflow sono fissate per SHA completo")
def t_action_sha():
    # Supply chain: un tag (@v4) può essere spostato da chi controlla l'action, uno SHA no.
    # Dependabot aggiorna SHA e commento di versione.
    cartella = os.path.join(ROOT, ".github", "workflows")
    for nome in sorted(os.listdir(cartella)):
        for n, riga in enumerate(open(os.path.join(cartella, nome), encoding="utf-8"), 1):
            m = re.search(r"uses:\s*([^\s#]+)", riga)
            if m:
                assert re.search(r"@[0-9a-f]{40}$", m.group(1)), f"{nome}:{n}: action non fissata per SHA ({m.group(1)})"


@test("compilazione: tutti gli script Python compilano")
def t_compila():
    import py_compile
    trovati = 0
    for base, _, files in os.walk(SKILLS):
        for f in files:
            if f.endswith(".py"):
                py_compile.compile(os.path.join(base, f), doraise=True)
                trovati += 1
    assert trovati >= 10, f"attesi ≥10 script, trovati {trovati}"


# ══════════════════════ it-pianificazione (previdenza) ══════════════════════

@test("importa-previdenza: parser XML INPS su fixture (settimane, retribuzioni)")
def t_inps_parser():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    anag, righe = m.leggi_estratto_inps(os.path.join(FIXTURES, "estratto-inps-test.xml"))
    assert anag["Cognome"] == "ROSSI" and "nascita" in anag
    assert len(righe) == 2 and sum(r["settimane"] for r in righe) == 104
    assert abs(sum(r["retribuzione"] for r in righe) - 61000) < 0.01


@test("importa-previdenza: ricostruzione montante = formula replicata a mano")
def t_inps_montante():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    retrib = {2023: 30000.0, 2024: 31000.0}
    montante, nominali, _ = m.ricostruisci_montante(retrib, 2026)
    # replica indipendente della meccanica L.335/1995 con la stessa tabella tassi
    atteso = 0.0
    for anno in range(2023, 2027):
        atteso *= m.TASSI_CAPITALIZZAZIONE.get(anno, m.TASSO_CAP_DEFAULT)
        atteso += retrib.get(anno, 0.0) * m.ALIQUOTA_COMPUTO
    assert abs(montante - atteso) < 0.01, f"{montante} != {atteso}"
    assert abs(nominali - 61000 * m.ALIQUOTA_COMPUTO) < 0.01


@test("importa-previdenza: fondo su fixture + REGRESSIONE substring (obbligazionario ≠ azionario)")
def t_fondo():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    quote, nav, vers = m.leggi_storico_fondo(os.path.join(FIXTURES, "storico-fondo-test.csv"))
    val = {c: quote[c] * nav[c][1] for c in quote}
    assert abs(sum(val.values()) - 2000.0) < 0.01, f"montante fondo {sum(val.values())}"
    # regressione del bug reale: 'azionar' è sottostringa di 'obbligAZIONARio'
    pct_ob, _ = m.quota_azionaria("FONDO TEST COMPARTO OBBLIGAZIONARIO")
    pct_az, _ = m.quota_azionaria("FONDO TEST COMPARTO AZIONARIO")
    assert pct_ob == 0.05, f"obbligazionario → {pct_ob} (bug substring?)"
    assert pct_az == 0.90
    assert abs(sum(vers[2025].values()) - 2000.0) < 0.01


@test("proiezione-inps: valore chiuso via --set (formula annuità indipendente, PIL ≠ 0)")
def t_proiezione():
    rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"),
                         "--set", "MONTANTE_ATTUALE=100_000.0", "--set", "RAL_ATTUALE=30_000.0",
                         "--set", "ETA_ATTUALE=37.0", "--set", "ETA_PENSIONAMENTO=67.0",
                         "--set", "CRESCITA_REALE_RAL=0.0", "--set", "PIL_REALE=0.02",
                         "--set", "COEFF_ESPLICITO=0.05")
    assert rc == 0, out[-400:]
    assert "[override]" in out, "gli override applicati devono essere loggati"
    # verifica incrociata: lo script usa un loop, qui la formula chiusa dell'annuità.
    # Il PIL ≠ 0 rende osservabile la meccanica "l'ultimo anno non si rivaluta":
    # montante = 100k×1.02^30 + 9.900×(1.02^30 − 1)/0.02, pensione = montante × 5%.
    atteso = (100_000 * 1.02 ** 30 + 30_000 * 0.33 * ((1.02 ** 30 - 1) / 0.02)) * 0.05
    pens = euro(out, "PENSIONE LORDA ANNUA")
    assert abs(pens - atteso) <= 2, f"pensione {pens} != {atteso:.0f}"


# Decreto direttoriale Min. Lavoro-MEF del 16/10/2026, tabella allegata: età → (divisore, coefficiente)
DECRETO_COEFF_2027 = {
    57: (24.080, 0.04153), 58: (23.507, 0.04254), 59: (22.929, 0.04361), 60: (22.345, 0.04475), 61: (21.756, 0.04596),
    62: (21.163, 0.04725), 63: (20.565, 0.04863), 64: (19.963, 0.05009), 65: (19.357, 0.05166), 66: (18.747, 0.05334),
    67: (18.136, 0.05514), 68: (17.523, 0.05707), 69: (16.908, 0.05914), 70: (16.290, 0.06139), 71: (15.669, 0.06382)}


@test("proiezione-inps: coefficienti 2027-2028 del decreto 16/10/2026, 1/divisore, default di proiezione, riscatto e ponte")
def t_coefficienti_2027():
    pi = _modulo_previdenza("proiezione-inps.py")
    assert pi.COEFF_VIGENTI == {eta: c for eta, (_, c) in DECRETO_COEFF_2027.items()}, pi.COEFF_VIGENTI
    assert all(round(1 / d, 5) == c for d, c in DECRETO_COEFF_2027.values()), "un coefficiente non è 1/divisore"
    assert pi._BIENNIO_COEFF == "2027-2028" and not hasattr(pi, "COEFF_2025_2026")
    # Review Focus 5: 67 anni e 7 mesi, l'esempio della reference (5,6266%)
    assert abs(pi.coeff_vigente(67 + 7 / 12) - 0.0562658) < 5e-7, pi.coeff_vigente(67 + 7 / 12)
    tmp = tempfile.mkdtemp()
    try:
        j = os.path.join(tmp, "x.json")
        rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"), "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["coefficiente_trasformazione"] == 0.04723 and r["pensione_inps_lorda_annua"] == 29247.4, r
        assert "tabella 2027-2028 a 69 anni (5,914%)" in out and "2025-26" not in out, out[-900:]
        rc, out = run_script(asset("it-pianificazione", "riscatto-laurea.py"), "--json", j)
        assert rc == 0 and "tabella 2027-2028" in out and "2025-26" not in out, out[-900:]
        rc, out = run_script(asset("it-pianificazione", "ponte-pensione.py"), "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["costo_permanente_lordo_annuo"] == 19916.59, r["costo_permanente_lordo_annuo"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert _modulo_previdenza("ponte-pensione.py").COEFF_TRASFORMAZIONE == 0.047


@test("override --set: refuso su costante inesistente respinto con errore chiaro")
def t_override_refuso():
    rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"),
                         "--set", "COSTANTE_INESISTENTE=1")
    assert rc != 0, "un --set su costante inesistente deve fermare lo script"
    assert "sconosciuta" in out, out[-200:]


@test("montecarlo-pensione: run sui default, mediana simulata ≈ check deterministico")
def t_mc_pensione():
    rc, out = run_script(asset("it-pianificazione", "montecarlo-pensione.py"))
    assert rc == 0, out[-400:]
    det = euro(out, "montante FP deterministico")
    med = euro(out, "mediana simulata")
    dev = abs(det - med) / det
    assert dev < 0.20, f"mediana devia dal deterministico del {dev:.0%} (>20%)"


@test("serie storica: gli script la trovano anche lanciati dalla cartella di lavoro dell'utente")
def t_cwd_esterna():
    # REGRESSIONE F005: ponte e montecarlo-pensione aprivano rendimenti-storici.csv
    # rispetto alla cwd e andavano in FileNotFoundError fuori da assets/.
    tmp = tempfile.mkdtemp()
    try:
        for skill, nome, *args in (("it-pianificazione", "ponte-pensione.py"),
                                   ("it-pianificazione", "montecarlo-pensione.py"),
                                   ("it-pianificazione-obiettivi", "montecarlo-obiettivi.py",
                                    "--set", "MODELLO=bootstrap"),
                                   ("it-pianificazione-obiettivi", "decumulo-obiettivi.py")):
            rc, out = run_script(asset(skill, nome), *args, cwd=tmp)
            assert rc == 0, f"{nome} da una cartella esterna: {out[-300:]}"
            assert "serie storica non trovata" not in out, f"{nome}: serie storica non trovata"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═══════════════ T9: interfaccia comune degli script (F056, Windows, formati) ═══════════════

SCRIPT_CLI = [
    ("it-pianificazione", "proiezione-inps.py"),
    ("it-pianificazione", "montecarlo-pensione.py"),
    ("it-pianificazione", "netto-pensione.py"),
    ("it-pianificazione", "ponte-pensione.py"),
    ("it-pianificazione", "importa-previdenza.py"),
    ("it-pianificazione", "riscatto-laurea.py"),
    ("it-pianificazione-obiettivi", "aggiustamento-target.py"),
    ("it-pianificazione-obiettivi", "allocatore-capitale.py"),
    ("it-pianificazione-obiettivi", "asset-location-optimizer.py"),
    ("it-pianificazione-obiettivi", "capitale-umano.py"),
    ("it-pianificazione-obiettivi", "importa-composizione-etf.py"),
    ("it-pianificazione-obiettivi", "importa-rendimenti.py"),
    ("it-pianificazione-obiettivi", "look-through-portafoglio.py"),
    ("it-pianificazione-obiettivi", "decumulo-obiettivi.py"),
    ("it-pianificazione-obiettivi", "glidepath-obiettivi.py"),
    ("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"),
    ("it-rebalance", "ribilanciamento-multibroker.py"),
    ("it-revisione", "genera-cruscotto.py"),
    ("it-revisione", "genera-ips.py"),
    ("it-tax-optimization", "importa-estratto-broker.py"),
]
# argomenti con cui ogni script gira sui default (quelli con un input obbligatorio usano le fixture)
ARGOMENTI_DEFAULT = {
    "importa-previdenza.py": (os.path.join(FIXTURES, "estratto-inps-test.xml"),
                              os.path.join(FIXTURES, "storico-fondo-test.csv")),
    "importa-estratto-broker.py": (os.path.join(FIXTURES, "estratto-broker-test.csv"),),
    "genera-cruscotto.py": ("--from", os.path.join(FIXTURES, "cruscotto-allocatore.json")),
    "importa-composizione-etf.py": ("--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"),
                                    "--strumento", "ETF MSCI World"),
    "importa-rendimenti.py": (os.path.join(FIXTURES, "french-3-factors-sintetico.csv"),),
    "look-through-portafoglio.py": ("--composizione", os.path.join(FIXTURES, "composizione-look-through.csv"),
                                    "--posizioni", asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json")),
    "aggiustamento-target.py": ("--from", os.path.join(FIXTURES, "aggiustamento-glide.json"),
                                "--from", os.path.join(FIXTURES, "aggiustamento-capitale-umano.json")),
}
_OUTPUT_CP1252 = {}


def _tutti_gli_script_cp1252():
    """Ogni script lanciato una volta da una cartella esterna con una console cp1252 (come Windows);
    un solo giro per esecuzione della suite, riusato dai test sui formati."""
    if not _OUTPUT_CP1252:
        tmp = tempfile.mkdtemp()
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        try:
            for skill, nome in SCRIPT_CLI:
                rc, out = run_script(asset(skill, nome), *ARGOMENTI_DEFAULT.get(nome, ()), cwd=tmp, env=env)
                _OUTPUT_CP1252[nome] = (rc, out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return _OUTPUT_CP1252


@test("T9 interfaccia: ogni script ha --help (rc 0) e respinge un argomento ignoto con rc 2")
def t_cli_help():
    tutti = [asset(s, n) for s, n in SCRIPT_CLI]
    assert len(tutti) == 20 and all(os.path.exists(p) for p in tutti), tutti
    sorgenti = {os.path.basename(p): open(p, encoding="utf-8").read() for p in tutti}
    for path in tutti:
        nome = os.path.basename(path)
        rc, out = run_script(path, "--help")
        assert rc == 0 and "usage:" in out and "Traceback" not in out, f"{nome} --help: rc {rc}, {out[-300:]}"
        assert "-h, --help" in out, f"{nome}: --help senza l'aiuto di argparse"
        if "motore_bootstrap import" in sorgenti[nome] and "cli(" in sorgenti[nome]:
            assert "--set NOME=VALORE" in out and "costanti sovrascrivibili" in out, f"{nome}: --help senza l'elenco delle costanti"
        rc, out = run_script(path, "--argomento-ignoto", *ARGOMENTI_DEFAULT.get(nome, ()))
        assert rc == 2 and "usage:" in out and "Traceback" not in out, f"{nome} con un flag ignoto: rc {rc}, {out[-300:]}"
    # codice 1 per i dati, con «ERRORE:» su stderr e niente su stdout: file mancante (ogni script che legge un
    # file), costante --set sconosciuta o non numerica, file di output non scrivibile, foglio senza obiettivi
    def errore_pulito(path, *args, atteso="ERRORE:"):
        rc, so, se = run_script_split(path, *args)
        assert rc == 1, f"{os.path.basename(path)} {args}: rc {rc}, {so[-200:]} {se[-200:]}"
        assert se.lstrip().startswith("ERRORE:") and "ERRORE:" not in so and "Traceback" not in se, \
            f"{os.path.basename(path)} {args}: stdout «{so[-150:]}» stderr «{se[-300:]}»"
        assert atteso in se, f"{os.path.basename(path)} {args}: manca «{atteso}» in «{se[-300:]}»"
    OB = "it-pianificazione-obiettivi"
    for nome in ("glidepath-obiettivi.py", "montecarlo-obiettivi.py", "allocatore-capitale.py", "asset-location-optimizer.py"):
        errore_pulito(asset(OB, nome), "/non/esiste.xlsx", atteso="non trovato")
    vuoto = _excel_test([])
    for nome in ("glidepath-obiettivi.py", "montecarlo-obiettivi.py", "allocatore-capitale.py", "asset-location-optimizer.py"):
        errore_pulito(asset(OB, nome), vuoto, atteso="nessun obiettivo")
    shutil.rmtree(os.path.dirname(vuoto), ignore_errors=True)
    errore_pulito(asset("it-pianificazione", "importa-previdenza.py"), "/non/esiste.xml", atteso="non trovato")
    errore_pulito(asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-test.xml"), "/non/esiste.csv", atteso="non trovato")
    errore_pulito(asset("it-pianificazione", "netto-pensione.py"), "--set", "NON_ESISTE=1", atteso="sconosciuta")
    errore_pulito(asset("it-pianificazione", "proiezione-inps.py"), "--set", "RAL_ATTUALE=abc", atteso="non è un numero")
    errore_pulito(asset("it-pianificazione", "proiezione-inps.py"), "--json", "/non/esiste/x.json", atteso="impossibile scrivere")
    errore_pulito(asset("it-revisione", "genera-ips.py"), os.path.join(tempfile.gettempdir(), "cartella-inesistente", "x.docx"), atteso="impossibile scrivere")
    errore_pulito(asset("it-tax-optimization", "importa-estratto-broker.py"), "/non/esiste.csv", atteso="non trovato")
    errore_pulito(asset("it-pianificazione-obiettivi", "importa-composizione-etf.py"), "--file", "/non/esiste.csv",
                  "--strumento", "X", atteso="non trovato")
    errore_pulito(asset("it-pianificazione-obiettivi", "look-through-portafoglio.py"), "--composizione", "/non/esiste.csv",
                  "--posizioni", "/non/esiste.json", atteso="non trovato")
    # niente abbreviazioni dei flag: «--se» non è «--set»
    rc, out = run_script(asset("it-pianificazione", "netto-pensione.py"), "--se", "RAL_FINALE_LORDA=1")
    assert rc == 2 and "usage:" in out, (rc, out[-200:])


@test("T9 interfaccia: tutti gli script girano da una cartella esterna con una console cp1252 (Windows)")
def t_cli_utf8():
    # Prima della 0.11 undici script su tredici andavano in UnicodeEncodeError su «€», «→» e «≈» su qualsiasi
    # output, gli altri due (genera-ips, importa-estratto-broker) su percorsi specifici
    # con stdout in cp1252: ogni script forza l'UTF-8 (sys.stdout.reconfigure) prima di stampare.
    for nome, (rc, out) in _tutti_gli_script_cp1252().items():
        assert rc == 0, f"{nome} da una cartella esterna con cp1252: rc {rc}, {out[-400:]}"
        assert "UnicodeEncodeError" not in out and "Traceback" not in out, f"{nome}: {out[-400:]}"
        assert "serie storica non trovata" not in out, f"{nome}: serie storica non trovata"
        # lo stdout resta UTF-8: ogni script stampa almeno un «€» (l'importatore della composizione, che non
        # stampa importi, una «à»), e senza reconfigure il carattere uscirebbe in cp1252 (qui decodificato
        # come «\ufffd») anche dove non va in crash
        carattere = "à" if nome in ("importa-composizione-etf.py", "importa-rendimenti.py") else "€"
        assert carattere in out and "\ufffd" not in out, f"{nome}: stdout non UTF-8 ({out[:200]!r})"
    # nessuna open() senza encoding negli script e nel runner: su Windows leggerebbero in cp1252
    cartelle = [os.path.join(SKILLS, s, "assets") for s in sorted(os.listdir(SKILLS))] + \
               [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "tests")]
    senza = []
    for cartella in cartelle:
        for f in sorted(os.listdir(cartella)) if os.path.isdir(cartella) else []:
            if f.endswith(".py"):
                righe = open(os.path.join(cartella, f), encoding="utf-8").read().splitlines()
                for n, riga in enumerate(righe, 1):
                    chiamata = riga + " " + (righe[n] if n < len(righe) else "")   # argomenti anche a capo
                    if re.search(r"\bopen\(", riga) and "encoding=" not in chiamata and "rb" not in chiamata \
                            and "def " not in riga and not riga.strip().startswith(("#", "assert")):
                        senza.append(f"{f}:{n}")
    assert not senza, f"open() senza encoding (su Windows leggerebbero in cp1252): {senza}"


@test("T9 formati: importi e percentuali in formato italiano in tutti gli script (punto migliaia, virgola decimali)")
def t_formati_italiani():
    # Nei sorgenti nessun format spec anglosassone («{x:,.0f}», «{x:.1%}»): si passa da numero()/pct()
    # («{x:.1f}» con decimali è anglosassone anche senza «%»: «12.6 punti»; «.0f» non ha decimali e resta)
    anglo = re.compile(r":[<>^]?\+?\d*,\.?\d*[fd]?\}|:[<>^]?\+?\d*\.\d%\}|:[<>^]?\+?\d*\.[1-9]\d*f\}")
    for skill, nome in SCRIPT_CLI + [("it-pianificazione", "motore_bootstrap.py")]:
        for n, riga in enumerate(open(asset(skill, nome), encoding="utf-8"), 1):
            if anglo.search(riga) and ".replace(" not in riga and "--set" not in riga:
                raise AssertionError(f"{nome}:{n}: format spec anglosassone: {riga.strip()[:100]}")
    # Negli output nessun «€ 1,234» né «7.0%»; valori chiusi sui default
    for nome, (rc, out) in _tutti_gli_script_cp1252().items():
        assert rc == 0, nome
        m = re.search(r"€\s?\d{1,3},\d{3}\b", out)
        assert not m, f"{nome}: importo anglosassone «{m.group(0)}»"
        m = re.search(r"\d\.\d+%", out)
        assert not m, f"{nome}: percentuale col punto «{m.group(0)}»"
    out = _tutti_gli_script_cp1252()["proiezione-inps.py"][1]
    assert "RAL: € 36.000 oggi" in out and "+1,5%/anno" in out and "PIL reale +0,5%" in out, out[:600]
    out = _tutti_gli_script_cp1252()["ribilanciamento-multibroker.py"][1]
    assert "VENDI €8.000 azionario/diverso @ Fineco" in out and "68,0%" in out and "patrimonio €100.000" in out, out[:900]
    out = _tutti_gli_script_cp1252()["decumulo-obiettivi.py"][1]
    assert re.search(r"€\s*\d{1,3}\.\d{3}\s+\d+,\d%\s+\d+,\d%", out), "decumulo: tabella di sensibilità non in formato italiano"
    motore = carica_modulo(asset("it-pianificazione", "motore_bootstrap.py"))
    assert motore.numero(1234567.891, 2) == "1.234.567,89" and motore.numero(-0.5, 1) == "-0,5"
    assert motore.euro(-1234.4) == "-€1.234" and motore.euro(999.5) == "€1.000" and motore.euro(0) == "€0"
    assert motore.pct(0.125) == "12,5%" and motore.pct(0.0712, 1, segno=True) == "+7,1%" and motore.pct(1, 0) == "100%"


@test("T9 formati: CSV degli ordini apribile in Excel italiano (BOM, «;», virgola decimale), importi invariati")
def t_csv_italiano():
    import csv
    m, p = _ribilancia()
    tmp = tempfile.mkdtemp()
    try:
        (path, n), = m.scrivi_csv_per_broker(m.genera_ordini(p), tmp)
        grezzo = open(path, "rb").read()
        assert grezzo.startswith(b"\xef\xbb\xbf"), "senza BOM Excel apre il CSV in cp1252 e sporca «€»"
        testo = grezzo.decode("utf-8-sig")
        assert testo.splitlines()[0] == ";".join(m.CAMPI_CSV), testo.splitlines()[0]
        assert re.search(r"^Fineco;VENDITA;azionario;reddito_diverso;;8000,00;3200,00;0,00;3200,00;", testo, re.M), testo
        assert not re.search(r"\d\.\d\d;", testo), "importi con il punto decimale"
        with open(path, encoding="utf-8-sig", newline="") as f:
            righe = list(csv.DictReader(f, delimiter=";"))
        assert [r["operazione"] for r in righe] == ["VENDITA", "ACQUISTO", "ACQUISTO", "NOTA"], righe
        assert sum(float(r["importo_eur"].replace(",", ".")) for r in righe[:-1]) == 16000, righe
        assert "€3.200" in righe[0]["nota"], righe[0]["nota"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ══════════════════════ previdenza (T5, T4, T6) ══════════════════════

def _modulo_previdenza(nome):
    """Importa uno script di it-pianificazione/assets (importano motore_bootstrap dalla loro cartella)."""
    cartella = os.path.join(SKILLS, "it-pianificazione", "assets")
    sys.path.insert(0, cartella)
    try:
        return carica_modulo(os.path.join(cartella, nome))
    finally:
        sys.path.remove(cartella)


def riga_estratto_in_coda(testo, anno, settimane, retribuzione, tipo=None):
    """Copia di un estratto INPS con una RigaContributi in più in fondo all'elenco, sulla forma dell'ultima riga
    (con tipo, un altro TipoContribuzione)."""
    inizio = testo.rindex("<RigaContributi>")
    fine = testo.index("</RigaContributi>", inizio) + len("</RigaContributi>")
    riga = testo[inizio:fine]
    riga = re.sub(r"<Anno>\d{4}</Anno>", f"<Anno>{anno}</Anno>", riga)
    riga = re.sub(r"(<ContributiUtiliCalcolo>)\d+", rf"\g<1>{settimane}", riga)
    riga = re.sub(r"(<RetribuzioneEuro>)[\d.,]+", rf"\g<1>{retribuzione}", riga)
    if tipo is not None:
        riga = re.sub(r"(<TipoContribuzione>)[^<]*", rf"\g<1>{tipo}", riga)
    return testo[:fine] + "\n      " + riga + testo[fine:]


def togli_anno_estratto(testo, anno):
    """Copia di un estratto INPS senza le RigaContributi che finiscono nell'anno dato (un anno di calendario mancante)."""
    righe = [m for m in re.finditer(r"\s*<RigaContributi>.*?</RigaContributi>", testo, re.S)
             if f"<Anno>{anno}</Anno></PeriodoAl>" in m.group(0)]
    assert righe, anno
    for m in reversed(righe):
        testo = testo[:m.start()] + testo[m.end():]
    return testo


def _per_etichetta(ws, testo, col="B"):
    """Valore della colonna col nella riga la cui etichetta in A contiene testo (layout-indipendente)."""
    for r in range(1, ws.max_row + 1):
        if testo.lower() in str(ws[f"A{r}"].value or "").lower():
            return ws[f"{col}{r}"].value
    raise AssertionError(f"{ws.title}: nessuna riga con etichetta «{testo}»")


_VARIANTI = {}


def _varianti(skill, nome_xlsx, varianti):
    """Copie ricalcolate di un xlsx con input modificati, una sola volta per suite.

    varianti: {nome: {(foglio, cella): valore}} → {nome: workbook data_only}.
    Le copie sono temporanee: l'originale non viene mai salvato con openpyxl."""
    from openpyxl import load_workbook
    chiave = (skill, nome_xlsx, repr(sorted((k, sorted(v.items())) for k, v in varianti.items())))
    if chiave not in _VARIANTI:
        mod = ricalcolatore()
        tmp = tempfile.mkdtemp()
        try:
            percorsi = []
            for nome, celle in varianti.items():
                wb = load_workbook(asset(skill, nome_xlsx))
                for (foglio, cella), v in celle.items():
                    wb[foglio][cella] = v
                percorsi.append(os.path.join(tmp, f"{nome}.xlsx"))
                wb.save(percorsi[-1])
            prodotti = mod.ricalcola(percorsi, os.path.join(tmp, "out"))
            _VARIANTI[chiave] = {n: load_workbook(p, data_only=True) for n, p in zip(varianti, prodotti)}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return _VARIANTI[chiave]


def _pensione_contributiva(m0, ral, g, r, n, massimale, aliquota, coeff):
    """Replica indipendente della meccanica L. 335/1995 in euro di oggi: il montante si rivaluta
    al PIL reale r, il contributo dell'anno entra senza rivalutazione, la retribuzione oltre il
    massimale non versa contributi."""
    m = m0
    for t in range(n):
        m = m * (1 + r) + min(ral * (1 + g) ** t, massimale) * aliquota
    return m * coeff


def _coeff_excel(wb, eta):
    c = wb["Coefficienti"]
    return next(c[f"C{r}"].value for r in range(5, 20) if c[f"A{r}"].value == eta)


def _montante_stimato(ral, g, r, anzianita, massimale, aliquota):
    """Replica indipendente della stima di Pubblica!E5 (montante al 31/12 dell'anno scorso):
    la retribuzione dell'anno −k è RAL/(1+g)^k, il massimale è costante in euro di oggi
    (L. 335/1995 art. 2 c. 18: rivalutato sui prezzi) e il contributo dell'anno −k si è
    rivalutato k−1 volte (il contributo dell'anno scorso non ancora)."""
    return sum(min(ral / (1 + g) ** k, massimale) * aliquota * (1 + r) ** (k - 1)
               for k in range(1, int(anzianita) + 1))


PP = ("it-pianificazione", "proiezione-pensione.xlsx")
VARIANTI_PP = {"ral150k": {("Input", "B10"): 150_000, ("Input", "B12"): 0.0},
               "ral150k_g": {("Input", "B10"): 150_000, ("Input", "B12"): 0.015},
               "ral8k": {("Input", "B10"): 8_000},
               # coefficiente congelato: le colonne degli Scenari restano ordinate (offset dalla Base)
               "decadimento_zero": {("Input", "B18"): 0.0}}


@test("proiezione-pensione.xlsx: Pubblica in euro di oggi = proiezione-inps.py (PIL reale, massimale, contributo dell'anno)")
def t_pubblica_vs_script():
    # REGRESSIONE F013/F002: Pubblica!F rivalutava anche il contributo dell'anno, il PIL era
    # nominale (1,8%) su una RAL reale, e né l'Excel né lo script applicavano il massimale.
    from openpyxl import load_workbook
    inps = _modulo_previdenza("proiezione-inps.py")
    base = load_workbook(xlsx_ricalcolati()[asset(*PP)], data_only=True)
    assert base["Input"]["B16"].value == inps.PIL_REALE, \
        f"PIL dell'Excel {base['Input']['B16'].value} ≠ PIL_REALE di proiezione-inps.py {inps.PIL_REALE}"
    var = _varianti(*PP, VARIANTI_PP)
    for nome, wb in (("default", base), ("ral150k", var["ral150k"]), ("ral150k_g", var["ral150k_g"])):
        i, p = wb["Input"], wb["Pubblica"]
        massimale = _per_etichetta(i, "Massimale contributivo")
        n = int(i["B6"].value - i["B5"].value)
        # REGRESSIONE (revisione T5): E5 applicava il massimale alla RAL di oggi e poi lo
        # deflazionava con la RAL, e rivalutava anche il contributo dell'anno scorso
        assert not i["B14"].value, f"{nome}: la variante deve usare la stima del montante"
        stima = _montante_stimato(i["B10"].value, i["B12"].value, i["B16"].value, i["B11"].value,
                                  massimale, i["B13"].value)
        assert abs(p["E5"].value - stima) <= 1e-6 * stima, \
            f"{nome}: Pubblica!E5 = {p['E5'].value:,.2f}, stima anno per anno col massimale = {stima:,.2f}"
        atteso = _pensione_contributiva(p["E5"].value, i["B10"].value, i["B12"].value, i["B16"].value,
                                        n, massimale, i["B13"].value, p["B60"].value)
        assert abs(p["B61"].value - atteso) <= 1e-6 * atteso, \
            f"{nome}: Pubblica!B61 = {p['B61'].value:,.2f}, meccanica L. 335/1995 = {atteso:,.2f}"
        sets = (f"MONTANTE_ATTUALE={p['E5'].value!r}", f"RAL_ATTUALE={float(i['B10'].value)!r}",
                f"ETA_ATTUALE={float(i['B5'].value)!r}", f"ETA_PENSIONAMENTO={float(i['B6'].value)!r}",
                f"CRESCITA_REALE_RAL={float(i['B12'].value)!r}", f"PIL_REALE={float(i['B16'].value)!r}",
                f"COEFF_ESPLICITO={p['B60'].value!r}", f"MASSIMALE_CONTRIBUTIVO={float(massimale)!r}")
        rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"),
                             *[x for s in sets for x in ("--set", s)])
        assert rc == 0, out[-300:]
        pens = euro(out, "PENSIONE LORDA ANNUA")
        assert abs(pens - p["B61"].value) <= 1.0, f"{nome}: script {pens:,.0f} ≠ Excel {p['B61'].value:,.0f}"
    p = _varianti(*PP, VARIANTI_PP)["ral150k"]["Pubblica"]
    assert abs(p["D5"].value - 122_295 * 0.33) < 0.01, f"RAL 150k: contributo {p['D5'].value:,.2f} senza massimale"
    # lo script da solo, valore chiuso: 30 anni sopra il massimale, PIL 0, coefficiente 5%
    rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"),
                         "--set", "MONTANTE_ATTUALE=0.0", "--set", "RAL_ATTUALE=150_000.0",
                         "--set", "ETA_ATTUALE=37.0", "--set", "ETA_PENSIONAMENTO=67.0",
                         "--set", "CRESCITA_REALE_RAL=0.0", "--set", "PIL_REALE=0.0",
                         "--set", "COEFF_ESPLICITO=0.05")
    assert rc == 0, out[-300:]
    assert abs(euro(out, "PENSIONE LORDA ANNUA") - 30 * 122_295 * 0.33 * 0.05) <= 1, out[-500:]


@test("proiezione-pensione.xlsx: IRPEF, addizionali e netto di Pubblica = netto_pensionato() di netto-pensione.py")
def t_pubblica_netto():
    # Deliverable T5: Pubblica!B63:B66 ricostruite dallo script sugli stessi input, anche sotto
    # la no tax area (addizionali dovute solo se c'è IRPEF, come nello script).
    from openpyxl import load_workbook
    netto = _modulo_previdenza("netto-pensione.py")
    base = load_workbook(xlsx_ricalcolati()[asset(*PP)], data_only=True)
    for nome, wb in (("default", base), ("ral8k", _varianti(*PP, VARIANTI_PP)["ral8k"])):
        p = wb["Pubblica"]
        lorda = p["B61"].value
        n, irpef, addiz = netto.netto_pensionato(lorda, 0.02, 0.0)
        assert abs(max(0.0, p["B63"].value - p["B64"].value) - irpef) < 0.01, f"{nome}: IRPEF netta"
        assert abs(p["B65"].value - addiz) < 0.01, f"{nome}: addizionali {p['B65'].value:.2f} ≠ {addiz:.2f} (lorda {lorda:,.0f})"
        assert abs(p["B66"].value - n) < 0.01, f"{nome}: netto {p['B66'].value:,.2f} ≠ {n:,.2f}"


@test("proiezione-pensione.xlsx: Scenari in euro di oggi, Base = fogli di calcolo, parametri di colonna usati davvero")
def t_scenari_reali():
    # REGRESSIONE F013: spesa target inflazionata contro pensione in euro di oggi (il gap cambiava
    # segno) e righe crescita RAL / PIL / rendimento decorative. Anche sopra il massimale
    # (revisione T5): con i default il tetto di B11/D11 non scatta mai.
    from openpyxl import load_workbook
    base = load_workbook(xlsx_ricalcolati()[asset(*PP)], data_only=True)
    netto = _modulo_previdenza("netto-pensione.py")
    var = _varianti(*PP, VARIANTI_PP)
    for nome, wb in (("default", base), ("ral150k", var["ral150k"]), ("decadimento_zero", var["decadimento_zero"])):
        s, i, p = wb["Scenari"], wb["Input"], wb["Pubblica"]
        for col in "BCD":
            assert abs(s[f"{col}18"].value - i["B39"].value) < 0.01, \
                f"{nome}: Scenari!{col}18 = {s[f'{col}18'].value:,.0f}: la spesa target va in euro di oggi ({i['B39'].value:,.0f})"
        for riga, (foglio, cella) in ((11, ("Pubblica", "B61")), (12, ("Pubblica", "B66")),
                                      (13, ("Complementare", "B58")), (14, ("Complementare", "B61")),
                                      (15, ("Complementare", "B62"))):
            assert abs(s[f"C{riga}"].value - wb[foglio][cella].value) < 0.01, \
                f"{nome}: Base Scenari!C{riga} ≠ {foglio}!{cella}"
        n = int(i["B6"].value - i["B5"].value)
        massimale = _per_etichetta(i, "Massimale contributivo")
        coeff = _coeff_excel(wb, i["B6"].value)
        for col in "BD":
            g, r, d, rend = (s[f"{col}{k}"].value for k in (5, 6, 8, 9))
            atteso = _pensione_contributiva(p["E5"].value, i["B10"].value, g, r, n, massimale, i["B13"].value,
                                            coeff * (1 - d) ** (n / 2))
            assert abs(s[f"{col}11"].value - atteso) <= 1e-6 * atteso, \
                f"{nome}: Scenari!{col}11 = {s[f'{col}11'].value:,.0f}, ricalcolo con i parametri di colonna = {atteso:,.0f}"
            assert abs(s[f"{col}12"].value - netto.netto_pensionato(atteso, 0.02, 0.0)[0]) < 0.01, \
                f"{nome}: Scenari!{col}12"
            fondo = _fondo_scenario(wb, g, rend, n)
            assert abs(s[f"{col}13"].value - fondo) <= 1e-6 * fondo, \
                f"{nome}: Scenari!{col}13 = {s[f'{col}13'].value:,.0f}, fondo col rendimento di colonna = {fondo:,.0f}"
        assert s["B11"].value < s["C11"].value < s["D11"].value and s["B13"].value < s["C13"].value < s["D13"].value, nome


def _fondo_scenario(wb, g, rend, n):
    """Montante del fondo (foglio Complementare) ricalcolato con crescita RAL g e rendimento rend."""
    i = wb["Input"]
    dovuto = _per_etichetta(i, "Contributo dovuto lavoratore")
    m = i["B22"].value * i["B21"].value + i["B25"].value   # il saldo TFR entra solo se conferito
    for t in range(n):
        ral = i["B10"].value * (1 + g) ** t
        m = m * (1 + rend) + ral * (0.0691 * i["B21"].value + i["B27"].value + dovuto) + i["B26"].value
    return m


def _estratto_inps_xml(retrib_per_anno, path):
    """Estratto conto INPS sintetico: una riga di 52 settimane per anno."""
    righe = "".join(
        f"<RigaContributi><PeriodoDal><Giorno>01</Giorno><Mese>01</Mese><Anno>{a}</Anno></PeriodoDal>"
        f"<PeriodoAl><Giorno>31</Giorno><Mese>12</Mese><Anno>{a}</Anno></PeriodoAl>"
        f"<TipoContribuzione>Lavoro dipendente</TipoContribuzione><ContributiUtiliCalcolo>52</ContributiUtiliCalcolo>"
        f"<RetribuzioneEuro>{r}</RetribuzioneEuro><Descrizione>AZIENDA TEST SRL</Descrizione></RigaContributi>"
        for a, r in sorted(retrib_per_anno.items()))
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?><EstrattoConto><DatiAnagrafici><Cognome>ROSSI</Cognome>'
                '<Nome>MARIO</Nome></DatiAnagrafici><RegimeGenerale><Contributi>' + righe +
                '</Contributi></RegimeGenerale></EstrattoConto>')


@test("importa-previdenza: tassi di capitalizzazione ufficiali 1996-2026, solo contributi dal 1996, avvisi veri")
def t_tassi_capitalizzazione():
    # REGRESSIONE F062: tabella limitata al 2021-2025, default 1,01 per gli anni precedenti
    # (sottostima ~8% per chi ha iniziato a fine anni '90) e anche per l'anno in corso, non pubblicato.
    # Revisione T5: i contributi prima del 1996 entravano nel montante e si rivalutavano (×2,31)
    # mentre l'avviso diceva il contrario, e l'avviso perdeva il primo anno (carriera dal 1995: nessuno).
    ufficiali = {  # nota ISTAT prot. 2582754/26 del 16/10/2026 (lavoro.gov.it), serie allegata; 2014 e 2021 a 1,
                   # 2022 con recupero (DL 65/2015 art. 5)
        1996: 1.062054,
        1997: 1.055871, 1998: 1.053597, 1999: 1.056503, 2000: 1.051781, 2001: 1.047781, 2002: 1.043698,
        2003: 1.041614, 2004: 1.039272, 2005: 1.040506, 2006: 1.035386, 2007: 1.033937, 2008: 1.034625,
        2009: 1.033201, 2010: 1.017935, 2011: 1.016165, 2012: 1.011344, 2013: 1.001643, 2014: 1.000000,
        2015: 1.005058, 2016: 1.004684, 2017: 1.005205, 2018: 1.013478, 2019: 1.018254, 2020: 1.019199,
        2021: 1.000000, 2022: 1.009756, 2023: 1.023082, 2024: 1.036622, 2025: 1.040445, 2026: 1.063359}
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    for anno, tasso in ufficiali.items():
        assert m.TASSI_CAPITALIZZAZIONE.get(anno) == tasso, f"tasso {anno}: {m.TASSI_CAPITALIZZAZIONE.get(anno)} ≠ {tasso}"
    retrib = {a: 30_000.0 for a in range(1998, 2026)}
    montante, _, mancanti = m.ricostruisci_montante(retrib, 2026)
    atteso = 0.0
    for anno in range(1998, 2027):  # il 2026 ha il suo tasso: il montante al 31/12/2025 si rivaluta
        atteso = atteso * ufficiali.get(anno, 1.0) + retrib.get(anno, 0.0) * 0.33
    assert abs(montante - atteso) < 0.01, f"montante {montante:,.2f} ≠ {atteso:,.2f}"
    assert mancanti == [], f"anni senza tasso pubblicato: {mancanti}"
    # Review Focus 4: nel 2027, prima del tasso 2027, il montante resta quello del 31/12/2026
    montante_2027, _, mancanti = m.ricostruisci_montante(retrib, 2027)
    assert mancanti == [2027] and abs(montante_2027 - montante) < 0.01, (mancanti, montante_2027)
    # posizione mista: le retribuzioni prima del 1996 non entrano nel montante contributivo
    # (L. 335/1995 art. 1 c. 12-13: quota retributiva), né come nominali né rivalutate
    dal96 = {a: 30_000.0 for a in range(1996, 2026)}
    solo96, nom96, _ = m.ricostruisci_montante(dal96, 2026)
    for prima in ({1995: 25_000.0}, {1994: 30_000.0}, {a: 20_000.0 for a in range(1990, 1996)}):
        misto, nom, _ = m.ricostruisci_montante({**prima, **dal96}, 2026)
        assert abs(misto - solo96) < 0.01 and abs(nom - nom96) < 0.01, \
            f"{sorted(prima)}: montante {misto:,.2f} ≠ {solo96:,.2f} dei soli contributi dal 1996"
    # l'anno corrente si fissa con --set: il test non dipende dalla data in cui gira
    P, X = asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-test.xml")
    rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2026")
    assert rc == 0 and "non ancora pubblicat" not in out and "sono i primi anni" not in out, out[-600:]
    assert "prima del 1996" not in out, "carriera dal 2023: nessun avviso sugli anni prima del 1996"
    rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2027")
    assert rc == 0 and "tasso 2027 non ancora pubblicato" in out and "31/12/2026" in out, out[-600:]
    # Review Focus 3: un valore che non è un anno
    for cattivo in ("ANNO_CORRENTE=1990", "ANNO_CORRENTE=2026.5", "ANNO_CORRENTE='prossimo'"):
        rc, so, se = run_script_split(P, X, "--set", cattivo)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "ANNO_CORRENTE" in se and "Traceback" not in se, (cattivo, se[-200:])
    # revisione finale dell'ondata 0, M-5: un anno prima delle retribuzioni dell'estratto le lascia fuori, e lo script lo dice
    rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2023")
    avviso = next((r for r in out.splitlines() if "restano fuori dal montante" in r), "")
    assert rc == 0 and "2024" in avviso and "2023" in avviso, out[-600:]
    assert euro(out, "MONTANTE CONTRIBUTIVO RICOSTRUITO") == 9900, "solo il 2023: 30.000 × 33%"
    rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2024")
    assert rc == 0 and "restano fuori dal montante" not in out, out[-600:]
    # M-1: il marcatore di novembre copre la serie ISTAT riletta sull'allegato; la regola del DL 65/2015 resta a ottobre
    commento = " ".join(open(P, encoding="utf-8").read().split("TASSI_CAPITALIZZAZIONE = {")[0][-900:].replace("#", " ").split())
    m_istat = re.search(r"nota ISTAT prot\. 2582754/26 del 16/10/2026[^—]*— Verificato: 2026-11", commento)
    assert m_istat and "DL 65/2015" not in m_istat.group(0), commento
    assert re.search(r"DL 65/2015 — Verificato: 2026-10", commento), commento
    tmp = tempfile.mkdtemp()
    try:
        for inizio, intervallo in ((1995, "(1995,"), (1990, "(1990-1995,")):
            xml = os.path.join(tmp, f"da{inizio}.xml")
            _estratto_inps_xml({a: 30_000 for a in range(inizio, 2026)}, xml)
            rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), xml, "--set", "ANNO_CORRENTE=2026")
            assert rc == 0, out[-300:]
            avviso = next((r for r in out.splitlines() if "prima del 1996" in r), "")
            assert intervallo in avviso and "retributiv" in avviso, f"carriera dal {inizio}: avviso «{avviso.strip()}»"
            assert "non sono rivalutati" not in out, f"carriera dal {inizio}: avviso falso sulla rivalutazione"
            atteso = m.ricostruisci_montante({a: 30_000.0 for a in range(1996, 2026)}, 2026)[0]
            assert abs(euro(out, "MONTANTE CONTRIBUTIVO RICOSTRUITO") - atteso) <= 1, \
                f"carriera dal {inizio}: il montante stampato deve contare solo i contributi dal 1996"
        # revisione finale dell'ondata 0, M-4a: anche l'ultimo anno dei versamenti al fondo segue ANNO_CORRENTE
        fondo = os.path.join(tmp, "fondo-due-anni.csv")
        intestazione = open(os.path.join(FIXTURES, "storico-fondo-test.csv"), encoding="utf-8-sig").read().splitlines()[0]
        with open(fondo, "w", encoding="utf-8") as f:
            f.write(intestazione + "\n"
                    "15/06/2024;VERSAMENTO;FONDO TEST COMPARTO AZIONARIO;150,000;0,000;0,000;1.500,00;0,00;0,00;10,000;+\n"
                    "15/06/2025;VERSAMENTO;FONDO TEST COMPARTO AZIONARIO;200,000;0,000;0,000;2.000,00;0,00;0,00;10,000;+\n")
        for anno, versato, osservato in ((2026, 2000.0, 2025), (2025, 1500.0, 2024)):
            j = os.path.join(tmp, f"fondo-{anno}.json")
            rc, out = run_script(P, X, fondo, "--set", f"ANNO_CORRENTE={anno}", "--json", j)
            assert rc == 0, out[-300:]
            assert json.load(open(j, encoding="utf-8"))["fp_versamento_annuo"] == versato and f"osservato nel {osservato}" in out, (anno, out[-400:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 volatilità: tabella dei prezzi FOI 1996-2025 senza buchi, con fonte e marcatore")
def t_o2_prezzi():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    v = m.VARIAZIONE_PREZZI
    assert sorted(v) == list(range(1996, max(v) + 1)) and max(v) >= 2025
    assert (v[1996], v[2015], v[2022], v[2023], v[2025]) == (3.9, -0.1, 8.1, 5.4, 1.4)
    liv = m.livello_prezzi()
    assert abs(liv[1996] - 1.039) < 1e-12 and abs(liv[1997] / liv[1996] - 1.017) < 1e-12
    sorgente = open(asset("it-pianificazione", "importa-previdenza.py"), encoding="utf-8").read()
    commento = sorgente.split("VARIAZIONE_PREZZI = {")[0][-700:]
    assert "FOI" in commento and "rivaluta.istat.it" in commento and re.search(r"Verificato: \d{4}-\d{2}", commento)


@test("O2 volatilità: massimale ricavato dal valore di legge del 1996, uguale alle circolari INPS e alle costanti degli altri script")
def t_o2_massimale():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    assert abs(m.massimale(1996) - 68172.31) < 0.01
    for anno, circolare in ((2010, 92147), (2016, 100324), (2017, 100324), (2023, 113520)):   # 2016-2017: fermo dopo due variazioni negative
        assert abs(m.massimale(anno) - circolare) < 2, (anno, m.massimale(anno))
    assert m.massimale(1995) is None and m.massimale(max(m.VARIAZIONE_PREZZI) + 2) is None
    ultimo = max(m.VARIAZIONE_PREZZI) + 1
    for script in ("proiezione-inps.py", "netto-pensione.py"):
        costante = _modulo_previdenza(script).MASSIMALE_CONTRIBUTIVO
        assert abs(m.massimale(ultimo) - costante) < 2, (script, ultimo, m.massimale(ultimo), costante)


@test("O2 volatilità: anni validi (parziali, disoccupazione, prima del 1996, senza indice, al massimale, anomali) e retribuzioni reali")
def t_o2_anni_validi():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    liv = m.livello_prezzi()
    retrib = {a: 30000.0 for a in range(2010, 2021)}
    sett = {a: 52 for a in retrib}
    sett[2012] = 30                                   # parziale
    retrib[2014] = 0.0                                # 52 settimane a zero: parziale, nessun log(0)
    retrib[2016] = 4000.0                             # sotto il 20% della mediana: anomalo
    retrib[2018] = m.massimale(2018)                  # al massimale
    retrib[1994], sett[1994] = 20000.0, 52            # prima della tabella
    retrib[2020], sett[2020] = 31000.0, 104           # due datori: valido una volta
    reali, scarti = m.anni_validi(retrib, sett, 2020, False)
    assert scarti == {"parziali": [2012, 2014], "disoccupazione": [], "ante_1996": [1994], "senza_indice": [], "al_massimale": [2018], "anomali": [2016]}
    assert list(scarti) == ["parziali", "disoccupazione", "ante_1996", "senza_indice", "al_massimale", "anomali"]
    assert sorted(reali) == [2010, 2011, 2013, 2015, 2017, 2019]            # il 2020 è l'anno corrente: saltato, non contato
    # anni con disoccupazione indennizzata: fuori qualunque sia il numero di settimane, prima di ogni altro motivo
    # (non prima dell'anno corrente: quello resta saltato senza essere contato)
    reali_d, scarti_d = m.anni_validi(retrib, sett, 2020, False, anni_disoccupazione={2011, 2012, 2018, 2020})
    assert scarti_d == {"parziali": [2014], "disoccupazione": [2011, 2012, 2018], "ante_1996": [1994], "senza_indice": [], "al_massimale": [], "anomali": [2016]}
    assert sorted(reali_d) == [2010, 2013, 2015, 2017, 2019]
    assert abs(reali[2010] - 30000 / liv[2010]) < 1e-9
    assert 2020 in m.anni_validi(retrib, sett, 2021, False)[0]
    assert m.anni_validi(retrib, sett, 2020, True)[1]["al_massimale"] == []  # con contributi prima del 1996 non c'è massimale
    soglia = {a: 30000.0 for a in range(2005, 2013)}                        # 0,995 × massimale: già al massimale; poco sotto, no
    soglia[2010] = 0.995 * m.massimale(2010)
    assert m.anni_validi(soglia, {a: 52 for a in soglia}, 2020, False)[1]["al_massimale"] == [2010]
    soglia[2010] = 0.99 * m.massimale(2010)
    assert m.anni_validi(soglia, {a: 52 for a in soglia}, 2020, False)[1]["al_massimale"] == []
    code = {a: 30000.0 for a in range(2005, 2013)}                          # soglia sulla mediana, non sulla media
    for a in (2005, 2006, 2007):
        code[a] = 80000.0                                                   # pochi redditi alti alzano la media
    code[2011] = 7000.0                                                     # 23% della mediana, ma sotto il 20% della media
    reali_code, scarti_code = m.anni_validi(code, {a: 52 for a in code}, 2020, True)
    assert scarti_code["anomali"] == [] and 2011 in reali_code
    oltre = dict(retrib)
    oltre[max(liv) + 1] = 30000.0
    sett[max(liv) + 1] = 52
    assert m.anni_validi(oltre, sett, max(liv) + 2, False)[1]["senza_indice"] == [max(liv) + 1]   # dopo la tabella
    assert m.anni_validi(oltre, sett, max(liv) + 2, False)[1]["ante_1996"] == [1994]              # prima del contributivo


@test("O2 volatilità: osservata sulle sole coppie consecutive, indicazione = osservata × radice della quota, intervallo riproducibile")
def t_o2_stima():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    reali = {2000 + i: 30000 * math.exp(x) for i, x in enumerate(
        [0.00, 0.03, 0.01, 0.06, 0.04, 0.09, 0.05, 0.11, 0.10, 0.08, 0.14, 0.13, 0.18, 0.15])}
    del reali[2006]                                                            # un buco toglie due coppie
    diff = [math.log(reali[a + 1] / reali[a]) for a in sorted(reali) if a + 1 in reali]
    assert len(diff) == 11
    media = sum(diff) / len(diff)
    atteso = math.sqrt(sum((d - media) ** 2 for d in diff) / (len(diff) - 1))
    oss, coppie = m.volatilita_osservata(reali)
    assert coppie == 11 and abs(oss - atteso) < 1e-12
    s = m.stima_volatilita(reali)
    assert s["coppie"] == 11 and abs(s["osservata"] - atteso) < 1e-12
    assert abs(s["indicata"] - atteso * math.sqrt(0.20)) < 1e-12
    assert 0 < s["p10"] < s["indicata"] < s["p90"] and s == m.stima_volatilita(reali)   # seme fisso
    corta = {a: reali[a] for a in sorted(reali)[:6]}
    assert m.stima_volatilita(corta) == {"osservata": None, "indicata": None, "indicata_alta": None, "p10": None, "p90": None, "coppie": 5}
    assert m.volatilita_osservata({2001: 1.0, 2003: 2.0, 2005: 3.0}) == (None, 0)
    # il confine: 7 coppie non bastano, 8 sì
    serie = {2000 + i: 30000 * math.exp(x) for i, x in enumerate([0.00, 0.03, 0.01, 0.06, 0.04, 0.09, 0.05, 0.11, 0.10])}
    sette = {a: serie[a] for a in range(2000, 2008)}
    assert m.volatilita_osservata(sette)[1] == 7 and m.stima_volatilita(sette)["indicata"] is None
    otto = dict(serie)
    assert m.volatilita_osservata(otto)[1] == 8 and m.stima_volatilita(otto)["indicata"] is not None
    # la variazione più ampia in valore assoluto, con il suo segno e l'anno di partenza; None senza coppie
    assert m.variazione_piu_ampia({2001: 1.0, 2003: 2.0}) is None and m.variazione_piu_ampia({}) is None
    anno, d = m.variazione_piu_ampia({2001: 100.0, 2002: 150.0, 2003: 40.0, 2005: 400.0, 2006: 410.0})
    assert anno == 2002 and abs(d - math.log(40 / 150)) < 1e-12
    anno, d = m.variazione_piu_ampia({2001: 100.0, 2002: 300.0, 2003: 250.0})
    assert anno == 2001 and abs(d - math.log(3)) < 1e-12
    assert m.SOGLIA_VARIAZIONE_ANOMALA == 0.5
    m.QUOTA_PERMANENTE = 0.5
    assert abs(m.stima_volatilita(reali)["indicata"] - atteso * math.sqrt(0.5)) < 1e-12


@test("O2 volatilità: su una serie lunga con quota del 20% l'indicazione ritrova la parte permanente; con un'altra quota no (limite dichiarato)")
def t_o2_recupero():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    m.N_SIM_STIMA = 50                                   # qui conta il punto, non l'intervallo
    def serie(sp, se, n=3000, seme=7):
        rng, livello, out = random.Random(seme), 0.0, {}
        for i in range(n):
            livello += rng.gauss(0.01, sp)
            out[1000 + i] = math.exp(livello + rng.gauss(0, se))
        return out
    sp = 0.03
    se = sp * math.sqrt((1 - 0.20) / (2 * 0.20))         # quota permanente del 20%
    assert abs(m.stima_volatilita(serie(sp, se))["indicata"] - sp) < 0.002
    s = m.stima_volatilita(serie(0.05, 0.03))            # quota vera del 58%
    assert abs(s["indicata"] - s["osservata"] * math.sqrt(0.20)) < 1e-12 and s["indicata"] < 0.04


@test("O2 volatilità: sezione del report, parametri pronti e JSON sulla fixture di vent'anni")
def t_o2_report():
    P, X = asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-volatilita.xml")
    m = carica_modulo(P)
    _, righe = m.leggi_estratto_inps(X)
    retrib, sett = {}, {}
    for r in righe:
        retrib[r["al"].year] = retrib.get(r["al"].year, 0) + r["retribuzione"]
        sett[r["al"].year] = sett.get(r["al"].year, 0) + r["settimane"]
    reali, scarti = m.anni_validi(retrib, sett, 2026, False)
    s = m.stima_volatilita(reali)
    pct_it = m.pct                                       # lo stesso formato dello script (motore_bootstrap.pct)
    assert s["coppie"] == 17 and scarti["parziali"] == [2012]
    tmp = tempfile.mkdtemp()
    try:
        out_json = os.path.join(tmp, "dati.json")
        rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--json", out_json)
        assert rc == 0, out
        assert "VOLATILITÀ DEL REDDITO (indicazione, da 17 variazioni annue reali)" in out
        assert f"Variazioni annue osservate:   {pct_it(s['osservata'])}" in out
        assert f"Indicazione per sigma_h:      {pct_it(s['indicata'])}   tra {pct_it(s['p10'])} e {pct_it(s['p90'])}" in out
        assert "Anni esclusi: 1 parziale\n" in out and "persona.override.sigma_h" in out and "Il 20% della loro varianza" in out
        assert f"override.sigma_h = {s['indicata']:.3f}" in out
        assert "per capitale-umano.py (indicazione, il default resta il profilo):" in out
        assert out.index("MONTANTE CONTRIBUTIVO RICOSTRUITO") < out.index("VOLATILITÀ DEL REDDITO") < out.index("PARAMETRI PRONTI")
        d = json.load(open(out_json, encoding="utf-8"))
        assert d["sigma_h_coppie"] == 17 and d["quota_permanente"] == 0.2
        for k in ("osservata", "indicata", "p10", "p90"):
            assert d[f"sigma_h_{k}"] == round(s[k], 4), k
        # letterali presi dall'output dello script: fissano la stima e l'intervallo del bootstrap
        # (rumore transitorio, numero di simulazioni, quantili, anni di calendario simulati)
        assert [d[f"sigma_h_{k}"] for k in ("osservata", "indicata", "p10", "p90")] == [0.0486, 0.0218, 0.0166, 0.0275], d
        # un anno di calendario mancante in mezzo (il 2018, oltre al 2012 parziale): si simula lo stesso
        buco = os.path.join(tmp, "buco.xml")
        open(buco, "w", encoding="utf-8").write(togli_anno_estratto(open(X, encoding="utf-8").read(), 2018))
        out_buco = os.path.join(tmp, "buco.json")
        rc, out = run_script(P, buco, "--set", "ANNO_CORRENTE=2026", "--json", out_buco)
        assert rc == 0 and "da 15 variazioni annue reali" in out, out[-900:]
        d_buco = json.load(open(out_buco, encoding="utf-8"))
        assert [d_buco[f"sigma_h_{k}"] for k in ("osservata", "indicata", "p10", "p90")] == [0.0475, 0.0212, 0.016, 0.0272], d_buco
        # un anno con disoccupazione indennizzata (settimane figurative fino a 52 e oltre): esce dalla stima, con le sue due
        # variazioni; il tipo della riga si riconosce senza distinguere maiuscole
        testo = open(X, encoding="utf-8").read()
        for tipo in ("DISOCCUPAZIONE NASpI", "Indennità NASPI", "Mobilità ordinaria", "DIS-COLL"):
            naspi = os.path.join(tmp, "naspi.xml")
            open(naspi, "w", encoding="utf-8").write(riga_estratto_in_coda(testo, 2016, 20, 6000, tipo=tipo))
            rc, out = run_script(P, naspi, "--set", "ANNO_CORRENTE=2026")
            assert rc == 0 and "da 15 variazioni annue reali" in out and "Anni esclusi: 1 parziale, 1 con disoccupazione\n" in out, (tipo, out[-900:])
        open(naspi, "w", encoding="utf-8").write(riga_estratto_in_coda(testo, 2016, 20, 6000, tipo="Lavoro dipendente"))
        rc, out = run_script(P, naspi, "--set", "ANNO_CORRENTE=2026")
        assert rc == 0 and "da 17 variazioni annue reali" in out and "disoccupazione" not in out, out[-900:]
        # un anno anormalmente alto sotto il massimale (riga doppia): l'avviso sulla variazione più ampia, con il segno;
        # sulla fixture, con variazioni sotto il 50%, nessun avviso
        assert "variazione più ampia" not in out
        doppia = os.path.join(tmp, "doppia.xml")
        riga_2015 = re.search(r"<RigaContributi>(?:(?!</RigaContributi>).)*<Anno>2015</Anno></PeriodoAl>.*?</RigaContributi>", testo, re.S).group(0)
        open(doppia, "w", encoding="utf-8").write(testo.replace(riga_2015, riga_2015 + "\n      " + riga_2015))
        retrib_d = dict(retrib)
        retrib_d[2015] *= 2
        sett_d = dict(sett)
        sett_d[2015] *= 2
        reali_d, _ = m.anni_validi(retrib_d, sett_d, 2026, False)
        anno, diff = m.variazione_piu_ampia(reali_d)
        assert anno == 2014 and diff > math.log(1.5)
        rc, out = run_script(P, doppia, "--set", "ANNO_CORRENTE=2026")
        riga = (f"  ⚠ variazione più ampia: {pct_it(math.exp(diff) - 1, 1, True)} tra il 2014 e il 2015: se non è un "
                "cambiamento vero del reddito (riga doppia, arretrati), l'indicazione ne è gonfiata\n")
        assert rc == 0 and riga in out and riga.startswith("  ⚠ variazione più ampia: +") and "da 17 variazioni" in out, out[-1200:]
        assert out.index("Indicazione per sigma_h") < out.index("variazione più ampia") < out.index("Le due indicazioni contano")
        assert {"montante_attuale", "ral_attuale", "anzianita_contributiva"} <= set(d)     # le chiavi di oggi restano
        rc, out2 = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--set", "QUOTA_PERMANENTE=0.45")
        assert rc == 0, out2[-600:]
        assert f"Variazioni annue osservate:   {pct_it(s['osservata'])}" in out2 and "il 45% della loro" in out2
        assert f"override.sigma_h = {s['osservata'] * math.sqrt(0.45):.3f}" in out2
        rc, out3 = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--anonimo")
        assert rc == 0 and "VOLATILITÀ DEL REDDITO" in out3
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 volatilità: non stimabile sugli estratti corti, tabella dei prezzi indietro, quota senza senso")
def t_o2_non_stimabile():
    P = asset("it-pianificazione", "importa-previdenza.py")
    tmp = tempfile.mkdtemp()
    try:
        for fixture in ("estratto-inps-test.xml", "estratto-inps-xmlns.xml"):
            out_json = os.path.join(tmp, "d.json")
            rc, out = run_script(P, os.path.join(FIXTURES, fixture), "--json", out_json)
            assert rc == 0 and "VOLATILITÀ DEL REDDITO" in out and "Non stimabile: servono almeno 8" in out, out[-600:]
            assert "override.sigma_h" not in out
            d = json.load(open(out_json, encoding="utf-8"))
            assert all(d[k] is None for k in ("sigma_h_osservata", "sigma_h_indicata", "sigma_h_p10", "sigma_h_p90"))
            assert isinstance(d["sigma_h_coppie"], int) and d["quota_permanente"] == 0.2
        X = os.path.join(FIXTURES, "estratto-inps-volatilita.xml")
        m = carica_modulo(P)
        ultimo = max(m.VARIAZIONE_PREZZI)
        # un anno pieno dopo l'ultimo della tabella: resta fuori, con l'avviso (il caso di gennaio)
        dopo = os.path.join(tmp, "dopo.xml")
        testo = open(X, encoding="utf-8").read()
        open(dopo, "w", encoding="utf-8").write(riga_estratto_in_coda(testo, ultimo + 1, 52, 40000))
        rc, out = run_script(P, dopo, "--set", f"ANNO_CORRENTE={ultimo + 2}")
        assert rc == 0 and f"la tabella dei prezzi si ferma al {ultimo}" in out and "senza indice dei prezzi" in out, out[-900:]
        assert "Anni esclusi: 1 parziale, 1 senza indice dei prezzi\n" in out, out[-900:]      # l'ordine dei motivi
        assert f"l'anno {ultimo + 1} resta fuori dalla stima" in out, out[-900:]
        # due anni dopo la tabella, un secondo anno parziale e un anno anomalo: plurali e singolari giusti
        due = riga_estratto_in_coda(riga_estratto_in_coda(testo, ultimo + 1, 52, 40000), ultimo + 2, 52, 40000)
        open(dopo, "w", encoding="utf-8").write(riga_estratto_in_coda(riga_estratto_in_coda(due, 2004, 20, 9000), 2003, 52, 3000))
        rc, out = run_script(P, dopo, "--set", f"ANNO_CORRENTE={ultimo + 3}")
        assert rc == 0 and "Anni esclusi: 2 parziali, 2 senza indice dei prezzi, 1 anomalo\n" in out, out[-900:]
        assert f"gli anni {ultimo + 1}-{ultimo + 2} restano fuori dalla stima finché non si aggiorna VARIAZIONE_PREZZI" in out, out[-900:]
        open(dopo, "w", encoding="utf-8").write(riga_estratto_in_coda(riga_estratto_in_coda(testo, 2003, 52, 3000), 2002, 52, 2000))
        rc, out = run_script(P, dopo, "--set", "ANNO_CORRENTE=2026")
        assert rc == 0 and "Anni esclusi: 1 parziale, 2 anomali\n" in out, out[-900:]
        # un anno al massimale esce dalla stima, ma non con contributi ante 1996 (il massimale non vale per loro)
        alto = riga_estratto_in_coda(testo, ultimo, 52, 200000)
        pieno = os.path.join(tmp, "alto.xml")
        open(pieno, "w", encoding="utf-8").write(alto)
        rc, out = run_script(P, pieno, "--set", f"ANNO_CORRENTE={ultimo + 2}")
        assert rc == 0 and "Anni esclusi: 1 parziale, 1 al massimale\n" in out, out[-900:]
        misto = os.path.join(tmp, "misto.xml")
        open(misto, "w", encoding="utf-8").write(riga_estratto_in_coda(alto, 1990, 52, 20000))
        rc, out = run_script(P, misto, "--set", f"ANNO_CORRENTE={ultimo + 2}")
        assert rc == 0 and "al massimale" not in out and "Anni esclusi: 1 parziale, 1 prima del 1996\n" in out, out[-900:]   # il 1990 ha la sua etichetta
        assert "la tabella dei prezzi si ferma" not in out
        for valore in ("0", "1.5", "-0.2", "molta"):
            rc, so, se = run_script_split(P, X, "--set", f"QUOTA_PERMANENTE={valore}")
            assert rc != 0 and "Intestatario" not in so and "QUOTA_PERMANENTE" in se, (valore, rc)
        # costanti del bootstrap: respinte prima di stampare qualsiasi dato, con il minimo nel messaggio
        for nome, valore, minimo in (("MIN_COPPIE", "1", "2"), ("MIN_COPPIE", "0", "2"), ("MIN_COPPIE", "8.5", "2"),
                                     ("MIN_COPPIE", "True", "2"), ("N_SIM_STIMA", "0", "100"), ("N_SIM_STIMA", "1", "100"),
                                     ("N_SIM_STIMA", "99", "100"), ("N_SIM_STIMA", "2000.0", "100")):
            rc, so, se = run_script_split(P, X, "--set", f"{nome}={valore}")
            assert rc == 1 and "Intestatario" not in so and "PILASTRO" not in so and f"ERRORE: {nome}" in se and f"non minore di {minimo}" in se and "Traceback" not in se, (nome, valore, rc, se)
        for nome, valore in (("MIN_COPPIE", "2"), ("N_SIM_STIMA", "100")):
            rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--set", f"{nome}={valore}")
            assert rc == 0 and "Indicazione per sigma_h" in out, (nome, out[-600:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _volatilita(*extra, fixture="estratto-inps-volatilita.xml"):
    """(sezione «VOLATILITÀ DEL REDDITO», parametri pronti, JSON) di importa-previdenza.py su una fixture, nel 2026."""
    tmp = tempfile.mkdtemp()
    try:
        path = os.path.join(tmp, "d.json")
        rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, fixture),
                             "--set", "ANNO_CORRENTE=2026", *extra, "--json", path)
        assert rc == 0, out[-600:]
        corpo, pronti = out.split("PARAMETRI PRONTI")
        with open(path, encoding="utf-8") as f:
            return "VOLATILITÀ DEL REDDITO" + corpo.split("VOLATILITÀ DEL REDDITO")[1], pronti, json.load(f)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 quota permanente: il report dà l'indicazione al 20% e al 40%, con la prima, il suo intervallo e il parametro pronto invariati")
def t_o3_quota_forchetta():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    assert (m.QUOTA_PERMANENTE, m.QUOTA_PERMANENTE_ALTA) == (0.20, 0.40)
    sezione, pronti, d = _volatilita()
    assert "  Indicazione per sigma_h:      2,2%   tra 1,7% e 2,8% (P10-P90 della stima)\n" in sezione, sezione
    assert "  Se resta il 40%, non il 20%:  3,1%\n" in sezione, sezione
    # l'indicazione alta è quella di oggi per la radice del rapporto tra le quote
    s = m.stima_volatilita({2000 + i: 30000 * math.exp(x) for i, x in
                            enumerate([0.00, 0.03, 0.01, 0.06, 0.04, 0.09, 0.05, 0.11, 0.10])})
    assert abs(s["indicata_alta"] - s["indicata"] * math.sqrt(0.40 / 0.20)) < 1e-12
    assert m.pct(d["sigma_h_osservata"] * math.sqrt(0.40)) == "3,1%"
    nota = " ".join(sezione.split())
    for pezzo in ("da un estratto non si misura", "media misurata su famiglie americane (Carroll e Samwick 1997)",
                  "il 40% è quanto danno al più i dati INPS su tutti i dipendenti privati italiani, una stima per eccesso",
                  "sta plausibilmente in mezzo", "L'intervallo non conta questa ipotesi"):
        assert pezzo in nota, (pezzo, sezione)
    assert max(len(r) for r in sezione.splitlines()) <= 100, sezione
    # il valore suggerito resta quello al 20%; la forchetta è solo un commento
    assert "\n  override.sigma_h = 0.022   # fino a 0.031 se resta il 40%" in pronti, pronti
    assert pronti.count("override.sigma_h") == 1


@test("O3 quota permanente: nel JSON le chiavi di prima hanno lo stesso valore e se ne aggiungono due")
def t_o3_quota_json():
    prima = {"montante_attuale": 270844.35, "ral_attuale": 44600.0, "anzianita_contributiva": 19.58,
             "contributi_solo_dal_1996": False, "sigma_h_osservata": 0.0486, "sigma_h_indicata": 0.0218,
             "sigma_h_p10": 0.0166, "sigma_h_p90": 0.0275, "sigma_h_coppie": 17, "quota_permanente": 0.2}
    d = _volatilita()[2]
    assert {k: d[k] for k in prima} == prima, d
    assert set(d) - set(prima) == {"eta_attuale", "sigma_h_indicata_alta", "quota_permanente_alta"}, d
    assert (d["sigma_h_indicata_alta"], d["quota_permanente_alta"]) == (0.0308, 0.4), d
    # la quota alta non tocca l'indicazione, il suo intervallo né il parametro pronto
    _, pronti, d2 = _volatilita("--set", "QUOTA_PERMANENTE_ALTA=1")
    assert {k: d2[k] for k in prima} == prima and d2["sigma_h_indicata_alta"] == d["sigma_h_osservata"], d2
    assert "override.sigma_h = 0.022 " in pronti
    # non stimabile: la chiave c'è, a null, come le altre
    sezione, pronti, d3 = _volatilita(fixture="estratto-inps-test.xml")
    assert "Non stimabile" in sezione and "Se resta il" not in sezione and "override.sigma_h" not in pronti, sezione
    assert d3["sigma_h_indicata"] is None and d3["sigma_h_indicata_alta"] is None and d3["quota_permanente_alta"] == 0.4, d3


@test("O3 quota permanente: con le due quote uguali il report dà un valore solo")
def t_o3_quota_uguali():
    for quota, valore, pronto in (("0.2", "2,2%", "0.022"), ("0.4", "3,1%", "0.031")):
        sezione, pronti, d = _volatilita("--set", f"QUOTA_PERMANENTE={quota}", "--set", f"QUOTA_PERMANENTE_ALTA={quota}")
        assert f"Indicazione per sigma_h:      {valore}   tra " in sezione and "Se resta il" not in sezione, sezione
        assert "Le due indicazioni" not in sezione, sezione
        assert f"si assume che sia il {float(quota) * 100:.0f}% della loro" in sezione and "Carroll e Samwick 1997" in sezione, sezione
        assert f"  override.sigma_h = {pronto}\n" in pronti and "fino a" not in pronti, pronti
        assert d["sigma_h_indicata_alta"] == d["sigma_h_indicata"], d


@test("O3 quota permanente: una quota alta senza senso è un ERRORE prima di stampare dati; sotto quella bassa vale la bassa")
def t_o3_quota_errori():
    P, X = asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-volatilita.xml")
    for args in (("QUOTA_PERMANENTE_ALTA=0",), ("QUOTA_PERMANENTE_ALTA=1.5",), ("QUOTA_PERMANENTE_ALTA=True",),
                 ("QUOTA_PERMANENTE_ALTA=[0.4]",)):
        rc, so, se = run_script_split(P, X, *[x for a in args for x in ("--set", a)])
        assert rc == 1 and "PILASTRO" not in so and "ERRORE: QUOTA_PERMANENTE_ALTA" in se and "Traceback" not in se, (args, rc, se)
        assert "serve una quota tra 0 e 1, per esempio 0.4" in se, se
    # le due quote non si contraddicono mai: l'estremo alto non scende sotto la quota, e allora il valore è uno solo
    for args, quota, avviso in ((("QUOTA_PERMANENTE=0.45",), 0.45, "QUOTA_PERMANENTE_ALTA (40%) è sotto QUOTA_PERMANENTE"),
                                (("QUOTA_PERMANENTE_ALTA=0.1",), 0.2, "QUOTA_PERMANENTE_ALTA (10%) è sotto QUOTA_PERMANENTE")):
        sezione, pronti, d = _volatilita(*[x for a in args for x in ("--set", a)])
        assert "Se resta il" not in sezione and "Le due indicazioni" not in sezione and avviso in sezione, sezione
        assert "fino a" not in pronti, pronti
        assert (d["quota_permanente"], d["quota_permanente_alta"]) == (quota, quota), d
        assert d["sigma_h_indicata_alta"] == d["sigma_h_indicata"] == round(0.04864 * quota ** 0.5, 4), d
    # con le quote in ordine nessun avviso
    assert "è sotto QUOTA_PERMANENTE" not in _volatilita()[0]
    # la nota attribuisce 20% e 40% alle fonti solo quando sono le quote usate; con --set dice quali sono usate
    predefinita = _volatilita()[0]
    assert "Il 20% della loro varianza è la media misurata" in predefinita and "una scelta di chi" not in predefinita, predefinita
    for args, usate in ((("QUOTA_PERMANENTE=0.3",), "Le quote usate, 30% e 40%, sono una scelta di chi ha lanciato lo script (--set)."),
                        (("QUOTA_PERMANENTE_ALTA=0.5",), "Le quote usate, 20% e 50%, sono una scelta di chi"),
                        (("QUOTA_PERMANENTE=0.45",), "La quota usata, 45%, è una scelta di chi")):
        sezione = _volatilita(*[x for a in args for x in ("--set", a)])[0]
        assert usate in sezione and "Il 20% della loro varianza" not in sezione and "Il valore vero sta" not in sezione, sezione
        assert "il 20%, la media misurata su famiglie americane (Carroll e Samwick 1997), e il 40%," in sezione, sezione
        assert "L'intervallo non conta questa ipotesi." in sezione, sezione
    # un testo lo ferma già --set, con il suo messaggio
    rc, so, se = run_script_split(P, X, "--set", "QUOTA_PERMANENTE_ALTA=molta")
    assert rc == 1 and "PILASTRO" not in so and "ERRORE: --set QUOTA_PERMANENTE_ALTA=molta" in se, (rc, se)


@test("importa-previdenza: con --anonimo non stampa intestatario né data di nascita")
def t_importa_anonimo():
    # Pre-pubblicazione, privacy: tutto ciò che lo script stampa entra nel contesto del modello.
    xml = os.path.join(FIXTURES, "estratto-inps-test.xml")
    rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), xml)
    assert rc == 0 and "ROSSI" in out and "15/03/1990" in out, "senza il flag lo script resta com'era"
    for args in ((xml, "--anonimo"), ("--anonimo", xml)):
        rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), *args)
        assert rc == 0, out[-300:]
        for dato in ("ROSSI", "MARIO", "15/03/1990", "1990)"):
            assert dato not in out, f"--anonimo: stampato «{dato}»"
        eta = re.search(r"ETA_ATTUALE\s*=\s*([\d.]+)", out)
        assert eta and "." not in eta.group(1), "con --anonimo l'età resta, in anni interi"
        assert "MONTANTE_ATTUALE" in out and "omesso" in out
    # età arrotondata, non troncata: proiezione-inps.py usa round(ETA_PENSIONAMENTO − ETA_ATTUALE)
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    assert m.eta_stampata(36.6, True) == 37 and m.eta_stampata(36.4, True) == 36 and m.eta_stampata(36.6, False) == 36.6
    # un flag sbagliato non deve stampare i dati personali (revisione delle note del § 4)
    csv_fondo = os.path.join(FIXTURES, "storico-fondo-test.csv")
    for args in ((xml, "--anonymous"), (xml, "-anonimo"), (xml, "—anonimo"), (xml, csv_fondo, "--anonimi"),
                 (xml, csv_fondo, "altro.csv")):
        rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), *args)
        assert rc == 2 and "ROSSI" not in out and "15/03/1990" not in out and "usage:" in out, \
            f"argomenti {args[1:]}: rc {rc}, output «{out.strip()[:120]}»"


@test("netto-pensione: netto dello stipendio con le misure L. 207/2024 c. 4-6 e il contributo IVS aggiuntivo")
def t_netto_stipendio():
    netto = _modulo_previdenza("netto-pensione.py")
    # RAL 30.000: reddito 27.243 → ulteriore detrazione di 1.000 € (c. 6, reddito tra 20.000 e 32.000)
    _, contr, irpef, _ = netto.netto_lavoratore(30_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
    imponibile = 30_000 - 30_000 * 0.0919
    atteso = imponibile * 0.23 - (1_910 + 1_190 * (28_000 - imponibile) / 13_000) - 1_000
    assert abs(irpef - atteso) < 0.01, f"RAL 30k: IRPEF {irpef:,.2f} ≠ {atteso:,.2f}"
    # RAL 36.000: reddito 32.692,40 → detrazione decrescente 1.000 × (40.000 − R) / 8.000
    _, _, irpef, _ = netto.netto_lavoratore(36_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
    r = 36_000 * (1 - 0.0919)
    atteso = 6_440 + (r - 28_000) * 0.33 - 1_910 * (50_000 - r) / 22_000 - 1_000 * (40_000 - r) / 8_000
    assert abs(irpef - atteso) < 0.01, f"RAL 36k: IRPEF {irpef:,.2f} ≠ {atteso:,.2f}"
    # RAL 18.000: reddito 16.345,80 ≤ 20.000 → somma esente del 4,8% del reddito di lavoro (c. 4)
    n18, _, irpef18, _ = netto.netto_lavoratore(18_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
    r = 18_000 * (1 - 0.0919)
    assert abs(n18 - (r - irpef18 + r * 0.048)) < 0.01, f"RAL 18k: netto {n18:,.2f} senza la somma del c. 4"
    # RAL 80.000: 1% aggiuntivo sulla parte oltre la prima fascia di €56.224
    _, contr, _, _ = netto.netto_lavoratore(80_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
    assert abs(contr - (80_000 * 0.0919 + (80_000 - 56_224) * 0.01)) < 0.01, f"RAL 80k: contributi {contr:,.2f}"
    # RAL 150.000: niente contributi oltre il massimale di €122.295 (revisione T5, mutante «base = ral»)
    _, contr, _, _ = netto.netto_lavoratore(150_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
    assert abs(contr - (122_295 * 0.0919 + (122_295 - 56_224) * 0.01)) < 0.01, f"RAL 150k: contributi {contr:,.2f}"
    # fasce del c. 4: 7,1% fino a 8.500 di reddito, 5,3% fino a 15.000 (limiti inclusi)
    for ral, quota in ((9_000, 0.071), (12_000, 0.053)):
        n, _, irpef, _ = netto.netto_lavoratore(ral, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)
        r = ral * (1 - 0.0919)
        assert abs(n - (r - irpef + r * quota)) < 0.01, f"RAL {ral}: netto {n:,.2f}, somma esente al {quota:.1%} attesa"
    assert netto.netto_lavoratore(9_000, netto.ALIQ_CONTRIBUTI_DIP, 0.0, 0.0)[2] == 0, "RAL 9k: IRPEF dovuta"
    for r, quota in ((8_500, 0.071), (15_000, 0.053), (20_000, 0.048)):
        assert abs(netto.cuneo_l207(r)[0] - r * quota) < 0.01, f"reddito {r}: «non superiore a» include il limite"


def _file_testo(*basi):
    for base in basi:
        for cartella, _, files in os.walk(base):
            for f in sorted(files):
                if f.endswith((".md", ".py")):
                    p = os.path.join(cartella, f)
                    yield os.path.relpath(p, ROOT).replace(os.sep, "/"), open(p, encoding="utf-8").read()


@test("coerenza tra skill: massimale, prima fascia, plafond e assegno sociale 2026 uguali in tutte le copie")
def t_coerenza_parametri_2026():
    # Decisione 5 della roadmap: copie dei dati normativi in ogni skill, con un test di coerenza.
    from openpyxl import load_workbook
    regole = {
        "massimale": r"(?:[Mm]assimale(?: annuo)?(?: contributivo)?(?: 2026)?|[Tt]etto contributivo(?: annuo)?(?: 2026)?)"
                     r"\**:?\**\s*(?:di\s*)?€\s*(\d{3}\.\d{3})|massimale_(\d{6})",
        "prima fascia": r"prima fascia[^€\n]{0,60}€\s*(\d{2}\.\d{3})(?![\d.,])",
        "plafond": r"(?:[Dd]educibil\w*|plafond|[Tt]etto di deducibilità)[^€\n]{0,40}€\s*(\d\.\d{3}(?:,\d{2})?)(?![\d.])",
        "assegno sociale": r"assegno sociale[^€\n]{0,60}€\s*(\d{3},\d{2}) al mese",
    }
    trovati = {k: {} for k in regole}
    for rel, testo in _file_testo(SKILLS, os.path.join(ROOT, "commands")):
        for riga in testo.splitlines():
            if "120.607" in riga:
                assert "2025" in riga, f"{rel}: 120.607 (massimale 2025) senza l'anno: {riga.strip()[:120]}"
            for nome, rx in regole.items():
                for m in re.finditer(rx, riga):
                    v = next(g for g in m.groups() if g)
                    v = v.replace(".", "").replace(",", ".")
                    trovati[nome].setdefault(float(v), set()).add(rel)
    for nome, valori in trovati.items():
        assert len(valori) == 1, f"{nome}: valori diversi tra le copie {valori}"
    massimale = next(iter(trovati["massimale"]))
    prima_fascia = next(iter(trovati["prima fascia"]))
    assert _modulo_previdenza("proiezione-inps.py").MASSIMALE_CONTRIBUTIVO == massimale
    np_ = _modulo_previdenza("netto-pensione.py")
    assert np_.MASSIMALE_CONTRIBUTIVO == massimale and np_.PRIMA_FASCIA_PENSIONABILE == prima_fascia
    wb = load_workbook(asset(*PP))
    assert _per_etichetta(wb["Input"], "Massimale contributivo") == massimale, "massimale dell'Excel dipendenti"
    assert _per_etichetta(load_workbook(asset(*PA))["Input"], "Massimale contributivo") == massimale, \
        "massimale dell'Excel autonomi"
    plafond = next(iter(trovati["plafond"]))
    for skill, nome in (PP, ("it-pianificazione-autonomi", "proiezione-pensione-autonomi.xlsx")):
        assert _per_etichetta(load_workbook(asset(skill, nome))["Input"], "Plafond deducibilità") == plafond, \
            f"{nome}: plafond diverso da €{plafond:,.0f}"


def _colonna(ws, testo, riga=4):
    """Lettera della colonna la cui intestazione (riga 4) contiene testo."""
    from openpyxl.utils import get_column_letter
    for c in range(1, ws.max_column + 1):
        if testo.lower() in str(ws.cell(riga, c).value or "").lower():
            return get_column_letter(c)
    raise AssertionError(f"{ws.title}: nessuna colonna «{testo}» in riga {riga}")


def _irpef(r):
    return r * 0.23 if r <= 28_000 else 6_440 + (r - 28_000) * 0.33 if r <= 50_000 else 13_700 + (r - 50_000) * 0.43


def _base_uscita_fondo(i, g, n, infl):
    """Base imponibile in uscita del fondo dei dipendenti, in euro di oggi: TFR conferito e contributi
    dedotti (lavoratore + datore entro il plafond), al valore nominale riportato a oggi. Esclusi i
    rendimenti già tassati e i contributi non dedotti comunicati (art. 11 c. 6 D.Lgs. 252/2005)."""
    plafond = _per_etichetta(i, "Plafond deducibilità")
    dovuto = _per_etichetta(i, "Contributo dovuto lavoratore")
    base = (i["B22"].value * i["B21"].value + i["B25"].value) * (1 + infl) ** -n
    for t in range(n):
        ral = i["B10"].value * (1 + g) ** t
        dedotti = min(plafond, i["B26"].value + ral * (dovuto + i["B27"].value))
        base += (ral * 0.0691 * i["B21"].value + dedotti) * (1 + infl) ** (t - n)
    return base


VARIANTI_T4 = {
    "ral60k": {("Input", "B10"): 60_000, ("Input", "B27"): 0.02, ("Input", "B26"): 5_000},
    "ral60k_dovuto": {("Input", "B10"): 60_000, ("Input", "B27"): 0.02, ("Input", "B47"): 0.01},
    "rend6": {("Input", "B28"): 0.06},
    "tfr_azienda": {("Input", "B21"): 0},
    "tfr40k": {("Input", "B5"): 37, ("Input", "B6"): 67, ("Input", "B10"): 40_000, ("Input", "B12"): 0.0,
               ("Input", "B22"): 0, ("Input", "B48"): 0, ("Input", "B29"): 0, ("Input", "B17"): 0.02,
               ("Input", "B28"): 0.025, ("Input", "B21"): 1},
    "tfr_azienda_senza_saldo": {("Input", "B21"): 0, ("Input", "B22"): 0},
}


@test("proiezione-pensione.xlsx: plafond condiviso col datore, quota deducibile e spazio residuo (RAL 60k, datore 2% → €4.100)")
def t_plafond_excel():
    # REGRESSIONE F007: Complementare!E5 tappava solo il volontario a 5.300 e B64 deduceva tutto il
    # volontario anche quando il datore aveva già usato parte del plafond.
    v = _varianti(*PP, VARIANTI_T4)
    for nome, residuo, deducibile, non_dedotto in (("ral60k", 4_100, 4_100, 900), ("ral60k_dovuto", 3_500, 2_000, 0)):
        wb = v[nome]
        i, c = wb["Input"], wb["Complementare"]
        assert abs(_per_etichetta(c, "Spazio deducibile residuo") - residuo) < 0.01, \
            f"{nome}: spazio residuo {_per_etichetta(c, 'Spazio deducibile residuo')} ≠ {residuo}"
        q, nd, e = _colonna(c, "Quota deducibile"), _colonna(c, "Non dedotto"), _colonna(c, "Contrib. lavoratore")
        assert abs(c[f"{q}5"].value - deducibile) < 0.01, f"{nome}: quota deducibile {c[f'{q}5'].value}"
        assert abs(c[f"{nd}5"].value - non_dedotto) < 0.01, f"{nome}: non dedotto {c[f'{nd}5'].value}"
        attesi = i["B26"].value + i["B10"].value * _per_etichetta(i, "Contributo dovuto lavoratore")
        assert abs(c[f"{e}5"].value - attesi) < 0.01, f"{nome}: il contributo del lavoratore va tutto a montante"
        # replica indipendente anno per anno (revisione T4: le righe dopo la prima non erano vincolate)
        plafond = _per_etichetta(i, "Plafond deducibilità")
        dovuto = _per_etichetta(i, "Contributo dovuto lavoratore")
        deducibili = non_dedotti = 0.0
        for t in range(int(i["B36"].value)):
            ral = i["B10"].value * (1 + i["B12"].value) ** t
            versato = i["B26"].value + ral * (dovuto + i["B27"].value)
            deducibili += min(plafond, versato) - min(plafond, ral * (dovuto + i["B27"].value))
            non_dedotti += max(0.0, versato - plafond)
        assert abs(_per_etichetta(c, "Risparmio IRPEF") - deducibili * i["B37"].value) < 0.01, \
            f"{nome}: risparmio IRPEF {_per_etichetta(c, 'Risparmio IRPEF'):,.2f} ≠ {deducibili * i['B37'].value:,.2f}"
        assert abs(_per_etichetta(c, "Non dedotto da comunicare") - non_dedotti) < 0.01, \
            f"{nome}: non dedotto {_per_etichetta(c, 'Non dedotto da comunicare'):,.2f} ≠ {non_dedotti:,.2f}"
    formula = load_workbook_formule(asset(*PP))["Complementare"][f"{_colonna(v['ral60k']['Complementare'], 'Quota deducibile')}5"].value
    assert "Input!$B$44" in formula, f"la quota deducibile deve usare la cella del plafond: {formula}"


def load_workbook_formule(path):
    from openpyxl import load_workbook
    return load_workbook(path)


@test("proiezione-pensione.xlsx: tassa in uscita solo su TFR e contributi dedotti, TFR in azienda fuori dal fondo")
def t_uscita_fondo_excel():
    # REGRESSIONE F014/F037: B60 tassava l'intero montante (rendimenti già tassati compresi) e
    # G5/H5 sommavano al fondo il saldo TFR anche con il TFR lasciato in azienda.
    from openpyxl import load_workbook
    base = load_workbook(xlsx_ricalcolati()[asset(*PP)], data_only=True)
    v = _varianti(*PP, VARIANTI_T4)
    for nome, wb in (("default", base), ("rend6", v["rend6"]), ("tfr_azienda", v["tfr_azienda"]),
                     ("ral60k", v["ral60k"]), ("ral60k_dovuto", v["ral60k_dovuto"])):
        i, c = wb["Input"], wb["Complementare"]
        n = int(i["B36"].value)
        attesa = _base_uscita_fondo(i, i["B12"].value, n, i["B17"].value) * i["B38"].value
        assert abs(c["B60"].value - attesa) < 0.01, f"{nome}: tassa in uscita {c['B60'].value:,.2f} ≠ {attesa:,.2f}"
    # ral60k: 900 € l'anno oltre il plafond, non dedotti e quindi fuori dalla base (revisione T4, NV0)
    i = v["ral60k"]["Input"]
    n = int(i["B36"].value)
    tutti = (i["B22"].value * i["B21"].value + i["B25"].value) * (1 + i["B17"].value) ** -n + sum(
        (i["B10"].value * (1 + i["B12"].value) ** t * (0.0691 * i["B21"].value + i["B27"].value) + i["B26"].value)
        * (1 + i["B17"].value) ** (t - n) for t in range(n))
    assert v["ral60k"]["Complementare"]["B60"].value < tutti * i["B38"].value - 1, \
        "ral60k: i contributi non dedotti non vanno tassati in uscita"
    assert abs(v["rend6"]["Complementare"]["B60"].value - base["Complementare"]["B60"].value) < 0.01, \
        "il rendimento non deve cambiare la base imponibile in uscita"
    assert v["rend6"]["Complementare"]["B58"].value > base["Complementare"]["B58"].value
    c, i = v["tfr_azienda"]["Complementare"], v["tfr_azienda"]["Input"]
    assert c["D5"].value == 0 and abs(c["H5"].value - (i["B25"].value * (1 + i["B28"].value) + c["E5"].value + c["F5"].value)) < 0.01, \
        "con il TFR in azienda il saldo TFR non entra nel montante del fondo"
    f = load_workbook_formule(asset(*PP))["Complementare"]
    assert "Input!$B$22*Input!$B$21" in f["G5"].value and "Input!$B$22*Input!$B$21" in f["H5"].value
    # Scenari: la prestazione netta di ogni colonna usa la stessa base, con crescita RAL e inflazione della colonna
    for nome, wb in (("default", base), ("ral60k", v["ral60k"])):
        s, i = wb["Scenari"], wb["Input"]
        n = int(i["B36"].value)
        for col in "BCD":
            g, infl, rend = s[f"{col}5"].value, s[f"{col}7"].value, s[f"{col}9"].value
            netta = _fondo_scenario(wb, g, rend, n) - _base_uscita_fondo(i, g, n, infl) * i["B38"].value
            assert abs(s[f"{col}14"].value - netta) <= 1e-6 * netta, \
                f"{nome}: Scenari!{col}14 = {s[f'{col}14'].value:,.0f} ≠ {netta:,.0f}"


def _tfr_confronto(i):
    """Confronto TFR in azienda vs nel fondo, in euro di oggi, replicato dalle regole di legge:
    quota RAL × 6,91%; in azienda rivalutazione 1,5% + 75% dell'inflazione tassata al 17% e
    tassazione separata all'aliquota media sul reddito di riferimento (base × 12 / anni);
    nel fondo rendimento del comparto e 15%→9% sulle sole quote (art. 2120 c.c., art. 19 TUIR,
    art. 11 c. 6 D.Lgs. 252/2005)."""
    n, infl, rend = int(i["B36"].value), i["B17"].value, i["B28"].value
    r_tfr = (1 + (0.015 + 0.75 * infl) * 0.83) / (1 + infl) - 1
    # il TFR già maturato in azienda ci resta (art. 8 c. 7 D.Lgs. 252/2005: si conferisce il maturando):
    # se non è già nel fondo, la decisione riguarda solo le quote future (revisione T4)
    saldo = i["B22"].value * i["B21"].value
    azienda = fondo = saldo
    base = saldo * (1 + infl) ** -n
    for t in range(n):
        quota = i["B10"].value * (1 + i["B12"].value) ** t * 0.0691
        azienda = azienda * (1 + r_tfr) + quota
        fondo = fondo * (1 + rend) + quota
        base += quota * (1 + infl) ** (t - n)
    rif = base * 12 / (_per_etichetta(i, "Anni di servizio già maturati") * i["B21"].value + n)
    aliq_sep = _irpef(rif) / rif if rif > 0 else 0.0
    netto_azienda = azienda - base * aliq_sep
    netto_fondo = fondo - base * i["B38"].value
    return netto_azienda, netto_fondo


@test("proiezione-pensione.xlsx: confronto TFR in azienda vs fondo (RAL 40k per 30 anni) e TFR in azienda negli Scenari")
def t_tfr_confronto():
    # F037: il confronto era promesso dalla skill ma nessuno strumento lo calcolava.
    from openpyxl import load_workbook
    v = _varianti(*PP, VARIANTI_T4)
    base = load_workbook(xlsx_ricalcolati()[asset(*PP)], data_only=True)
    sopra = _varianti(*PP, VARIANTI_PP)["ral150k"]  # reddito di riferimento oltre €50.000: scaglione al 43%
    for nome, wb in (("tfr40k", v["tfr40k"]), ("default", base), ("tfr_azienda", v["tfr_azienda"]),
                     ("ral150k", sopra)):
        i, c = wb["Input"], wb["Complementare"]
        azienda, fondo = _tfr_confronto(i)
        assert abs(_per_etichetta(c, "TFR in azienda NETTO") - azienda) < 0.01, \
            f"{nome}: TFR in azienda netto {_per_etichetta(c, 'TFR in azienda NETTO'):,.2f} ≠ {azienda:,.2f}"
        assert abs(_per_etichetta(c, "TFR nel fondo NETTO") - fondo) < 0.01, f"{nome}: TFR nel fondo netto"
        assert abs(_per_etichetta(c, "Vantaggio netto del fondo") - (fondo - azienda)) < 0.01, f"{nome}: delta"
    assert _per_etichetta(sopra["Complementare"], "Aliquota media della tassazione separata") > 0.33, \
        "ral150k: il reddito di riferimento supera €50.000 e deve toccare lo scaglione al 43%"
    # il saldo già in azienda resta lì in entrambi i rami: il conto della decisione non dipende dal saldo
    d_saldo = _per_etichetta(v["tfr_azienda"]["Complementare"], "Vantaggio netto del fondo")
    d_zero = _per_etichetta(v["tfr_azienda_senza_saldo"]["Complementare"], "Vantaggio netto del fondo")
    assert abs(d_saldo - d_zero) < 0.01, f"TFR in azienda: delta {d_saldo:,.2f} con il saldo, {d_zero:,.2f} senza"
    # valore chiuso del caso RAL 40k × 30 anni (inflazione 2%, comparto 2,5% reale, nessun saldo)
    delta = _per_etichetta(v["tfr40k"]["Complementare"], "Vantaggio netto del fondo")
    # azienda: lordo 88.963,53, base 61.903,80 al 23% → netto 74.725,66; fondo: 121.347,07 − 10,5% della base
    assert abs(delta - DELTA_TFR40K) < 0.5, f"RAL 40k × 30 anni: vantaggio del fondo {delta:,.2f} ≠ {DELTA_TFR40K:,.2f}"
    # la forbice della reference contiene l'esempio calcolato (revisione T4)
    azienda, fondo = _tfr_confronto(v["tfr40k"]["Input"])
    pc = open(os.path.join(SKILLS, "it-pianificazione", "references", "previdenza-complementare.md"), encoding="utf-8").read()
    lo, hi = map(int, re.search(r"\+(\d+)-(\d+)% di prestazione netta", pc).groups())
    assert lo <= (fondo / azienda - 1) * 100 <= hi, f"forbice +{lo}-{hi}% senza l'esempio (+{(fondo / azienda - 1) * 100:.0f}%)"
    s = v["tfr_azienda"]["Scenari"]
    assert abs(s["C16"].value - _tfr_azienda_scenario(v["tfr_azienda"], "C")) < 0.01, \
        "Scenari: con il TFR in azienda il suo netto va mostrato come capitale fuori dalla rendita"
    for col in "BD":  # colonne con crescita RAL e inflazione proprie (revisione T4, NV2)
        assert abs(s[f"{col}16"].value - _tfr_azienda_scenario(v["tfr_azienda"], col)) < 0.01, f"Scenari!{col}16"
        assert abs(s[f"{col}34"].value - s[f"{col}16"].value * 0.055) < 0.01, f"Scenari!{col}34: rendita equivalente"
    assert base["Scenari"]["C16"].value == 0, "con il TFR nel fondo la riga del TFR in azienda è zero"


DELTA_TFR40K = 40_121.51


def _tfr_azienda_scenario(wb, col):
    """TFR effettivamente in azienda (saldo compreso) netto al pensionamento con crescita RAL e
    inflazione della colonna degli Scenari: rivalutazione 1,5% + 75% dell'inflazione tassata al 17%,
    tassazione separata sul reddito di riferimento (saldo e quote, anni già maturati + residui)."""
    i, s = wb["Input"], wb["Scenari"]
    n, g, infl = int(i["B36"].value), s[f"{col}5"].value, s[f"{col}7"].value
    r_tfr = (1 + (0.015 + 0.75 * infl) * 0.83) / (1 + infl) - 1
    lordo, base = i["B22"].value, i["B22"].value * (1 + infl) ** -n
    for t in range(n):
        quota = i["B10"].value * (1 + g) ** t * 0.0691
        lordo = lordo * (1 + r_tfr) + quota
        base += quota * (1 + infl) ** (t - n)
    rif = base * 12 / (_per_etichetta(i, "Anni di servizio già maturati") + n)
    return lordo - base * (_irpef(rif) / rif)


PA = ("it-pianificazione-autonomi", "proiezione-pensione-autonomi.xlsx")
VARIANTI_PA_T4 = {
    "forf_comunica": {("Input", "B28"): 3_000, ("Input", "B19"): 1},
    "forf_non_comunica": {("Input", "B28"): 3_000, ("Input", "B19"): 1, ("Input", "B47"): 0},
    "ordinario": {("Input", "B28"): 6_000, ("Input", "B19"): 2},
    "ordinario_montante": {("Input", "B28"): 6_000, ("Input", "B19"): 2, ("Input", "B31"): 20_000},
    "forf_montante": {("Input", "B28"): 3_000, ("Input", "B19"): 1, ("Input", "B31"): 20_000},
    "ordinario_plafond_2025": {("Input", "B28"): 6_000, ("Input", "B19"): 2, ("Input", "B48"): 5_164.57},
}


@test("proiezione-pensione-autonomi.xlsx: forfettario che comunica i non dedotti → tassa in uscita zero")
def t_uscita_fondo_autonomi():
    # REGRESSIONE F014: Complementare!B60 tassava l'intero versato anche per il forfettario puro, che
    # non deduce e, comunicando i non dedotti, in uscita non paga nulla su quella parte.
    v = _varianti(*PA, VARIANTI_PA_T4)
    for nome, dedotto_annuo, comunica in (("forf_comunica", 0, 1), ("forf_non_comunica", 0, 0), ("ordinario", 5_300, 1),
                                          ("ordinario_montante", 5_300, 1), ("forf_montante", 0, 1),
                                          ("ordinario_plafond_2025", 5_164.57, 1)):
        i, c = v[nome]["Input"], v[nome]["Complementare"]
        n, infl = int(i["B7"].value), i["B39"].value
        assert _per_etichetta(i, "Versamento dedotto") == dedotto_annuo, f"{nome}: dedotto {_per_etichetta(i, 'Versamento dedotto')}"
        tassato = dedotto_annuo + (0 if comunica else i["B28"].value - dedotto_annuo)
        attesa = (i["B31"].value * (1 + infl) ** -n + sum(tassato * (1 + infl) ** (t - n) for t in range(n))) * i["B38"].value
        tassa = _per_etichetta(c, "Tassa finale")
        assert abs(tassa - attesa) < 0.01, f"{nome}: tassa in uscita {tassa:,.2f} ≠ {attesa:,.2f}"
    assert _per_etichetta(v["forf_comunica"]["Complementare"], "Tassa finale") == 0
    # montante già accumulato: trattato come dedotto, al valore riportato a oggi (revisione T4, NV3)
    i = v["forf_montante"]["Input"]
    attesa = 20_000 * (1 + i["B39"].value) ** -int(i["B7"].value) * i["B38"].value
    assert abs(_per_etichetta(v["forf_montante"]["Complementare"], "Tassa finale") - attesa) < 0.01, "forf_montante"
    # un solo plafond nel foglio: Fiscalità deduce quanto Input!B46 (revisione T4)
    for nome in ("ordinario", "ordinario_plafond_2025"):
        f, i = v[nome]["Fiscalità"], v[nome]["Input"]
        assert abs(f["C8"].value - _per_etichetta(i, "Versamento dedotto")) < 0.01, \
            f"{nome}: Fiscalità!C8 = {f['C8'].value} ≠ versamento dedotto {_per_etichetta(i, 'Versamento dedotto')}"
        assert f["B8"].value == 0, f"{nome}: il forfettario non deduce il fondo"
    # nessun plafond cablato nelle formule dei due Excel
    for skill, nome_xlsx in (PP, PA):
        for ws in load_workbook_formule(asset(skill, nome_xlsx)).worksheets:
            for riga in ws.iter_rows():
                for cella in riga:
                    if isinstance(cella.value, str) and cella.value.startswith("="):
                        assert not re.search(r"(?<![\d.])(5300|5164)", cella.value), \
                            f"{nome_xlsx} {ws.title}!{cella.coordinate}: plafond cablato {cella.value[:80]}"


@test("proiezione-pensione.xlsx: rendimento del comparto dichiarato reale, default = montecarlo-pensione.py")
def t_rendimento_reale_fondo():
    # Revisione T5/T4: il foglio è in euro di oggi ma il campo era «Rendimento netto comparto» al 3,5%,
    # contro il 2,5% reale del Monte Carlo.
    from openpyxl import load_workbook
    wb = load_workbook(asset(*PP))
    i = wb["Input"]
    mc = _modulo_previdenza("montecarlo-pensione.py")
    assert "reale" in i["A28"].value.lower() and i["B28"].value == mc.FP_RENDIMENTO_ATTESO_REALE, \
        f"Input!A28 «{i['A28'].value}» = {i['B28'].value}, Monte Carlo {mc.FP_RENDIMENTO_ATTESO_REALE}"
    assert "inflazione" in i["C28"].value
    assert "reale" in wb["Scenari"]["A9"].value.lower()


@test("previdenza complementare: base in uscita, non dedotti, nuove erogazioni 2026, capitale al 50%, marcatore")
def t_testi_fondo():
    pc = open(os.path.join(SKILLS, "it-pianificazione", "references", "previdenza-complementare.md"), encoding="utf-8").read()
    for atteso in ("durata definita", "frazionata"):
        assert atteso in pc, f"previdenza-complementare.md: manca «{atteso}»"
    # ancorati alle frasi nuove (revisione T4: le stringhe sciolte erano già nel file di prima)
    assert re.search(r"non dedott[^\n]*31/12[^\n]*9-15%", pc), "perdita del 9-15% sui non dedotti non comunicati"
    assert "si applica al TFR conferito e ai contributi dedotti" in pc, "base in uscita sulle sole quote dedotte"
    # vantaggio del TFR nel fondo: niente stime vecchie, vantaggio fiscale separato da quello di rendimento
    for vietato in ("decine di migliaia", "15-25%", "27% medio"):
        assert vietato not in pc, f"previdenza-complementare.md: stima superata «{vietato}»"
    # nuove forme di erogazione con i vincoli (art. 11 c. 3-quater e 3-quinquies, delibera COVIP 25/6/2026)
    nuove = pc[pc.index("### Nuove forme di erogazione"):pc.index("## Heuristic per la skill")]
    for atteso in ("rate maturate", "irrevocabil", "RITA", "31/12/2026", "3-quinquies"):
        assert atteso in nuove, f"nuove forme di erogazione: manca il vincolo «{atteso}»"
    # § 2.7: vincoli di legge riletti su Normattiva e vincoli della delibera COVIP 25/6/2026 letti in
    # GU n. 155 del 7/7/2026 (revisione T14: il testo è in Gazzetta), separati per fonte
    legge, covip = nuove.split("Vincoli delle istruzioni COVIP")
    assert "in luogo della rendita vitalizia" in legge and "rate maturate e non riscosse" in legge, "vincoli di legge"
    for solo_covip in ("irrevocabil", "RITA", "non si combinano", "revoca", "non si versa", "transitorio"):
        assert solo_covip not in legge, f"vincolo della delibera COVIP presentato come vincolo di legge: «{solo_covip}»"
    assert "GU n. 155 del 7/7/2026" in covip and "non riletti" not in covip, "vincoli COVIP senza la fonte in Gazzetta"
    assert "nuovo rapporto di lavoro" in covip, "durante l'erogazione si versa ancora il TFR di un nuovo rapporto (par. 4)"
    assert "art. 258 c. 5" in legge, "c. 6-bis senza la corrispondenza 2027"
    marcatore = next(r for r in pc.splitlines() if "201-204" in r and "Verificato: 2026-10" in r)
    verificato = marcatore.split("— Verificato")[0]
    assert "delibera del 25/6/2026, letta in GU n. 155" in verificato and "restano fuori" not in marcatore, marcatore[-300:]
    # la copia in it-rebalance (sequenza-liquidazione.md) cita la stessa fonte
    sl_testo = open(os.path.join(SKILLS, "it-rebalance", "references", "sequenza-liquidazione.md"), encoding="utf-8").read()
    riga_sl = next(r for r in sl_testo.splitlines() if "irrevocabil" in r)
    assert "COVIP" in riga_sl and "GU n. 155" in riga_sl, riga_sl[:200]
    assert "mix 50/50" not in pc, "regola pratica capitale/rendita come default consulenziale"
    # esempio RAL 60k: gli ultimi ~850 € della deduzione cadono nello scaglione al 33%
    netto = _modulo_previdenza("netto-pensione.py")
    imp = 60_000 - netto.contributi_lavoratore(60_000, netto.ALIQ_CONTRIBUTI_DIP)
    risparmio = netto.irpef_lorda(imp) - netto.irpef_lorda(imp - 5_300)
    assert f"€{round(risparmio):,}".replace(",", ".") in pc, f"esempio RAL 60k: risparmio atteso €{risparmio:,.0f}"
    assert "€2.279" not in pc
    # doppia citazione dal 2027 della base in uscita (art. 258 c. 4 TU imposte sui redditi, D.Lgs. 117/2026)
    for rel in ("it-pianificazione/references/previdenza-complementare.md", "it-pianificazione/SKILL.md",
                "it-pianificazione/references/proiezione-tenore-vita.md",
                "it-pianificazione-autonomi/references/fiscalita-forfettario.md"):
        testo = open(os.path.join(SKILLS, rel), encoding="utf-8").read()
        for par in testo.split("\n\n"):
            if "art. 11 c. 6 D.Lgs. 252/2005" in par:
                assert "258" in par, f"{rel}: art. 11 c. 6 D.Lgs. 252/2005 senza «dal 2027 art. 258»: {par.strip()[:90]}"
    # stessa regola nelle altre skill: it-rebalance e l'esempio J1
    sl = open(os.path.join(SKILLS, "it-rebalance", "references", "sequenza-liquidazione.md"), encoding="utf-8").read()
    for vietato in ("almeno il 50% va in rendita vitalizia", "solo sulla parte di capitale", "non a chiamata"):
        assert vietato not in sl, f"sequenza-liquidazione.md: «{vietato}»"
    for atteso in ("durata definita", "prelievi", "contributi dedotti"):
        assert atteso in sl, f"sequenza-liquidazione.md: manca «{atteso}»"
    joint = open(os.path.join(SKILLS, "it-pianificazione", "references", "integrazione-fiscale-joint.md"), encoding="utf-8").read()
    assert "€86.700" not in joint and "11,4%" in joint, "J1: tassa in uscita sull'intero montante"
    sk = open(os.path.join(SKILLS, "it-pianificazione", "SKILL.md"), encoding="utf-8").read()
    assert "max 50% montante in molte forme" not in sk
    assert "Verificato: 2026-06" not in pc, "marcatore di giugno non aggiornato dopo la riverifica"
    assert re.search(r"201-204[^\n]*Verificato: 2026-10|Verificato: 2026-10[^\n]*201-204", pc), "marcatore senza i commi 201-204"
    assert "contributi + rendimenti già tassati" not in pc, "base imponibile in uscita con i rendimenti già tassati"
    assert not re.search(r"(?:fino al|massimo) 60%", pc), "il capitale resta al 50% (DL 62/2026)"
    ff = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "references", "fiscalita-forfettario.md"), encoding="utf-8").read()
    assert "12.800" not in ff and "15→9% sulla prestazione" not in ff, "fiscalita-forfettario.md: uscita del forfettario ancora tassata"
    for rel in ("it-pianificazione/SKILL.md", "it-pianificazione-autonomi/SKILL.md"):
        testo = open(os.path.join(SKILLS, rel), encoding="utf-8").read()
        assert "tassazione agevolata della prestazione finale (15→9%)" not in testo, f"{rel}: uscita del forfettario"


VARIANTI_PA_T6 = {
    "ord150k": {("Input", "B19"): 2, ("Input", "B21"): 150_000, ("Input", "B22"): 0},
    # affitti tassati a IRPEF ordinaria: nessuna detrazione propria, il risparmio è l'IRPEF lorda
    "forf_altri12k": {("Input", "B19"): 1, ("Input", "B28"): 3_000, ("Input", "B52"): 12_000},
    "forf_altri2k": {("Input", "B19"): 1, ("Input", "B28"): 3_000, ("Input", "B52"): 2_000},
    "forf_altri40k": {("Input", "B19"): 1, ("Input", "B28"): 8_000, ("Input", "B52"): 40_000},
    "fondo3k": {("Input", "B28"): 3_000, ("Input", "B31"): 10_000, ("Input", "B32"): 30},
    # cassa con coefficiente proprio, scritto sopra Input!B43 come dice il foglio Coefficienti
    "cassa_coeff": {("Input", "B11"): 2, ("Input", "B43"): 0.045, ("Input", "B28"): 3_000, ("Input", "B31"): 10_000},
    # cassa che imposta solo la soggettiva: l'aliquota di computo la segue (revisione delle correzioni T6)
    "cassa_inarcassa": {("Input", "B11"): 2, ("Input", "B12"): 0.145},
    "gs_24": {("Input", "B12"): 0.24},
    "decadimento_zero": {("Input", "B15"): 0.0},
    "forf8k": {("Input", "B21"): 8_000},
}


def _pensione_autonomi(i, g, r, n, massimale, coeff):
    """Previdenza autonomi: stessa meccanica L. 335/1995 dei dipendenti, sul reddito professionale.
    A montante va l'aliquota di computo (Gestione Separata: 25% IVS), non quella versata (26,07%)."""
    return _pensione_contributiva(i["B13"].value, i["B23"].value, g, r, n, massimale,
                                  _per_etichetta(i, "Aliquota di computo"), coeff)


@test("proiezione-pensione-autonomi.xlsx: massimale (150k in ordinario → versati €31.882,31, a montante €30.573,75) e rivalutazione L. 335/1995")
def t_autonomi_massimale():
    # REGRESSIONE F015: nessuna cella applicava il massimale (contributo 39.105 invece di 31.882,
    # pensione +38,8%); Previdenza!F rivalutava anche il contributo dell'anno.
    from openpyxl import load_workbook
    base = load_workbook(xlsx_ricalcolati()[asset(*PA)], data_only=True)
    v = _varianti(*PA, VARIANTI_PA_T6)
    p, f = v["ord150k"]["Previdenza"], v["ord150k"]["Fiscalità"]
    # a montante il 25% IVS (Circ. INPS 8/2026: 26,07% = 25% IVS + 0,72% + 0,35% ISCRO); si deduce tutto il versato
    assert abs(p["D5"].value - 122_295 * 0.25) < 0.01, f"Previdenza!D5 = {p['D5'].value:,.2f}"
    assert abs(f["C7"].value - 122_295 * 0.2607) < 0.01, f"Fiscalità!C7 = {f['C7'].value:,.2f} senza massimale"
    assert _per_etichetta(base["Input"], "Aliquota di computo") == 0.25
    assert base["Input"]["B14"].value == _modulo_previdenza("proiezione-inps.py").PIL_REALE, \
        "rivalutazione di default degli autonomi ≠ PIL_REALE di proiezione-inps.py"
    formule = load_workbook_formule(asset(*PA))
    assert "Input!$B$51" in formule["Previdenza"]["D5"].value and "MIN(" in formule["Previdenza"]["D5"].value
    netto = _modulo_previdenza("netto-pensione.py")
    for nome in ("ord150k", "forf8k"):  # rami della detrazione oltre 28.000 e sotto la no tax area
        p = v[nome]["Previdenza"]
        assert abs(_per_etichetta(p, "NETTA annua") - netto.netto_pensionato(p["B60"].value, 0.02, 0.0)[0]) < 0.01, \
            f"{nome}: netto della pensione (lorda {p['B60'].value:,.0f})"
    assert v["forf8k"]["Previdenza"]["B60"].value <= 8_500 < 28_000 < v["ord150k"]["Previdenza"]["B60"].value
    for nome, wb in (("default", base), ("ord150k", v["ord150k"])):
        i, p = wb["Input"], wb["Previdenza"]
        n = int(i["B7"].value)
        atteso = _pensione_autonomi(i, i["B24"].value, i["B14"].value, n, _per_etichetta(i, "Massimale contributivo"), 1.0)
        assert abs(p["B58"].value - atteso) <= 1e-6 * atteso, f"{nome}: montante {p['B58'].value:,.0f} ≠ {atteso:,.0f}"


@test("proiezione-pensione-autonomi.xlsx: il forfettario deduce il fondo solo fino agli altri redditi IRPEF")
def t_autonomi_altri_redditi():
    # REGRESSIONE F039: Fiscalità!B8 = MIN(versamento; 5.300) × 0, cablato: l'eccezione del forfettario
    # con affitti o lavoro dipendente part-time non era calcolabile.
    from openpyxl import load_workbook
    base = load_workbook(xlsx_ricalcolati()[asset(*PA)], data_only=True)
    v = _varianti(*PA, VARIANTI_PA_T6)
    for nome, wb, dedotto in (("altri 12k", v["forf_altri12k"], 3_000), ("altri 2k", v["forf_altri2k"], 2_000),
                              ("altri 40k", v["forf_altri40k"], 5_300), ("default", base, 0)):
        i, f = wb["Input"], wb["Fiscalità"]
        altri = _per_etichetta(i, "Altri redditi IRPEF")
        assert _per_etichetta(i, "Versamento dedotto") == min(dedotto, i["B28"].value), f"{nome}: versamento dedotto"
        risparmio = _irpef(altri) - _irpef(altri - min(i["B28"].value, 5_300, altri))
        assert abs(f["B15"].value - risparmio) < 0.01, f"{nome}: risparmio forfettario {f['B15'].value:,.2f} ≠ {risparmio:,.2f}"
        # colonna Ordinario: gli altri redditi si sommano al reddito professionale (revisione T6)
        x = f["C6"].value - f["C7"].value + altri
        ded = min(i["B28"].value, _per_etichetta(i, "Plafond deducibilità"))
        assert abs(f["C8"].value - ded) < 0.01 and abs(f["C9"].value - max(0, x - ded)) < 0.01, f"{nome}: Ordinario C8/C9"
        assert abs(f["C14"].value - _irpef(max(0, x))) < 0.01 and abs(f["C10"].value - _irpef(f["C9"].value)) < 0.01
        assert abs(f["C11"].value - (x - f["C10"].value)) < 0.01, f"{nome}: Ordinario C11"
        assert abs(f["C15"].value - (_irpef(x) - _irpef(max(0, x - ded)))) < 0.01, f"{nome}: risparmio ordinario"
    assert abs(v["forf_altri12k"]["Fiscalità"]["B15"].value - 690) < 0.01
    assert abs(v["forf_altri12k"]["Fiscalità"]["C15"].value - 990) < 0.01, "ordinario con 12k di altri redditi: 3.000 al 33%"
    assert abs(v["forf_altri40k"]["Fiscalità"]["B15"].value - 1_749) < 0.01, "plafond e secondo scaglione"
    # il modello vale per redditi senza detrazioni proprie: col lavoro dipendente il risparmio è minore
    c52 = load_workbook_formule(asset(*PA))["Input"]["C52"].value
    assert "detrazion" in c52 and "part-time: danno capienza" not in c52, f"Input!C52: {c52}"


def _tassa_uscita_autonomi(i):
    """Tassa in uscita del fondo degli autonomi, in euro di oggi: montante già accumulato, versamenti
    dedotti e non dedotti NON comunicati, al nominale riportato a oggi (art. 11 c. 6 D.Lgs. 252/2005)."""
    n, infl = int(i["B7"].value), i["B39"].value
    ded = _per_etichetta(i, "Versamento dedotto")
    tassato = ded + (0 if i["B47"].value == 1 else i["B28"].value - ded)
    return (i["B31"].value * (1 + infl) ** -n + sum(tassato * (1 + infl) ** (t - n) for t in range(n))) * i["B38"].value


def _scenari_autonomi(wb, nome):
    """Tabella Scenari del Riepilogo autonomi contro repliche indipendenti, colonna per colonna:
    pensione lorda (massimale, aliquota di computo, coefficiente effettivo di Input!B43), netta con
    netto_pensionato(), rendita del fondo al netto della tassa in uscita, totale e gap mai letti dal foglio."""
    i, p, c, r = wb["Input"], wb["Previdenza"], wb["Complementare"], wb["Riepilogo"]
    netto = _modulo_previdenza("netto-pensione.py")
    righe = {str(r[f"A{k}"].value): k for k in range(1, r.max_row + 1) if r[f"A{k}"].value}
    def riga(testo):
        return next(k for e, k in righe.items() if e.startswith(testo))
    intest = riga("Voce")
    assert [r[f"{x}{intest}"].value for x in "BCD"] == ["Conservativo", "Base", "Ottimistico"], nome
    # Base = fogli di calcolo, anche con il coefficiente della cassa scritto in Input!B43
    assert abs(r[f"C{riga('Pensione obbligatoria lorda')}"].value - p["B60"].value) < 0.01, f"{nome}: Base lorda"
    assert abs(r[f"C{riga('Pensione obbligatoria netta')}"].value - _per_etichetta(p, "NETTA annua")) < 0.01, nome
    assert abs(r[f"C{riga('Rendita fondo')}"].value - c["B62"].value) < 0.01, f"{nome}: Base ≠ Complementare!B62"
    spesa = _per_etichetta(i, "Spesa mensile attuale") * 12 * _per_etichetta(i, "Fattore riduzione spesa")
    n, massimale = int(i["B7"].value), _per_etichetta(i, "Massimale contributivo")
    dec_base = i["B15"].value
    # coefficiente replicato dalla tabella (o quello della cassa scritto nella variante), mai letto da Input!B43
    coeff = VARIANTI_PA_T6["cassa_coeff"][("Input", "B43")] if nome == "cassa_coeff" else \
        _coeff_excel(wb, i["B6"].value) * (1 - dec_base) ** (n / 2)
    assert abs(p["B59"].value - coeff) < 1e-12, f"{nome}: coefficiente proiettato {p['B59'].value} ≠ {coeff}"
    tassa = _tassa_uscita_autonomi(i)
    lorde = []
    for col in "BCD":
        g, rv, d, rend = (r[f"{col}{riga(t)}"].value for t in ("Crescita reddito", "Rivalutazione montante",
                                                                "Decadimento", "Rendimento netto fondo"))
        coeff_col = coeff * ((1 - d) / (1 - dec_base)) ** (n / 2)
        attesa = _pensione_autonomi(i, g, rv, n, massimale, coeff_col)
        lorda = r[f"{col}{riga('Pensione obbligatoria lorda')}"].value
        assert abs(lorda - attesa) <= 1e-6 * attesa, f"{nome} {col}: pensione {lorda:,.2f} ≠ {attesa:,.2f}"
        netta = netto.netto_pensionato(attesa, 0.02, 0.0)[0]
        assert abs(r[f"{col}{riga('Pensione obbligatoria netta')}"].value - netta) < 0.01, f"{nome} {col}: netta"
        montante = i["B31"].value * (1 + rend) ** n + sum(i["B28"].value * (1 + rend) ** (n - t) for t in range(n))
        rendita = (montante - tassa) * coeff_col
        nel_foglio = r[f"{col}{riga('Rendita fondo')}"].value
        assert abs(nel_foglio - rendita) <= 1e-6 * max(rendita, 1), \
            f"{nome} {col}: rendita del fondo {nel_foglio:,.2f} ≠ {rendita:,.2f}"
        tot = netta + rendita
        assert abs(r[f"{col}{riga('Pensione totale netta')}"].value - tot) < 0.01, f"{nome} {col}: totale netto"
        assert abs(r[f"{col}{riga('Spesa target')}"].value - spesa) < 0.01, f"{nome} {col}: spesa target in euro di oggi"
        assert abs(r[f"{col}{riga('GAP')}"].value - (spesa - tot)) < 0.01, f"{nome} {col}: gap = spesa − pensione netta"
        lorde.append(attesa)
    assert lorde[0] < lorde[1] < lorde[2], f"{nome}: scenari non ordinati {lorde}"


@test("proiezione-pensione-autonomi.xlsx: pensione netta e tre scenari sul gap rispetto alla spesa target")
def t_autonomi_scenari():
    # REGRESSIONE F039: nessun netto, gap solo rispetto al reddito, «Scenari» = due righe.
    # Revisione T6: totale e gap verificati senza leggere il foglio; sopra il massimale; coefficiente
    # della cassa in Input!B43; tassa in uscita su dedotti e non dedotti non comunicati.
    from openpyxl import load_workbook
    wb = load_workbook(xlsx_ricalcolati()[asset(*PA)], data_only=True)
    netto = _modulo_previdenza("netto-pensione.py")
    assert abs(_per_etichetta(wb["Previdenza"], "NETTA annua")
               - netto.netto_pensionato(wb["Previdenza"]["B60"].value, 0.02, 0.0)[0]) < 0.01, "pensione netta"
    v6, v4 = _varianti(*PA, VARIANTI_PA_T6), _varianti(*PA, VARIANTI_PA_T4)
    i = v6["ord150k"]["Input"]
    assert i["B23"].value > _per_etichetta(i, "Massimale contributivo"), "ord150k: il massimale deve scattare dall'anno 0"
    for nome, w in (("default", wb), ("ord150k", v6["ord150k"]), ("fondo3k", v6["fondo3k"]),
                    ("cassa_coeff", v6["cassa_coeff"]), ("ordinario", v4["ordinario"]),
                    ("forf_non_comunica", v4["forf_non_comunica"]), ("decadimento_zero", v6["decadimento_zero"])):
        _scenari_autonomi(w, nome)
    # aliquota di computo: segue la soggettiva della cassa; in Gestione Separata è l'IVS (25%, o 24%)
    for nome, attesa in (("cassa_inarcassa", 0.145), ("gs_24", 0.24)):
        i, p = v6[nome]["Input"], v6[nome]["Previdenza"]
        assert abs(_per_etichetta(i, "Aliquota di computo") - attesa) < 1e-12, f"{nome}: aliquota di computo"
        assert abs(p["D5"].value - p["C5"].value * attesa) < 0.01, f"{nome}: contributo a montante"
    assert v6["fondo3k"]["Complementare"]["B62"].value > 0 and v4["forf_non_comunica"]["Complementare"]["B60"].value > 0


@test("casse professionali: ogni riga della tabella ha una fonte ufficiale e il marcatore, dati 2026 corretti")
def t_casse_fonti():
    # F038/T6: tabella «indicativa, da verificare» senza fonti; Inarcassa con un 3% oltre il massimale
    # abolito dal 2013, Forense con il volontario all'1-10% (è 1-20%).
    testo = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "references", "casse-professionali.md"),
                 encoding="utf-8").read()
    righe = [r for r in testo.splitlines() if r.startswith("| **")]
    assert len(righe) >= 6, f"tabella casse: {len(righe)} righe"
    for riga in righe:
        nome = riga.split("**")[1]
        link = re.findall(r"\]\((https://[^)]+)\)", riga)
        assert link and all(re.match(r"https://[^/]+/\S+", u) for u in link), \
            f"{nome}: ogni link deve puntare a una pagina ufficiale, non alla homepage: {link}"
        assert "Verificato: 2026-10" in riga, f"{nome}: manca il marcatore"
    per_nome = {r.split("**")[1]: r for r in righe}
    assert "2.785" in per_nome["Inarcassa"] and "3%" not in per_nome["Inarcassa"], per_nome["Inarcassa"][:160]
    assert "reddito medio" in per_nome["Inarcassa"] and "non oltre i 35" in per_nome["Inarcassa"], "Inarcassa: limiti dell'agevolazione under 35"
    # RGP art. 4.4 verificato: soglia = reddito medio del biennio precedente, contribuzione figurativa a 25 anni
    assert "da verificare sul regolamento" not in per_nome["Inarcassa"] and "25 anni" in per_nome["Inarcassa"], \
        "Inarcassa: condizioni under 35 dal RGP art. 4.4 (soglia di reddito, integrazione figurativa)"
    assert "20%" in per_nome["Cassa Forense"] and "131.800" in per_nome["Cassa Forense"], per_nome["Cassa Forense"][:160]
    assert "209.300" in per_nome["CNPADC"] and "856" in per_nome["ENPAP"], "CNPADC/ENPAP"


@test("previdenza: requisiti 2027-2028 completi nelle due reference, tassi storici veri, nessun dominio inesistente")
def t_requisiti_e_link_inps():
    # Revisione T5. Requisiti: Circ. INPS 28/2026, All. 2 (anticipata ordinaria 43a1m/42a1m dal 2028,
    # contributi dell'anticipata contributiva adeguati anche loro, finestra di 3 mesi).
    dip = open(os.path.join(SKILLS, "it-pianificazione", "references", "previdenza-obbligatoria.md"),
               encoding="utf-8").read()
    gs = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "references", "previdenza-gestione-separata.md"),
              encoding="utf-8").read()
    for nome, testo in (("previdenza-obbligatoria.md", dip), ("previdenza-gestione-separata.md", gs)):
        for req in ("42 anni e 11 mesi", "43 anni e 1 mese", "42 anni e 1 mese", "20 anni e 1 mese", "20 anni e 3 mesi"):
            assert req in testo, f"{nome}: manca «{req}» tra i requisiti 2027-2028"
    assert not re.search(r"Dal 2027: 42 anni e 11 mesi", dip), "anticipata ordinaria: «dal 2027» copre anche il 2028"
    for req in ("71 anni e 3 mesi", "41 anni e 3 mesi"):
        assert req in dip, f"previdenza-obbligatoria.md: manca «{req}»"
    ponte = open(asset("it-pianificazione", "ponte-pensione.py"), encoding="utf-8").read()
    inizio = ponte.index('"""') + 3
    doc = " ".join(ponte[inizio:ponte.index('"""', inizio)].split())
    assert "20 anni e 1 mese" in doc and "20 anni e 3 mesi" in doc and re.search(r"(tre|3) mesi dopo", doc), \
        "ponte-pensione: anticipata contributiva senza i contributi adeguati o senza la finestra di 3 mesi"
    # tassi nominali di rivalutazione: medie dalla tabella ufficiale dello script, non «1,5-2,5%»
    tassi = carica_modulo(asset("it-pianificazione", "importa-previdenza.py")).TASSI_CAPITALIZZAZIONE
    def media(da, a):
        prodotto = 1.0
        for anno in range(da, a + 1):
            prodotto *= tassi[anno]
        return prodotto ** (1 / (a - da + 1)) - 1
    for da in (1996, 2006):
        cifra = f"~{media(da, 2026) * 100:.1f}%".replace(".", ",")
        assert f"{cifra} annuo nel {da}-2026" in dip, f"previdenza-obbligatoria.md: media {da}-2026 attesa {cifra}"
    assert "1,5-2,5% annuo negli ultimi decenni" not in dip
    # mypensione.it non è un dominio INPS: le credenziali SPID vanno solo sul portale INPS
    for rel, testo in _file_testo(SKILLS, os.path.join(ROOT, "commands")):
        assert "mypensione" not in testo.lower(), f"{rel}: rimando a «mypensione», dominio che non è dell'INPS"
        assert "PIN/CIE/SPID" not in testo, f"{rel}: il PIN INPS dei cittadini non esiste più dal 2021"
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert "mypensione" not in readme.lower(), "README: rimando a «mypensione»"
    # cuneo L. 207/2024: il c. 6 (ulteriore detrazione) vale fino al 2026, poi il TUIR 2027
    netto = open(asset("it-pianificazione", "netto-pensione.py"), encoding="utf-8").read()
    netto = " ".join(netto.split())
    assert re.search(r"c\. 6 vale fino al 2026", netto) and "D.Lgs. 117/2026" in netto, \
        "netto-pensione: il c. 6 della L. 207/2024 senza la doppia citazione dal 2027"
    # comma verificato sul testo in GU (S.O. 26 alla GU 152/2026): art. 13 c. 10, abrogazione art. 376 c. 1 lett. pppppp
    assert "art. 13 c. 10" in netto and "comma da verificare" not in netto, \
        "netto-pensione: l'ulteriore detrazione dal 2027 è l'art. 13 c. 10 D.Lgs. 117/2026"


@test("previdenza: coefficienti 2027-2028 nella reference e nelle skill, esempi ricalcolati, cosa fare di JSON e fogli vecchi")
def t_coefficienti_testi_2027():
    leggi = lambda *p: open(os.path.join(SKILLS, *p), encoding="utf-8").read()
    rif = leggi("it-pianificazione", "references", "previdenza-obbligatoria.md")
    it = lambda x, d: f"{x:.{d}f}".replace(".", ",")
    for eta, (div, coeff) in DECRETO_COEFF_2027.items():
        assert f"| {eta} | {it(div, 3)} | **{it(coeff * 100, 3)}%** |" in rif, f"reference: riga dei {eta} anni"
    for atteso in ("16 ottobre 2026", "1° gennaio 2027", "| 67 | 5,608% | 5,514% | -1,68% |", "5,6266%", "€16.542",
                   "€16.880", "€17.121", "4,199%", "€33.004", "€43.340", "1,2-2,2%", "2029-2030", "€13.844"):
        assert atteso in rif, f"previdenza-obbligatoria.md: manca «{atteso}»"
    for superato in ("atteso entro novembre 2026", "atteso novembre 2026", "5,7247%", "€16.824", "4,271%", "1,5-2,2%"):
        assert superato not in rif, f"previdenza-obbligatoria.md: resta «{superato}»"
    skill = leggi("it-pianificazione", "SKILL.md")
    gs = leggi("it-pianificazione-autonomi", "references", "previdenza-gestione-separata.md")
    assert "a 67 anni = **5,514%** (era 5,608%)" in skill and "Coefficiente attuale a 67 anni: 5,514%" in skill
    assert "4,199%" in skill and "€33.004" in skill and "€43.340" in skill
    assert "A 67 anni = 5,514% per il biennio 2027-2028" in gs and "5,608%" not in gs
    for nome, testo in (("it-pianificazione/SKILL.md", skill), ("previdenza-gestione-separata.md", gs),
                        ("it-pianificazione-autonomi/SKILL.md", leggi("it-pianificazione-autonomi", "SKILL.md"))):
        assert "20/11/2024" not in testo and "16/10/2026" in testo, f"{nome}: il decreto citato è ancora quello del 2024"
    # Review Focus 1 e 2: i JSON e i fogli compilati prima dell'aggiornamento portano i numeri vecchi
    assert "rilancia la catena dall'inizio" in skill and "foglio Coefficienti della tua copia" in skill
    # revisione finale dell'ondata 0, I-1: chi usa l'Excel degli autonomi ha solo la sua copia del foglio
    autonomi = leggi("it-pianificazione-autonomi", "SKILL.md")
    assert "foglio Coefficienti della tua copia" in autonomi and "prima della 0.13.0" in autonomi
    # M-6: 33.004 / 43.340 × 78% = 59,4%
    assert "da un irrealistico 78% a un realistico 59%" in skill
    # M-1 e M-7: il marcatore sta sul decreto nuovo, non sulla citazione del vecchio, e la frase non invecchia a gennaio
    sezione = rif.split("## Coefficienti di trasformazione 2027-2028")[1].split("\n| Età |")[0]
    assert sezione.index("Verificato: 2026-11") < sezione.index("20 novembre 2024") and "valgono ancora" not in sezione, sezione
    # M-2: la storia delle due skill dice tutto ciò che la versione porta, non solo ciò che era fatto al primo commit
    storia = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read().split("## Storia delle skill")[1]
    v014 = storia.split("#### v0.14 (plugin 0.13.0)")[1].split("####")[0]
    v06 = storia.split("#### v0.6 (plugin 0.13.0)")[1].split("####")[0]
    for parola in ("foglio Coefficienti di", "tasso di capitalizzazione 2026", "ANNO_CORRENTE"):
        assert parola in v014, f"storia di it-pianificazione v0.14: manca «{parola}»"
    assert "foglio Coefficienti di" in v06 and "copia già compilata" in v06, v06


# ══════════════════ it-pianificazione-obiettivi (goals-based) ══════════════════

def _excel_test(obiettivi):
    """Copia del pianificatore con gli obiettivi dati; ritorna il path."""
    from openpyxl import load_workbook
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, "p.xlsx")
    shutil.copy(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"), dst)
    wb = load_workbook(dst)
    o = wb["Obiettivi"]
    for i, (nome, target, oriz, prof, gia, prio, tipo) in enumerate(obiettivi):
        r = 5 + i
        for col, v in zip("ABCDFGN", (nome, target, oriz, prof, gia, prio, tipo)):
            o[f"{col}{r}"] = v
    # F022: azzera TUTTE le righe residue (5..14): prima restava la riga demo 7 con un solo obiettivo
    for r in range(5 + len(obiettivi), 15):
        for col in "ABCDFGN":
            o[f"{col}{r}"] = None
    wb.save(dst)
    return dst


@test("glidepath: REGRESSIONE obiettivi senza target (entrano, marcati (max), aggregato coerente)")
def t_glidepath_senza_target():
    xlsx = _excel_test([
        ("Con target", 50000, 10, "Moderato", 10000, "importante", "terminante"),
        ("Senza target", None, 20, "Crescita massima", 20000, "desiderabile", "permanente"),
    ])
    rc, out = run_script(asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"), xlsx)
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    assert rc == 0, out[-400:]
    assert "(max" in out, "marcatore (max) assente: obiettivo senza target saltato?"
    assert "PORTAFOGLIO" in out
    # il permanente senza target non de-riska: la sua colonna resta al 90% anche all'ultimo anno
    ultima = [r for r in out.splitlines() if re.match(r"\s*20\s\s", r)]
    assert ultima and "90%" in ultima[-1], "il permanente senza target deve restare al 90%"


def _pianificatore_modificato(modifica):
    """Copia del pianificatore d'esempio a cui `modifica(wb)` applica un caso limite; ritorna il path."""
    from openpyxl import load_workbook
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, "p.xlsx")
    shutil.copy(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"), dst)
    wb = load_workbook(dst)
    modifica(wb)
    wb.save(dst)
    return dst


@test("T9 lettore unico del pianificatore: profilo minuscolo, target vuoto, 1,5 anni, foglio mancante, già coperto")
def t_lettore_pianificatore():
    # F028: quattro lettori con filtri diversi; «crescita» dava 0% al glide path, KeyError all'allocatore e
    # «Salto» al Monte Carlo; il target vuoto spariva in silenzio; 1,5 anni diventava 1; la riserva già
    # piena risultava «da versamenti». Ora un solo lettore con le stesse regole per i quattro script.
    OB = "it-pianificazione-obiettivi"
    script = {n: asset(OB, n) for n in ("glidepath-obiettivi.py", "montecarlo-obiettivi.py",
                                        "allocatore-capitale.py", "asset-location-optimizer.py")}
    motore = carica_modulo(asset(OB, "motore_bootstrap.py"))
    avvisi = []
    d = motore.leggi_pianificatore(asset(OB, "pianificatore-obiettivi.xlsx"), avvisa=avvisi.append)
    assert [g["nome"] for g in d["obiettivi"]] == ["Fondo di emergenza", "Anticipo casa", "Lungo termine / libertà"]
    assert d["capacita"] == 1200 and d["inflazione"] == 0.02 and d["finestra"] == 7 and d["finestra_nel_foglio"]
    assert d["profili"]["Crescita"] == {"rendimento": 0.055, "volatilita": 0.13, "azionario": 0.65}
    casa = d["obiettivi"][1]
    assert casa == {"nome": "Anticipo casa", "target_oggi": 40000.0, "orizzonte": 6, "profilo": "Moderato",
                    "gia": 5000.0, "priorita": "importante", "tipo": "terminante", "permanente": False, "coperto": False}
    assert d["obiettivi"][0]["permanente"] and d["obiettivi"][0]["priorita"] == "essenziale"
    assert any("dentro il plugin" in a for a in avvisi), "il modello dentro il plugin va segnalato"
    # (a) profilo in minuscolo e con spazi: canonico della tabella, stessi numeri di «Crescita» in tutti e quattro
    xlsx = _excel_test([("Lungo", 100000, 20, " crescita ", 0, "desiderabile", "terminante")])
    d = motore.leggi_pianificatore(xlsx, avvisa=avvisi.append)
    assert d["obiettivi"][0]["profilo"] == "Crescita", d["obiettivi"][0]
    assert not any("dentro il plugin" in a for a in avvisi[1:]), "una copia fuori dal plugin non va segnalata"
    for nome, path in script.items():
        rc, out = run_script(path, xlsx)
        assert rc == 0 and "Traceback" not in out and "Salto" not in out and "non in tabella" not in out, f"{nome}: {out[-300:]}"
    rc, out = run_script(script["glidepath-obiettivi.py"], xlsx)
    assert re.search(r"^\s+1\s+65%", out, re.M) and "Lungo: €384/mese" in out, \
        f"glide path con «crescita»: attesi il 65% del profilo Crescita all'anno 1 e €384/mese (prima dava 0%): {out[:900]}"
    rc, out = run_script(script["montecarlo-obiettivi.py"], xlsx)
    assert "Rendimento 5,5% · volatilità 13,0%" in out, out[-600:]
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # (b) target vuoto: il glide path e l'asset location lo tengono; Monte Carlo e allocatore lo escludono dicendolo
    xlsx = _excel_test([("Con target", 50000, 10, "Moderato", 10000, "importante", "terminante"),
                        ("Senza target", None, 15, "Crescita", 20000, "desiderabile", "terminante")])
    assert motore.leggi_pianificatore(xlsx)["obiettivi"][1]["target_oggi"] is None
    rc, out = run_script(script["glidepath-obiettivi.py"], xlsx)
    assert rc == 0 and "(max)" in out, out[-300:]
    for nome in ("montecarlo-obiettivi.py", "allocatore-capitale.py"):
        rc, out = run_script(script[nome], xlsx)
        assert rc == 0 and "Senza target: senza importo target" in out and "escluso" in out, f"{nome}: {out[-400:]}"
        assert "Con target" in out
    # revisione T9: all'asset location il target non serve (contano capitale, orizzonte e profilo),
    # quindi l'obiettivo «il più possibile» a lungo termine entra nel confronto PIR/dossier
    rc, out = run_script(script["asset-location-optimizer.py"], xlsx)
    assert rc == 0 and "▸ Senza target" in out and "scenario di esempio" not in out, out[-500:]
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # revisione T9: due obiettivi con lo stesso nome mescolavano i calendari del glide path (chiave = nome)
    xlsx = _excel_test([("Anticipo casa", 40000, 6, "Moderato", 0, "importante", "terminante"),
                        (" anticipo CASA", 20000, 3, "Conservativo", 0, "importante", "terminante")])
    for nome, path in script.items():
        rc, out = run_script(path, xlsx)
        assert rc == 1 and "ERRORE:" in out and "ripetuto" in out and "Obiettivi!A6" in out and "Obiettivi!A5" in out, f"{nome}: {out[-300:]}"
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # (c) orizzonte 1,5 anni: errore esplicito, non «1 anni»; (f) profilo ignoto: errore con la tabella
    for caso, atteso in ((("Casa", 40000, 1.5, "Moderato", 0, "importante", "terminante"), "anni interi"),
                         (("Casa", 40000, 6, "Boh", 0, "importante", "terminante"), "non è nella tabella dei profili")):
        xlsx = _excel_test([caso])
        for nome, path in script.items():
            rc, out = run_script(path, xlsx)
            assert rc == 1 and "ERRORE:" in out and atteso in out and "Traceback" not in out, f"{nome} {caso[2:4]}: rc {rc}, {out[-300:]}"
        shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # (d) riserva già coperta: «già coperto», non «da versamenti»
    xlsx = _excel_test([("Fondo di emergenza", 12000, 2, "Preservazione", 12000, "essenziale", "permanente"),
                        ("Casa", 40000, 6, "Moderato", 5000, "importante", "terminante")])
    assert motore.leggi_pianificatore(xlsx)["obiettivi"][0]["coperto"] is True
    rc, out = run_script(script["allocatore-capitale.py"], xlsx, "50000")
    riga = next(r for r in out.splitlines() if r.strip().startswith("Fondo di emergenza"))
    assert rc == 0 and "già coperto" in riga and "da versamenti" not in riga, riga
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # (e) foglio mancante: errore, non KeyError; importo scritto come testo: errore con la cella
    xlsx = _pianificatore_modificato(lambda wb: wb.remove(wb["Parametri"]))
    for nome, path in script.items():
        rc, out = run_script(path, xlsx)
        assert rc == 1 and "foglio «Parametri» mancante" in out and "KeyError" not in out, f"{nome}: {out[-300:]}"
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # file esistente ma non xlsx (revisione T9a, codice-test 3): ERRORE, non BadZipFile
    finto = os.path.join(tempfile.mkdtemp(), "finto.xlsx")
    open(finto, "w", encoding="utf-8").write("non sono un foglio")
    for nome, path in script.items():
        rc, out = run_script(path, finto)
        assert rc == 1 and "ERRORE:" in out and "non è un pianificatore xlsx leggibile" in out and "Traceback" not in out, f"{nome}: {out[-300:]}"
    shutil.rmtree(os.path.dirname(finto), ignore_errors=True)
    # revisione T9: anche il testo che sembra un numero è un errore. Prima «1.5» diventava 15 anni,
    # «0.02» un'inflazione del 200% e «40.000» passava: ogni punto era preso per le migliaia.
    for cella, testo in (("Obiettivi!B6", "quarantamila"), ("Obiettivi!B6", "40.000"), ("Obiettivi!C6", "1.5"),
                         ("Parametri!B6", "0.02"), ("Parametri!B11", "0.025")):
        foglio, rif = cella.split("!")
        xlsx = _pianificatore_modificato(lambda wb: wb[foglio].__setitem__(rif, testo))
        for nome, path in script.items():
            rc, out = run_script(path, xlsx)
            assert rc == 1 and "ERRORE:" in out and cella in out and "testo" in out and "Traceback" not in out, \
                f"{nome}, {cella} = {testo!r}: rc {rc}, {out[-300:]}"
        shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # (h) riga col nome ma senza orizzonte: scartata con il motivo; riga senza nome: scartata
    def incompleta(wb):
        o = wb["Obiettivi"]
        o["A8"], o["B8"], o["D8"] = "Monca", 1000, "Moderato"
        o["B9"], o["C9"], o["D9"] = 5000, 3, "Moderato"
    xlsx = _pianificatore_modificato(incompleta)
    avvisi = []
    d = motore.leggi_pianificatore(xlsx, avvisa=avvisi.append)
    assert [g["nome"] for g in d["obiettivi"]] == ["Fondo di emergenza", "Anticipo casa", "Lungo termine / libertà"]
    assert any("«Monca» scartato, manca orizzonte" in a for a in avvisi) and any("riga 9" in a and "senza nome" in a for a in avvisi), avvisi
    rc, out = run_script(script["montecarlo-obiettivi.py"], xlsx)
    assert rc == 0 and "«Monca» scartato" in out, out[-400:]
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)


@test("O4 aggiustamento: il JSON del glide path porta priorità e dati d'esempio, e nient'altro di nuovo")
def t_o4_at_glide_json():
    gp = asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py")
    avviso = "Stai leggendo il pianificatore d'esempio"

    def esegui(*excel):
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "g.json")
            rc, out = run_script(gp, *excel, "--json", dst)
            assert rc == 0, out[-400:]
            with open(dst, encoding="utf-8") as f:
                return json.load(f), out

    def su_copia(modifica):
        xlsx = _pianificatore_modificato(modifica)
        try:
            d, out = esegui(xlsx)
        finally:
            shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
        assert avviso not in out, "una copia fuori dal plugin non va segnalata"
        return d

    d, out = esegui()
    assert d.get("dati_esempio") is True, f"default del plugin: dati_esempio {d.get('dati_esempio')!r}"
    assert out.count(avviso) == 1, f"avviso sul modello atteso una volta sola, non {out.count(avviso)}"
    assert [g.get("priorita") for g in d["obiettivi"]] == ["essenziale", "importante", "desiderabile"], d["obiettivi"]
    assert set(d) == {"finestra", "atterraggio", "curvatura", "inflazione", "scarti_dal_foglio", "anni",
                      "portafoglio", "obiettivi", "dati_esempio"}, sorted(d)
    for g in d["obiettivi"]:
        assert set(g) == {"nome", "profilo", "orizzonte", "permanente", "target_oggi", "gia", "versamento_mensile",
                          "quota_azionaria", "capitale_proiettato", "priorita"}, sorted(g)
    # conta il contenuto, non il percorso: la copia identica resta d'esempio, un euro in più no
    assert su_copia(lambda wb: None)["dati_esempio"] is True
    assert su_copia(lambda wb: wb["Obiettivi"].__setitem__("F6", 5001))["dati_esempio"] is False
    assert su_copia(lambda wb: wb["Parametri"].__setitem__("B5", 1201))["dati_esempio"] is False      # il risparmio mensile
    casa = su_copia(lambda wb: wb["Obiettivi"].__setitem__("G6", None))["obiettivi"][1]
    assert casa["nome"] == "Anticipo casa" and casa["priorita"] == "", casa


AT = asset("it-pianificazione-obiettivi", "aggiustamento-target.py")
PIANO_AT = [("Fondo di emergenza", 15000, 1, "Preservazione", 15000, "essenziale", "permanente"),
            ("Auto", 20000, 4, "Conservativo", 10000, "importante", "terminante"),
            ("Integrazione della pensione", 300000, 12, "Crescita", 200000, "desiderabile", "terminante"),
            ("Aiuto ai figli", 60000, 10, "Moderato", 50000, "importante", "terminante")]
# caso → (piano, persona): "AB" è PIANO_AT con la persona di 58 anni degli esempi A e B (profilo, età, quota del reddito in
# azioni del datore); "CDE" il modello con altri già accantonato; "F" gli esempi del plugin senza modifiche
CASI_AT = {"A": ("AB", ("privato_ciclico", 58, 0)), "finanza": ("AB", ("finanza", 58, 0)),
           "B58": ("AB", ("pubblico", 58, 0)), "B62": ("AB", ("pubblico", 62, 0)),
           "stabile": ("AB", ("privato_stabile", 58, 0)), "stabile30": ("AB", ("privato_stabile", 30, 0)),
           "stabile64": ("AB", ("privato_stabile", 64, 0)), "datore": ("AB", ("privato_stabile", 58, 0.1)),
           "C": ("CDE", "sviluppatore"), "D": ("CDE", "nucleo"), "E": ("CDE", "sviluppatore"), "F": ("F", "esempio")}
_INGRESSI_AT = {}


def _persona_at(profilo, eta, datore, **persona):
    """I dati di capitale-umano.py della persona degli esempi A e B; `persona` cambia altri suoi campi."""
    d = _cu_esempio()
    del d["persona"]["settore"]
    d["persona"].update(profilo=profilo, eta=eta, override={}, quota_reddito_azioni_datore=datore, **persona)
    for p, valore in zip(d["posizioni"], (150000, 100000)):
        p["valore"] = valore
    d["liquidita"] = 25000
    return d


def _lente_at(dati):
    """Il JSON di capitale-umano.py su questi dati, come dizionario."""
    with tempfile.TemporaryDirectory() as tmp:
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "persona.json"), dati), "--json", "-", cwd=tmp)
    assert rc == 0, se[-400:]
    return json.loads(so)


def _ingressi_at(caso):
    """I percorsi dei due JSON della catena vera (glide path, capitale umano) di un esempio dell'aggiustamento, ciascuno
    scritto una volta sola per esecuzione della suite. I file sono condivisi: chi li modifica lavora su una copia."""
    piano, persona = CASI_AT[caso]
    if piano not in _INGRESSI_AT:
        cartella = tempfile.mkdtemp(prefix="aggiustamento-")
        if piano == "AB":
            xlsx = _excel_test(PIANO_AT)
        elif piano == "CDE":
            def gia(wb):
                for cella, valore in (("F5", 12000), ("F6", 10000), ("F7", 68000)):
                    wb["Obiettivi"][cella] = valore
            xlsx = _pianificatore_modificato(gia)
        else:
            xlsx = _pianificatore_modificato(lambda wb: None)
        rc, out = run_script(asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"), xlsx, "--json", "glide.json", cwd=cartella)
        shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
        assert rc == 0, out[-400:]
        _INGRESSI_AT[piano] = os.path.join(cartella, "glide.json")
    if persona not in _INGRESSI_AT:
        cartella = tempfile.mkdtemp(prefix="aggiustamento-")
        if persona == "nucleo":
            d = dict(_cu_nucleo(), risparmio_annuo=13000)
        else:
            d = _cu_esempio() if isinstance(persona, str) else _persona_at(*persona)
            if persona == "sviluppatore":
                d["risparmio_annuo"] = 10000
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(cartella, "persona.json"), d), "--json", "cu.json", cwd=cartella)
        assert rc == 0, se[-400:]
        _INGRESSI_AT[persona] = os.path.join(cartella, "cu.json")
    return _INGRESSI_AT[piano], _INGRESSI_AT[persona]


def _at(caso, *args):
    """Lancia aggiustamento-target.py su un esempio: (JSON, stdout); pretende rc 0."""
    glide, cu = _ingressi_at(caso)
    with tempfile.TemporaryDirectory() as tmp:
        rc, so, se = run_script_split(AT, "--from", glide, "--from", cu, *args, "--json", "at.json", cwd=tmp)
        assert rc == 0, (caso, args, rc, se[-400:])
        with open(os.path.join(tmp, "at.json"), encoding="utf-8") as f:
            return json.load(f), so


def _at_errore(args, *attesi):
    """Lancia aggiustamento-target.py e pretende un errore sui dati pulito, con `attesi` nel messaggio; ritorna stderr."""
    with tempfile.TemporaryDirectory() as tmp:
        rc, so, se = run_script_split(AT, *args, cwd=tmp)
    assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (args, rc, so[-200:], se[-400:])
    # con --set il motore ha già stampato l'elenco degli override: del report non c'è niente
    assert not [r for r in so.splitlines() if not r.startswith("[override]")], (args, so[-300:])
    for atteso in attesi:
        assert atteso in se, f"{args}: manca «{atteso}» in «{se[-400:]}»"
    return se


@test("O4 aggiustamento: scarto dal lavoro neutro sulla catena vera, per persona e per nucleo")
def t_o4_at_scarto():
    attesi = {  # caso: (scarto, verso, [(profilo, HC, s, scarto della persona)])
        "A": (40524.41, "meno_azioni", [("privato_ciclico", 270162.75, 0.30, 40524.41)]),
        "finanza": (94747.99, "meno_azioni", [("finanza", None, 0.50, 94747.99)]),
        "B58": (-29920.58, "piu_azioni", [("pubblico", 299205.78, 0.05, -29920.58)]),
        "B62": (-16949.49, "piu_azioni", [("pubblico", 169494.93, 0.05, -16949.49)]),
        "stabile": (0, "nessuno", [("privato_stabile", None, 0.15, 0)]),
        "stabile30": (0, "nessuno", [("privato_stabile", None, 0.15, 0)]),
        "stabile64": (0, "nessuno", [("privato_stabile", None, 0.15, 0)]),
        "datore": (24208.40, "meno_azioni", [("privato_stabile", None, 0.235, 24208.40)]),
        "C": (105755.40, "meno_azioni", [("privato_ciclico", 705036.01, 0.30, 105755.40)]),
        "D": (40155.27, "meno_azioni", [("privato_ciclico", 705036.01, 0.30, 105755.40), ("pubblico", 656001.27, 0.05, -65600.13)]),
        "F": (105755.40, "meno_azioni", [("privato_ciclico", 705036.01, 0.30, 105755.40)])}
    vicino = lambda a, b: abs(a - b) < 0.0101
    for caso, (scarto, verso, persone) in attesi.items():
        d, out = _at(caso)
        assert set(d) >= {"dati_esempio", "anno_piano", "neutro", "scarto", "validita", "disclaimer"}, sorted(d)
        assert d["neutro"] == {"profilo": "privato_stabile", "quota": 0.15} and d["anno_piano"] == 0, (caso, d)
        assert d["dati_esempio"] is (caso == "F"), caso
        s = d["scarto"]
        assert set(s) == {"euro", "verso", "persone"} and s["verso"] == verso and vicino(s["euro"], scarto), (caso, s)
        assert [p["persona"] for p in s["persone"]] == list(range(1, len(persone) + 1)), (caso, s)
        for p, (profilo, HC, quota, suo) in zip(s["persone"], persone):
            assert set(p) == {"persona", "profilo", "HC", "s", "scarto"}, p
            assert p["profilo"] == profilo and p["s"] == quota and vicino(p["scarto"], suo), (caso, p)
            assert p["HC"] > 0 and (HC is None or vicino(p["HC"], HC)), (caso, p)
        # disclaimer in testa e in fondo, validità e scarto nel report
        assert out.count(d["disclaimer"]) == 2 and d["validita"] in out, out
        importo = ("-" if scarto < 0 else "") + "€" + f"{abs(round(scarto)):,}".replace(",", ".")
        assert f"  Totale: {importo} (" in out and "-€0" not in out, (caso, importo, out)
    # l'ordine dei due file non conta; con --json - stdout è il solo JSON, anche con un --set
    glide, cu = _ingressi_at("A")
    dritto, _ = _at("A")
    with tempfile.TemporaryDirectory() as tmp:
        rc, so, se = run_script_split(AT, "--from", cu, "--from", glide, "--set", "ANNO_PIANO=0", "--json", "-", cwd=tmp)
        assert rc == 0 and json.loads(so) == dritto and os.listdir(tmp) == [], (rc, so[:200], se[-300:])


@test("O4 aggiustamento: scarto sotto un euro, capitale umano nullo e scarti opposti valgono zero")
def t_o4_at_tolleranza():
    m = _modulo_obiettivi("aggiustamento-target.py")
    assert [m.verso(x) for x in (1.0, 0.99, 0, -0.99, -1.0)] == ["meno_azioni", "nessuno", "nessuno", "nessuno", "piu_azioni"]
    glide, cu = _ingressi_at("D")
    with open(cu, encoding="utf-8") as f:
        d = json.load(f)
    for HC, scarti in (((0, 0), [0, 0]), ((10000, 15004), [1500, -1500.4])):   # pensionati; due scarti opposti
        for p, valore in zip(d["persone"], HC):
            p["HC"] = valore
        with tempfile.TemporaryDirectory() as tmp:
            rc, so, se = run_script_split(AT, "--from", glide, "--from", _scrivi_json(os.path.join(tmp, "cu.json"), d),
                                          "--json", "at.json", cwd=tmp)
            assert rc == 0, se[-300:]
            with open(os.path.join(tmp, "at.json"), encoding="utf-8") as f:
                testo = f.read()
        s = json.loads(testo)["scarto"]
        assert s["euro"] == 0 and s["verso"] == "nessuno" and [p["scarto"] for p in s["persone"]] == scarti, s
        assert "-0.0" not in testo and "-€0" not in so, (testo, so)


@test("O4 aggiustamento: la quota del neutro viene dal CSV dei profili")
def t_o4_at_neutro_dal_csv():
    glide, cu = _ingressi_at("A")
    with tempfile.TemporaryDirectory() as tmp:
        for nome in ("aggiustamento-target.py", "capitale-umano.py", "motore_bootstrap.py", "profili-capitale-umano.csv"):
            shutil.copy(asset("it-pianificazione-obiettivi", nome), tmp)
        profili = os.path.join(tmp, "profili-capitale-umano.csv")
        with open(profili, encoding="utf-8") as f:
            testo = f.read()
        assert testo.count("\nprivato_stabile;0,15;") == 1
        with open(profili, "w", encoding="utf-8") as f:
            f.write(testo.replace("\nprivato_stabile;0,15;", "\nprivato_stabile;0,05;"))
        rc, so, se = run_script_split(os.path.join(tmp, "aggiustamento-target.py"), "--from", glide, "--from", cu, "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        d = json.loads(so)
        assert d["neutro"] == {"profilo": "privato_stabile", "quota": 0.05} and abs(d["scarto"]["euro"] - 67540.69) < 0.0101, d


@test("O4 aggiustamento: ingressi mancanti, doppi, vecchi o illeggibili sono errori con il rimedio")
def t_o4_at_ingressi():
    glide, cu = _ingressi_at("A")
    da = lambda *percorsi: [a for p in percorsi for a in ("--from", p)]
    with open(glide, encoding="utf-8") as f:
        testo_glide = f.read()
    with open(cu, encoding="utf-8") as f:
        testo_cu = f.read()
    _at_errore([], "glidepath-obiettivi.py", "capitale-umano.py", "--json")
    _at_errore(da(glide), "capitale-umano.py", "--json")
    _at_errore(da(cu), "glidepath-obiettivi.py", "--json")
    with tempfile.TemporaryDirectory() as tmp:
        def scrivi(nome, testo, encoding="utf-8"):
            path = os.path.join(tmp, nome)
            with open(path, "w", encoding=encoding) as f:
                f.write(testo)
            return path

        def variante(nome, testo, modifica):
            d = json.loads(testo)
            modifica(d)
            return scrivi(nome, json.dumps(d))
        g2, c2 = scrivi("glide-2.json", testo_glide), scrivi("cu-2.json", testo_cu)
        _at_errore(da(glide, g2), glide, g2)
        _at_errore(da(glide, cu, g2), glide, g2)
        _at_errore(da(cu, c2), cu, c2)
        _at_errore(da(glide, cu, c2), cu, c2)
        protezione = scrivi("protezione.json", _testo_obiettivi("assets/esempio-protezione.json"))
        _at_errore(da(glide, protezione), "protezione.json")
        for nome, testo in (("lista.json", "[1, 2]"), ("numero.json", "3"), ("nullo.json", "null")):
            _at_errore(da(glide, scrivi(nome, testo)), nome)
        # il glide path di una versione precedente, o con campi che non si possono leggere
        rigenera = ("rigenera", "glidepath-obiettivi.py --json")
        for i, modifica in enumerate((lambda d: d["obiettivi"][2].pop("priorita"), lambda d: d.pop("dati_esempio"),
                                      lambda d: d.update(dati_esempio="no"), lambda d: d.update(anni=[]),
                                      lambda d: d.update(obiettivi=[]), lambda d: d.update(obiettivi=[1]),
                                      lambda d: d["obiettivi"][1].update(gia=None),
                                      lambda d: [g.update(gia=1.7e308) for g in d["obiettivi"]], lambda d: d["obiettivi"][1].update(quota_azionaria=[0.1]),
                                      lambda d: d["portafoglio"].pop(), lambda d: d.pop("atterraggio"))):
            nome = f"glide-vecchio-{i}.json"
            _at_errore(da(variante(nome, testo_glide, modifica), cu), nome, *rigenera)
        rigenera = ("rigenera", "capitale-umano.py --json")
        for i, modifica in enumerate((lambda d: d.pop("persone"), lambda d: d.update(persone=[]), lambda d: d.update(persone=["x"]),
                                      lambda d: d.pop("dati_esempio"), lambda d: d.update(bilancio={}),
                                      lambda d: d["persone"][0].update(HC="molto"), lambda d: d["persone"][0].update(HC=float("nan")),
                                      lambda d: d["persone"][0].update(HC=10 ** 400),
                                      lambda d: d.update(persone=[dict(d["persone"][0], HC=1.7e308)] * 2),
                                      lambda d: d["persone"][0].pop("s"), lambda d: d["persone"][0].update(profilo_usato=None))):
            nome = f"cu-vecchio-{i}.json"
            _at_errore(da(glide, variante(nome, testo_cu, modifica)), nome, *rigenera)
        # file che non si leggono
        _at_errore(da(glide, os.path.join(tmp, "manca.json")), "manca.json")
        _at_errore(da(glide, tmp), tmp)
        for nome, testo, encoding in (("vuoto.json", "", "utf-8"), ("troncato.json", testo_cu[:len(testo_cu) // 2], "utf-8"),
                                      ("utf16.json", testo_cu, "utf-16"), ("annidato.json", "[" * 200000, "utf-8")):
            _at_errore(da(glide, scrivi(nome, testo, encoding)), nome)
        # con il BOM si legge
        rc, so, se = run_script_split(AT, *da(scrivi("bom.json", testo_glide, "utf-8-sig"), cu), "--json", "-", cwd=tmp)
        assert rc == 0 and json.loads(so) == _at("A")[0], (rc, se[-300:])


@test("O4 aggiustamento: un solo ingresso d'esempio è un errore, due si dichiarano")
def t_o4_at_esempio():
    (glide_a, cu_a), (glide_f, cu_f) = _ingressi_at("A"), _ingressi_at("F")
    se = _at_errore(["--from", glide_f, "--from", cu_a], glide_f, "esempio")
    assert cu_a not in se and "cu.json" not in se, se
    se = _at_errore(["--from", glide_a, "--from", cu_f], cu_f, "esempio")
    assert glide_a not in se and "glide.json" not in se, se
    d, out = _at("F")
    assert d["dati_esempio"] is True and "dati d'esempio" in out, out
    assert "dati d'esempio" not in _at("A")[1]


@test("O4 aggiustamento: valori di --set controllati, un gate non si apre per un refuso")
def t_o4_at_set():
    glide, cu = _ingressi_at("A")
    for nome, valori in (("ANNO_PIANO", ("-1", "1.5", "True", "13", "abc", "None")),
                         ("TETTO_RIDUZIONE", ("1.5", "-0.1", "abc", "True", "None")),
                         ("AGGIUSTA_IN_AUMENTO", ("si", "1", "0", "None")),
                         ("_TETTO_AUMENTO", ("0.2",)), ("_ORIZZONTE_MINIMO", ("1",)), ("_PROFILO_NEUTRO", ("pubblico",)),
                         ("_TOLLERANZA", ("0",)), ("_DISCLAIMER", ("x",)), ("_VALIDITA", ("x",))):
        for valore in valori:
            _at_errore(["--from", glide, "--from", cu, "--set", f"{nome}={valore}"], nome)
    # un nome dello script che non è una costante: lo stesso rifiuto di un refuso, prima di applicare qualunque --set
    for nome in ("quota_neutro", "json", "errore", "main", "print", "TETTO"):
        for prima in ((), ("--set", "ANNO_PIANO=1")):
            args = ["--from", glide, "--from", cu, *prima, "--set", f"{nome}=0"]
            _at_errore(args, f"--set: costante sconosciuta o malformata '{nome}=0'")
    _at_errore(["--from", glide, "--from", cu, "--set", "TETTO_RIDUZIONE=1" + "0" * 400], "TETTO_RIDUZIONE")
    _at_errore(["--from", glide, "--from", cu, "--set", "ANNO_PIANO=1" + "0" * 400], "ANNO_PIANO")
    for espressione in ("ANNO_PIANO=12", "TETTO_RIDUZIONE=0", "TETTO_RIDUZIONE=1", "AGGIUSTA_IN_AUMENTO=False"):
        d, _ = _at("A", "--set", espressione)
        assert d["anno_piano"] == (12 if espressione == "ANNO_PIANO=12" else 0), (espressione, d["anno_piano"])
    m = _modulo_obiettivi("aggiustamento-target.py")
    assert (m.ANNO_PIANO, m.TETTO_RIDUZIONE, m.AGGIUSTA_IN_AUMENTO) == (0, 0.20, False)
    assert (m._TETTO_AUMENTO, m._ORIZZONTE_MINIMO, m._PROFILO_NEUTRO, m._TOLLERANZA) == (0.10, 10, "privato_stabile", 1.0)
    motore = carica_modulo(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"))
    assert motore.costanti_sovrascrivibili(vars(m)) == ["ANNO_PIANO", "TETTO_RIDUZIONE", "AGGIUSTA_IN_AUMENTO"]


@test("O4 aggiustamento: le fixture dei due ingressi sono quelle della catena")
def t_o4_at_fixture():
    def leggi(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    glide, cu = (leggi(p) for p in _ingressi_at("A"))
    assert leggi(os.path.join(FIXTURES, "aggiustamento-glide.json")) == glide
    ridotta = leggi(os.path.join(FIXTURES, "aggiustamento-capitale-umano.json"))
    assert set(ridotta) == {"bilancio", "dati_esempio", "persone", "proiezione"} and ridotta["proiezione"] == [], ridotta
    assert set(ridotta["bilancio"]) == {"F_portafoglio"}, ridotta
    assert abs(ridotta["bilancio"]["F_portafoglio"] - cu["bilancio"]["F_portafoglio"]) <= 0.01
    assert ridotta["dati_esempio"] is cu["dati_esempio"] is False and len(ridotta["persone"]) == len(cu["persone"]) == 1
    for r, p in zip(ridotta["persone"], cu["persone"]):
        assert set(r) == {"persona", "HC", "s", "profilo_usato"} and r["persona"] == p["persona"], r
        assert abs(r["HC"] - p["HC"]) <= 0.01 and abs(r["s"] - p["s"]) <= 0.01, (r, p["HC"], p["s"])
        assert r["profilo_usato"] == {"nome": p["profilo_usato"]["nome"]}, r


# riga della tabella degli esempi: (caso, parametri, glide path con ATTERRAGGIO_AZ=0.2) → valori chiusi
_RIGHE_AT = [
    # caso, --set, atterraggio 0.2, punti prima, punti, capitale, mossi, scoperti, limiti, quote aggiustate, (originale, aggiustata)
    ("A", (), False, 0.1559, 0.1559, 260000, 39965.78, 558.63, ["atterraggio"],
     {"Auto": 0, "Integrazione della pensione": 0.4941, "Aiuto ai figli": 0.2441}, (0.5491, 0.4038)),
    ("A", ("TETTO_RIDUZIONE=0",), False, 0.1559, 0, 260000, 0, 40524.41, ["tetto"],
     {"Auto": 0.10, "Integrazione della pensione": 0.65, "Aiuto ai figli": 0.40}, (0.5491, 0.5491)),
    ("A", (), True, 0.1621, 0.1621, 250000, 40524.41, 0, [],
     {"Integrazione della pensione": 0.4879, "Aiuto ai figli": 0.2379}, (0.5491, 0.4017)),
    ("finanza", ("TETTO_RIDUZIONE=0.3",), True, 0.3790, 0.30, 250000, 70000, 24747.99, ["tetto", "atterraggio"],
     {"Integrazione della pensione": 0.35, "Aiuto ai figli": 0.20}, (0.5491, 0.2945)),
    ("B58", ("AGGIUSTA_IN_AUMENTO=True",), False, 0.1496, 0.10, 200000, 20000, 9920.58, ["tetto"],
     {"Integrazione della pensione": 0.75}, (0.5491, 0.6218)),
    ("B62", ("AGGIUSTA_IN_AUMENTO=True",), False, 0.0847, 0.0847, 200000, 16949.49, 0, [],
     {"Integrazione della pensione": 0.7347}, (0.5491, 0.6107)),
    ("datore", (), False, 0.0931, 0.0931, 260000, 24208.40, 0, [],
     {"Auto": 0.0069, "Integrazione della pensione": 0.5569, "Aiuto ai figli": 0.3069}, (0.5491, 0.4611)),
    ("C", (), False, 1.3558, 0.20, 78000, 15600, 90155.40, ["tetto"],
     {"Anticipo casa": 0.20, "LUNGO": 0.45}, (0.5356, 0.3622)),
    ("D", (), False, 0.5148, 0.20, 78000, 15600, 24555.27, ["tetto"],
     {"Anticipo casa": 0.20, "LUNGO": 0.45}, (0.5356, 0.3622)),
    ("E", ("ANNO_PIANO=15",), False, 1.5552, 0.20, 68000, 13600, 92155.40, ["tetto"],
     {"LUNGO": 0.2643}, (0.3947, 0.2247)),
    ("F", (), False, 21.1511, 0.20, 5000, 1000, 104755.40, ["tetto"], {"Anticipo casa": 0.20}, (0.40, 0.20))]


def _glide_at(obiettivi, *args, finestra=None):
    """Il JSON del glide path su un pianificatore con gli obiettivi dati (e la finestra nel foglio), come dizionario."""
    from openpyxl import load_workbook
    xlsx = _excel_test(obiettivi)
    cartella = os.path.dirname(xlsx)
    try:
        if finestra is not None:
            wb = load_workbook(xlsx)
            wb["Parametri"]["B7"] = finestra
            wb.save(xlsx)
        rc, out = run_script(asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"), xlsx, *args, "--json", "g.json", cwd=cartella)
        assert rc == 0, out[-400:]
        with open(os.path.join(cartella, "g.json"), encoding="utf-8") as f:
            return json.load(f)
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


def _at_su(glide, caso, *args):
    """Come _at, ma con un glide path dato come dizionario e la lente di `caso` (o una data anch'essa come dizionario)."""
    with tempfile.TemporaryDirectory() as tmp:
        cu = _ingressi_at(caso)[1] if isinstance(caso, str) else _scrivi_json(os.path.join(tmp, "cu.json"), caso)
        rc, so, se = run_script_split(AT, "--from", _scrivi_json(os.path.join(tmp, "glide.json"), glide), "--from", cu, *args, "--json", "at.json", cwd=tmp)
        assert rc == 0, (caso, args, rc, se[-400:])
        with open(os.path.join(tmp, "at.json"), encoding="utf-8") as f:
            return json.load(f), so


def _leggi_glide_at(caso):
    with open(_ingressi_at(caso)[0], encoding="utf-8") as f:
        return json.load(f)


def _righe_at():
    """Per ogni riga della tabella degli esempi: (riga, glide path usato, JSON, stdout)."""
    atterra = _glide_at(PIANO_AT, "--set", "ATTERRAGGIO_AZ=0.2")
    for riga in _RIGHE_AT:
        glide = atterra if riga[2] else _leggi_glide_at(riga[0])
        d, out = _at_su(glide, riga[0], *[a for s in riga[1] for a in ("--set", s)])
        yield riga, glide, d, out


@test("O4 aggiustamento: gli esempi della spec sulla catena vera")
def t_o4_at_esempi():
    quota = lambda a, b: abs(a - b) <= 0.0001 + 1e-9
    importo = lambda a, b: abs(a - b) <= 0.01 + 1e-6
    for riga, glide, d, out in _righe_at():
        caso, parametri, _, prima, punti, capitale, mossi, scoperti, limiti, quote, (originale, aggiustata) = riga
        dove, a = (caso, parametri, riga[2]), d["aggiustamento"]
        assert d["gate"]["aperto"] is True and a is not None, (dove, d["gate"])
        assert set(a) == {"punti_prima_del_tetto", "punti", "tetto", "limiti_scattati", "capitale_ammesso", "euro_mossi",
                          "euro_scoperti", "voci", "quota_complessiva"}, sorted(a)
        assert quota(a["punti_prima_del_tetto"], prima) and quota(a["punti"], punti), (dove, a)
        assert a["capitale_ammesso"] == capitale and a["limiti_scattati"] == limiti, (dove, a)
        assert importo(a["euro_mossi"], mossi) and importo(a["euro_scoperti"], scoperti), (dove, a)
        tetto = 0.10 if caso.startswith("B") else {"TETTO_RIDUZIONE=0": 0, "TETTO_RIDUZIONE=0.3": 0.3}.get("".join(parametri), 0.20)
        assert a["tetto"] == tetto, (dove, a["tetto"])
        # «LUNGO» è l'ultimo obiettivo del modello, qualunque nome abbia
        attese = {(glide["obiettivi"][-1]["nome"] if n == "LUNGO" else n): q for n, q in quote.items()}
        assert [v["nome"] for v in a["voci"]] == [g["nome"] for g in glide["obiettivi"]], (dove, a["voci"])
        assert {v["nome"] for v in a["voci"] if v["ammesso"]} == set(attese), (dove, a["voci"])
        for v, g in zip(a["voci"], glide["obiettivi"]):
            assert set(v) == {"nome", "ammesso", "motivo_esclusione", "capitale", "quota_originale", "quota_aggiustata",
                              "differenza", "euro"}, sorted(v)
            assert v["capitale"] == g["gia"] and v["ammesso"] is (v["motivo_esclusione"] is None), (dove, v)
            if v["ammesso"]:
                assert quota(v["quota_aggiustata"], attese[v["nome"]]), (dove, v)
                assert quota(v["differenza"], v["quota_aggiustata"] - v["quota_originale"]), (dove, v)
                # differenza con il segno, euro in valore assoluto
                assert v["euro"] >= 0 and abs(v["euro"] - v["capitale"] * abs(v["differenza"])) <= v["capitale"] * 0.0001, (dove, v)
            elif v["quota_originale"] is None:
                assert v["quota_aggiustata"] is None and v["differenza"] is None and v["euro"] == 0, (dove, v)
            else:
                assert v["quota_aggiustata"] == v["quota_originale"] and v["differenza"] == 0 and v["euro"] == 0, (dove, v)
            # a terminale i due target affiancati, e per gli esclusi il motivo
            sua = next(r for r in out.splitlines() if r.strip().startswith(v["nome"][:30]))
            if v["ammesso"]:
                assert _pct_at(v["quota_originale"]) in sua and _pct_at(v["quota_aggiustata"]) in sua, (dove, sua)
            else:
                assert v["motivo_esclusione"] in sua, (dove, sua)
        q = a["quota_complessiva"]
        assert set(q) == {"originale", "aggiustata", "calendario", "differenza"}, sorted(q)
        assert quota(q["originale"], originale) and quota(q["aggiustata"], aggiustata), (dove, q)
        assert q["calendario"] == glide["portafoglio"][d["anno_piano"]], (dove, q)
        assert quota(q["differenza"], aggiustata - originale), (dove, q)
        assert "target del piano" in out and "con l'aggiustamento" in out and "-€0" not in out, (dove, out)
        assert ("a decidere i punti è il tetto, non lo scarto" in out) is ("tetto" in limiti), (dove, out)
        assert f"{round(scoperti):,}".replace(",", ".") in out, (dove, out)
    # i particolari dei singoli esempi
    d, out = _at("E", "--set", "ANNO_PIANO=15")
    assert d["aggiustamento"]["quota_complessiva"]["calendario"] == 0.4288, d["aggiustamento"]["quota_complessiva"]
    assert d["aggiustamento"]["quota_complessiva"]["differenza"] == -0.17 and "42,9%" in out and "-17,0 punti" in out, out
    assert abs(d["aggiustamento"]["voci"][-1]["quota_originale"] - 0.4643) < 1e-9, d["aggiustamento"]["voci"]


def _pct_at(frazione):
    return f"{frazione * 100:.1f}".replace(".", ",") + "%"


@test("O4 aggiustamento: un obiettivo che parte sotto l'atterraggio non sale fino al pavimento")
def t_o4_at_sotto_atterraggio():
    d, _ = _at_su(_glide_at(PIANO_AT, "--set", "ATTERRAGGIO_AZ=0.2"), "A")
    auto = d["aggiustamento"]["voci"][1]
    m = _modulo_obiettivi("aggiustamento-target.py")
    assert auto["nome"] == "Auto" and auto["quota_originale"] == auto["quota_aggiustata"] == 0.10, auto
    assert auto["ammesso"] is False and auto["motivo_esclusione"] == m._MOTIVI_ESCLUSIONE["atterraggio"], auto


@test("O4 aggiustamento: ammissione nei due versi, una riga per condizione")
def t_o4_at_ammissione():
    m = _modulo_obiettivi("aggiustamento-target.py")
    motivi = m._MOTIVI_ESCLUSIONE
    assert len(set(motivi.values())) == len(motivi) and all(motivi.values()), motivi

    def prova(riduzione, aumento, anno=0, finestra=7, atterraggio=0, quota=0.65, **modifiche):
        g = {"nome": "X", "priorita": "desiderabile", "orizzonte": 12, "gia": 1000, "target_oggi": 5000,
             "permanente": False, "quota_azionaria": [quota] * 21, **modifiche}
        for verso, atteso in (("meno_azioni", riduzione), ("piu_azioni", aumento)):
            ottenuto = m.motivo_esclusione(g, anno, verso, finestra, atterraggio)
            assert ottenuto == (None if atteso is None else motivi[atteso]), (modifiche, anno, finestra, quota, verso, ottenuto)
    prova(None, None)
    prova("permanente", "permanente", permanente=True)
    prova("essenziale", "essenziale", priorita="essenziale")
    for priorita in ("importante", "", "boh"):
        prova(None, "priorita", priorita=priorita)
    prova(None, None, priorita="discrezionale")
    prova(None, None, priorita="Discrezionale")
    prova(None, "orizzonte", orizzonte=9)
    prova(None, None, orizzonte=10)
    prova(None, "orizzonte", orizzonte=11, finestra=12)
    prova(None, "orizzonte", orizzonte=12, finestra=12)
    prova(None, "orizzonte", orizzonte=15, anno=6)
    prova("scade", "scade", anno=12)
    prova("concluso", "concluso", quota=None)
    prova("atterraggio", "atterraggio", quota=0.2, atterraggio=0.2)
    prova("atterraggio", "atterraggio", quota=0.1, atterraggio=0.2)
    prova(None, "massimo", quota=1.0)
    prova("capitale", "capitale", gia=0)
    prova(None, "coperto", gia=5000)
    prova(None, None, target_oggi=None)
    # più motivi insieme: vale il primo nell'ordine
    prova("permanente", "permanente", permanente=True, priorita="essenziale", gia=0)
    prova("scade", "scade", anno=12, priorita="essenziale", quota=0)
    prova("essenziale", "essenziale", priorita="essenziale", quota=0, gia=0)
    prova("capitale", "priorita", priorita="importante", orizzonte=5, gia=0)


@test("O4 aggiustamento: foglio con target vuoto, priorità «Discrezionale» o vuota")
def t_o4_at_foglio_libero():
    nomi = ("Libero", "Senza priorità")
    glide = _glide_at([("Libero", None, 12, "Crescita", 50000, "Discrezionale", "terminante"),
                       ("Senza priorità", 90000, 15, "Crescita", 50000, None, "terminante")])
    ammessi = lambda d: [v["nome"] for v in d["aggiustamento"]["voci"] if v["ammesso"]]
    assert ammessi(_at_su(glide, "A")[0]) == list(nomi)
    assert ammessi(_at_su(glide, "B58", "--set", "AGGIUSTA_IN_AUMENTO=True")[0]) == ["Libero"]


@test("O4 aggiustamento: finestra di 12 anni nel foglio, un obiettivo a 11 resta fuori dall'aumento")
def t_o4_at_finestra():
    m = _modulo_obiettivi("aggiustamento-target.py")
    piano = [("Integrazione della pensione", 300000, 11, "Crescita", 200000, "desiderabile", "terminante")]
    glide = _glide_at(piano, finestra=12)
    assert glide["finestra"] == 12, glide["finestra"]
    d, out = _at_su(glide, "B58", "--set", "AGGIUSTA_IN_AUMENTO=True")
    assert d["aggiustamento"] is None and d["gate"]["aperto"] is True, d
    assert m._MOTIVI_ESCLUSIONE["orizzonte"] in out and "Integrazione della pensione" in out, out
    d, _ = _at_su(_glide_at(piano), "B58", "--set", "AGGIUSTA_IN_AUMENTO=True")
    assert d["aggiustamento"]["voci"][0]["quota_aggiustata"] == 0.75, d["aggiustamento"]


@test("O4 aggiustamento: verso più azioni il gate è chiuso senza interruttore")
def t_o4_at_gate():
    m = _modulo_obiettivi("aggiustamento-target.py")
    motivi = m._MOTIVI_GATE
    assert len(motivi) == len(set(motivi.values())) == 5, motivi
    for argomenti, aperto, motivo in ((("meno_azioni", False, 1000), True, "meno_azioni"), (("meno_azioni", True, 1000), True, "meno_azioni"),
                                      (("piu_azioni", True, 1000), True, "aumento_richiesto"),
                                      (("piu_azioni", False, 1000), False, "aumento_non_richiesto"),
                                      (("nessuno", False, 1000), True, "nessuno_scarto"), (("nessuno", True, 1000), True, "nessuno_scarto"),
                                      (("nessuno", False, 0), True, "nessun_reddito")):
        assert m.gate(*argomenti) == {"aperto": aperto, "motivo": motivi[motivo]}, (argomenti, m.gate(*argomenti))
    d, out = _at("B58")
    assert d["gate"] == {"aperto": False, "motivo": motivi["aumento_non_richiesto"]} and d["aggiustamento"] is None, d
    assert "€29.921" in out and "AGGIUSTA_IN_AUMENTO=True" in out and motivi["aumento_non_richiesto"] in out, out
    assert "75,0%" not in out and "con l'aggiustamento" not in out.lower(), out
    # dopo il verso nessuna percentuale e nessun numero di punti, tolta la nota sulla quota del lavoro che si ferma a zero
    dopo = " ".join(out.split("\nVERSO\n")[1].split())
    nota = "Persona 1, -10 punti: la quota azionaria del lavoro è 5,0% e si ferma a 0%, quindi si sposta solo di 5,0 punti."
    assert dopo.count(nota) == 1, dopo
    dopo = dopo.replace(nota, "")
    assert "%" not in dopo and set(re.findall(r"([-+]?\d[\d.,]*) punti", dopo)) == {"10", "+10", "-10"}, dopo
    # verso meno azioni l'interruttore non cambia niente, e il report lo dice
    spento, out_spento = _at("A")
    acceso, out_acceso = _at("A", "--set", "AGGIUSTA_IN_AUMENTO=True")
    assert acceso == spento and spento["gate"] == {"aperto": True, "motivo": motivi["meno_azioni"]}, acceso["gate"]
    assert "non ha effetto" in out_acceso and "non ha effetto" not in out_spento, out_acceso
    # scarto zero: gate aperto, nessun aggiustamento, nessun elenco di esclusi
    d, out = _at("stabile")
    assert d["gate"] == {"aperto": True, "motivo": motivi["nessuno_scarto"]} and d["aggiustamento"] is None, d
    assert motivi["nessuno_scarto"] in out and "Fondo di emergenza" not in out, out


def _glide_sintetico_at(*obiettivi):
    """Glide path minimo per le funzioni: ogni obiettivo è (quota, già accantonato), desiderabile a 20 anni."""
    return {"finestra": 7, "atterraggio": 0.0, "portafoglio": [0.5] * 21,
            "obiettivi": [{"nome": f"O{i}", "priorita": "desiderabile", "orizzonte": 20, "gia": gia, "target_oggi": None,
                           "permanente": False, "quota_azionaria": [q] * 21} for i, (q, gia) in enumerate(obiettivi)]}


@test("O4 aggiustamento: limiti dei due versi sulle funzioni")
def t_o4_at_limiti():
    m = _modulo_obiettivi("aggiustamento-target.py")
    a = m.aggiusta(_glide_sintetico_at((0.95, 200000)), -29920.58, 0, 0.20)
    assert a["voci"][0]["quota_aggiustata"] == 1.0 and abs(a["euro_mossi"] - 10000) < 0.01, a
    assert abs(a["euro_scoperti"] - 19920.58) < 0.01 and a["limiti_scattati"] == ["tetto", "massimo"], a
    a = m.aggiusta(_glide_sintetico_at((0.90, 200000)), -29920.58, 0, 0.20)
    assert a["limiti_scattati"] == ["tetto"] and abs(a["voci"][0]["quota_aggiustata"] - 1) < 1e-9, a
    # il tetto dell'aumento non dipende da quello della riduzione
    assert m.aggiusta(_glide_sintetico_at((0.5, 200000)), -29920.58, 0, 0.0)["tetto"] == 0.10
    # punti pari al tetto, o quota che arriva giusta al pavimento: nessun limite scattato
    a = m.aggiusta(_glide_sintetico_at((0.20, 100000)), 20000, 0, 0.20)
    assert a["limiti_scattati"] == [] and a["euro_scoperti"] == 0 and a["voci"][0]["quota_aggiustata"] == 0, a
    # anche lo scoperto ha la tolleranza di 1 euro
    for scarto, scoperti in ((20000.5, 0), (20001, 1)):
        a = m.aggiusta(_glide_sintetico_at((0.5, 100000)), scarto, 0, 0.20)
        assert a["euro_scoperti"] == scoperti, (scarto, a["euro_scoperti"])
    # le frasi dei limiti sul singolo obiettivo
    assert "Limite scattato: almeno un obiettivo è fermo alla quota di atterraggio (0,0%)." in _at("A")[1]
    glide = _leggi_glide_at("B58")
    glide["obiettivi"][2]["quota_azionaria"][0] = 0.95
    assert "Limite scattato: almeno un obiettivo è fermo al 100% di azioni." in _at_su(glide, "B58", "--set", "AGGIUSTA_IN_AUMENTO=True")[1]
    # senza scarto o senza capitale ammesso non c'è aggiustamento
    assert m.aggiusta(_glide_sintetico_at((0.5, 1000)), 0.5, 0, 0.20) is None
    assert m.aggiusta(_glide_sintetico_at((0.5, 0)), 5000, 0, 0.20) is None
    # un già accantonato negativo, che il foglio lascia scrivere, non pesa: nessuna divisione per zero
    a = m.aggiusta(_glide_sintetico_at((0.5, 100000), (0.9, -100000)), 10000, 0, 0.20)
    assert abs(a["quota_complessiva"]["aggiustata"] - 0.4) < 1e-9 and a["voci"][1]["ammesso"] is False, a
    # un obiettivo al pavimento non passa la sua parte agli altri
    voci = {v["nome"]: v["differenza"] for v in _at("A")[0]["aggiustamento"]["voci"]}
    assert voci["Integrazione della pensione"] == voci["Aiuto ai figli"] == -0.1559 and voci["Auto"] == -0.10, voci


@test("O4 aggiustamento: anno del piano ai bordi del calendario")
def t_o4_at_anno():
    m = _modulo_obiettivi("aggiustamento-target.py")
    motivi = m._MOTIVI_ESCLUSIONE
    glide = _leggi_glide_at("A")
    for anno, motivo, originale in ((4, "scade", 0.5351), (5, "concluso", 0.5445)):
        d, out = _at("A", "--set", f"ANNO_PIANO={anno}")
        a = d["aggiustamento"]
        assert a["voci"][1]["nome"] == "Auto" and a["voci"][1]["motivo_esclusione"] == motivi[motivo], (anno, a["voci"][1])
        assert a["voci"][1]["quota_originale"] == (0 if anno == 4 else None), (anno, a["voci"][1])
        assert abs(a["quota_complessiva"]["originale"] - originale) <= 0.0001, (anno, a["quota_complessiva"])
        assert a["quota_complessiva"]["calendario"] == glide["portafoglio"][anno], (anno, a["quota_complessiva"])
        assert motivi[motivo] in out, out
    d, out = _at("A", "--set", "ANNO_PIANO=12")
    assert d["aggiustamento"] is None and d["gate"]["aperto"] is True, d
    for g, motivo in zip(glide["obiettivi"], ("permanente", "concluso", "scade", "concluso")):
        assert any(g["nome"] in r and motivi[motivo] in r for r in out.splitlines()), (g["nome"], out)
    # C, anno dopo anno: la quota aggiustata non risale mai
    glide, (scarto, precedenti) = _leggi_glide_at("C"), (_at("C")[0]["scarto"]["euro"], {})
    assert glide["anni"][-1] == 20, glide["anni"]
    for anno in range(21):
        a = m.aggiusta(glide, scarto, anno, 0.20)
        # senza aggiustamento (anno 20: tutto concluso, in scadenza o permanente) vale la quota del calendario
        quote = ({v["nome"]: v["quota_aggiustata"] for v in a["voci"]} if a else
                 {g["nome"]: g["quota_azionaria"][anno] for g in glide["obiettivi"]})
        for nome, q in quote.items():
            if q is not None:
                assert q <= precedenti.get(nome, 1) + 1e-9, (anno, nome, precedenti[nome], q)
                precedenti[nome] = q


@test("O4 aggiustamento: invarianti")
def t_o4_at_invarianti():
    for riga, glide, d, _ in _righe_at():
        a, anno = d["aggiustamento"], d["anno_piano"]
        assert abs(a["euro_mossi"] + a["euro_scoperti"] - abs(d["scarto"]["euro"])) <= 1, (riga[:2], a)
        # mai più euro mossi dello scarto, e il totale è la somma degli obiettivi
        assert a["euro_mossi"] <= abs(d["scarto"]["euro"]) + 0.01, (riga[:2], a)
        assert abs(a["euro_mossi"] - sum(v["euro"] for v in a["voci"])) <= 0.02, (riga[:2], a)
        if anno == 0:
            assert abs(a["quota_complessiva"]["originale"] - glide["portafoglio"][0]) <= 0.0001, (riga[:2], a["quota_complessiva"])
        for v, g in zip(a["voci"], glide["obiettivi"]):
            assert v["quota_originale"] == g["quota_azionaria"][anno], (riga[:2], v)
    # lavoro via via più azionario, interruttore acceso: la quota aggiustata non sale mai
    m = _modulo_obiettivi("aggiustamento-target.py")
    glide = _leggi_glide_at("A")
    with open(_ingressi_at("A")[1], encoding="utf-8") as f:
        persone = json.load(f)["persone"]
    precedenti = [1.0] * len(glide["obiettivi"])
    viste = set()
    for i in range(21):
        scarto = m.scarto_totale(m.scarti_persone([dict(persone[0], s=i / 20)], 0.15))
        a = m.aggiusta(glide, scarto, 0, 0.20)
        quote = [v["quota_aggiustata"] for v in a["voci"]] if a else [g["quota_azionaria"][0] for g in glide["obiettivi"]]
        assert all(q <= p + 1e-9 for q, p in zip(quote, precedenti)), (i / 20, precedenti, quote)
        precedenti = quote
        viste.add(m.verso(scarto))
    assert viste == {"meno_azioni", "nessuno", "piu_azioni"}, viste


@test("O4 aggiustamento: sensibilità a ±10 punti, una persona alla volta, con i punti prima del tetto")
def t_o4_at_sensibilita():
    acceso, chiuso = ("--set", "AGGIUSTA_IN_AUMENTO=True"), (None, None)
    attese = [  # caso, parametri, [(persona, scarto, verso, prima del tetto, punti) per +10 e poi -10]
        ("A", (), [(1, 67540.69, "meno_azioni", 0.2598, 0.20), (1, 13508.14, "meno_azioni", 0.0520, 0.0520)]),
        ("C", (), [(1, 176259.00, "meno_azioni", 2.2597, 0.20), (1, 35251.80, "meno_azioni", 0.4519, 0.20)]),
        ("B58", acceso, [(1, 0, "nessuno", 0, 0), (1, -44880.87, "piu_azioni", 0.2244, 0.10)]),
        ("B58", (), [(1, 0, "nessuno", 0, 0), (1, -44880.87, "piu_azioni", *chiuso)]),
        ("D", (), [(1, 110658.88, "meno_azioni", 1.4187, 0.20), (1, -30348.33, "piu_azioni", *chiuso),
                   (2, 105755.40, "meno_azioni", 1.3558, 0.20), (2, 7355.21, "meno_azioni", 0.0943, 0.0943)]),
        ("D", acceso, [(1, 110658.88, "meno_azioni", 1.4187, 0.20), (1, -30348.33, "piu_azioni", 0.4463, 0.10),
                       (2, 105755.40, "meno_azioni", 1.3558, 0.20), (2, 7355.21, "meno_azioni", 0.0943, 0.0943)]),
        ("stabile", acceso, [(1, 28480.47, "meno_azioni", 0.1095, 0.1095), (1, -28480.47, "piu_azioni", 0.1424, 0.10)])]
    vicino = lambda a, b, entro: a is b is None or (None not in (a, b) and abs(a - b) <= entro + 1e-9)
    for caso, parametri, righe in attese:
        d, out = _at(caso, *parametri)
        assert len(d["sensibilita"]) == len(righe), (caso, d["sensibilita"])
        for i, (r, (persona, scarto, verso, prima, punti)) in enumerate(zip(d["sensibilita"], righe)):
            assert set(r) == {"persona", "variante", "scarto", "verso", "punti_prima_del_tetto", "punti"}, sorted(r)
            assert r["persona"] == persona and r["variante"] == ("+10 punti", "-10 punti")[i % 2] and r["verso"] == verso, (caso, r)
            assert vicino(r["scarto"], scarto, 0.0101), (caso, parametri, r, scarto)
            assert vicino(r["punti_prima_del_tetto"], prima, 0.0001) and vicino(r["punti"], punti, 0.0001), (caso, parametri, r)
        assert "SENSIBILITÀ" in out and "-€0" not in out, (caso, out)
    # a terminale: la variante che cambia verso e quella che porta lo scarto a zero sono frasi, non solo righe
    frasi = lambda out: [r for r in out.splitlines() if r.startswith("  Con ")]
    (cambia,), (zero,) = frasi(_at("D")[1]), frasi(_at("B58")[1])
    assert "persona 1" in cambia and "-10 punti" in cambia and "cambia verso" in cambia, cambia
    assert "persona 1" in zero and "+10 punti" in zero and "zero" in zero and "incertezza" in zero, zero
    assert frasi(_at("A")[1]) == [], _at("A")[1]
    # a verso chiuso la tabella non mostra i punti della variante, né quelli del caso base
    tabella = _at("B58")[1].split("SENSIBILITÀ")[1].split("COME USARLO")[0]
    assert "15,0" not in tabella and "22,4" not in tabella and tabella.count("verso chiuso") == 2, tabella
    # interruttore acceso e nessun ammesso in aumento: null, non zero
    piano = [("Integrazione della pensione", 300000, 11, "Crescita", 200000, "desiderabile", "terminante")]
    d, out = _at_su(_glide_at(piano, finestra=12), "B58", *acceso)
    assert [(r["punti_prima_del_tetto"], r["punti"]) for r in d["sensibilita"]] == [(0, 0), chiuso], d["sensibilita"]
    assert "nessun ammesso" in out.split("SENSIBILITÀ")[1] and "verso chiuso" not in out, out
    # la quota variata resta tra 0 e 1
    m = _modulo_obiettivi("aggiustamento-target.py")
    lente = {"persone": [{"persona": 1, "profilo_usato": {"nome": "x"}, "HC": 1000, "s": s} for s in (0.95, 0.04)]}
    righe = m.sensibilita(_glide_sintetico_at((0.5, 100000)), lente, 0.15, 0, 0.20, False)
    assert [round(r["scarto"], 6) for r in righe] == [740, 590, 790, 650], righe


@test("O4 aggiustamento: avvisi su anno 0, somma dei già accantonato e priorità")
def t_o4_at_avvisi():
    m = _modulo_obiettivi("aggiustamento-target.py")

    def prova(F=100000, anno=0, **modifiche):
        g = {"nome": "Casa al mare", "priorita": "desiderabile", "orizzonte": 20, "gia": 100000, "target_oggi": None,
             "permanente": False, "quota_azionaria": [0.5] * 21, **modifiche}
        return m.avvisi({"finestra": 7, "atterraggio": 0.0, "obiettivi": [g]}, {"bilancio": {"F_portafoglio": F}}, anno)
    assert prova() == []
    # anno 0 e orizzonte sotto la finestra
    (avviso,) = prova(orizzonte=6)
    assert "Casa al mare" in avviso and "ANNO_PIANO" in avviso, avviso
    for senza in (prova(orizzonte=6, anno=1), prova(orizzonte=7), prova(orizzonte=1, permanente=True)):
        assert senza == [], senza
    # somma dei già accantonato contro il portafoglio della lente
    assert prova(gia=90000) == prova(gia=110000) == [], (prova(gia=90000), prova(gia=110000))
    for gia in (89999, 110001):
        (avviso,) = prova(gia=gia)
        assert "fondo pensione" in avviso and "TFR" in avviso and "€100.000" in avviso, avviso
        assert "€" + f"{gia:,}".replace(",", ".") in avviso, avviso
    (avviso,) = prova(F=0)
    assert "€0" in avviso, avviso
    assert prova(F=0, gia=0) == []
    # priorità fuori dal vocabolario
    for priorita in ("", "boh"):
        (avviso,) = prova(priorita=priorita)
        assert "Casa al mare" in avviso and "priorità" in avviso and "meno azioni" in avviso, avviso
        assert prova(priorita=priorita, permanente=True) == []
    for priorita in ("importante", "discrezionale", "Discrezionale", "essenziale"):
        assert prova(priorita=priorita) == [], priorita
    # sulla catena vera; permanenti e conclusi contano nella somma
    d, out = _at("A")
    assert len(d["avvisi"]) == 1 and "Auto" in d["avvisi"][0] and "ANNO_PIANO" in d["avvisi"][0], d["avvisi"]
    assert "AVVISI" in out and "Fondo di emergenza" not in d["avvisi"][0], out
    d, out = _at("A", "--set", "ANNO_PIANO=1")
    assert d["avvisi"] == [] and "AVVISI" not in out, d["avvisi"]
    assert _at("C", "--set", "ANNO_PIANO=15")[0]["avvisi"] == []
    d, out = _at("F")
    assert len(d["avvisi"]) == 2 and "ANNO_PIANO" in d["avvisi"][0], d["avvisi"]
    assert "€5.000" in d["avvisi"][1] and "€90.000" in d["avvisi"][1], d["avvisi"]
    piatto = " ".join(out.split())
    assert all(a in piatto for a in d["avvisi"]), out
    # anche a gate chiuso e a scarto zero
    for caso in ("B58", "stabile"):
        assert len(_at(caso)[0]["avvisi"]) == 1, caso


@test("O4 aggiustamento: nuclei particolari, pensionati e scarti che si annullano")
def t_o4_at_nuclei():
    nessuno = "Nessun reddito da lavoro futuro"
    d, out = _at_su(_leggi_glide_at("A"), _lente_at(_persona_at("privato_ciclico", 70, 0, eta_pensione=67, netto_annuo=0, tfr_annuo=0)))
    assert d["scarto"]["euro"] == 0 and d["aggiustamento"] is None and d["sensibilita"] == [], d
    assert nessuno in out and "SENSIBILITÀ" not in out and "-€0" not in out, out
    # una persona già in pensione nel nucleo: conta l'altra
    nucleo = dict(_cu_nucleo(), risparmio_annuo=13000)
    nucleo["persone"][1].update(eta=70, eta_pensione=67, netto_annuo=0, tfr_annuo=0)
    d, out = _at_su(_leggi_glide_at("D"), _lente_at(nucleo))
    assert abs(d["scarto"]["euro"] - 105755.40) < 0.0101 and d["scarto"]["persone"][1]["scarto"] == 0, d["scarto"]
    assert [r["persona"] for r in d["sensibilita"]] == [1, 1] and nessuno not in out, d["sensibilita"]
    # la forma `persone` con una voce sola dà lo stesso risultato di `persona`
    una = _cu_come_persone(dict(_cu_esempio(), risparmio_annuo=10000))
    assert _at_su(_leggi_glide_at("C"), _lente_at(una))[0] == _at("C")[0]
    # due scarti opposti che si annullano
    with open(_ingressi_at("D")[1], encoding="utf-8") as f:
        lente = json.load(f)
    for p, s in zip(lente["persone"], (0.25, 0.05)):
        p.update(HC=100000, s=s)
    d, out = _at_su(_leggi_glide_at("D"), lente)
    assert d["scarto"]["verso"] == "nessuno" and d["scarto"]["euro"] == 0 and d["aggiustamento"] is None, d
    assert "restano le tue" in out and "SENSIBILITÀ" in out and nessuno not in out, out
    # la quota della persona 2 scende da 0,05 a zero, non sotto
    assert [r["scarto"] for r in d["sensibilita"]] == [10000, -10000, 10000, -5000], d["sensibilita"]
    assert "-€0" not in out and "−€0" not in out, out


@test("O4 aggiustamento: il report dice come usarlo, che cosa costa e i limiti")
def t_o4_at_report():
    d, out = _at("A")
    posti = [out.index(x) for x in (d["disclaimer"], d["validita"], "%", "SCARTO DAL LAVORO NEUTRO", "VERSO\n", "AVVISI", "OBIETTIVI",
                                    "Portafoglio ", "PUNTI E LIMITI", "SENSIBILITÀ", "COME USARLO")] + [out.rindex(d["disclaimer"])]
    posti[2], posti[3] = posti[3], posti[2]      # la prima quota è nella sezione dello scarto
    assert posti == sorted(posti) and len(set(posti)) == len(posti), posti
    uso = " ".join(out.split("COME USARLO")[1].split())
    for atteso in ("differenza in punti", "se si decide", "resti 100%", "Mai nelle quote dei profili del pianificatore", "OPZIONE",
                   "Monte Carlo", "versamento", "probabilità", "evento fiscale", "prossima revisione", "rigenerando insieme i due JSON"):
        assert atteso in uso, (atteso, uso)
    # verso più azioni: il Monte Carlo prima, e il caso brutto
    uso = " ".join(_at("B58", "--set", "AGGIUSTA_IN_AUMENTO=True")[1].split("COME USARLO")[1].split())
    assert "guarda prima il Monte Carlo" in uso and "caso brutto" in uso, uso
    # senza aggiustamento non c'è niente da ricopiare
    for caso in ("B58", "stabile"):
        uso = " ".join(_at(caso)[1].split("COME USARLO")[1].split())
        assert "Nessuna differenza da applicare" in uso and "prossima revisione" in uso and "OPZIONE" not in uso, (caso, uso)
    # un piano già in corso: la differenza sul target del calendario, non il valore «dopo»
    out = _at("C", "--set", "ANNO_PIANO=15")[1]
    (riga,) = [r for r in out.splitlines() if "Target del calendario" in r]
    assert all(x in riga for x in ("42,9%", "17,0 punti", "25,9%")) and "22,5%" not in riga, riga
    # 22,5% è nella riga del portafoglio e nella frase che dice di non ricopiarlo, e in nessun altro posto
    assert [r.split()[0] for r in out.split("COME USARLO")[0].splitlines() if "22,5%" in r] == ["Portafoglio"], out
    # quale differenza si ricopia: quella della riga «Portafoglio», non i punti di un obiettivo né una percentuale
    in_corso = ("Dopo l'anno 0 le percentuali della riga «Portafoglio» (39,5% e 22,5%) sono pesate sul già accantonato: nessuna "
                "delle due è il target del calendario, che è 42,9%.")
    for caso, parametri, punti, frase in (("C", (), "-17,3", None), ("B58", ("--set", "AGGIUSTA_IN_AUMENTO=True"), "+7,3", None),
                                          ("E", ("--set", "ANNO_PIANO=15"), "-17,0", in_corso)):
        uso = " ".join(_at(caso, *parametri)[1].split("COME USARLO")[1].split())
        for atteso in (f"Per tutto il portafoglio sono i punti della riga «Portafoglio» ({punti}), applicati al target del calendario",
                       "i punti di un obiettivo valgono solo per il capitale di quell'obiettivo",
                       "Le percentuali «con l'aggiustamento» non si ricopiano"):
            assert atteso in uso, (caso, atteso, uso)
        assert (frase in uso) if frase else "Dopo l'anno 0" not in uso, (caso, uso)
    # il target del calendario con la differenza resta tra 0% e 100%
    for caso, parametri, calendario, atteso in (("C", (), 0.05, "diventa 0,0%"),
                                                ("B58", ("--set", "AGGIUSTA_IN_AUMENTO=True"), 0.99, "diventa 100,0%")):
        glide = _leggi_glide_at(caso)
        glide["portafoglio"][0] = calendario
        assert atteso in _at_su(glide, caso, *parametri)[1], (caso, atteso)
    # il tetto che decide
    out = _at("C")[1]
    assert "a decidere i punti è il tetto" in out and "€90.155" in out, out
    tabella = out.split("SENSIBILITÀ")[1].split("COME USARLO")[0]
    assert all(x in tabella for x in ("45,2", "135,6", "226,0")), tabella


@test("O4 aggiustamento: le righe stampate, per intero e nell'ordine")
def t_o4_at_righe():
    interruttore = ("--set", "AGGIUSTA_IN_AUMENTO=True")
    permanente = "Fondo di emergenza 0,0% escluso, permanente: è una riserva, senza una scadenza"
    priorita = "escluso, verso più azioni contano solo gli obiettivi desiderabili"
    intestazione = "target del piano con l'aggiustamento punti da applicare euro mossi"
    arrotondati = "Percentuali e punti sono arrotondati: una sottrazione a mano può differire di 0,1."
    colonne = ("Le due colonne dei punti sono l'aggiustamento per obiettivo ammesso, non la quota del lavoro.",
               "scarto verso punti prima del tetto punti dopo il tetto")
    attese = {
        ("A", ()): [
            "persona 1, privato_ciclico: capitale umano €270.163, quota azionaria 30,0%, scarto €40.524",
            "Totale: €40.524 (più azionario del neutro, verso meno azioni nel portafoglio)",
            intestazione, permanente,
            "Auto 10,0% 0,0% -10,0 €1.000",
            "Integrazione della pensione 65,0% 49,4% -15,6 €31.173",
            "Aiuto ai figli 40,0% 24,4% -15,6 €7.793",
            "Portafoglio 54,9% 40,4% -14,5 €39.966",
            "Target del calendario per l'anno 0: 54,9%; con la differenza di -14,5 punti diventa 40,4%.", arrotondati,
            "€40.524 di scarto su €260.000 ammessi: 15,6 punti per obiettivo ammesso; dopo il tetto di 20,0: 15,6.",
            "Scarto che resta scoperto: €559.", *colonne,
            "caso base €40.524 meno azioni 15,6 15,6",
            "persona 1, +10 punti €67.541 meno azioni 26,0 20,0",
            "persona 1, -10 punti €13.508 meno azioni 5,2 5,2"],
        ("B58", interruttore): [
            "persona 1, pubblico: capitale umano €299.206, quota azionaria 5,0%, scarto -€29.921",
            "Totale: -€29.921 (più obbligazionario del neutro, verso più azioni nel portafoglio)",
            intestazione, permanente, f"Auto 10,0% {priorita}",
            "Integrazione della pensione 65,0% 75,0% +10,0 €20.000", f"Aiuto ai figli 40,0% {priorita}",
            "Portafoglio 54,9% 62,2% +7,3 €20.000",
            "€29.921 di scarto su €200.000 ammessi: 15,0 punti per obiettivo ammesso; dopo il tetto di 10,0: 10,0.",
            "Scarto che resta scoperto: €9.921.", *colonne,
            "caso base -€29.921 più azioni 15,0 10,0",
            "persona 1, +10 punti €0 nessuno 0,0 0,0",
            "persona 1, -10 punti -€44.881 più azioni 22,4 10,0"],
        ("C", ()): [
            "Anticipo casa 40,0% 20,0% -20,0 €2.000", "Lungo termine / libertà 65,0% 45,0% -20,0 €13.600",
            "Portafoglio 53,6% 36,2% -17,3 €15.600",
            "€105.755 di scarto su €78.000 ammessi: 135,6 punti per obiettivo ammesso; dopo il tetto di 20,0: 20,0.",
            "Scarto che resta scoperto: €90.155."],
        ("D", interruttore): [
            "persona 1, privato_ciclico: capitale umano €705.036, quota azionaria 30,0%, scarto €105.755",
            "persona 2, pubblico: capitale umano €656.001, quota azionaria 5,0%, scarto -€65.600",
            "Totale: €40.155 (più azionario del neutro, verso meno azioni nel portafoglio)",
            "caso base €40.155 meno azioni 51,5 20,0",
            "persona 1, +10 punti €110.659 meno azioni 141,9 20,0",
            "persona 1, -10 punti -€30.348 più azioni 44,6 10,0",
            "persona 2, +10 punti €105.755 meno azioni 135,6 20,0",
            "persona 2, -10 punti €7.355 meno azioni 9,4 9,4"],
        ("E", ("--set", "ANNO_PIANO=15")): [
            "Anticipo casa concluso escluso, già concluso prima dell'anno del piano",
            "Lungo termine / libertà 46,4% 26,4% -20,0 €13.600", "Portafoglio 39,5% 22,5% -17,0 €13.600",
            "Target del calendario per l'anno 15: 42,9%; con la differenza di -17,0 punti diventa 25,9%."]}
    for (caso, parametri), righe in attese.items():
        stampate = [" ".join(r.split()) for r in _at(caso, *parametri)[1].splitlines()]
        posti = [stampate.index(r) if stampate.count(r) == 1 else None for r in righe]
        assert None not in posti, (caso, [r for r, posto in zip(righe, posti) if posto is None], stampate)
        assert posti == sorted(posti), (caso, posti)
    # la nota sulla quota che si ferma a un bordo esce solo quando succede, per la persona giusta
    assert "si ferma a" not in _at("A")[1] and "si ferma a" not in _at("C")[1]
    (nota,) = [r for r in _at("D")[1].splitlines() if "si ferma a" in r]
    assert nota.strip().startswith("Persona 2, -10 punti: la quota azionaria del lavoro è 5,0% e si ferma a 0%"), nota
    with open(_ingressi_at("A")[1], encoding="utf-8") as f:
        lente = json.load(f)
    lente["persone"][0]["s"] = 0.97
    piatto = " ".join(_at_su(_leggi_glide_at("A"), lente)[1].split())
    assert "Persona 1, +10 punti: la quota azionaria del lavoro è 97,0% e si ferma a 100%, quindi si sposta solo di 3,0 punti." in piatto, piatto


def _chiavi_di(x):
    """Tutte le chiavi di un JSON, a ogni livello."""
    if isinstance(x, dict):
        return set(x).union(*map(_chiavi_di, x.values()))
    return set().union(*map(_chiavi_di, x)) if isinstance(x, list) else set()


@test("O4 aggiustamento: il JSON non passa per un calendario, e gli ingressi non si toccano")
def t_o4_at_separazione():
    for caso in ("A", "C"):
        vietate = {"portafoglio", "anni", "posizioni", "target", "quota_azionaria"} & _chiavi_di(_at(caso)[0])
        assert not vietate, (caso, vietate)
    glide, cu = _ingressi_at("A")
    xlsx = _excel_test(PIANO_AT)
    tmp = os.path.dirname(xlsx)
    try:
        percorsi = [xlsx, shutil.copy(glide, tmp), shutil.copy(cu, tmp)]

        def impronte():
            contenuti = []
            for p in percorsi:
                with open(p, "rb") as f:
                    contenuti.append(f.read())
            return contenuti
        prima, presenti = impronte(), sorted(os.listdir(tmp))
        args = ("--from", percorsi[1], "--from", percorsi[2])
        rc, so, se = run_script_split(AT, *args, "--json", "-", cwd=tmp)
        assert rc == 0 and sorted(os.listdir(tmp)) == presenti, (rc, se[-300:], os.listdir(tmp))
        rc, _, se = run_script_split(AT, *args, "--json", "esito.json", cwd=tmp)
        assert rc == 0 and impronte() == prima, (rc, se[-300:])
        esito = os.path.join(tmp, "esito.json")
        with open(esito, encoding="utf-8") as f:
            assert json.load(f) == json.loads(so)
        rc, _, se = _cu("--from", esito, cwd=tmp)
        assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (rc, se[-400:])
        rc, out = run_script(asset("it-revisione", "genera-cruscotto.py"), "--from", esito, cwd=tmp)
        assert rc == 1 and "ERRORE" in out and "Traceback" not in out, (rc, out[-400:])
        assert not os.path.exists(os.path.join(tmp, "cruscotto.html"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("igiene O4 aggiustamento: nessuna formula da raccomandazione, disclaimer a terminale e nel JSON")
def t_o4_at_igiene():
    with open(AT, encoding="utf-8") as f:
        testi = {"sorgente": f.read()}
    for caso, parametri in (("A", ()), ("B58", ()), ("B58", ("--set", "AGGIUSTA_IN_AUMENTO=True")), ("C", ())):
        d, out = _at(caso, *parametri)
        assert "non è consulenza" in out and "non è consulenza" in d["disclaimer"], (caso, d["disclaimer"])
        testi[caso, parametri, "stdout"], testi[caso, parametri, "JSON"] = out, json.dumps(d, ensure_ascii=False)
    for dove, testo in testi.items():
        testo = " ".join(testo.lower().split())
        trovate = [x for x in ("ti consigli", "ti conviene", "conviene", "compra", "vendi ", "raccomandiamo") if x in testo]
        assert not trovate and not re.search(r"\bdevi\b", testo), (dove, trovate)


@test("O4 aggiustamento: gli esempi della reference sono quelli dello script")
def t_o4_at_reference():
    ref = _testo_obiettivi("references/aggiustamento-target.md")
    m = _modulo_obiettivi("aggiustamento-target.py")
    euro, punti, decimale = m.euro, m._punti, lambda q: m.numero(q * 100, 1)
    quota = lambda q: m.pct(q, 1)

    def pretende(sezione, *attesi):
        testo = ref.split(f"\n### {sezione}. ")[1].split("\n#")[0]
        for atteso in attesi:
            assert atteso in testo, f"esempio {sezione}: manca «{atteso}»"

    def tabella(a):
        righe = [f"| {v['nome']} | {quota(v['quota_originale'])} | " + (f"{quota(v['quota_aggiustata'])} | {punti(v['differenza'])} | "
                 f"{euro(v['euro'])} |" if v["ammesso"] else "escluso: ") for v in a["voci"]]
        q = a["quota_complessiva"]
        return [*righe, f"| **Portafoglio** | {quota(q['originale'])} | {quota(q['aggiustata'])} | {punti(q['differenza'])} | "
                        f"{euro(a['euro_mossi'])} |"]

    def sensibilita(d):
        a = d["aggiustamento"]
        righe = [("caso base", d["scarto"]["euro"], a["punti_prima_del_tetto"], a["punti"])] + [
            (r["variante"], r["scarto"], r["punti_prima_del_tetto"], r["punti"]) for r in d["sensibilita"]]
        return [f"| {nome} | {euro(scarto)} | {decimale(prima)} | {decimale(dopo)} |" for nome, scarto, prima, dopo in righe]

    def conto(d):
        a = d["aggiustamento"]
        return [euro(d["scarto"]["persone"][0]["HC"]), euro(d["scarto"]["euro"]), euro(a["capitale_ammesso"]),
                f"**{decimale(a['punti_prima_del_tetto'])}**", euro(a["euro_scoperti"])]

    for caso in ("A", "C"):
        d, _ = _at(caso)
        pretende(caso, *tabella(d["aggiustamento"]), *sensibilita(d), *conto(d))
    interruttore = ("--set", "AGGIUSTA_IN_AUMENTO=True")
    chiuso, _ = _at("B58")
    assert chiuso["aggiustamento"] is None
    d, _ = _at("B58", *interruttore)
    pretende("B", *tabella(d["aggiustamento"]), *sensibilita(d), *conto(d))
    for caso, eta in (("B58", 58), ("B62", 62)):
        d, _ = _at(caso, *interruttore)
        a = d["aggiustamento"]
        (v,) = [v for v in a["voci"] if v["ammesso"]]
        pretende("B", f"| {eta} | {euro(d['scarto']['persone'][0]['HC'])} | {euro(d['scarto']['euro'])} | "
                 f"{decimale(a['punti_prima_del_tetto'])} | {decimale(a['punti'])} | {quota(v['quota_aggiustata'])} | "
                 f"{quota(a['quota_complessiva']['aggiustata'])} | {euro(a['euro_scoperti'])} |")
    # il piano già in corso: la differenza sul target del calendario, non la quota «dopo»
    q = _at("C", "--set", "ANNO_PIANO=15")[0]["aggiustamento"]["quota_complessiva"]
    uso = ref.split("\n## L'anno del piano e la quota del portafoglio\n")[1].split("\n## ")[0]
    for atteso in (quota(q["originale"]), quota(q["aggiustata"]), punti(q["differenza"]), quota(q["calendario"]),
                   quota(q["calendario"] + q["differenza"])):
        assert atteso in uso, f"anno 15: manca «{atteso}»"

    fare = ref.split("\n## Che cosa fare del risultato\n")[1].split("\n## ")[0]
    assert "riga «Portafoglio»" in fare and "non si ricopiano" in fare and "+7,3" in fare and "+10,0" in fare, fare

    # il tetto per età, dalla proiezione dell'esempio del plugin
    proiezione = {r["eta"]: r for r in _lente_at(_cu_esempio())["proiezione"]}
    per_eta = ref.split("\n## Il tetto per età\n")[1].split("\n## ")[0]
    for eta, attesi in ((35, "117,5"), (45, "42,4"), (50, "27,1"), (53, "20,3"), (55, "16,5"), (60, "8,6")):
        r = proiezione[eta]
        scarto = r["HC"] * (0.30 - m.quota_neutro())
        rapporto = decimale(scarto / r["portafoglio"])
        assert rapporto == attesi, (eta, rapporto)
        riga = f"| {eta} | {euro(r['HC'])} | {euro(scarto)} | {euro(r['portafoglio'])} | {rapporto} |"
        assert riga in per_eta, f"tetto per età: manca «{riga}»"

    # quanto costa scendere dal 65% al 45%: il versamento dell'obiettivo d'esempio
    pmt = _modulo_obiettivi("motore_bootstrap.py").pmt_glide
    prima, dopo = (pmt(100000 * 1.02 ** 20, 0, rendimento, 0.015, 20, 7) for rendimento in (0.055, 0.043))
    assert (euro(prima), euro(dopo), m.numero((dopo / prima - 1) * 100)) == ("€384", "€425", "11"), (prima, dopo)
    assert all(x in ref for x in ("€384", "€425", "+11%", "5,5%", "4,3%"))

    # i parametri, e di chi sono
    for riga in (f"| `TETTO_RIDUZIONE` | {m.numero(m.TETTO_RIDUZIONE * 100)} punti |", f"| `_TETTO_AUMENTO` | {m.numero(m._TETTO_AUMENTO * 100)} punti |",
                 f"| `_ORIZZONTE_MINIMO` | {m._ORIZZONTE_MINIMO} anni |", f"| `_PROFILO_NEUTRO` | `{m._PROFILO_NEUTRO}`, {m.pct(m.quota_neutro(), 0)} |"):
        assert riga in ref, f"parametri: manca «{riga}»"
    assert "Il lavoro neutro, i due tetti e le regole di ammissione sono scelte del progetto" in ref
    assert "verificato:" not in ref.lower(), "la reference non contiene norme: niente marcatore"


@test("O4 aggiustamento: skill, comando e revisione dicono quando si usa e quando no")
def t_o4_at_testi():
    def leggi(*rel):
        with open(os.path.join(ROOT, *rel), encoding="utf-8") as f:
            return f.read()
    skill, ref = _testo_obiettivi("SKILL.md"), _testo_obiettivi("references/aggiustamento-target.md")
    passo = skill.split("\n### Step 8 ")[1].split("\n### Step 9 ")[0]
    lente, opzione, look = (passo.index(x) for x in ("**lente, non un target**", "**Opzione: l'aggiustamento dei target.**",
                                                     "**Look-through del portafoglio.**"))
    assert lente < opzione < look, "l'opzione sta dopo «lente, non un target» e prima del look-through"
    paragrafo = passo[opzione:look]
    for atteso in ('glidepath-obiettivi.py" pianificatore-obiettivi.xlsx --json glide.json', "--json cu.json",
                   'aggiustamento-target.py" --from glide.json --from cu.json', "references/aggiustamento-target.md",
                   "solo se l'utente la chiede", "AGGIUSTA_IN_AUMENTO=True", "di tua iniziativa",
                   "target originale", "tetto", "scoperto", "sensibilità", "file dell'utente"):
        assert atteso in paragrafo, f"SKILL.md, Step 8: manca «{atteso}»"
    assert "aggiustamento-target" in skill.split("\n## Anti-pattern")[1].split("\n## ")[0], "manca l'anti-pattern"
    assert "`references/aggiustamento-target.md`" in skill.split("\n## Riferimenti")[1]
    assert "### Step 10" not in skill and len(skill.splitlines()) <= 499, len(skill.splitlines())

    comando = leggi("commands", "aggiustamento-target.md")
    assert "Step 8" in comando and "non è consulenza" in comando, comando
    for dove, testo in (("reference", ref), ("paragrafo della skill", paragrafo), ("comando", comando)):
        trovate = re.findall(r"\b(?:devi|ti conviene|ti consigli\w*|compra|vendi|raccomandiamo)\b", testo.lower())
        assert not trovate, (dove, trovate)

    # la reference dice com'è fatto l'opzione: gate, costanti di --set, sensibilità
    for atteso in ("`ANNO_PIANO`", "`TETTO_RIDUZIONE`", "`AGGIUSTA_IN_AUMENTO`", "non è consulenza", "`capitale-umano.md`"):
        assert atteso in ref, f"reference: manca «{atteso}»"

    cu = _testo_obiettivi("references/capitale-umano.md")
    apertura, diagnosi = cu.split("\n## Indice")[0], cu.split("\n2. **Esposizione azionaria.**")[1].split("\n3. ")[0]
    assert "**lente**, non un target" in apertura and "non un target" in diagnosi
    assert all("`aggiustamento-target.md`" in x for x in (apertura, diagnosi)), "capitale-umano.md non rimanda all'opzione"
    collegamento = _testo_obiettivi("references/glide-path.md").split("\n## Il collegamento con it-rebalance")[1].split("\n## ")[0]
    assert "aggiustamento-target.md" in collegamento and "calendario originale" in collegamento, collegamento

    revisione = leggi("skills", "it-revisione", "SKILL.md")
    contratto = next(r for r in revisione.splitlines() if r.startswith("| Capitale umano |"))
    assert "/aggiustamento-target" in revisione and "JSON dell'anno" in revisione
    assert "non un target" in contratto and "aggiustamento" not in contratto, "il contratto di input non cambia"
    sezione = leggi("skills", "it-revisione", "assets", "template-revisione.md").split("\n### Capitale umano")[1].split("\n### ")[0]
    assert "non un target" in sezione and "Aggiustamento dei target" in sezione and "JSON dell'anno" in sezione, sezione

    d1 = next(r for r in leggi("docs", "sviluppo", "specs", "2026-10-25-capitale-umano-design.md").splitlines() if r.startswith("| D1 |"))
    assert "Lente diagnostica (A)" in d1 and "precisata il 1/1/2027" in d1 \
        and "2027-01-01-ondata-4-aggiustamento-target-design.md" in d1, d1
    flusso = next(r for r in leggi("README.md").splitlines() if r.startswith("Il flusso end-to-end"))
    assert "come lente e non come target" in flusso and "aggiustamento" in flusso, flusso


@test("allocatore-capitale: invariante — la somma allocata è il capitale dato")
def t_allocatore():
    xlsx = _excel_test([
        ("Emergenza", 10000, 5, "Preservazione", 0, "essenziale", "permanente"),
        ("Casa", 40000, 12, "Moderato", 0, "importante", "terminante"),
    ])
    out_json = os.path.join(os.path.dirname(xlsx), "a.json")
    rc, out = run_script(asset("it-pianificazione-obiettivi", "allocatore-capitale.py"),
                         xlsx, "50000", "--json", out_json)
    assert rc == 0, out[-400:]
    d = json.load(open(out_json, encoding="utf-8"))
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    # F032: prima si parsava lo stdout con una regex; qui il JSON, al centesimo
    agg = d["aggregato"]
    assert agg["totale"] == 50000 and abs(agg["azioni"] + agg["obbligazioni"] + agg["liquidita"] - 50000) <= 0.01, agg
    assert abs(sum(o["allocato"] for o in d["obiettivi"]) + d["surplus_capitale_libero"] - d["capitale"]) <= 0.01, d
    assert d["capitale"] == 50000 and d["deficit"] == 0
    emergenza = next(o for o in d["obiettivi"] if o["nome"] == "Emergenza")
    assert emergenza["richiesto"] == 10000 and emergenza["allocato"] == 10000 and emergenza["pieno"], emergenza
    # l'aggregato dello stdout coincide col JSON
    tot = sum(float(x.replace(".", "").replace(",", "."))
              for x in re.findall(r"€\s*([\d.]+,?\d*)\s", out.split("AGGREGATA")[-1])[:3])
    assert abs(tot - 50000) < 3, f"somma aggregata stampata {tot} != 50000"


def _prob_obiettivi(out):
    """{nome: probabilità di successo col versamento deterministico} dall'output di montecarlo-obiettivi."""
    return {nome: int(re.search(r"Probabilità di successo con questo versamento: (\d+)%", testo).group(1))
            for nome, (_, _, testo) in _sezioni_obiettivi(out).items()}


@test("montecarlo-obiettivi: obiettivo ampiamente finanziato → probabilità alta, controllo a bassa volatilità ≈ 50%")
def t_mc_obiettivi():
    # F022: la fixture lasciava la riga demo 7 e il regex prendeva la quota azionaria dell'OPZIONE
    # (~100%) invece della probabilità: il mutante «già accantonato ignorato» passava.
    xlsx = _excel_test([("Sovra-finanziato", 10000, 10, "Moderato", 14000, "importante", "terminante"),
                        ("Controllo", 20000, 10, "Preservazione", 6000, "importante", "terminante")])
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"), xlsx)
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    assert rc == 0, out[-400:]
    prob = _prob_obiettivi(out)
    assert set(prob) == {"Sovra-finanziato", "Controllo"}, f"obiettivi letti: {sorted(prob)} (riga demo residua?)"
    assert prob["Sovra-finanziato"] >= 95, f"14.000 accantonati su 12.190 nominali: probabilità {prob['Sovra-finanziato']}%"
    # versamento deterministico a volatilità 1,5%: ~50%. Se il già accantonato è ignorato nella
    # simulazione la probabilità crolla; se è ignorato nel versamento sale verso il 100%.
    assert 40 <= prob["Controllo"] <= 55, f"controllo Preservazione: probabilità {prob['Controllo']}%, attesa 40-55%"


def _sezioni_obiettivi(out):
    """{nome: (anni, priorità, testo della sezione)} dall'output di montecarlo-obiettivi."""
    sezioni = {}
    for m in re.finditer(r"▸ (.+?)  \[[^,]+, (\d+) anni, priorità: ([^\]]*)\]\n(.*?)(?=\n▸ |\n={10,})", out, re.S):
        sezioni[m.group(1)] = (int(m.group(2)), m.group(3).strip().lower(), m.group(4))
    return sezioni


@test("montecarlo-obiettivi: la leva di rischio è un'OPZIONE solo per i desiderabili oltre la finestra di de-risking")
def t_leva_rischio():
    # REGRESSIONE F017: sui default proponeva ~95% azionario per l'anticipo casa a 6 anni.
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"))
    assert rc == 0, out[-400:]
    sezioni = _sezioni_obiettivi(out)
    assert "Anticipo casa" in sezioni, f"obiettivo d'esempio non trovato: {list(sezioni)}"
    assert "INADATTA" in sezioni["Anticipo casa"][2], "anticipo casa a 6 anni: la leva deve essere INADATTA"
    for nome, (anni, prio, testo) in sezioni.items():
        if anni <= 7 or not prio.startswith("desider"):
            assert "OPZIONE:" not in testo, f"{nome} ({anni} anni, {prio}): OPZIONE fuori dal gate"
    # il gate non spegne la leva: un desiderabile lungo e sotto-finanziato la riceve ancora
    xlsx = _excel_test([("Barca", 400000, 20, "Moderato", 0, "desiderabile", "terminante")])
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"), xlsx)
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    assert rc == 0, out[-400:]
    assert "OPZIONE:" in _sezioni_obiettivi(out)["Barca"][2], "desiderabile a 20 anni: OPZIONE attesa"


@test("decumulo-obiettivi: il bootstrap a blocchi campiona ogni anno della serie, ultimo compreso")
def t_decumulo_indici():
    # REGRESSIONE F029: start = integers(0, n - BLOCCO) escludeva l'ultimo anno (2025).
    import numpy as np
    cartella = os.path.join(SKILLS, "it-pianificazione-obiettivi", "assets")
    sys.path.insert(0, cartella)
    try:
        mod = carica_modulo(os.path.join(cartella, "decumulo-obiettivi.py"))
    finally:
        sys.path.remove(cartella)
    n = 98
    rng = np.random.default_rng(0)
    visti = np.zeros(n, dtype=int)
    for _ in range(3000):
        for i in mod.percorso_bootstrap(np.arange(n, dtype=float), rng):
            visti[int(i)] += 1
    assert visti.min() > 0, f"anni mai campionati: {np.flatnonzero(visti == 0).tolist()}"


@test("smoke: decumulo, asset-location, ribilanciamento, importa-estratto-broker girano")
def t_smoke_altri():
    rc, out = run_script(asset("it-pianificazione-obiettivi", "decumulo-obiettivi.py"))
    assert rc == 0 and "%" in out, "decumulo: " + out[-200:]
    rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"))
    assert rc == 0, "asset-location: " + out[-200:]
    tmp = tempfile.mkdtemp()  # il ribilanciamento scrive ordini/ nella cwd: non deve sporcare gli assets
    rc, out = run_script(asset("it-rebalance", "ribilanciamento-multibroker.py"), cwd=tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    assert rc == 0, "ribilanciamento: " + out[-200:]
    rc, out = run_script(asset("it-tax-optimization", "importa-estratto-broker.py"),
                         os.path.join(FIXTURES, "estratto-broker-test.csv"), "--json", "-")
    assert rc == 0 and json.loads(out)["analisi"]["plus_latenti_compensabili"] == 300, "importatore broker: " + out[-200:]


@test("postura: ogni comando chiede in fondo il disclaimer «non è consulenza»")
def t_disclaimer_comandi():
    cartella = os.path.join(ROOT, "commands")
    for nome in sorted(os.listdir(cartella)):
        testo = open(os.path.join(cartella, nome), encoding="utf-8").read()
        assert re.search(r"[Dd]isclaimer obbligatorio[^:\n]*:[^\n]*consulenza", testo), \
            f"commands/{nome}: manca «Disclaimer obbligatorio …: … consulenza …»"


@test("ribilanciamento: CSV degli ordini e stdout portano il disclaimer, intestazione invariata")
def t_disclaimer_csv():
    import csv
    import glob
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(asset("it-rebalance", "ribilanciamento-multibroker.py"), cwd=tmp)
        assert rc == 0, out[-300:]
        assert "non costituisce consulenza" in out, "stdout senza disclaimer"
        files = glob.glob(os.path.join(tmp, "ordini", "ordini_*.csv"))
        assert files, "nessun CSV degli ordini"
        for path in files:
            with open(path, encoding="utf-8-sig", newline="") as f:
                righe = list(csv.DictReader(f, delimiter=";"))
            assert righe and righe[-1]["operazione"] == "NOTA", f"{os.path.basename(path)}: manca la riga NOTA finale"
            assert "non costituisce consulenza" in righe[-1]["nota"], f"{os.path.basename(path)}: nota senza disclaimer"
            assert all(r["operazione"] in ("VENDITA", "ACQUISTO", "PRELIEVO") for r in righe[:-1]), "righe d'ordine alterate"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ══════════════════════ ribilanciamento tax-aware (T7) ══════════════════════

def _ribilancia(**parametri):
    """Importa ribilanciamento-multibroker.py, imposta i parametri e ritorna (modulo, piano)."""
    m = carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py"))
    for k, v in parametri.items():
        setattr(m, k, v)
    return m, m.pianifica()


def _stampato(m, piano):
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.stampa(piano)
    return buf.getvalue()


def _cassa_per_broker(m, piano):
    """Per ogni broker: acquisti + prelievi ≤ vendite nette d'imposta + versamenti che vi atterrano."""
    ordini = m.genera_ordini(piano)
    entrate = {}
    for o in ordini:
        segno = {"VENDITA": 1, "ACQUISTO": -1, "PRELIEVO": -1}[o["operazione"]]
        netto = o["importo_eur"] - (o["imposta_eur"] or 0) if o["operazione"] == "VENDITA" else o["importo_eur"]
        entrate[o["broker"]] = entrate.get(o["broker"], 0) + segno * netto
    entrate[m.BROKER_VERSAMENTI] = entrate.get(m.BROKER_VERSAMENTI, 0) + m.NUOVI_VERSAMENTI + m.FLUSSI_ATTESI
    return ordini, entrate


@test("T9 input esterno: ribilanciamento con --dati, --zainetto dell'importatore, --out, sinonimi del vocabolario")
def t_dati_ribilanciamento():
    # F033: portafoglio, zainetto e target erano cablati; F026: tipo_fiscale/categoria_fiscale e
    # reddito_diverso/diverso non erano accettati dallo script (tipo fuori vocabolario → piano degradato in silenzio).
    import csv
    script = asset("it-rebalance", "ribilanciamento-multibroker.py")
    m = carica_modulo(script)
    tmp = tempfile.mkdtemp()
    try:
        piano = os.path.join(tmp, "piano.json")
        # lo stesso caso di default, scritto col vocabolario del plugin (categoria_fiscale, plus_minus, classe)
        pos = [{"broker": "Fineco", "classe": "azionario", "categoria_fiscale": "reddito_capitale", "controvalore": 40000, "plus_minus": 10000},
               {"broker": "Fineco", "classe": "azionario", "categoria_fiscale": "reddito_diverso", "controvalore": 10000, "plus_minus": 4000},
               {"broker": "Fineco", "classe": "obbligazionario", "tipo_fiscale": "capitale", "valore": 15000, "plus": -500},
               {"broker": "Directa", "classe": "azionario", "tipo": "reddito_capitale", "valore": 18000, "plus": 3000},
               {"broker": "Directa", "classe": "obbligazionario", "tipo": "diverso", "valore": 9000, "plus": 0},
               {"broker": "Directa", "classe": "monetario", "tipo": "capitale", "valore": 8000, "plus": 0}]
        json.dump({"posizioni": pos, "zainetto": {"Fineco": 5000, "Directa": 0},
                   "target": {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}}, open(piano, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", piano, "--out", os.path.join(tmp, "csv"), cwd=tmp)
        assert rc == 0 and "Dati di esempio" not in out, out[-400:]
        assert "VENDI €8.000 azionario/diverso @ Fineco" in out and "COSTO FISCALE TOTALE: €0" in out, out[-900:]
        assert os.path.exists(os.path.join(tmp, "csv", "ordini_Fineco.csv")) and not os.path.exists(os.path.join(tmp, "ordini")), os.listdir(tmp)
        with open(os.path.join(tmp, "csv", "ordini_Fineco.csv"), encoding="utf-8-sig", newline="") as f:
            righe = list(csv.DictReader(f, delimiter=";"))
        # rilettura degli output (§ 2.6): nel CSV il valore canonico del vocabolario, non la forma breve interna
        assert righe[0]["categoria_fiscale"] == "reddito_diverso" and "tipo_fiscale" not in righe[0], righe[0]
        assert "esempio" not in righe[-1]["nota"].lower(), righe[-1]
        assert "un CSV per broker in " + os.path.join(tmp, "csv") + os.sep in out and "./" + tmp not in out, \
            "intestazione della sezione 5 con il percorso di --out così com'è"
        # senza --dati: dati di esempio dichiarati, anche nella riga NOTA del CSV
        rc, out = run_script(script, cwd=tmp)
        assert rc == 0 and "Dati di esempio" in out, out[:300]
        with open(os.path.join(tmp, "ordini", "ordini_Fineco.csv"), encoding="utf-8-sig", newline="") as f:
            nota = list(csv.DictReader(f, delimiter=";"))[-1]["nota"]
        assert nota.startswith("DATI DI ESEMPIO") and "non costituisce consulenza" in nota, nota
        # chiave ignota, posizione fuori perimetro, tipo sconosciuto, target sbagliato → rc 1 con il motivo
        for dati, atteso in (({"posizioni": pos, "zainetto": {}, "target": {"azionario": 1.0}, "prelievi": 1}, "non riconosciute"),
                             ({"posizioni": [dict(pos[0], categoria_fiscale="da_classificare")], "zainetto": {}, "target": {"azionario": 1.0}}, "classifica prima"),
                             ({"posizioni": [dict(pos[0], categoria_fiscale="reddito_capitale_irpef")], "zainetto": {}, "target": {"azionario": 1.0}}, "IRPEF"),
                             ({"posizioni": [dict(pos[0], categoria_fiscale="boh")], "zainetto": {}, "target": {"azionario": 1.0}}, "reddito_diverso o reddito_capitale"),
                             ({"posizioni": pos, "zainetto": {}, "target": {"azionario": "60%"}}, "numeri")):
            json.dump(dati, open(piano, "w", encoding="utf-8"))
            rc, out = run_script(script, "--dati", piano, cwd=tmp)
            assert rc == 1 and "ERRORE" in out and atteso in out and "Traceback" not in out, (atteso, rc, out[-300:])
        # --zainetto dal JSON dell'importatore: zainetto_26_equivalente per broker
        rc, out = run_script(asset("it-tax-optimization", "importa-estratto-broker.py"),
                             os.path.join(FIXTURES, "estratto-multibroker.csv"), os.path.join(FIXTURES, "zainetto-multibroker.csv"),
                             "--anno", "2026", "--json", os.path.join(tmp, "imp.json"))
        assert rc == 0, out[-300:]
        imp = json.load(open(os.path.join(tmp, "imp.json"), encoding="utf-8"))
        atteso = {b: v["zainetto_26_equivalente"] for b, v in imp["analisi"]["per_broker"].items()}
        json.dump({"posizioni": [dict(p, broker=list(atteso)[0]) for p in pos], "zainetto": {"X": 1},
                   "target": {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}}, open(piano, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", piano, "--zainetto", os.path.join(tmp, "imp.json"), "--out", os.path.join(tmp, "z"), cwd=tmp)
        assert rc == 0, out[-400:]
        m2 = carica_modulo(script)
        m2.carica_dati(piano)
        assert m2.carica_zainetto_importatore(os.path.join(tmp, "imp.json")) == atteso and m2.ZAINETTO == atteso
        rc, out = run_script(script, "--dati", piano, "--zainetto", piano, cwd=tmp)
        assert rc == 1 and "non è il JSON di importa-estratto-broker" in out, out[-300:]
        # revisione T9: dal JSON dell'importatore al piano copiando le posizioni così come sono (più la
        # classe). L'importatore scrive l'aliquota in percento (12.5): prima il BTP veniva respinto, o
        # tassato al 26% togliendo il campo; ora vale il 12,5% e consuma lo zainetto al 48,08%.
        open(os.path.join(tmp, "e.csv"), "w", encoding="utf-8").write(
            "broker,isin,descrizione,quantita,pmc,prezzo_corrente\n"
            "Fineco,IT0005436693,BTP 0.6% 2031,10000,0.80,0.95\n"
            "Fineco,IE00B4L5Y983,ISHARES CORE MSCI WORLD UCITS ETF,100,50,50\n")
        open(os.path.join(tmp, "z.csv"), "w", encoding="utf-8").write("broker,anno,importo,aliquota\nFineco,2024,1000,26\n")
        rc, out = run_script(asset("it-tax-optimization", "importa-estratto-broker.py"), os.path.join(tmp, "e.csv"),
                             os.path.join(tmp, "z.csv"), "--anno", "2026", "--json", os.path.join(tmp, "imp2.json"))
        assert rc == 0, out[-300:]
        imp2 = json.load(open(os.path.join(tmp, "imp2.json"), encoding="utf-8"))
        assert sorted(p["aliquota"] for p in imp2["posizioni"]) == [12.5, 26.0], imp2["posizioni"]
        classi = {"IT0005436693": "obbligazionario", "IE00B4L5Y983": "azionario"}
        json.dump({"posizioni": [dict(p, classe=classi[p["isin"]]) for p in imp2["posizioni"]], "zainetto": {},
                   "target": {"azionario": 0.6, "obbligazionario": 0.4}}, open(piano, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", piano, "--zainetto", os.path.join(tmp, "imp2.json"), "--out", os.path.join(tmp, "z2"), cwd=tmp)
        assert rc == 0 and "in percento" in out, out[-600:]
        vendita = next(r for r in out.splitlines() if "VENDI" in r and "obbligazionario" in r)
        assert "imposta €0" in vendita and "48,08%" in out, out[-900:]
        # zainetto con il nome del broker scritto diversamente: allineato con un avviso, non perso;
        # zainetto di un broker senza posizioni: avviso «non usato» (con il suggerimento di --broker)
        json.dump({"posizioni": pos, "zainetto": {"FINECO": 5000, "(broker non indicato)": 700, "Directa": 0},
                   "target": {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}}, open(piano, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", piano, "--out", os.path.join(tmp, "z3"), cwd=tmp)
        assert rc == 0 and "«FINECO» → «Fineco»" in out and "compensata €3.200 dallo zainetto Fineco" in out, out[-900:]
        assert "(broker non indicato)" in out and "non usato" in out and "--broker" in out, out[-900:]
        # revisione T14: un --dati senza zainetto o senza target usava in silenzio quelli d'esempio
        # (e il CSV si dichiarava dato reale); lo zainetto può arrivare anche da --zainetto
        base = {"posizioni": pos, "zainetto": {"Fineco": 5000}, "target": {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}}
        for manca in ("zainetto", "target", "posizioni"):
            json.dump({k: v for k, v in base.items() if k != manca}, open(piano, "w", encoding="utf-8"))
            rc, out = run_script(script, "--dati", piano, cwd=tmp)
            assert rc == 1 and "ERRORE" in out and f"«{manca}»" in out and "Traceback" not in out, (manca, rc, out[-300:])
        json.dump({k: v for k, v in base.items() if k != "zainetto"}, open(piano, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", piano, "--zainetto", os.path.join(tmp, "imp.json"), "--out", os.path.join(tmp, "z4"), cwd=tmp)
        assert rc == 0, out[-300:]
        # numeri scritti come testo nel JSON: ERRORE con rc 1, mai un Traceback
        for chiave, valore in (("target", {"azionario": "0.6", "obbligazionario": 0.3, "monetario": 0.1}),
                               ("nuovi_versamenti", "1000"), ("zainetto", {"Fineco": "5.000"})):
            json.dump({"posizioni": pos, "zainetto": {"Fineco": 5000}, "target": {"azionario": 0.6, "obbligazionario": 0.3,
                       "monetario": 0.1}, chiave: valore}, open(piano, "w", encoding="utf-8"))
            rc, out = run_script(script, "--dati", piano, cwd=tmp)
            assert rc == 1 and "ERRORE" in out and "Traceback" not in out, (chiave, rc, out[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # i sinonimi normalizzati producono lo stesso piano dei dati canonici
    canon = [m.normalizza_posizione(p) for p in pos]
    assert canon[0] == {"broker": "Fineco", "asset_class": "azionario", "tipo": "capitale", "valore": 40000, "plus": 10000}, canon[0]
    assert [p["tipo"] for p in canon] == ["capitale", "diverso", "capitale", "capitale", "diverso", "capitale"]
    m.POSITIONS = pos
    piano_sin = m.pianifica()
    m.POSITIONS = carica_modulo(script).POSITIONS
    piano_can = m.pianifica()
    assert [(v["broker"], v["classe"], round(v["vendi"])) for v in piano_sin["vendite"]] == \
        [(v["broker"], v["classe"], round(v["vendi"])) for v in piano_can["vendite"]] == [("Fineco", "azionario", 8000)]


@test("T9 input esterno: genera-ips con --dati dalla cartella di lavoro, esempio dichiarato senza, JSON errato → rc 1")
def t_dati_ips():
    try:
        from docx import Document
    except ImportError:
        raise AssertionError("python-docx non installato: pip install python-docx")
    script = asset("it-revisione", "genera-ips.py")
    tmp = tempfile.mkdtemp()
    try:
        dati = os.path.join(tmp, "ips.json")
        json.dump({"investitore": "Giulia Test", "capitale": 50000, "sottotitolo": "Prova",
                   "profilo": [["Età", "40 anni"]],
                   "obiettivi": [["Fondo emergenza", "permanente", "Preservazione (0%)", "€10.000", 10000],
                                 ["Casa", "8 anni · terminante", "Moderato (40%)", "€40.000", 40000]],
                   "allocazione": [["Azioni", 16000, 32.0], ["Obbligazioni", 24000, 48.0], ["Liquidità", 10000, 20.0]],
                   "glide_path": [["Partenza", "oggi", "32%", "allocazione iniziale"]],
                   "versamenti": ["€200/mese sulla casa"], "strumenti": [["Azioni", "ETF globale"]],
                   "previdenza": ["Aggiornare la proiezione ogni anno."]}, open(dati, "w", encoding="utf-8"), ensure_ascii=False)
        out_docx = os.path.join(tmp, "ips.docx")
        rc, out = run_script(script, out_docx, "--dati", dati, cwd=tmp)
        assert rc == 0 and "Dati di esempio" not in out and "Giulia Test" in out, out[-400:]
        testo = "\n".join(p.text for p in Document(out_docx).paragraphs)
        assert "Giulia Test" in testo and "Mario Rossi" not in testo and "€50.000" in testo, testo[:600]
        m = re.search(r"perdere circa il (\d+)%", testo)
        assert m and int(m.group(1)) == 16, "nota di rischio dalla quota azionaria del JSON (32% → 16%)"
        assert "DATI DI ESEMPIO" not in testo, "IPS con i dati del JSON marcato come esempio"
        # revisione T9: con --dati nulla viene dall'esempio di Mario Rossi (prima: note, profilo e
        # glide path dell'esempio riempivano in silenzio le chiavi mancanti)
        for estraneo in ("fondo emergenza è tenuto", "35 anni", "€32.000", "lungo termine\u201d) guida"):
            assert estraneo not in testo, f"IPS con --dati contiene un pezzo dell'esempio: «{estraneo}»"
        completo = json.load(open(dati, encoding="utf-8"))
        for parziale, attesi in (({"investitore": "X", "capitale": 50000}, ("chiavi mancanti", "profilo", "glide_path")),
                                 (dict(completo, capitale="50000"), ("capitale",)),
                                 (dict(completo, allocazione=[["Azioni", "16000", 32.0]]), ("allocazione",))):
            json.dump(parziale, open(dati, "w", encoding="utf-8"))
            rc, out = run_script(script, os.path.join(tmp, "x.docx"), "--dati", dati, cwd=tmp)
            assert rc == 1 and "ERRORE:" in out and all(a in out for a in attesi) and "Traceback" not in out, (parziale, rc, out[-400:])
        json.dump(completo, open(dati, "w", encoding="utf-8"))
        rc, out = run_script(script, os.path.join(tmp, "demo.docx"), cwd=tmp)
        assert rc == 0 and "Dati di esempio" in out and "Mario Rossi" in out, out[-300:]
        # rilettura degli output (§ 2.6): il documento può circolare da solo, lo dice anche lui
        demo = "\n".join(p.text for p in Document(os.path.join(tmp, "demo.docx")).paragraphs)
        assert "DATI DI ESEMPIO" in demo.split("INVESTMENT POLICY STATEMENT")[1][:600], "copertina senza l'avviso dei dati di esempio"
        assert not os.path.exists(os.path.join(tmp, "--dati")), "«--dati» non è un nome di file di output"
        json.dump({"capitale": 1}, open(dati, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", dati, cwd=tmp)
        assert rc == 1 and "investitore" in out and "Traceback" not in out, (rc, out[-300:])
        json.dump({"investitore": "X", "capitali": 1}, open(dati, "w", encoding="utf-8"))
        rc, out = run_script(script, "--dati", dati, cwd=tmp)
        assert rc == 1 and "non riconosciute" in out and "capitali" in out, (rc, out[-300:])
        open(dati, "w", encoding="utf-8").write("{non json")
        rc, out = run_script(script, "--dati", dati, cwd=tmp)
        assert rc == 1 and "JSON valido" in out, (rc, out[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T9 «Dove lavorare»: ogni SKILL.md ha la sezione con ${CLAUDE_SKILL_DIR}, nessuna invocazione a nome nudo, command con ${CLAUDE_PLUGIN_ROOT}")
def t_dove_lavorare():
    # F059/F058: la cartella di lavoro era solo prosa nel README e gli script erano invocati a nome nudo,
    # cioè solo con cwd = assets/. Variabili verificate sulla documentazione ufficiale di Claude Code
    # (code.claude.com/docs/en/skills, «Available string substitutions»; plugins-reference, «Environment variables»).
    # gli script del repository (scripts/…) si lanciano dal checkout e non sono nello zip: restano fuori dalla regola
    nudo = re.compile(r"python3? (?!\")(?!scripts/)[\w./-]*[\w-]+\.py\b")
    for skill in sorted(os.listdir(SKILLS)):
        testo = open(os.path.join(SKILLS, skill, "SKILL.md"), encoding="utf-8").read()
        assert "## Dove lavorare" in testo, f"{skill}: manca la sezione «Dove lavorare»"
        sez = testo.split("## Dove lavorare")[1].split("\n## ")[0]
        assert "${CLAUDE_SKILL_DIR}" in sez and "cartella di lavoro" in sez and "${user_config.cartella_lavoro}" in sez, skill
        assert "mai dentro il plugin" in sez or "mai in `assets/`" in sez, skill
        if os.path.isdir(os.path.join(SKILLS, skill, "assets")) and any(f.endswith(".xlsx") for f in os.listdir(os.path.join(SKILLS, skill, "assets"))):
            assert "copiano" in sez, f"{skill}: i modelli Excel vanno copiati nella cartella di lavoro"
        m = nudo.search(testo)
        assert not m, f"{skill}/SKILL.md: invocazione a nome nudo «{m.group(0)}»: usare python \"${{CLAUDE_SKILL_DIR}}/assets/…\""
        # T14: i comandi sono alias della skill, quindi niente percorso «per i command» (revisione T14)
        assert "nei command vale" not in sez, f"{skill}: i comandi non lanciano script"
        assert not re.search(r"python3? scripts/", testo), f"{skill}: scripts/ si lancia con ${{CLAUDE_PLUGIN_ROOT}}"
    for nome in sorted(os.listdir(os.path.join(ROOT, "commands"))):
        testo = open(os.path.join(ROOT, "commands", nome), encoding="utf-8").read()
        m = nudo.search(testo)
        assert not m, f"commands/{nome}: invocazione a nome nudo «{m.group(0)}»"
        assert ".py" not in testo, f"commands/{nome}: un alias non lancia script, lo fa la skill"
    manifest = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    cfg = manifest["userConfig"]["cartella_lavoro"]
    assert cfg["type"] == "directory" and cfg.get("default") and set(cfg) <= {"type", "title", "description", "default", "required"}, cfg
    # contestato in revisione T9: la riga delle dipendenze era la stessa in ogni skill. Ora elenca i
    # pacchetti esterni importati in testa agli script della skill (e del motore, se lo importano).
    pacchetti = {"numpy": "numpy", "openpyxl": "openpyxl", "docx": "python-docx"}
    for skill in sorted(os.listdir(SKILLS)):
        assets_dir = os.path.join(SKILLS, skill, "assets")
        sez = open(os.path.join(SKILLS, skill, "SKILL.md"), encoding="utf-8").read().split("## Dove lavorare")[1].split("\n## ")[0]
        script = [f for f in os.listdir(assets_dir) if f.endswith(".py")] if os.path.isdir(assets_dir) else []
        if not script:
            assert "non ha script" in sez and "pip install" not in sez, f"{skill}: senza script, niente dipendenze"
            continue
        usati = set()
        for f in script:
            testo_f = open(os.path.join(assets_dir, f), encoding="utf-8").read()
            for m in re.finditer(r"^(?:import|from) (\w+)", testo_f, re.M):
                if m.group(1) in pacchetti:
                    usati.add(pacchetti[m.group(1)])
            if f != "motore_bootstrap.py" and "leggi_pianificatore" in testo_f:
                usati.add("openpyxl")   # il lettore del motore importa openpyxl quando serve
        riga_dip = re.search(r"Dipendenz[ae][^\n]*?(?:\)|standard)\.", sez).group(0)
        for nome in pacchetti.values():
            assert (nome in riga_dip) == (nome in usati), f"{skill}: dipendenze dichiarate «{riga_dip}», usate {sorted(usati)}"
        if not usati:
            assert "solo libreria standard" in riga_dip, f"{skill}: {riga_dip}"
    # il rimando al ricalcolo da riga di comando dice che scripts/ non è nello zip di Cowork
    rev = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    assert re.search(r"ricalcola-excel\.py[^\n]*", rev) and "non lo zip per Cowork" in rev, "it-revisione: ricalcolo condizionale"


@test("T9 vocabolario: categoria fiscale con gli stessi nomi e valori in README, skill, importatore e ribilanciamento")
def t_lessico():
    # F026: lo stesso campo si chiamava categoria_fiscale / tipo_fiscale / tipo con valori reddito_diverso / diverso.
    imp = carica_modulo(asset("it-tax-optimization", "importa-estratto-broker.py"))
    valori = set(imp.CATEGORIE)
    assert valori == {"reddito_diverso", "reddito_capitale", "reddito_capitale_irpef", "da_classificare"}, valori
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    gloss = readme.split("## Glossario")[1].split("\n## ")[0]
    for v in valori:
        assert f"`{v}`" in gloss, f"glossario del README senza «{v}»"
    for termine in ("Zainetto fiscale", "Categoria fiscale", "PMC", "Secchiello", "Glide path", "Profilo", "Asset class", "Tasso di sostituzione"):
        assert f"**{termine}**" in gloss, f"glossario senza «{termine}»"
    assert gloss.count("\n| **") >= 8, "glossario con meno di 8 termini"
    assert "broker,isin,descrizione" in readme and "broker,anno_realizzo" in readme, "README «Input richiesto»: schema senza broker"
    tax = open(os.path.join(SKILLS, "it-tax-optimization", "SKILL.md"), encoding="utf-8").read()
    reb = open(os.path.join(SKILLS, "it-rebalance", "SKILL.md"), encoding="utf-8").read()
    for v in valori:
        assert f"`{v}`" in tax, f"it-tax-optimization/SKILL.md senza «{v}»"
    assert "`categoria_fiscale`" in reb and not re.search(r"^- `tipo_fiscale`", reb, re.M), "it-rebalance: il campo si chiama categoria_fiscale"
    assert "`categoria_fiscale`" in tax and "`broker`" in tax
    m = carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py"))
    assert "categoria_fiscale" in m.CAMPI_CSV and "tipo_fiscale" not in m.CAMPI_CSV
    for sinonimo, canonico in (("reddito_diverso", "diverso"), ("reddito_capitale", "capitale"), ("Reddito di capitale", "capitale")):
        assert m.normalizza_posizione({"tipo_fiscale": sinonimo})["tipo"] == canonico
    assert set(m.SINONIMI_CHIAVI) >= {"categoria_fiscale", "tipo_fiscale", "classe", "plus_minus", "controvalore"}
    # revisione T9: i sinonimi del PMC nel glossario sono quelli del prezzo unitario dell'importatore,
    # mai quelli del costo totale della posizione (prima `costo`, che l'importatore legge come totale)
    riga_pmc = next(r for r in gloss.splitlines() if r.startswith("| **PMC**"))
    sinonimi_pmc = [s.strip("`«» ") for s in riga_pmc.rstrip(" |").split("|")[-1].split(",")]
    for s in sinonimi_pmc:
        assert s.lower() in imp.SINONIMI["prezzo_carico"] and s.lower() not in imp.SINONIMI["valore_carico"], \
            f"glossario: «{s}» non è un sinonimo del prezzo medio di carico nell'importatore"


@test("T7 ribilanciamento: caso di validazione con asserzioni (vendita €8.000 a imposta zero, CSV, cassa per broker)")
def t_t7_default():
    # REGRESSIONE F047: lo smoke test controllava solo rc == 0, e il caso ATTESO era scaduto
    # (monetario «FUORI banda» con la modulazione per volatilità accesa di default).
    import csv
    m, p = _ribilancia()
    assert m.MODULA_VOLATILITA is False, "modulazione per volatilità spenta di default (decisione 5)"
    assert [(v["broker"], v["classe"], v["tipo"], round(v["vendi"])) for v in p["vendite"]] == \
        [("Fineco", "azionario", "diverso", 8000)], p["vendite"]
    assert p["imposta"] == 0 and round(p["zainetto"]["Fineco"]) == 1800, (p["imposta"], p["zainetto"])
    assert not p["drift"]["monetario"]["fuori_banda"], p["drift"]["monetario"]
    assert {c: round(w, 6) for c, w in p["risultante"].items()} == {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}
    ordini, saldo = _cassa_per_broker(m, p)
    assert all(v >= -0.01 for v in saldo.values()), saldo
    tmp = tempfile.mkdtemp()
    try:
        scritti = m.scrivi_csv_per_broker(ordini, tmp)
        assert [(os.path.basename(f), n) for f, n in scritti] == [("ordini_Fineco.csv", 3)], scritti
        with open(scritti[0][0], encoding="utf-8-sig", newline="") as f:
            assert next(csv.reader(f, delimiter=";")) == m.CAMPI_CSV
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    testo = _stampato(m, p)
    assert "COSTO FISCALE TOTALE: €0" in testo and "nessuna vendita necessaria" not in testo, testo[-600:]


@test("T7 ribilanciamento: versamenti nel totale, minus che ricaricano lo zainetto, aliquota 12,5% per posizione")
def t_t7_flussi_minus_aliquota():
    # REGRESSIONE F004: con €20.000 in entrata lo script vendeva comunque €8.000 di azionario e
    # lasciava la cassa fuori piano; una minus realizzata non ricaricava lo zainetto del broker.
    m, p = _ribilancia(NUOVI_VERSAMENTI=20000)
    assert p["vendite"] == [] and round(sum(p["acquisti"].values())) == 20000, (p["vendite"], p["acquisti"])
    assert {c: round(w, 6) for c, w in p["risultante"].items()} == {"azionario": 0.6, "obbligazionario": 0.3, "monetario": 0.1}
    pos = [{"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 20000, "plus": -6000},
           {"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 10000, "plus": 4000},
           {"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 10000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"azionario": 0.125, "obbligazionario": 0.875})
    assert round(sum(v["vendi"] for v in p["vendite"])) == 25000 and p["imposta"] == 0, p["vendite"]
    assert round(p["zainetto"]["X"]) == 4000, p["zainetto"]          # 6.000 di minus − 2.000 compensati
    # REGRESSIONE F044: BTP al 12,5%, non al 26%; il 12,5% consuma lo zainetto al 48,08%
    btp = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "diverso", "valore": 13000, "plus": 3000,
            "aliquota": 0.125},
           {"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 7000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=btp, ZAINETTO={"X": 0}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    assert abs(p["imposta"] - 375) < 0.01, p["imposta"]
    m, p = _ribilancia(POSITIONS=btp, ZAINETTO={"X": 5000}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    assert p["imposta"] == 0 and abs(5000 - p["zainetto"]["X"] - 3000 * 12.5 / 26) < 0.01, p["zainetto"]
    # zainetto di €1.000 (al 26%): copre €2.080 di plus al 12,5%; restano €920 tassati al 12,5%
    m, p = _ribilancia(POSITIONS=btp, ZAINETTO={"X": 1000}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    assert abs(p["imposta"] - (3000 - 1000 * 26 / 12.5) * 0.125) < 0.01 and abs(p["zainetto"]["X"]) < 0.01, p


@test("T7 ribilanciamento: quota a costo zero venduta, residuo rinviato stampato, regola di rientro mista")
def t_t7_gate_rientro():
    # REGRESSIONE F019: con zainetto €2.000 il gate saltava l'intera posizione e stampava
    # «nessuna vendita necessaria»; F045: «a target» contro «in banda» senza regola unica.
    m, p = _ribilancia(ZAINETTO={"Fineco": 2000, "Directa": 0})
    assert [(v["broker"], v["tipo"], round(v["vendi"])) for v in p["vendite"]] == [("Fineco", "diverso", 5000)], p["vendite"]
    assert p["imposta"] == 0 and round(p["drift"]["azionario"]["residuo_non_corretto"]) == 3000, p["drift"]["azionario"]
    assert round(p["acquisti"]["obbligazionario"]) == 5000 and round(p["acquisti"]["monetario"]) == 0, p["acquisti"]
    testo = _stampato(m, p)
    assert "nessuna vendita necessaria" not in testo and re.search(r"rinviat[^\n]*3\.000|3\.000[^\n]*rinviat", testo), testo[-800:]
    # drift +18% oltre la banda larga, nessuna vendita gratis: si vende con imposta fino a metà banda
    target = {"azionario": 0.50, "obbligazionario": 0.40, "monetario": 0.10}
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0}, TARGET=target)
    assert m.OBIETTIVO_RIENTRO == "misto" and m.MARGINE_RIENTRO == 0.5
    assert round(sum(v["vendi"] for v in p["vendite"])) == 15500, p["vendite"]       # 68% → 52,5%
    assert abs(p["imposta"] - 15500 * 3000 / 18000 * 0.26) < 0.01, p["imposta"]     # prima l'ETF Directa (costo minore)
    az = p["drift"]["azionario"]
    assert abs(az["costo_a_target"] - 780) < 0.01 and abs(az["costo_in_banda"] - p["imposta"]) < 0.01, az
    testo = _stampato(m, p)
    assert "780" in testo and "672" in testo, testo[-800:]
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0}, TARGET=target, OBIETTIVO_RIENTRO="target")
    assert round(sum(v["vendi"] for v in p["vendite"])) == 18000 and abs(p["imposta"] - 780) < 0.01, p["vendite"]


@test("T7 ribilanciamento: prelievo in decumulo (vendite = prelievo + imposta) e validazione dell'input")
def t_t7_prelievo_input():
    # REGRESSIONE F046: sequenza-liquidazione prometteva il calcolo del prelievo, che lo script non aveva.
    m, p = _ribilancia(PRELIEVO=10000)
    venduto = sum(v["vendi"] for v in p["vendite"])
    assert venduto >= 10000 + p["imposta"] - 0.01, (venduto, p["imposta"])
    assert abs(venduto - p["imposta"] - sum(p["acquisti"].values()) - 10000) < 0.01, p
    assert p["prelievo"] == 10000
    ordini, saldo = _cassa_per_broker(m, p)
    assert all(v >= -0.01 for v in saldo.values()) and \
        round(sum(o["importo_eur"] for o in ordini if o["operazione"] == "PRELIEVO")) == 10000, ordini
    testo = _stampato(m, p)
    assert re.search(r"netto prelevato[^\n]*10\.000", testo), testo[-600:]
    # portafoglio già in banda: il prelievo da solo obbliga a vendere, imposta compresa
    target = {"azionario": 0.68, "obbligazionario": 0.24, "monetario": 0.08}
    m, p = _ribilancia(PRELIEVO=3000, TARGET=target)
    assert not any(d["fuori_banda"] for d in p["drift"].values()), p["drift"]
    venduto = sum(v["vendi"] for v in p["vendite"])
    assert venduto >= 3000 - 0.01 and abs(venduto - p["imposta"] - sum(p["acquisti"].values()) - 3000) < 0.01, p
    assert all(v["forzata"] for v in p["vendite"]), p["vendite"]
    assert all(abs(p["risultante"][c] - t) < 0.001 for c, t in target.items()), p["risultante"]
    # instradamento: il broker trattiene l'imposta, il prelievo non può superare la cassa netta
    piano = {"vendite": [{"broker": "A", "classe": "azionario", "tipo": "capitale", "aliquota": 0.26, "vendi": 10000,
                          "plus_real": 7692.31, "comp": 0, "tassa": 2000, "forzata": True},
                         {"broker": "B", "classe": "azionario", "tipo": "capitale", "aliquota": 0.26, "vendi": 9000,
                          "plus_real": 0, "comp": 0, "tassa": 0, "forzata": True}],
             "entrate": 0, "prelievo": 17000, "acquisti": {}}
    prelievi = {o["broker"]: o["importo_eur"] for o in m.genera_ordini(piano) if o["operazione"] == "PRELIEVO"}
    assert prelievi == {"A": 8000, "B": 9000}, prelievi
    for errato in ({"TARGET": {"azionario": 0.6, "obbligazionario": 0.3}},
                   {"POSITIONS": [{"broker": "X", "asset_class": "cripto", "tipo": "diverso", "valore": 100, "plus": 0}]},
                   {"POSITIONS": [{"broker": "X", "asset_class": "azionario", "tipo": "etf", "valore": 100, "plus": 0}]},
                   {"POSITIONS": [{"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 100,
                                   "plus": 0, "aliquota": 0.20}]},
                   {"OBIETTIVO_RIENTRO": "boh"}):
        m = carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py"))
        for k, v in errato.items():
            setattr(m, k, v)
        try:
            m.pianifica()
        except m.ErroreInput:
            continue
        raise AssertionError(f"input non valido accettato: {errato}")


@test("T7 ribilanciamento: Leva 3 di tutte le classi prima della Leva 4, piano indipendente dall'ordine di TARGET")
def t_t7_ordine_leve():
    # REGRESSIONE (revisione T7): la minus di una classe elaborata dopo non compensava la plus
    # venduta prima sullo stesso broker, e piano e imposta dipendevano dall'ordine delle chiavi.
    pos = [{"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 68000, "plus": 20000},
           {"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 24000, "plus": -3000},
           {"broker": "X", "asset_class": "monetario", "tipo": "capitale", "valore": 8000, "plus": 0}]
    classi = ("azionario", "obbligazionario", "monetario")
    for pesi, imposta, residuo in (((0.60, 0.15, 0.25), 0.0, 4175), ((0.55, 0.15, 0.30), 6675 * 20000 / 68000 * 0.26, 2500)):
        esiti = []
        for ordine in (classi, ("obbligazionario", "azionario", "monetario"), ("monetario", "obbligazionario", "azionario")):
            pesi_cl = dict(zip(classi, pesi))
            m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={c: pesi_cl[c] for c in ordine})
            assert abs(p["imposta"] - imposta) < 0.01, (ordine, p["imposta"], p["vendite"])
            assert abs(p["drift"]["azionario"]["residuo_non_corretto"] - residuo) < 0.01, (ordine, p["drift"]["azionario"])
            vendite = {v["classe"]: (round(v["vendi"], 2), round(v["comp"], 2)) for v in p["vendite"]}
            assert vendite["obbligazionario"] == (9000, 0) and vendite["azionario"][1] == 1125, (ordine, vendite)
            esiti.append((sorted(vendite.items()), round(p["imposta"], 2), round(p["zainetto"]["X"], 2),
                          {c: round(w, 6) for c, w in p["risultante"].items()}))
            # nel CSV di X la vendita in minus viene prima di quella in plus, e la nota lo dice
            vendite_x = [o for o in m.genera_ordini(p) if o["operazione"] == "VENDITA"]
            assert [o["classe"] for o in vendite_x] == ["obbligazionario", "azionario"], vendite_x
            assert "prima delle vendite in plus" in vendite_x[0]["nota"], vendite_x[0]["nota"]
        assert esiti[0] == esiti[1] == esiti[2], esiti
    # la minus venduta per riempire una sottopesata (dopo la plus decisa per la sovrappesata) va
    # comunque eseguita per prima, e l'imposta si calcola in quell'ordine
    pos = [{"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 70000, "plus": 21000},
           {"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 25000, "plus": -2500},
           {"broker": "X", "asset_class": "monetario", "tipo": "capitale", "valore": 5000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"azionario": 0.55, "obbligazionario": 0.21, "monetario": 0.24})
    assert [(v["classe"], round(v["vendi"], 2)) for v in p["vendite"]] == [("obbligazionario", 4000), ("azionario", 13833.33)], p["vendite"]
    assert abs(p["imposta"] - 12500 * 0.3 * 0.26) < 0.01 and abs(p["zainetto"]["X"]) < 0.01, (p["imposta"], p["zainetto"])
    # due sottopesate fuori banda in concorrenza per la stessa vendita a costo zero: prima la più grave
    pos = [{"broker": "X", "asset_class": c, "tipo": "capitale", "valore": v, "plus": pl}
           for c, v, pl in (("azionario", 64000, 16000), ("obbligazionario", 26000, 0), ("monetario", 6000, 0), ("oro", 4000, 0))]
    pesi = {"azionario": 0.60, "obbligazionario": 0.22, "monetario": 0.10, "oro": 0.08}
    for ordine in (list(pesi), ["monetario", "oro", "azionario", "obbligazionario"]):
        m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={c: pesi[c] for c in ordine})
        assert round(p["acquisti"]["oro"]) == 4000 and round(p["drift"]["monetario"]["residuo_non_corretto"]) == 4000, \
            (ordine, p["acquisti"], p["drift"]["monetario"])
    # la cassa che non basta per tutte le sottopesate fuori banda si divide in proporzione al fabbisogno
    pos = [{"broker": "X", "asset_class": c, "tipo": "capitale", "valore": v, "plus": pl}
           for c, v, pl in (("azionario", 70500, 0), ("obbligazionario", 19500, 4000), ("monetario", 6000, 0), ("oro", 4000, 0))]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"azionario": 0.60, "obbligazionario": 0.16, "monetario": 0.14, "oro": 0.10})
    assert {c: round(x) for c, x in p["acquisti"].items()} == {"azionario": 0, "obbligazionario": 0, "monetario": 6000, "oro": 4500}, p["acquisti"]


@test("T7 ribilanciamento: una sottopesata fuori banda si riempie vendendo dalle classi sopra il target, anche in banda")
def t_t7_sottopesata():
    # REGRESSIONE (revisione T7): con il solo monetario fuori banda (sottopeso) lo script non
    # vendeva nulla e stampava «nessuna vendita necessaria (… o tutto in banda)».
    target = {"azionario": 0.64, "obbligazionario": 0.21, "monetario": 0.15}
    m, p = _ribilancia(TARGET=target)
    assert [d["fuori_banda"] for d in p["drift"].values()] == [False, False, True], p["drift"]
    assert sorted((v["broker"], v["classe"], v["tipo"], round(v["vendi"])) for v in p["vendite"]) == \
        [("Fineco", "azionario", "diverso", 4000), ("Fineco", "obbligazionario", "capitale", 3000)], p["vendite"]
    assert p["imposta"] == 0 and round(p["acquisti"]["monetario"]) == 7000, (p["imposta"], p["acquisti"])
    assert all(abs(p["risultante"][c] - t) < 1e-6 for c, t in target.items()), p["risultante"]
    assert "nessuna vendita necessaria" not in _stampato(m, p)
    pos = [{"broker": "X", "asset_class": c, "tipo": "capitale", "valore": v, "plus": 0}
           for c, v in (("azionario", 44000), ("obbligazionario", 44000), ("monetario", 12000))]
    target = {"azionario": 0.40, "obbligazionario": 0.40, "monetario": 0.20}
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET=target)
    assert sorted((v["classe"], round(v["vendi"])) for v in p["vendite"]) == [("azionario", 4000), ("obbligazionario", 4000)]
    assert all(abs(p["risultante"][c] - t) < 1e-6 for c, t in target.items()), p["risultante"]
    # sottopesata entro la banda larga e niente a costo zero: si rinvia, con il costo dichiarato
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0})
    ob = p["drift"]["obbligazionario"]
    assert round(ob["residuo_non_corretto"]) == 6000 and abs(ob["costo_a_target"] - 6000 * 3000 / 18000 * 0.26) < 0.01, ob
    # dopo la cassa delle vendite già decise la sottopesata è in banda: nessuna vendita tassata in più
    pos = [{"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 30000, "plus": 6000},
           {"broker": "Y", "asset_class": "azionario", "tipo": "diverso", "valore": 40000, "plus": 12000, "aliquota": 0.125},
           {"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 30000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0, "Y": 0}, TARGET={"azionario": 0.5, "obbligazionario": 0.5})
    assert [(v["broker"], v["aliquota"], round(v["vendi"], 2)) for v in p["vendite"]] == [("Y", 0.125, 17500)], p["vendite"]
    assert abs(p["imposta"] - 17500 * 0.3 * 0.125) < 0.01, p["imposta"]      # Leva 4 per imposta effettiva (F044)
    # sottopesata ancora oltre la banda larga dopo cassa e costo zero: vendite tassate dalle classi
    # sopra il target (anche in banda), le più economiche per prime, fino a metà banda (o a target)
    pos = [{"broker": "X", "asset_class": c, "tipo": "capitale", "valore": v, "plus": pl}
           for c, v, pl in (("azionario", 34000, 6800), ("obbligazionario", 24000, 2400), ("oro", 24000, 4800), ("monetario", 18000, 0))]
    target = {"azionario": 0.30, "obbligazionario": 0.20, "oro": 0.20, "monetario": 0.30}
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET=target)
    lordo = (9500 - 4000 * (0.052 - 0.026)) / (1 - 0.052)        # obbligazionario al 2,6% per euro, poi il 5,2%
    assert abs(p["acquisti"]["monetario"] - 9500) < 0.01 and abs(sum(v["vendi"] for v in p["vendite"]) - lordo) < 0.01, p["vendite"]
    assert [v["classe"] for v in p["vendite"]][0] == "obbligazionario" and abs(p["imposta"] - (lordo - 9500)) < 0.01, p["vendite"]
    mon = p["drift"]["monetario"]
    assert "rientro a metà banda" in mon["motivo"] and f"così €{m.numero(p['imposta'])}" in mon["motivo"], mon["motivo"]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET=target, OBIETTIVO_RIENTRO="target")
    assert round(sum(v["vendi"] for v in p["vendite"])) == 12000 and abs(p["imposta"] - 520) < 0.01, p["vendite"]
    assert "metà banda" not in p["drift"]["monetario"]["motivo"], p["drift"]["monetario"]
    # nessuna vendita, classi fuori banda corrette dai versamenti: il messaggio lo dice
    m, p = _ribilancia(NUOVI_VERSAMENTI=20000)
    testo = _stampato(m, p)
    assert "si correggono con versamenti e flussi" in testo and "tutto in banda" not in testo, testo


@test("T7 ribilanciamento: minus al 12,5% nello zainetto al 48,08%, quota a costo zero scalata, etichette del consumo")
def t_t7_coefficiente():
    # REGRESSIONE (revisione T7, F044): tre mutanti che cambiano l'imposta passavano i test.
    pos = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "diverso", "valore": 20000, "plus": -2000, "aliquota": 0.125},
           {"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 20000, "plus": 4000},
           {"broker": "X", "asset_class": "monetario", "tipo": "capitale", "valore": 60000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"azionario": 0.0, "obbligazionario": 0.0, "monetario": 1.0})
    zero = 2000 * 12.5 / 26 / 0.2                                 # euro di azionario coperti dalla minus del BTP
    assert abs(p["imposta"] - (20000 - zero) * 0.2 * 0.26) < 0.01, p["imposta"]
    az = [v for v in p["vendite"] if v["classe"] == "azionario"][0]
    assert abs(az["comp"] - 2000 * 12.5 / 26) < 0.01, az
    testo = _stampato(m, p)
    assert re.search(r"minus €2\.000[^\n]*€962 di zainetto: minus al 12,5% computata al 48,08%", testo), testo
    assert "VENDI €20.000 obbligazionario/diverso (12,5%) @ X" in testo, testo
    pos = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "diverso", "valore": 38000, "plus": 3800, "aliquota": 0.125},
           {"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 62000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 300}, TARGET={"obbligazionario": 0.30, "azionario": 0.70})
    assert [round(v["vendi"], 2) for v in p["vendite"]] == [round(300 / (12.5 / 26 * 0.1), 2)] and p["imposta"] == 0, p["vendite"]
    assert abs(p["zainetto"]["X"]) < 0.01, p["zainetto"]
    btp = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "diverso", "valore": 13000, "plus": 3000, "aliquota": 0.125},
           {"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 7000, "plus": 0}]
    # l'imposta pagata esce dal portafoglio: non è un sottopeso dell'azionario (100% del patrimonio finale)
    m, p = _ribilancia(POSITIONS=btp, ZAINETTO={"X": 0}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    assert p["drift"]["azionario"]["residuo_non_corretto"] == 0 and p["risultante"]["azionario"] == 1.0, p["drift"]["azionario"]
    m, p = _ribilancia(POSITIONS=btp, ZAINETTO={"X": 5000}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    testo = _stampato(m, p)
    assert re.search(r"compensata €3\.000[^\n]*€1\.442 di zainetto: plus al 12,5% computata al 48,08%", testo), testo
    nota = [o for o in m.genera_ordini(p) if o["operazione"] == "VENDITA"][0]["nota"]
    assert "1.442" in nota and "48,08%" in nota, nota


@test("T7 ribilanciamento: OBIETTIVO_RIENTRO «banda» e residui dichiarati (nessuna vendita, sezione 5 senza ordini)")
def t_t7_rientro_banda_residui():
    # REGRESSIONE (revisione T7): «rinviata per imposta €0» in modalità «banda»; caso EC3 (zainetto 0,
    # nessuna vendita) mai testato; sezione 5 «ORDINI ESPORTATI» stampata senza ordini.
    m, p = _ribilancia(OBIETTIVO_RIENTRO="banda")
    assert [round(v["vendi"]) for v in p["vendite"]] == [5500] and p["imposta"] == 0, p["vendite"]
    # la cassa oltre il rientro va prima alla classe fuori banda, poi alle altre
    assert {c: round(x) for c, x in p["acquisti"].items()} == {"azionario": 0, "obbligazionario": 5500, "monetario": 0}, p["acquisti"]
    az = p["drift"]["azionario"]
    assert round(az["residuo_non_corretto"]) == 2500 and "rinviat" not in az["motivo"] and "OBIETTIVO_RIENTRO" in az["motivo"], az
    m, p = _ribilancia(OBIETTIVO_RIENTRO="banda", ZAINETTO={"Fineco": 2000, "Directa": 0})
    az = p["drift"]["azionario"]
    assert "€22 " in az["motivo"] and "€130" not in az["motivo"], az["motivo"]
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0})
    assert p["vendite"] == [] and p["imposta"] == 0, (p["vendite"], p["imposta"])
    assert round(p["drift"]["azionario"]["residuo_non_corretto"]) == 8000, p["drift"]["azionario"]
    testo = _stampato(m, p)
    assert "nessuna vendita necessaria" not in testo and re.search(r"rinviat[^\n]*8\.000|8\.000[^\n]*rinviat", testo), testo[-800:]
    import contextlib
    import io
    tmp = tempfile.mkdtemp()
    try:
        m.CARTELLA_OUTPUT = os.path.join(tmp, "ordini")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            m.esporta_ordini(p)
        assert "NESSUN ORDINE" in buf.getvalue() and "ORDINI ESPORTATI" not in buf.getvalue(), buf.getvalue()
        assert not os.path.exists(m.CARTELLA_OUTPUT), "cartella ordini/ creata senza ordini"
        assert m.scrivi_csv_per_broker([], m.CARTELLA_OUTPUT) == [] and not os.path.exists(m.CARTELLA_OUTPUT)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # MARGINE_RIENTRO diverso da 0,5: la stampa non dice «metà banda»
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0}, MARGINE_RIENTRO=0.2,
                       TARGET={"azionario": 0.50, "obbligazionario": 0.40, "monetario": 0.10})
    assert round(sum(v["vendi"] for v in p["vendite"])) == 17000, p["vendite"]
    testo = _stampato(m, p)
    assert "metà banda" not in testo and "20% della banda stretta" in testo, testo


@test("T7 ribilanciamento: prelievo con imposta in una sola vendita per posizione, residui ricalcolati, prelievo non finanziabile")
def t_t7_prelievo_imposta():
    # REGRESSIONE (revisione T7): il gross-up del prelievo aggiungeva una riga a ogni giro (fino a
    # €0,01), vendeva per intero la posizione con una piccola quota a costo zero, lasciava il residuo
    # calcolato prima delle vendite forzate e dichiarava eseguito un prelievo non finanziabile.
    zero = {"Fineco": 0, "Directa": 0}
    for prelievo, target in ((2000, None), (3000, {"azionario": 0.68, "obbligazionario": 0.24, "monetario": 0.08})):
        parametri = {"PRELIEVO": prelievo, "ZAINETTO": zero}
        if target:
            parametri["TARGET"] = target
        m, p = _ribilancia(**parametri)
        venduto = sum(v["vendi"] for v in p["vendite"])
        assert p["imposta"] > 0 and abs(venduto - p["imposta"] - sum(p["acquisti"].values()) - prelievo) < 0.01, p
        chiavi = [(v["broker"], v["classe"], v["tipo"]) for v in p["vendite"]]
        assert len(chiavi) == len(set(chiavi)), chiavi
        ordini, saldo = _cassa_per_broker(m, p)
        assert all(o["importo_eur"] >= 1 for o in ordini if o["operazione"] == "VENDITA"), ordini
        assert all(v >= -0.01 for v in saldo.values()), saldo
        testo = _stampato(m, p)
        assert "il resto è reinvestito" not in testo, testo
        if target:
            assert all(abs(p["risultante"][c] - t) < 0.001 for c, t in target.items()), p["risultante"]
            # per euro lordo: 68% dall'azionario, di cui la parte coperta dalla minus dell'ETF obbligazionario
            # Fineco (24% × 500/15.000, sul diverso Fineco con plus al 40%) a costo zero, il resto
            # dall'ETF Directa (plus 3.000/18.000 al 26%)
            k = (0.68 - 0.24 * 500 / 15000 / 0.4) * 3000 / 18000 * 0.26
            assert abs(p["imposta"] - prelievo * k / (1 - k)) < 0.01, p["imposta"]
        else:
            az = p["drift"]["azionario"]
            atteso = 9200 - sum(v["vendi"] for v in p["vendite"] if v["classe"] == "azionario")
            assert abs(az["residuo_non_corretto"] - atteso) < 0.01, (az, atteso)
            assert m.numero(atteso) in testo and "9.200" not in testo and "prelievo" in az["motivo"], testo
    # la quota a costo zero va per prima, il resto della posizione dopo le tassate più economiche
    imposte = []
    for z in (0, 200, 1000):
        m, p = _ribilancia(PRELIEVO=5000, ZAINETTO={"Fineco": z, "Directa": 0},
                           TARGET={"azionario": 0.68, "obbligazionario": 0.24, "monetario": 0.08})
        imposte.append(p["imposta"])
        if z == 200:
            div = [v for v in p["vendite"] if v["tipo"] == "diverso" and v["classe"] == "azionario"]
            assert div and div[0]["tassa"] == 0 and div[0]["vendi"] < 1000, p["vendite"]
    assert imposte[0] > imposte[1] > imposte[2], imposte
    # una classe appena sopra il livello del water-filling: nessuna vendita da centesimi
    # (o una minus minuscola che renderebbe a costo zero pochi centesimi di plus)
    for indice, meno, prelievi in ((5, 10, (112, 116, 123)), (4, 20, (100,))):
        pos = [dict(x) for x in carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py")).POSITIONS]
        pos[indice]["valore"] -= meno
        for prelievo in prelievi:
            m, p = _ribilancia(PRELIEVO=prelievo, POSITIONS=pos, ZAINETTO={"Fineco": 0, "Directa": 0},
                               TARGET={"azionario": 0.68, "obbligazionario": 0.24, "monetario": 0.08})
            assert all(o["importo_eur"] >= 1 for o in m.genera_ordini(p) if o["operazione"] == "VENDITA"), (prelievo, p["vendite"])
    pos = [{"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 70000, "plus": 0},
           {"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 0.6, "plus": -0.1},
           {"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 30000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"azionario": 0.6, "obbligazionario": 0.4})
    assert [(v["vendi"] > 1, round(v["vendi"])) for v in p["vendite"]] == [(True, 10000)], p["vendite"]
    m, p = _ribilancia(PRELIEVO=20000, ZAINETTO={"Fineco": 1000, "Directa": 0})
    ordini, saldo = _cassa_per_broker(m, p)
    assert all(o["importo_eur"] >= 1 for o in ordini if o["operazione"] == "VENDITA"), ordini
    chiavi = [(v["broker"], v["classe"], v["tipo"]) for v in p["vendite"]]
    assert len(chiavi) == len(set(chiavi)), chiavi
    # prelievo oltre il netto di liquidazione: errore; pari al netto: tutto venduto, pesi a zero
    m = carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py"))
    m.PRELIEVO = 99000
    try:
        m.pianifica()
        raise AssertionError("prelievo non finanziabile accettato")
    except m.ErroreInput as e:
        assert "96.620" in str(e), e
    m, p = _ribilancia(PRELIEVO=96620)
    assert all(0 <= w <= 1 for w in p["risultante"].values()), p["risultante"]
    assert round(sum(o["importo_eur"] for o in m.genera_ordini(p) if o["operazione"] == "PRELIEVO"), 2) == 96620
    assert "interamente liquidato" in _stampato(m, p)


@test("T7 ribilanciamento: aliquota mista di ETF e fondi su titoli di Stato (DM 13/12/2011, circ. 19/E/2014)")
def t_t7_aliquota_mista():
    # Per gli OICR la parte di proventi e perdite riferibile ai titoli di Stato e white list (quota
    # media dell'attivo) conta per il 48,08%: aliquota effettiva = 12,5% × p + 26% × (1 − p), e le
    # minus entrano nello zainetto per (1 − 51,92% × p). Esempio della circ. 19/E/2014, par. 5.1:
    # provento 300, p = 26,5% → ritenuta 67,27.
    etf = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 1300, "plus": 300,
            "quota_titoli_stato": 0.265},
           {"broker": "X", "asset_class": "azionario", "tipo": "capitale", "valore": 8700, "plus": 0}]
    m, p = _ribilancia(POSITIONS=etf, ZAINETTO={"X": 0}, TARGET={"azionario": 1.0, "obbligazionario": 0.0})
    assert abs(p["imposta"] - 67.27) < 0.01, p["imposta"]
    assert abs(m._aliquota(etf[0]) - (0.125 * 0.265 + 0.26 * 0.735)) < 1e-12
    nota = [o for o in m.genera_ordini(p) if o["operazione"] == "VENDITA"][0]["nota"]
    assert "plus €300 TASSATA ad aliquota mista 22,4% (reddito di capitale: non si compensa" in nota, nota
    # quota 1 → 12,5% pieno; vicino agli estremi l'etichetta passa a due decimali
    for quota, etichetta, imposta in ((1.0, "obbligazionario/capitale (12,5%) @", 37.5),
                                      (0.003, "(aliquota mista 25,96%)", 300 * (0.125 * 0.003 + 0.26 * 0.997)),
                                      (0.9995, "(aliquota mista 12,51%)", 300 * (0.125 * 0.9995 + 0.26 * 0.0005))):
        m, p = _ribilancia(POSITIONS=[dict(etf[0], quota_titoli_stato=quota), etf[1]], ZAINETTO={"X": 0},
                           TARGET={"azionario": 1.0, "obbligazionario": 0.0})
        assert abs(p["imposta"] - imposta) < 0.01 and etichetta in _stampato(m, p), (quota, p["imposta"])
    # la minus dell'ETF misto entra nello zainetto ridotta, e compensa così la plus di un'azione
    pos = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 10000, "plus": -1000,
            "quota_titoli_stato": 0.6},
           {"broker": "X", "asset_class": "azionario", "tipo": "diverso", "valore": 10000, "plus": 5000},
           {"broker": "X", "asset_class": "monetario", "tipo": "capitale", "valore": 80000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"obbligazionario": 0.0, "azionario": 0.0, "monetario": 1.0})
    credito = 1000 * (1 - 0.6 * (26 - 12.5) / 26)
    az = [v for v in p["vendite"] if v["classe"] == "azionario"][0]
    assert abs(az["comp"] - credito) < 0.01 and abs(p["imposta"] - (5000 - credito) * 0.26) < 0.01, (az, p["imposta"])
    testo = _stampato(m, p)
    assert re.search(r"VENDI €10\.000 obbligazionario/capitale \(aliquota mista 17,9%\) @ X", testo), testo
    assert re.search(r"minus €1\.000[^\n]*€688 di zainetto: minus ad aliquota mista 17,9% computata al 68,85%",
                     testo), testo                                      # 12,5% × 0,6 + 26% × 0,4
    # in alternativa alla quota si può dare l'aliquota effettiva tra 12,5% e 26%
    pos[0] = dict(pos[0], aliquota=0.179)
    del pos[0]["quota_titoli_stato"]
    m, p2 = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"obbligazionario": 0.0, "azionario": 0.0, "monetario": 1.0})
    assert abs(p2["imposta"] - p["imposta"]) < 0.01, (p2["imposta"], p["imposta"])
    # Leva 4: a parità di plus, prima l'ETF con più titoli di Stato (imposta per euro più bassa)
    pos = [{"broker": "X", "asset_class": "obbligazionario", "tipo": "capitale", "valore": 20000, "plus": 4000,
            "quota_titoli_stato": q} for q in (0.0, 0.9)] + \
          [{"broker": "X", "asset_class": "monetario", "tipo": "capitale", "valore": 60000, "plus": 0}]
    m, p = _ribilancia(POSITIONS=pos, ZAINETTO={"X": 0}, TARGET={"obbligazionario": 0.25, "monetario": 0.75})
    venduta = [v for v in p["vendite"] if v["classe"] == "obbligazionario"]
    assert len(venduta) == 1 and abs(venduta[0]["aliquota"] - (0.125 * 0.9 + 0.26 * 0.1)) < 1e-9, venduta
    # validazione: la quota vale solo per fondi ed ETF (capitale), l'aliquota effettiva tra 12,5% e 26%
    for errato in ({"tipo": "diverso", "quota_titoli_stato": 0.5}, {"tipo": "capitale", "quota_titoli_stato": 1.2},
                   {"tipo": "capitale", "quota_titoli_stato": -0.1},
                   {"tipo": "capitale", "aliquota": 0.30}, {"tipo": "capitale", "aliquota": 0.10},
                   {"tipo": "capitale", "aliquota": 0.2, "quota_titoli_stato": 0.5},
                   {"tipo": "capitale", "aliquota": "12,5%"}, {"tipo": "capitale", "quota_titoli_stato": "60%"},
                   {"tipo": "capitale", "quota_titoli_stato": True}):
        pos = [dict({"broker": "X", "asset_class": "azionario", "valore": 100, "plus": 0}, **errato)]
        m = carica_modulo(asset("it-rebalance", "ribilanciamento-multibroker.py"))
        m.POSITIONS, m.TARGET = pos, {"azionario": 1.0}
        try:
            m.pianifica()
        except m.ErroreInput:
            continue
        raise AssertionError(f"input non valido accettato: {errato}")


@test("T7 ribilanciamento: una sola regola di rientro e di banda in skill e reference")
def t_t7_testi():
    # REGRESSIONE F045/F046/F030: «a target» contro «in banda», prelievo promesso e non fatto,
    # «banda fissa ±5%» come regola di base.
    reb = os.path.join(SKILLS, "it-rebalance")
    testi = {rel: open(os.path.join(reb, rel), encoding="utf-8").read()
             for rel in ("SKILL.md", "references/gerarchia-leve.md", "references/bande-dinamiche.md",
                         "references/sequenza-liquidazione.md", "references/ribilanciamento-multibroker.md",
                         "references/coordinamento-zainetto.md")}
    regola = re.compile(r"a target[^\n]*costo (netto )?zero[^\n]*metà (della )?banda", re.I)
    for rel in ("SKILL.md", "references/gerarchia-leve.md", "references/bande-dinamiche.md"):
        assert regola.search(testi[rel]), f"{rel}: manca la regola di rientro mista"
    vietate = [r"raccomandare quella in banda", r"\"In banda\" batte", r"banda fissa\*\* \(±5% assoluto\)",
               r"prevista per v0\.5", r"Lo strumento fa esattamente così", r"PMC \(o lotti\)",
               r"Ribilanciare \"a target esatto\" quando",
               # revisione T7: banda fissa, Leva 4 per plus latente, vendita tassata senza gate,
               # «capitale per ultime», OBIETTIVO_RIENTRO a due valori, frase citata che non esiste più
               r"banda ±5%", r"plus latente minore", r"accettando la tassa", r"per ultime le posizioni",
               r"permette di scegliere «target» o «banda»", r"ribilanciamento parziale o attesa\"",
               r"Risparmio dal coordinamento: €582",
               # aliquota mista: ETF e fondi su titoli di Stato non più forzati al 26%
               r"che lo script non rappresenta", r"imposta stimata è per eccesso", r"ultima certificazione"]
    for rel, testo in testi.items():
        for v in vietate:
            assert not re.search(v, testo), f"{rel}: «{v}»"
    # il prelievo in decumulo si passa con la chiave «prelievo» del JSON di --dati (revisione T9)
    assert "chiave `prelievo`" in testi["references/sequenza-liquidazione.md"] and "chiave `prelievo`" in testi["SKILL.md"]
    assert "MODULA_VOLATILITA = False" in testi["references/bande-dinamiche.md"] or \
        "spenta di default" in testi["references/bande-dinamiche.md"], "bande-dinamiche: modulazione spenta di default"
    assert "aliquota" in testi["SKILL.md"].split("### Step 1")[1].split("### Step 2")[0], "Step 1 senza l'aliquota per posizione"
    for rel in ("SKILL.md", "references/ribilanciamento-multibroker.md"):
        assert "quota_titoli_stato" in testi[rel], f"{rel}: manca l'aliquota mista di ETF e fondi su titoli di Stato"
    aliquote = open(os.path.join(SKILLS, "it-tax-optimization", "references", "aliquote-12-5-26.md"), encoding="utf-8").read()
    for frase in ("67,27", "Non dal KID", "art. 1 c. 3", "valida per il semestre della vendita"):
        assert frase in aliquote, f"aliquote-12-5-26.md: manca «{frase}»"
    assert "ultima certificazione" not in aliquote, "aliquote-12-5-26.md: conta la certificazione del semestre della vendita"
    assert re.search(r"\*\*perdite\*\* \(DM 13/12/2011, art\. 1 c\. 4\)[^\n]*ridotta del 51,92% \(circ\. AdE "
                     r"19/E/2014, par\. 5\.1", aliquote), \
        "aliquote-12-5-26.md: le minus dei fondi su titoli di Stato entrano ridotte nello zainetto"
    # revisione T7: Leva 4 per imposta per euro venduto, minus eseguite per prime, sottopesate,
    # tre valori di OBIETTIVO_RIENTRO, gate nel coordinamento di fine anno, unità dello zainetto
    for rel in ("SKILL.md", "references/ribilanciamento-multibroker.md", "references/sequenza-liquidazione.md",
                "references/gerarchia-leve.md"):
        assert re.search(r"imposta per euro venduto", testi[rel]), f"{rel}: Leva 4 senza l'imposta per euro venduto"
    for rel in ("SKILL.md", "references/gerarchia-leve.md", "references/ribilanciamento-multibroker.md"):
        assert re.search(r"minus[^\n]*(prima delle plus|eseguit[ao] per prim|per prim[ae][^\n]*CSV)", testi[rel]), \
            f"{rel}: manca l'ordine di esecuzione (le minus prima delle plus)"
    assert "art. 6 c. 5 D.Lgs. 461/97 → art. 306 c. 6 TU 2027" in testi["SKILL.md"]
    for rel in ("SKILL.md", "references/bande-dinamiche.md", "references/ribilanciamento-multibroker.md"):
        assert re.search(r"(?i)sottopesat[ae] fuori banda", testi[rel]), f"{rel}: manca la regola delle sottopesate fuori banda"
    for rel in ("SKILL.md", "references/bande-dinamiche.md"):
        assert all(x in testi[rel] for x in ("«misto»", "«target»", "«banda»", "MARGINE_RIENTRO")), f"{rel}: OBIETTIVO_RIENTRO"
    coord = testi["references/coordinamento-zainetto.md"]
    fase4 = coord.split("### Fase 4")[1].split("## Esempio")[0]
    assert "banda larga" in fase4 and "metà banda" in fase4, "coordinamento-zainetto: Leva 4 senza gate"
    assert "0,4808" in coord.split("### Fase 3")[1].split("### Fase 4")[0], "coordinamento-zainetto: Fase 3 senza il 48,08%"
    assert re.search(r"\+7%[^\n]*sotto la banda larga[^\n]*rinvia", coord), "coordinamento-zainetto: esempio senza gate"
    for rel in ("SKILL.md",):
        assert "26%-equivalenti" in testi[rel], f"{rel}: zainetto senza unità"
    assert re.search(r"reddito_diverso` \([^)]*obbligazioni", testi["SKILL.md"]), "SKILL.md: tipo_fiscale senza obbligazioni"

# ══════════════════════ obiettivi (T8) ══════════════════════

def _modulo_obiettivi(nome):
    """Importa uno script di it-pianificazione-obiettivi (con il suo motore_bootstrap)."""
    cartella = os.path.join(SKILLS, "it-pianificazione-obiettivi", "assets")
    sys.path.insert(0, cartella)
    try:
        return carica_modulo(os.path.join(cartella, nome))
    finally:
        sys.path.remove(cartella)


def _testo_obiettivi(rel):
    return open(os.path.join(SKILLS, "it-pianificazione-obiettivi", rel), encoding="utf-8").read()


def _euro_it(x):
    return f"€{x:,.0f}".replace(",", ".")


def _pct_it(x, decimali=1):
    return f"{x:.{decimali}f}".replace(".", ",")


def _da_it(testo):
    """Numero da un testo in formato italiano: '1.234,5' → 1234.5."""
    return float(testo.replace(".", "").replace(",", "."))


def _pmt_anno_per_anno(target, gia, rend, rend_atterraggio, anni, finestra):
    """Replica indipendente del versamento col calendario annuale del glide path: la quota
    dell'anno y è quella del calendario a inizio anno (anni residui = anni − y), il rendimento
    è lineare nella quota tra il profilo e l'atterraggio; 12 versamenti di fine mese."""
    w = min(finestra, anni)
    tassi = [rend_atterraggio + (rend - rend_atterraggio) * (1.0 if anni - y >= w else (anni - y) / w)
             for y in range(anni)]
    crescita, coeff = 1.0, 0.0
    for r in reversed(tassi):  # FV = gia·Π(1+r) + PMT·Σ a(r_y)·Π_{z>y}(1+r_z)
        coeff += (12.0 if r == 0 else r / ((1 + r) ** (1 / 12) - 1)) * crescita
        crescita *= 1 + r
    return (target - gia * crescita) / coeff, crescita


def _obiettivi_foglio():
    """Obiettivi e parametri del pianificatore d'esempio, dalle cache ricalcolate."""
    from openpyxl import load_workbook
    wb = load_workbook(xlsx_ricalcolati()[asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx")],
                       data_only=True)
    par, obj = wb["Parametri"], wb["Obiettivi"]
    profili = {par[f"A{r}"].value: (par[f"B{r}"].value, par[f"C{r}"].value, par[f"D{r}"].value)
               for r in range(10, 16) if par[f"A{r}"].value}
    obiettivi = []
    for r in range(5, 15):
        if obj[f"A{r}"].value:
            obiettivi.append({c: obj[f"{col}{r}"].value for c, col in (
                ("nome", "A"), ("target", "B"), ("anni", "C"), ("profilo", "D"), ("gia", "F"),
                ("priorita", "G"), ("versamento", "I"), ("tipo", "N"))})
    return par, profili, obiettivi


@test("obiettivi: versamento col glide path ≥ quota fissa, stesso numero in foglio, motore, Monte Carlo e glide path")
def t_versamento_glide():
    # F040: gli obiettivi terminanti de-riskano negli ultimi anni, ma il versamento usava il
    # rendimento pieno del profilo (shortfall ~10% a 20 anni). Il foglio approssima la rampa col
    # suo rendimento medio: sugli obiettivi d'esempio entro l'1,5% dal calcolo anno per anno, mai
    # sotto la quota fissa (l'errore per profilo e finestra è in t_errore_due_fasi).
    par, profili, obiettivi = _obiettivi_foglio()
    infl = par["B6"].value
    rend_l = min(profili.values(), key=lambda p: p[2])[0]   # rendimento all'atterraggio (0% azionario)
    finestra = 7
    attesi = {}
    for g in obiettivi:
        rend, _, quota = profili[g["profilo"]]
        target_nom = g["target"] * (1 + infl) ** g["anni"]
        fisso, _ = _pmt_anno_per_anno(target_nom, g["gia"] or 0, rend, rend, g["anni"], finestra)
        foglio = g["versamento"]
        if g["tipo"] == "permanente" or quota == 0:
            assert abs(foglio - fisso) < 0.01, f"{g['nome']}: permanente €{foglio:.2f} ≠ quota fissa €{fisso:.2f}"
        else:
            esatto, _ = _pmt_anno_per_anno(target_nom, g["gia"] or 0, rend, rend_l, g["anni"], finestra)
            assert foglio >= 0.985 * esatto, (f"{g['nome']}: il foglio chiede €{foglio:.0f}/mese, col glide path "
                                              f"ne servono €{esatto:.0f}: de-risking ignorato nel versamento")
            assert fisso < foglio <= esatto + 0.01, f"{g['nome']}: €{foglio:.2f} fuori da [{fisso:.2f}, {esatto:.2f}]"
        attesi[g["nome"]] = (foglio, target_nom, g, rend)
    assert "finestra" in str(par["A7"].value).lower() and par["B7"].value == finestra, \
        "Parametri!A7:B7 deve portare la finestra di de-risking (7 anni, come glidepath-obiettivi.py)"
    motore = _modulo_obiettivi("motore_bootstrap.py")
    for nome, (foglio, target_nom, g, rend) in attesi.items():
        glide = g["tipo"] != "permanente" and profili[g["profilo"]][2] > 0
        calcolo = motore.pmt_glide(target_nom, g["gia"] or 0, rend, rend_l if glide else rend, g["anni"], finestra)
        assert abs(calcolo - foglio) < 0.01, f"{nome}: motore €{calcolo:.2f} ≠ foglio €{foglio:.2f}"
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"))
    assert rc == 0, out[-400:]
    for nome, (_, _, testo) in _sezioni_obiettivi(out).items():
        m = re.search(r"Versamento deterministico:\s*(€[\d.]+)/mese", testo)
        assert m and m.group(1) == _euro_it(attesi[nome][0]), f"Monte Carlo, {nome}: {m and m.group(1)} ≠ foglio"
    rc, out = run_script(asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"))
    assert rc == 0, out[-400:]
    assert "VERSAMENTI" in out, "glidepath: manca il riepilogo dei versamenti usati nella proiezione"
    for nome, (foglio, *_) in attesi.items():
        m = re.search(re.escape(nome) + r"[^\n]*?(€[\d.]+)/mese", out.split("VERSAMENTI")[-1])
        assert m and m.group(1) == _euro_it(foglio), f"glide path, {nome}: {m and m.group(1)} ≠ foglio"
    # allocatore: il capitale richiesto oggi da un terminante segue la stessa crescita col glide
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(asset("it-pianificazione-obiettivi", "allocatore-capitale.py"),
                             "--json", os.path.join(tmp, "a.json"))
        assert rc == 0, out[-400:]
        righe = {r["nome"]: r for r in json.load(open(os.path.join(tmp, "a.json"), encoding="utf-8"))["obiettivi"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    g = attesi["Lungo termine / libertà"][2]
    rend = profili[g["profilo"]][0]
    target_nom = g["target"] * (1 + infl) ** g["anni"]
    _, crescita = _pmt_anno_per_anno(target_nom, 0, rend, rend_l, g["anni"], finestra)
    atteso = target_nom / crescita - (g["gia"] or 0)
    assert abs(righe[g["nome"]]["richiesto"] - atteso) < 1, \
        f"allocatore: richiesto €{righe[g['nome']]['richiesto']:.0f}, col glide path €{atteso:.0f}"


@test("obiettivi: l'errore della formula in due fasi è quello documentato, per profilo e finestra")
def t_errore_due_fasi():
    # Revisione T8: «sbaglia per difetto di meno dell'1,5%» era falso già con la finestra di
    # default (Crescita massima 1,7%, Azionario totale 1,8%) e con la finestra di 10 anni, che
    # glide-path.md propone, arriva al 3%. Il caso peggiore è un orizzonte pari alla finestra.
    motore = _modulo_obiettivi("motore_bootstrap.py")
    _, profili, _ = _obiettivi_foglio()
    rend_l = min(profili.values(), key=lambda p: p[2])[0]

    def errore_max(rend, finestra):
        peggiore = 0.0
        for n in range(1, 41):
            target = 100_000 * 1.02 ** n
            esatto, _ = _pmt_anno_per_anno(target, 0, rend, rend_l, n, finestra)
            peggiore = max(peggiore, 1 - motore.pmt_glide(target, 0, rend, rend_l, n, finestra) / esatto)
        return peggiore * 100

    err = {(nome, f): errore_max(p[0], f) for nome, p in profili.items() if p[2] > 0 for f in (7, 10)}
    for (nome, f), e in err.items():
        assert e >= 0, f"{nome}, finestra {f}: la formula in due fasi non sbaglia per difetto"
        if f == 7:
            assert e < 2, f"{nome}: errore {e:.2f}% con la finestra di default, oltre il 2%"
    assert err[("Moderato", 7)] < 1, f"Moderato: errore {err[('Moderato', 7)]:.2f}%, documentato sotto l'1%"
    frasi = ("sotto l'1% con Moderato",
             f"{_pct_it(err[('Crescita', 7)])}% con Crescita",
             f"{_pct_it(err[('Azionario totale', 7)])}% con Azionario totale",
             f"{_pct_it(err[('Crescita massima', 10)])}% con Crescita massima",
             f"{_pct_it(err[('Azionario totale', 10)])}% con Azionario totale")
    motore_txt = open(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"), encoding="utf-8").read()
    for rel, testo in (("references/glide-path.md", _testo_obiettivi("references/glide-path.md")),
                       ("references/matematica-accumulo.md", _testo_obiettivi("references/matematica-accumulo.md")),
                       ("motore_bootstrap.py", " ".join(motore_txt.split()))):
        testo = " ".join(testo.split())
        assert "meno dell'1,5%" not in testo, f"{rel}: «meno dell'1,5%» vale solo fino al profilo Crescita"
        for frase in frasi:
            assert frase in testo, f"{rel}: manca «{frase}» (errore misurato)"


@test("glidepath e Monte Carlo: «come la colonna I» solo coi parametri del foglio, avviso sui pianificatori vecchi")
def t_glide_come_foglio():
    # Revisione T8: su un pianificatore compilato prima della 0.10.0 (senza Parametri!B7, colonna I
    # a quota fissa) o con ATTERRAGGIO_AZ/CURVATURA/FINESTRA_DERISK cambiati, gli script davano un
    # versamento diverso dal foglio dichiarandolo «come la colonna I».
    from openpyxl import load_workbook
    gp = asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py")
    mc = asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py")
    rc, out = run_script(gp)
    assert rc == 0 and "come la colonna I del foglio" in out, "default: i versamenti sono quelli della colonna I"
    assert "0.10.0" not in out, "default: avviso sul pianificatore vecchio fuori luogo"
    for args in (("--set", "CURVATURA=0.5"), ("--set", "ATTERRAGGIO_AZ=0.2"), ("--set", "FINESTRA_DERISK=5")):
        rc, out = run_script(gp, *args)
        assert rc == 0, out[-400:]
        assert "come la colonna I" not in out and "DIVERSI dalla colonna I" in out, f"{args}: versamenti spacciati per la colonna I"
        rc, out = run_script(mc, *args)
        assert rc == 0 and "non è quello della colonna I" in out, f"Monte Carlo {args}: manca l'avviso"
    xlsx = _excel_test([("Casa", 40000, 6, "Moderato", 5000, "importante", "terminante")])
    try:
        wb = load_workbook(xlsx)
        wb["Parametri"]["A7"] = None
        wb["Parametri"]["B7"] = None
        wb.save(xlsx)
        for script in (gp, mc, asset("it-pianificazione-obiettivi", "allocatore-capitale.py")):
            rc, out = run_script(script, xlsx)
            assert rc == 0, out[-400:]
            assert "prima della 0.10.0" in out, f"{os.path.basename(script)}: nessun avviso sul pianificatore vecchio"
            assert "come la colonna I" not in out, f"{os.path.basename(script)}: «come la colonna I» su un foglio a quota fissa"
    finally:
        shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    assert "prima della 0.10.0" in _testo_obiettivi("SKILL.md"), "SKILL.md: manca la nota sui pianificatori vecchi"
    assert "ATTERRAGGIO_AZ" in _testo_obiettivi("references/glide-path.md").split("## Il glide path nel versamento")[0] \
        and "colonna I" in _testo_obiettivi("references/glide-path.md").split("## Il glide path nel versamento")[0], \
        "glide-path.md: dire che atterraggio e curvatura diversi dal foglio fanno divergere dalla colonna I"


@test("montecarlo-obiettivi: il rendimento del profilo è la media aritmetica annua (volatilità → 0 ⇒ 50%)")
def t_convenzione_media():
    # F041: il modello normale centra la MEDIA del capitale sul versamento deterministico; con
    # volatilità quasi nulla la probabilità tende al 50%. Il mutante «media mensile = rend/12»
    # (media aritmetica annua > rend) la porta al 100%.
    import numpy as np
    mod = _modulo_obiettivi("montecarlo-obiettivi.py")
    mod.MODELLO = "normale"
    np.random.seed(3)
    target, rend, anni = 100_000.0, 0.05, 10
    pmt = mod.pmt_deterministico(target, 0.0, rend, anni)
    p, _ = mod.prob_successo(target, 0.0, pmt, rend, 0.001, anni)
    assert 0.45 <= p <= 0.55, f"volatilità 0,1%: probabilità {p:.1%}, attesa ~50%"
    # le etichette dicevano «geometrica»; serve la nota σ²/2 per tarare su rendimenti annualizzati
    assert "(geometrica)" not in open(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"),
                                      encoding="utf-8").read(), "etichetta «(geometrica)» nello script"
    mc = _testo_obiettivi("references/monte-carlo.md")
    assert "composizione geometrica" not in mc, "monte-carlo.md: «composizione geometrica»"
    for rel in ("references/monte-carlo.md", "references/mercati-e-correlazione.md"):
        assert "σ²/2" in _testo_obiettivi(rel), f"{rel}: manca la conversione σ²/2 tra media aritmetica e annualizzata"


@test("obiettivi: la ricetta DMS → profilo è svolta sui Parametri, confronti tra grandezze omogenee")
def t_ricetta_dms():
    # Revisione T8: la ricetta aggiungeva σ²/2 al lordo e poi tassava, mentre il Monte Carlo applica la
    # volatilità del profilo al rendimento NETTO (e il suo esempio 4,65% ↔ 5,5% era già netto); mancava
    # un esempio svolto fino a un default del foglio, che sta sopra la ricetta mondiale; monte-carlo.md
    # chiamava «prudenti» i profili confrontando il loro netto con la media storica lorda.
    import numpy as np
    foglio, profili, _ = _obiettivi_foglio()
    infl = foglio["B6"].value
    al = _modulo_obiettivi("asset-location-optimizer.py")
    costi, tassa = al.TER_DOSSIER + al.BOLLO, al.TASSA_PLUS_DOSSIER
    rend, vol, _ = profili["Azionario totale"]
    dms = 0.052  # azionario mondiale reale annualizzato 1900-2024 (DMS), citato nella reference
    profilo_dms = ((1 + dms) * (1 + infl) - 1 - costi) * (1 - tassa) + vol ** 2 / 2  # nominale → netto → +σ²/2
    reale_foglio = (1 + (rend - vol ** 2 / 2) / (1 - tassa) + costi) / (1 + infl) - 1  # il default, a ritroso
    mer = " ".join(_testo_obiettivi("references/mercati-e-correlazione.md").split())
    ricetta = mer.split("**Come tradurre un dato DMS")[1].split("**(b)")[0]
    assert ricetta.index("(1 − 26%)") < ricetta.index("aggiungere σ²/2"), \
        "ricetta DMS: σ²/2 si aggiunge al netto, dopo costi e imposte (il Monte Carlo applica σ al netto)"
    for cifra in (f"{_pct_it(profilo_dms * 100)}%", f"{_pct_it(rend * 100)}%", f"{_pct_it(reale_foglio * 100)}% reale"):
        assert cifra in ricetta, f"mercati-e-correlazione.md: manca {cifra} nell'esempio svolto DMS → Azionario totale"
    crescita, vol_c, peso_c = profili["Crescita"]
    m = re.search(r"(\d+,\d+)% netto annualizzato ↔ " + re.escape(_pct_it(crescita * 100)) + "% del foglio", ricetta)
    assert m and abs(float(m.group(1).replace(",", ".")) - (crescita - vol_c ** 2 / 2) * 100) <= 0.006, \
        "ricetta DMS: l'esempio σ²/2 della Crescita va sul netto annualizzato (rendimento − σ²/2)"
    motore = _modulo_obiettivi("motore_bootstrap.py")
    az, ob = motore.carica_storico("rendimenti-storici.csv")
    storico = float(np.mean(peso_c * az + (1 - peso_c) * ob)) * 100
    mc = " ".join(_testo_obiettivi("references/monte-carlo.md").split())
    for cifra in (f"~{_pct_it(storico)}% nominale lordo", f"{_pct_it(al.lordo_da_netto(crescita) * 100)}% lordo"):
        assert cifra in mc, f"monte-carlo.md (ricentratura): manca {cifra}, il confronto va fatto lordo con lordo"


@test("montecarlo-obiettivi (bootstrap): la coda congiunta di due essenziali supera il prodotto delle marginali")
def t_rischio_sistemico():
    # F022: simula_congiunta non era mai esercitata dai test. Con un mercato condiviso la
    # probabilità che falliscano insieme è più alta che sotto indipendenza.
    xlsx = _excel_test([("Casa", 60000, 8, "Moderato", 0, "essenziale", "terminante"),
                        ("Università", 80000, 12, "Crescita", 0, "essenziale", "terminante")])
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"), xlsx,
                         "--set", "MODELLO=bootstrap")
    shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)
    assert rc == 0, out[-400:]
    sez = out.split("RISCHIO SISTEMICO")[-1]
    assert "essenziali): Casa, Università" in sez, sez[:300]
    coda = re.search(r"falliscono.*?prodotto\):\s*([\d,]+)%.*?congiunta\):\s*([\d,]+)%", sez, re.S)
    insieme = re.search(r"riescono insieme.*?prodotto\):\s*([\d,]+)%.*?congiunta\):\s*([\d,]+)%", sez, re.S)
    ind, cong = _da_it(coda.group(1)), _da_it(coda.group(2))
    assert cong >= ind + 2, f"P(falliscono insieme): congiunta {cong}% vs prodotto {ind}%: shock non condivisi?"
    assert _da_it(insieme.group(2)) >= _da_it(insieme.group(1)), "P(riescono insieme) congiunta < prodotto"


@test("montecarlo-obiettivi: accanto all'OPZIONE la probabilità sul percorso glide, più bassa che a quota fissa")
def t_opzione_glide():
    # F017 (resto): la OPZIONE a quota fissa (58%) ignorava il de-risking che it-rebalance eseguirà
    # (sul glide path la stessa leva dà molto meno). Si mostrano entrambi i numeri, in entrambi i modelli.
    xlsx = _excel_test([("Barca", 400000, 20, "Moderato", 0, "desiderabile", "terminante")])
    try:
        for args in ((), ("--set", "GLIDE=False")):
            rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"), xlsx, *args)
            assert rc == 0, out[-400:]
            testo = _sezioni_obiettivi(out)["Barca"][2]
            assert "OPZIONE:" in testo, f"{args}: OPZIONE attesa per un desiderabile a 20 anni"
            glide = re.search(r"percorso glide[^\n]*dal (\d+)% al (\d+)%", testo)
            fissa = re.search(r"quota fissa[^\n]*dal (\d+)% al (\d+)%", testo)
            assert glide and fissa, f"{args}: mancano le probabilità glide e quota fissa accanto all'OPZIONE"
            assert int(glide.group(2)) < int(fissa.group(2)), "col de-risking la leva non può rendere di più"
            assert int(glide.group(2)) > int(glide.group(1)), "OPZIONE senza guadagno sul percorso glide"
    finally:
        shutil.rmtree(os.path.dirname(xlsx), ignore_errors=True)


@test("asset-location: l'ottimizzatore riceve un rendimento lordo esplicito, «netto» definito ovunque")
def t_rendimento_lordo():
    # F018: i rendimenti dei profili sono netti di costi e imposte; l'ottimizzatore toglie TER,
    # bollo e imposte da sé, quindi deve partire dal LORDO (prima: 5,5% netto trattato come lordo,
    # verdetto PIR ribaltato). Conversione dichiarata: lordo = netto / (1 − 26%) + TER + bollo.
    mod = _modulo_obiettivi("asset-location-optimizer.py")
    lordo = 0.055 / (1 - 0.26) + 0.002 + 0.002
    def dossier(r, gia, anni):  # replica: ETF ad accumulazione, plus 26% alla fine
        m = gia * (1 + r - 0.002 - 0.002) ** anni
        return m - max(0.0, m - gia) * 0.26
    def pareggio(r):
        lo, hi = 0.0, 0.10
        for _ in range(60):  # TER del PIR a cui PIR (plus esente, bollo) = dossier
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if 10_000 * (1 + r - mid - 0.002) ** 15 > dossier(r, 10_000, 15) else (lo, mid)
        return lo
    lo = pareggio(lordo)
    rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"))
    assert rc == 0, out[-400:]
    m = re.search(r"TER di pareggio del PIR: ([\d,]+)%", out)
    assert m and abs(_da_it(m.group(1)) - lo * 100) <= 0.006, \
        f"TER di pareggio {m and m.group(1)}%, atteso {lo*100:.2f}% col lordo {lordo:.2%}"
    assert abs(mod.lordo_da_netto(0.055) - lordo) < 1e-12
    assert re.search(r"lordo[^\n]*7[.,]8%", out), "l'output deve dichiarare il rendimento lordo usato"
    # Revisione T8: la conversione tratta l'imposta come annua, quindi dà il lordo più alto compatibile
    # col netto e favorisce i contenitori esenti. Con l'imposta alla vendita (ETF ad accumulazione) il
    # lordo equivalente è più basso e il pareggio del PIR scende: verso e variante vanno detti.
    differito = ((1.055 ** 15 - 0.26) / 0.74) ** (1 / 15) - 1 + 0.004
    m = re.search(r"lordo equivalente a 15 anni è ([\d,]+)%.*?pareggio scende a ([\d,]+)%", out, re.S)
    assert m, "l'output deve dare la variante con l'imposta alla vendita (lordo equivalente e pareggio)"
    assert abs(_da_it(m.group(1)) - differito * 100) <= 0.006, f"lordo con imposta differita {m.group(1)}%, atteso {differito:.2%}"
    assert abs(_da_it(m.group(2)) - pareggio(differito) * 100) <= 0.006, \
        f"pareggio con imposta differita {m.group(2)}%, atteso {pareggio(differito):.2%}"
    assert "Prudente:" not in (mod.lordo_da_netto.__doc__ or ""), "lordo_da_netto: nell'ottimizzatore non è prudente"
    skill = _testo_obiettivi("SKILL.md")
    for cifra in (f"{_pct_it(pareggio(differito) * 100, 2)}%", "favorisce i contenitori esenti"):
        assert cifra in skill, f"SKILL.md (asset location): manca «{cifra}»"
    rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"),
                         "--set", "RENDIMENTO_LORDO=0.07")
    assert rc == 0 and "@ 7,0%" in out, "RENDIMENTO_LORDO esplicito non usato nello scenario pensione"
    par, _, _ = _obiettivi_foglio()
    note = " ".join(str(par[f"A{r}"].value or "") for r in range(1, 30))
    formula = "(lordo − costi) × (1 − 26%)"
    assert "netti di costi e imposte" in str(par["A8"].value), f"Parametri!A8: {par['A8'].value!r}"
    for dove, testo in (("Parametri", note), ("SKILL.md", _testo_obiettivi("SKILL.md")),
                        ("matematica-accumulo.md", _testo_obiettivi("references/matematica-accumulo.md"))):
        assert formula in testo, f"{dove}: manca la definizione di «netto» ({formula})"


@test("obiettivi: le cifre citate in SKILL.md e nelle reference sono l'output sui default")
def t_cifre_documentate():
    # F043: gli esempi usavano 3,5%/5% (€487/€366/€1.353) contro il 4,0%/5,5% dell'Excel, e le
    # cifre dell'asset location venivano da un «test sui dati reali» non riproducibile.
    from openpyxl import load_workbook
    skill = _testo_obiettivi("SKILL.md")
    mat = _testo_obiettivi("references/matematica-accumulo.md")
    mc = _testo_obiettivi("references/monte-carlo.md")
    dec = _testo_obiettivi("references/decumulo.md")
    mer = _testo_obiettivi("references/mercati-e-correlazione.md")
    # piano di accumulo: i versamenti del foglio d'esempio
    foglio, profili, obiettivi = _obiettivi_foglio()
    totale = sum(g["versamento"] for g in obiettivi)
    for v in [g["versamento"] for g in obiettivi] + [totale]:
        assert _euro_it(v) in mat, f"matematica-accumulo.md non cita {_euro_it(v)} del foglio d'esempio"
    for vecchio in ("€487", "€366", "€1.353"):
        assert vecchio not in mat, f"matematica-accumulo.md: {vecchio} non è l'output dei Parametri"
    glide = {g["nome"]: _euro_it(g["versamento"]) for g in obiettivi}
    for rel, testo, nomi in (("references/glide-path.md", _testo_obiettivi("references/glide-path.md"),
                              ("Anticipo casa", "Lungo termine / libertà")),
                             ("SKILL.md", skill, ("Lungo termine / libertà",))):
        for nome in nomi:
            assert glide[nome] in testo, f"{rel} non cita il versamento col glide path di {nome} ({glide[nome]})"
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(asset("it-pianificazione-obiettivi", "allocatore-capitale.py"),
                             "--json", os.path.join(tmp, "a.json"))
        assert rc == 0, out[-400:]
        righe = {r["nome"]: r for r in json.load(open(os.path.join(tmp, "a.json"), encoding="utf-8"))["obiettivi"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    richiesto = _euro_it(righe["Lungo termine / libertà"]["richiesto"])
    assert richiesto in _testo_obiettivi("references/allocazione-capitale.md"), \
        f"allocazione-capitale.md non cita il capitale richiesto col glide path ({richiesto})"
    # Revisione T8: anche le cifre a quota fissa e quelle che dipendono dai default o dalla serie
    # (aggiornata ogni gennaio) devono essere l'output, non numeri scritti a mano.
    infl = foglio["B6"].value
    per_nome = {g["nome"]: g for g in obiettivi}
    gp = _testo_obiettivi("references/glide-path.md")
    alloc = _testo_obiettivi("references/allocazione-capitale.md")
    fissi = {}
    for nome in ("Anticipo casa", "Lungo termine / libertà"):
        g = per_nome[nome]
        rend = profili[g["profilo"]][0]
        target_nom = g["target"] * (1 + infl) ** g["anni"]
        fissi[nome], _ = _pmt_anno_per_anno(target_nom, g["gia"] or 0, rend, rend, g["anni"], 7)
        for rel, testo in (("references/glide-path.md", gp), ("references/matematica-accumulo.md", mat)):
            assert _euro_it(fissi[nome]) in testo, \
                f"{rel}: manca il versamento a quota fissa di {nome} ({_euro_it(fissi[nome])})"
    g = per_nome["Lungo termine / libertà"]
    rend, fisso = profili[g["profilo"]][0], fissi["Lungo termine / libertà"]
    target_nom = g["target"] * (1 + infl) ** g["anni"]
    assert _euro_it(fisso) in skill, f"SKILL.md: manca il versamento a quota fissa a 20 anni ({_euro_it(fisso)})"
    aumento = f"(+{round((g['versamento'] / fisso - 1) * 100)}%)"
    assert aumento in gp, f"glide-path.md: il glide path alza il versamento a 20 anni di {aumento}"
    rend_l = min(profili.values(), key=lambda p: p[2])[0]
    cap = 0.0  # capitale finale col versamento a quota fissa, seguendo il glide path
    for r in rend_l + (rend - rend_l) * _modulo_obiettivi("motore_bootstrap.py").frazioni_glide(g["anni"], 7):
        cap = cap * (1 + r) + fisso * r / ((1 + r) ** (1 / 12) - 1)
    quota = f"circa il {round(cap / target_nom * 100)}% del target"
    assert quota in gp, f"glide-path.md: a quota fissa il capitale si ferma a «{quota}»"
    pv_fisso = g["target"] * ((1 + infl) / (1 + rend)) ** g["anni"]
    for rel, testo in (("references/allocazione-capitale.md", alloc), ("SKILL.md", skill)):
        for cifra in (_euro_it(pv_fisso), richiesto):
            assert cifra in testo, f"{rel}: manca {cifra} (present value a rendimento pieno e col glide path)"
    aumento = f"(+{round((righe[g['nome']]['richiesto'] / pv_fisso - 1) * 100)}%)"
    assert aumento in alloc, f"allocazione-capitale.md: il glide path alza il capitale richiesto di {aumento}"
    # tabella dei profili di monte-carlo.md = Parametri (sei profili)
    righe = re.findall(r"^\| ([A-Z][a-z ]+) \| ([\d,]+)% \| ([\d,]+)% \|", mc, re.M)
    doc = {n: (float(r.replace(",", ".")) / 100, float(v.replace(",", ".")) / 100) for n, r, v in righe}
    assert set(doc) == set(profili), f"monte-carlo.md elenca {sorted(doc)}, il foglio {sorted(profili)}"
    for n, (r, v, _) in profili.items():
        assert abs(doc[n][0] - r) < 1e-9 and abs(doc[n][1] - v) < 1e-9, f"monte-carlo.md, {n}: {doc[n]} ≠ {(r, v)}"
    # Monte Carlo sui default
    rc, out = run_script(asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"))
    assert rc == 0, out[-400:]
    sez = _sezioni_obiettivi(out)
    casa = sez["Anticipo casa"][2]
    pmt = re.search(r"Versamento deterministico:\s*(€[\d.]+)/mese", casa).group(1)
    p = re.search(r"questo versamento: (\d+)%", casa).group(1)
    pmt85 = re.search(r"confidenza:\s*(€[\d.]+)/mese", casa).group(1)
    frase = f"con {pmt}/mese hai il {p}% di arrivarci; per l'85% te ne servono {pmt85}"
    assert frase in mc, f"monte-carlo.md deve citare l'output sui default: «{frase}»"
    prob = _prob_obiettivi(out)
    assert f"solo il ~{prob['Lungo termine / libertà']}% di probabilità" in mc, "monte-carlo.md: probabilità a 20 anni"
    assert f"vicino al {prob['Fondo di emergenza']}%" in mc, "monte-carlo.md: probabilità del fondo di emergenza"
    # asset location sui default
    rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"))
    assert rc == 0, out[-400:]
    vant = re.search(r"VANTAGGIO FONDO PENSIONE: (€[\d.]+)\s+\(\+(\d+)% vs dossier\)", out)
    pir = re.search(r"(VANTAGGIO|SVANTAGGIO) PIR: (-?€[\d.]+)", out)
    par = re.search(r"TER di pareggio del PIR: ([\d,]+)%", out)
    for cifra in (vant.group(1), f"+{vant.group(2)}% vs dossier", pir.group(2).replace("-", "−"),
                  par.group(1).replace(".", ",") + "%"):
        assert cifra in skill, f"SKILL.md non cita {cifra} dell'ottimizzatore sui default"
    al = _modulo_obiettivi("asset-location-optimizer.py")
    deduzione = _euro_it(al.CONTRIBUTO_ANNUO_FP * al.ALIQUOTA_IRPEF_MARGINALE * al.ANNI_A_PENSIONE)
    reinvestita = re.search(r"Driver: la deduzione IRPEF \((€[\d.]+)\)", out).group(1)
    for cifra in (deduzione, reinvestita):
        assert cifra in skill, f"SKILL.md non cita {cifra} (risparmio IRPEF e suo reinvestimento)"
    # decumulo sui default
    rc, out = run_script(asset("it-pianificazione-obiettivi", "decumulo-obiettivi.py"))
    assert rc == 0, out[-400:]
    sens = dict(re.findall(r"^\s+€\s*[\d.]+\s+([\d,]+)%\s+([\d,]+)%$", out, re.M))
    for tasso in ("3,0", "4,0", "5,0", "6,0"):
        assert f"{sens[tasso]}% al {tasso[0]}%" in dec, \
            f"decumulo.md: manca «{sens[tasso]}% al {tasso[0]}%» (output sui default)"
    anno = re.search(r"peggiori rendimenti PRIMA:\s+ESAURITO all'anno (\d+)", out).group(1)
    assert f"all'anno {anno}" in dec, f"decumulo.md: la sequenza peggiore esaurisce all'anno {anno}"
    iniziale = _da_it(re.search(r"capitale €([\d.]+)", out).group(1))
    finale = _da_it(re.search(r"migliori rendimenti PRIMA:\s+capitale finale €([\d.]+)", out).group(1))
    assert 1.75 <= finale / iniziale <= 2.25 and "circa il doppio" in dec, \
        f"decumulo.md: «circa il doppio» con i migliori prima, l'output dà {finale / iniziale:.2f} volte"
    # rendimento reale storico dell'azionario USA (dalla serie, deflazionata con la CPI)
    motore = _modulo_obiettivi("motore_bootstrap.py")
    az, _ = motore.carica_storico("rendimenti-storici.csv")
    cpi = motore.carica_inflazione("rendimenti-storici.csv")
    import numpy as np
    reale = (np.prod((1 + az) / (1 + cpi)) ** (1 / len(az)) - 1) * 100
    for rel, testo in (("mercati-e-correlazione.md", mer), ("monte-carlo.md", mc)):
        assert f"~{_pct_it(reale)}%" in testo, f"{rel}: l'azionario USA ha reso ~{_pct_it(reale)}% reale annuo"
    costante = (np.prod((1 + az) / 1.02) ** (1 / len(az)) - 1) * 100
    frase = f"inflazione costante del 2% l'azionario USA renderebbe ~{_pct_it(costante)}% reale invece di ~{_pct_it(reale)}%"
    assert frase in mer, f"mercati-e-correlazione.md: «{frase}»"
    i = 1974 - 1928
    meno = lambda x: x.replace("-", "−")
    frase = (f"1974: {meno(_pct_it(az[i] * 100))}% nominale con inflazione al {_pct_it(cpi[i] * 100)}%, "
             f"{meno(str(round(((1 + az[i]) / (1 + cpi[i]) - 1) * 100)))}% reale")
    assert frase in mer, f"mercati-e-correlazione.md: «{frase}» (dalla serie)"
    # numero di formule del pianificatore
    wb = load_workbook(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"))
    n = sum(1 for ws in wb.worksheets for riga in ws.iter_rows() for c in riga
            if isinstance(c.value, str) and c.value.startswith("="))
    citati = re.findall(r"(\d+) formule", skill)
    assert citati and all(int(c) == n for c in citati), f"SKILL.md cita {citati} formule, il foglio ne ha {n}"


@test("obiettivi: nessun rimando superato nelle reference (decumulo, correlazione, glide path, --json)")
def t_rimandi_superati():
    # F043: rimandi a «roadmap» per cose già fatte e limiti non più veri.
    # Revisione T8: l'allocatore non usa pmt_glide ma crescita_glide; il flag Tipo cambia anche la
    # vista per obiettivo; la finestra si legge da Parametri!B7; i profili non vanno confrontati
    # (netti) con la media storica (lorda) come «ipotesi prudenti»; SKILL.md descriveva l'allocatore
    # a rendimento pieno.
    vietati = {
        "references/monte-carlo.md": ("roadmap di `it-rebalance`", "roadmap di it-rebalance",
                                      "Nessuna correlazione tra obiettivi", "o glide path**",
                                      "7 anni come in `glidepath-obiettivi.py`", "ipotesi prudenti dei profili"),
        "references/glide-path.md": ("roadmap di it-rebalance", "sovrastima leggermente",
                                     "e l'allocatore (per il capitale richiesto oggi)",
                                     "La vista **per obiettivo** non dipende dal flag"),
        "references/matematica-accumulo.md": ("glide path e allocatore usano la stessa",),
        "SKILL.md": ("correlazione sistemica tra obiettivi nel Monte Carlo", "alimenta il tracker e il glide path",
                     "il capitale che al rendimento del profilo cresce fino al target",
                     "finestra di de-risking di 7 anni"),
        "assets/montecarlo-obiettivi.py": ("Parametri!A10:C14",),
    }
    for rel, frasi in vietati.items():
        testo = _testo_obiettivi(rel)
        for frase in frasi:
            assert frase not in testo, f"{rel}: «{frase}»"
    gp = _testo_obiettivi("references/glide-path.md")
    assert re.search(r"circa (il )?10%", gp), "glide-path.md: l'ordine di grandezza del de-risking ignorato (~10%)"
    # Step 4 di SKILL.md: lo pseudocodice era solo a quota fissa (chi lo segue in chat sottostima il
    # versamento dei terminanti); il report deve dichiarare le convenzioni.
    skill = _testo_obiettivi("SKILL.md")
    passo4 = skill.split("### Step 4")[1].split("### Step 5")[0]
    for formula in (r"m\s*=\s*min\(finestra, n\) − 1", r"r2\s*=\s*\(r \+ r_atterraggio\) / 2",
                    r"Quota fissa[^\n]*permanenti"):
        assert re.search(formula, passo4), f"SKILL.md, Step 4: manca «{formula}» (versamento in due fasi)"
    sezione3 = skill.split("### 3. Piano di accumulo")[1].split("### 4.")[0]
    assert "glide path" in sezione3 and "netto" in sezione3, "SKILL.md, report: dichiarare le convenzioni"


@test("serie storica: nominale in USD dichiarata, il decumulo deflaziona anno per anno con la CPI USA")
def t_serie_storica():
    # Critica dell'audit: la serie è nominale in dollari ma il motore la chiamava «reale», e il
    # decumulo la deflazionava con un 2% costante (cancellando la stagflazione degli anni '70).
    csv_path = asset("it-pianificazione-obiettivi", "rendimenti-storici.csv")
    righe = open(csv_path, encoding="utf-8").read().splitlines()
    commenti = " ".join(r for r in righe if r.startswith("#")).lower()
    assert "nominali" in commenti and "dollari" in commenti, "intestazione: dichiarare rendimenti nominali in dollari"
    assert "anno,azionario,obbligazionario,inflazione" in righe, "manca la colonna inflazione"
    dati = {int(r.split(",")[0]): [float(x) for x in r.split(",")[1:]] for r in righe
            if r and r[0].isdigit()}
    assert sorted(dati) == list(range(1928, 2026)) and all(len(v) == 3 for v in dati.values())
    # CPI-U dicembre su dicembre pubblicata dal BLS (tabella storica; release CPI dicembre 2025)
    for anno, bls in ((1946, 18.1), (1974, 12.3), (1979, 13.3), (1980, 12.5), (2008, 0.1), (2022, 6.5), (2025, 2.7)):
        assert abs(dati[anno][2] - bls) <= 0.05 + 1e-9, f"inflazione {anno}: {dati[anno][2]} vs BLS {bls}"
    motore = open(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"), encoding="utf-8").read()
    assert "serie annuali reali" not in motore, "motore_bootstrap: la serie non è reale"
    mod = _modulo_obiettivi("decumulo-obiettivi.py")
    mod.PESO_AZIONARIO, mod.INFLAZIONE = 1.0, None
    reali = mod.carica_rendimenti_reali(0.0)
    atteso = (1 + dati[1974][0] / 100) / (1 + dati[1974][2] / 100) - 1
    assert abs(reali[1974 - 1928] - atteso) < 1e-12, f"1974 reale {reali[1974 - 1928]:.4f}, atteso {atteso:.4f}"
    mod.INFLAZIONE = 0.02  # override esplicito: inflazione costante come prima
    assert abs(mod.carica_rendimenti_reali(0.0)[1974 - 1928] - ((1 + dati[1974][0] / 100) / 1.02 - 1)) < 1e-12


# ══════════════════════ motore bootstrap condiviso ══════════════════════

@test("sincronia: motore_bootstrap.py e rendimenti-storici.csv identici tra le due skill")
def t_sincronia():
    import hashlib
    def h(p):
        return hashlib.md5(open(p, "rb").read()).hexdigest()
    for nome in ("motore_bootstrap.py", "rendimenti-storici.csv"):
        a = h(asset("it-pianificazione", nome))
        b = h(asset("it-pianificazione-obiettivi", nome))
        assert a == b, f"{nome} DIVERGE tra le skill: riallineare le copie"


@test("motore bootstrap: blocchi circolari, valori dalla serie, riproducibile col seed")
def t_motore():
    import numpy as np
    m = carica_modulo(asset("it-pianificazione", "motore_bootstrap.py"))
    port = np.array([0.10, -0.05, 0.03, 0.20, -0.15, 0.07, 0.01])
    np.random.seed(7)
    idx = m.indici_bootstrap(len(port), n_sim=50, anni=12, blocco=5)
    assert idx.shape == (50, 12) and idx.min() >= 0 and idx.max() < len(port)
    # dentro un blocco gli indici sono consecutivi (circolari): idx[:,k+1] == (idx[:,k]+1) % n
    for k in range(4):  # il primo blocco copre le colonne 0..4
        assert (idx[:, k + 1] == (idx[:, k] + 1) % len(port)).all(), "blocco non consecutivo"
    np.random.seed(7)
    idx2 = m.indici_bootstrap(len(port), 50, 12, 5)
    assert (idx == idx2).all(), "stesso seed → indici diversi (non riproducibile)"
    np.random.seed(7)
    rend = m.blocchi_bootstrap(port, 50, 12, 5)
    assert (rend == port[idx]).all(), "blocchi_bootstrap incoerente con indici_bootstrap"
    assert set(np.unique(rend)) <= set(port), "il bootstrap ha inventato valori"


# ══════════════════════ it-revisione (generatore IPS) ══════════════════════

@test("genera-ips: documento completo (sezioni, tabelle, nota di rischio calibrata)")
def t_genera_ips():
    try:
        from docx import Document
    except ImportError:
        raise AssertionError("python-docx non installato: pip install python-docx")
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "ips.docx")
    rc, log = run_script(asset("it-revisione", "genera-ips.py"), out)
    assert rc == 0, log[-400:]
    doc = Document(out)
    testo = "\n".join(p.text for p in doc.paragraphs)
    shutil.rmtree(tmp, ignore_errors=True)
    assert len(doc.tables) >= 3, f"solo {len(doc.tables)} tabelle"
    for chiave in ("INVESTMENT POLICY STATEMENT", "Obiettivi", "Glide path",
                   "ribilanciamento", "Appendice A", "Onestà sul rischio"):
        assert chiave in testo, f"sezione mancante: {chiave}"
    # la nota di rischio è CALCOLATA dalla quota azionaria (57% nell'esempio → ~28%)
    m = re.search(r"perdere circa il (\d+)%", testo)
    assert m and abs(int(m.group(1)) - 28) <= 1, "nota di rischio non calibrata sull'allocazione"
    # T14: titolo e lingua del documento (prima: titolo vuoto e controllo ortografico in inglese)
    from docx.oxml.ns import qn
    assert doc.core_properties.title.startswith("Investment Policy Statement — "), doc.core_properties.title
    assert doc.core_properties.language == "it-IT", doc.core_properties.language
    lang = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr")).find(qn("w:lang"))
    assert lang is not None and lang.get(qn("w:val")) == "it-IT", "docDefaults senza w:lang it-IT"


@test("genera-ips: quota azionaria sommata su tutte le classi, mese in italiano in copertina")
def t_ips_quota():
    # REGRESSIONE F060: contava solo la prima classe che inizia per "azion" e scriveva il mese in inglese.
    from docx import Document
    mod = carica_modulo(asset("it-revisione", "genera-ips.py"))
    mesi = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
            "agosto", "settembre", "ottobre", "novembre", "dicembre")
    tmp = tempfile.mkdtemp()
    try:
        for allocazione, attesa in (
                ([("Azionario sviluppati", 45_000, 45.0), ("Azionario emergenti", 11_700, 11.7),
                  ("Obbligazionario", 31_300, 31.3), ("Liquidità", 12_000, 12.0)], 57),
                ([("ETF azionario globale", 60_000, 60.0), ("Obbligazioni", 40_000, 40.0)], 60)):
            out = os.path.join(tmp, "ips.docx")
            # i dati dell'esempio con l'allocazione del caso (genera() con un dict usa solo quel dict)
            mod.genera(dict(mod.DATI, allocazione=allocazione, capitale=100_000,
                            obiettivi=[o[:4] + (100_000 * o[4] / mod.DATI["capitale"],) + o[5:]
                                       for o in mod.DATI["obiettivi"]]), out)
            testo = "\n".join(p.text for p in Document(out).paragraphs)
            m = re.search(r"allocazione al (\d+)% azionario", testo)
            assert m and int(m.group(1)) == attesa, f"quota azionaria {m.group(1) if m else '—'}%, attesa {attesa}%"
        assert any(f"{mese.capitalize()} " in testo for mese in mesi), "mese della copertina non in italiano"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ══════════════════════ it-tax-optimization (T1-T3) ══════════════════════

TAX = os.path.join(SKILLS, "it-tax-optimization")


def _testi_regole():
    """{percorso relativo: testo} di skill, comandi, README e descrizione del plugin.json,
    con il grassetto Markdown tolto. CHANGELOG.md racconta le versioni passate e resta
    fuori: gli errata li aggiunge chi rilascia, non questi controlli."""
    testi = {}
    for base in (SKILLS, os.path.join(ROOT, "commands")):
        for cartella, _, files in os.walk(base):
            for f in files:
                if f.endswith((".md", ".py")):
                    p = os.path.join(cartella, f)
                    testi[os.path.relpath(p, ROOT).replace(os.sep, "/")] = open(p, encoding="utf-8").read()
    testi["README.md"] = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    plugin = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    testi[".claude-plugin/plugin.json"] = plugin["description"]
    return {k: v.replace("*", "") for k, v in testi.items()}


def _blocchi(testo):
    """Paragrafi, voci di elenco e righe di tabella."""
    return [b for b in re.split(r"\n\s*\n|\n(?=\s*[-*|] )|\n(?=\|)", testo) if b.strip()]


def _frasi(testo):
    """Spezza in frasi (punto/punto e virgola seguiti da maiuscola), righe e celle di tabella.
    Le abbreviazioni come «art. 67» o «c. 1-bis» restano unite perché segue una cifra."""
    return [f for f in re.split(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ý«(`\[])|\n|\|", testo) if f.strip()]


_LIFO = re.compile(r"\bL\.?I\.?F\.?O\b\.?", re.I)
_REGIME = re.compile(r"amministrat|dichiarativ", re.I)
_CONFINE = re.compile(r"[,;:]|\bmentre\b|\binvece\b", re.I)
# LIFO legato subito al dichiarativo: «LIFO in dichiarativo», «LIFO (dichiarativo)», «LIFO solo in
# dichiarativo», «il LIFO vale solo in dichiarativo»; oppure «in dichiarativo è il LIFO».
_LIFO_DICH_DOPO = re.compile(r"\s*\)?\s*\(?\s*(?:vale\s+)?(?:solo\s+)?(?:in|nel|per\s+il)?\s*(?:regime\s+)?dichiarativ", re.I)
_LIFO_DICH_PRIMA = re.compile(r"dichiarativ\w*[^.;:,()]{0,25}$", re.I)
_ELENCO_USA = re.compile(r"HIFO\s*/\s*L\.?I\.?F\.?O|L\.?I\.?F\.?O\.?\s*/\s*Spec", re.I)


def _lifo_errato(frase):
    """True se la frase riferisce il LIFO all'amministrato, o lo nomina senza alcun regime fuori
    dall'elenco dei metodi USA (HIFO/LIFO/SpecID). Ogni occorrenza (anche «Lifo», «L.I.F.O.») si
    lega al regime della propria clausola (confini: , ; : «mentre» «invece»); se la clausola non
    ne nomina, al regime nominato più vicino prima di lei nella frase, o al primo dopo."""
    for m in _LIFO.finditer(frase):
        if _LIFO_DICH_DOPO.match(frase, m.end()) or _LIFO_DICH_PRIMA.search(frase, 0, m.start()):
            continue
        inizio = max([0] + [c.end() for c in _CONFINE.finditer(frase, 0, m.start())])
        dopo = _CONFINE.search(frase, m.end())
        clausola = frase[inizio:dopo.start() if dopo else len(frase)]
        if re.search(r"amministrat", clausola, re.I):
            return True
        if re.search(r"dichiarativ", clausola, re.I):
            continue
        prima = list(_REGIME.finditer(frase, 0, m.start()))
        regime = prima[-1] if prima else _REGIME.search(frase, m.end())
        if regime is None:
            if not _ELENCO_USA.search(frase[max(0, m.start() - 8):m.end() + 8]):
                return True
        elif regime.group(0).lower().startswith("amministrat"):
            return True
    return False


@test("T1: nessun LIFO riferito al regime amministrato (costo medio ponderato, art. 6 c. 4 D.Lgs. 461/97)")
def t_t1_lifo_amministrato():
    # REGRESSIONE F012: in amministrato la base è il costo medio ponderato; il LIFO
    # (art. 67 c. 1-bis TUIR) individua i titoli ceduti solo in dichiarativo. Ogni LIFO deve
    # quindi essere legato al dichiarativo (o all'elenco dei metodi USA), non all'amministrato.
    for frase in ("- ❌ Assumere HIFO o Specific ID per la scelta del lotto: in amministrato è sempre LIFO.",
                  "In regime amministrato la plus si calcola con il LIFO, mentre in dichiarativo si usa il costo medio ponderato.",
                  "- ❌ Ignorare il LIFO: la scelta del lotto NON è libera come negli USA, e influenza la plus realizzata.",
                  "LIFO obbligatorio in regime amministrato",
                  "In regime amministrato il metodo di valorizzazione è Lifo per default.",
                  "In amministrato i lotti si scaricano con il L.I.F.O."):
        assert _lifo_errato(frase), f"il controllo non riconosce: «{frase}»"
    for frase in ("Costo medio ponderato in amministrato, LIFO in dichiarativo: il lotto non si sceglie",
                  "costo medio ponderato (LIFO solo in dichiarativo)",
                  "la base è il costo medio ponderato (il LIFO vale solo in dichiarativo).",
                  "Cambiano il metodo del costo, che in dichiarativo è il LIFO e non il costo medio ponderato dell'amministrato",
                  "Scelta investitore (HIFO/LIFO/SpecID)"):
        assert not _lifo_errato(frase), f"falso positivo: «{frase}»"
    errori = []
    for rel, testo in _testi_regole().items():
        for frase in _frasi(testo):
            if _lifo_errato(frase):
                errori.append(f"{rel}: «{frase.strip()[:110]}»")
    assert not errori, "LIFO riferito all'amministrato o senza regime:\n  " + "\n  ".join(errori[:12])
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    assert re.search(r"costo medio ponderato[^\n]*art\. 6 c\. 4", skill), "SKILL.md: manca la regola del costo medio (art. 6 c. 4)"
    dich = open(os.path.join(TAX, "references", "regime-dichiarativo.md"), encoding="utf-8").read()
    assert re.search(r"LIFO[^\n]*art\. 67 c\. 1-bis", dich), "regime-dichiarativo.md: manca il LIFO con l'art. 67 c. 1-bis"
    assert "identiche all'amministrato" not in dich, "regime-dichiarativo.md: regole «identiche» all'amministrato, ma il metodo del costo cambia"
    # Cripto in dichiarativo: la legge non richiama la lettera c-sexies, ma la Circ. 30/E/2023
    # (par. 3.2.1) prescrive il LIFO: non è una prassi «per analogia» da concordare.
    metodo = open(os.path.join(TAX, "references", "criptovalute.md"), encoding="utf-8").read().split("Metodo di valorizzazione")[1].split("\n")[0]
    assert re.search(r"LIFO[^\n]*Circ\. 30/E/2023, par\. 3\.2\.1", metodo), "criptovalute.md: manca il LIFO della Circ. 30/E/2023 par. 3.2.1"
    assert "analogia" not in metodo and "da concordare" not in metodo, "criptovalute.md: il LIFO cripto presentato come scelta da concordare"


_NA = r"(?:non[ -]armonizzat|non[ -]UCITS|US-listed)"
_NA_COMPENSABILE = (
    re.compile(_NA + r"[^→\n|]*→\s*`?reddito[ _]divers", re.I),          # «ETF non armonizzato → `reddito_diverso`»
    re.compile(r"reddit[oi][ _]divers[oi]`?\s*\([^)\n]*" + _NA, re.I),  # «`reddito_diverso` (azioni, ETF non armonizzati)»
    re.compile(_NA + r"[^\n]{0,40}?(?<!non )(?<!mai )compensabil", re.I),  # «ETF non armonizzati (compensabili)»
    re.compile(_NA + r"[^\n→]*→\s*SÌ"),                                   # «plus su ... ETF non armonizzati → SÌ, consumato»
)


@test("T1: nessun ETF o fondo non armonizzato tra gli strumenti compensabili con lo zainetto")
def t_t1_non_armonizzati():
    # REGRESSIONE F003: la plus di un OICR non armonizzato è reddito di capitale (art. 44
    # c. 1 lett. g TUIR; art. 10-ter L. 77/1983), mai compensabile; solo la minus è reddito diverso.
    # Su tutti i testi, riga per riga (gli anti-pattern «❌» descrivono l'errore e si saltano).
    errori = []
    for rel, testo in _testi_regole().items():
        for riga in testo.splitlines():
            if "❌" not in riga and any(p.search(riga) for p in _NA_COMPENSABILE):
                errori.append(f"{rel}: «{riga.strip()[:110]}»")
    assert not errori, "non armonizzati tra i compensabili:\n  " + "\n  ".join(errori[:12])
    joint = open(os.path.join(SKILLS, "it-pianificazione", "references", "integrazione-fiscale-joint.md"),
                 encoding="utf-8").read()
    mappa = joint.split("```")[1].splitlines()
    col = next(r for r in mappa if "Imposta sostitutiva" in r).index("Imposta sostitutiva")
    for r in mappa:
        assert not re.search(_NA, r[col:], re.I), f"integrazione-fiscale-joint: non armonizzati nella colonna della sostitutiva: {r.strip()}"
    assert re.search(r"regime dichiarativo[^\n]*non armonizzat[^\n]*quadro RL|regime dichiarativo[^\n]*quadro RL[^\n]*non armonizzat", joint.replace("*", "")), \
        "integrazione-fiscale-joint: in dichiarativo manca l'eccezione IRPEF dei non armonizzati"
    etf = open(os.path.join(TAX, "references", "etf-trap-redditi-capitale.md"), encoding="utf-8").read()
    amici = etf.split('## Strumenti "amici"')[1].split('## Strumenti "nemici"')[0]
    assert "armonizzat" not in amici, "etf-trap: un OICR non armonizzato nella tabella «amici»"
    assert re.search(r'## Strumenti "nemici".*non armonizzat', etf, re.S), "etf-trap: non armonizzati assenti dai «nemici»"
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    riga = next(r for r in skill.splitlines() if r.startswith("| **Reddito diverso** (art. 67"))
    assert "armonizzat" not in riga, f"SKILL.md: riga reddito diverso: {riga[:120]}"
    assert "reddito_capitale_irpef" in skill, "SKILL.md: manca la categoria reddito_capitale_irpef per gli OICR extra UE/SEE"
    assert re.search(r"non armonizzat[^\n]*→\s*`reddito_capitale`[^\n]*`reddito_capitale_irpef`", skill), \
        "SKILL.md: la deduzione della categoria non manda i non armonizzati a reddito_capitale/_irpef"
    reb = open(os.path.join(SKILLS, "it-rebalance", "SKILL.md"), encoding="utf-8").read()
    assert re.search(r"`categoria_fiscale`[^\n]*`reddito_capitale`\s*\([^)\n]*non armonizzat", reb), \
        "it-rebalance: la riga categoria_fiscale non mette i non armonizzati sotto reddito_capitale"
    trovate = 0
    for r in reb.splitlines():
        if "reddito diverso" in r and "**può**" in r:
            trovate += 1
            assert "armonizzat" not in r, f"it-rebalance: {r[:120]}"
    assert trovate >= 1, "it-rebalance: manca la riga su cosa il reddito diverso può compensare"
    mb = open(os.path.join(SKILLS, "it-rebalance", "references", "ribilanciamento-multibroker.md"), encoding="utf-8").read()
    m = re.search(r"compensa solo i \*\*redditi diversi\*\* \(([^)]*)\)", mb)
    assert m and "armonizzat" not in m.group(1), "ribilanciamento-multibroker.md: elenco dei redditi diversi"


@test("T1: alla chiusura del rapporto le minus si certificano (art. 6 c. 5 D.Lgs. 461/97), non «si perdono»")
def t_t1_chiusura_rapporto():
    # REGRESSIONE F011: chiudendo il rapporto (o revocando l'opzione) l'intermediario certifica
    # le minus residue, utilizzabili su un altro rapporto con gli stessi intestatari o in
    # dichiarazione entro la scadenza originaria. Il grassetto è tolto prima del confronto.
    for rel, testo in _testi_regole().items():
        assert not re.search(r"si\s+perde\s+definitivamente", testo), f"{rel}: «si perde definitivamente»"
        assert "unico modo per consolidare" not in testo, f"{rel}: il dichiarativo presentato come unica via"
    for rel in ("references/multi-intermediario.md", "SKILL.md"):
        testo = open(os.path.join(TAX, rel), encoding="utf-8").read()
        assert "certificazione" in testo and "art. 6 c. 5" in testo, f"{rel}: manca la certificazione ex art. 6 c. 5"
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    assert "Pattern E" in skill, "SKILL.md: manca il Pattern E (consolidamento via certificazione)"
    multi = open(os.path.join(TAX, "references", "multi-intermediario.md"), encoding="utf-8").read()
    pratico = multi.split("## Caso pratico")[1].split("\n---\n")[0]   # senza il marcatore in fondo
    assert "Verificato" not in pratico, "caso pratico: il taglio include il marcatore"
    for lettera, chiave in (("a", "consumo in loco"), ("b", "certificazione"), ("c", "dichiarativo")):
        assert re.search(rf"^\*\*Scenario \({lettera}\)[^\n]*{chiave}", pratico, re.M), \
            f"caso pratico: manca l'intestazione dello scenario ({lettera}) «{chiave}»"
        assert re.search(rf"^\| \({lettera}\) ", pratico, re.M), f"caso pratico: manca la riga ({lettera}) della tabella riassuntiva"
    # I totali seguono le regole dei Pattern A, D ed E applicate alla tabella dei rapporti: il
    # dichiarativo vale dall'anno dopo e non salva le minus che scadono il 31/12/N.
    rapporti = re.findall(r"^\| (\w[\w ]*?) \| ([\d.]+) \| (31/12/N(?:\+\d)?|—) \| ([\d.]+) \|$", pratico, re.M)
    assert len(rapporti) == 3, f"caso pratico: tabella dei rapporti illeggibile ({rapporti})"
    num = lambda s: int(s.replace(".", ""))
    in_loco = sum(min(num(z), num(p)) for _, z, _, p in rapporti)
    residuo = {b: num(z) - min(num(z), num(p)) for b, z, _, p in rapporti}
    capienza = sum(num(p) - min(num(z), num(p)) for _, z, _, p in rapporti)
    scade_ora = [b for b, _, s, _ in rapporti if s == "31/12/N" and residuo[b] > 0]
    assert scade_ora, "caso pratico: nessun rapporto con minus in scadenza il 31/12/N"
    eur = lambda x: "€" + f"{round(x * 0.26):,}".replace(",", ".")
    certificate = min(sum(residuo[b] for b in scade_ora), capienza)
    tutte = min(sum(residuo.values()), capienza)
    dichiarativo = min(sum(r for b, r in residuo.items() if b not in scade_ora), capienza)
    for lettera, attesi in (("a", [in_loco]), ("b", [in_loco + certificate, in_loco + tutte]),
                            ("c", [in_loco + dichiarativo])):
        riga = re.search(rf"^\| \({lettera}\) [^\n]*", pratico, re.M).group(0)
        for x in attesi:
            assert eur(x) in riga, f"caso pratico, riga ({lettera}): atteso {eur(x)} — {riga}"
    # Pattern D senza le minus in scadenza nell'anno; Pattern E con la capienza della destinazione
    # divisa tra le origini (le stesse plus non si contano due volte).
    pattern_d = skill.split("**Pattern D")[1].split("**Pattern E")[0]
    assert re.search(r"anno_scadenza\s*>\s*anno_corrente", pattern_d), "Pattern D: lo zainetto consolidato conta anche le minus che scadono nell'anno"
    assert "Pattern E" in pattern_d.split("```")[1], "Pattern D: la proposta non passa dal confronto con il Pattern E"
    pattern_e = skill.split("**Pattern E")[1].split("### Step 4")[0]
    assert re.search(r"capienza\s*[−-]=\s*recuperabile", pattern_e), "Pattern E: la capienza della destinazione non si riduce tra un'origine e l'altra"


@test("T1: scarto di emissione e coefficiente 48,08% con fonte corretta, marcatori delle reference")
def t_t1_scarto_marcatori():
    # REGRESSIONE F052/F035/F042: BOT e zero coupon tenuti a scadenza non consumano zainetto;
    # il 48,08% viene dall'art. 3 c. 5 DL 66/2014, non dall'art. 68 c. 6 TUIR.
    aliq = open(os.path.join(TAX, "references", "aliquote-12-5-26.md"), encoding="utf-8").read()
    assert "art. 68 c. 6 TUIR, art. 7 DLgs 461/97" not in aliq, "aliquote: fonte del coefficiente superata"
    assert "art. 3 c. 5 DL 66/2014" in aliq, "aliquote: manca la fonte del 48,08%"
    assert re.search(r"### Esempio D[^\n]*(BOT|zero coupon)", aliq), "aliquote: manca l'esempio BOT/zero coupon"
    assert "prezzo di emissione" in aliq and "scarto di emissione" in aliq, "aliquote: esempio senza prezzo di emissione"
    for rel in ("it-tax-optimization/references/etf-trap-redditi-capitale.md",
                "it-tax-optimization/references/multi-intermediario.md",
                "it-tax-optimization/references/aliquote-12-5-26.md",
                "it-pianificazione-obiettivi/references/asset-location.md"):
        testo = open(os.path.join(SKILLS, rel), encoding="utf-8").read()
        assert "Verificato: 2026-10" in testo, f"{rel}: manca il marcatore della verifica di ottobre 2026"
    al = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "references", "asset-location.md"), encoding="utf-8").read()
    assert "rischio demografico" in al, "asset-location: polizze esenti IRPEF solo per il rischio demografico"


@test("T1: le citazioni del D.Lgs. 461/97 e dell'art. 10-ter L. 77/1983 portano il riferimento dal 2027")
def t_t1_doppie_citazioni():
    # Regola della roadmap «Citazioni dal 2027»: l'art. 6 D.Lgs. 461/97 confluisce nell'art. 306
    # del TU D.Lgs. 117/2026 (c. 2 → c. 3, c. 4 → c. 5, c. 5 → c. 6, c. 7 → c. 8), l'art. 5 nel 304,
    # l'art. 10-ter L. 77/1983 nell'art. 59 dell'All. 1 al D.Lgs. 33/2025. Nei file del tema T1
    # ogni riga che cita la norma vecchia nomina anche quella nuova.
    file_t1 = ["README.md",
               "skills/it-pianificazione/references/integrazione-fiscale-joint.md",
               "skills/it-rebalance/SKILL.md",
               "skills/it-rebalance/assets/ribilanciamento-multibroker.py",
               "skills/it-rebalance/references/ribilanciamento-multibroker.md",
               "skills/it-rebalance/references/sequenza-liquidazione.md",
               "skills/it-tax-optimization/SKILL.md"] + [
               f"skills/it-tax-optimization/references/{f}" for f in
               ("aliquote-12-5-26.md", "criptovalute.md", "etf-trap-redditi-capitale.md",
                "multi-intermediario.md", "regime-dichiarativo.md")]
    testi = _testi_regole()
    errori = []
    for rel in file_t1:
        for riga in testi[rel].splitlines():
            if re.search(r"D\.\s?Lgs\.\s?461|10-ter", riga) and not re.search(r"30[4-7]|TU 2027|117/2026|33/2025", riga):
                errori.append(f"{rel}: «{riga.strip()[:110]}»")
    assert not errori, "citazioni senza il riferimento dal 2027:\n  " + "\n  ".join(errori)


IMPORTATORE = os.path.join(TAX, "assets", "importa-estratto-broker.py")


def _importa(*args):
    """Lancia l'importatore con --json - e ritorna (rc, dati JSON o None, output grezzo)."""
    rc, out = run_script(IMPORTATORE, *args, "--json", "-")
    try:
        return rc, json.loads(out), out
    except ValueError:
        return rc, None, out


@test("T2 importatore: sugli esempi distribuiti nessuna plus «a imposta zero» (ETF = reddito di capitale)")
def t_t2_esempi():
    # REGRESSIONE F001: con il default «diverso» la plus di €1.650 su iShares Core MSCI World
    # risultava compensabile; la minus 2021 scaduta finiva nello zainetto.
    es = lambda f: os.path.join(TAX, "assets", f)
    rc, d, out = _importa(es("esempio-estratto.csv"), es("esempio-zainetto.csv"), "--anno", "2027")
    assert rc == 0 and d, out[-400:]
    a = d["analisi"]
    assert a["plus_latenti_compensabili"] == 0, a
    assert a["zainetto_totale"] == 800, a                 # solo la minus 2023, valida fino al 31/12/2027
    assert a["zainetto_scaduto"] == 1200, a               # la 2022 è scaduta il 31/12/2026
    assert a["plus_realizzabili_a_costo_zero"] == 0, a
    ishares = next(p for p in d["posizioni"] if p["isin"] == "IE00B4L5Y983")
    assert ishares["categoria_fiscale"] == "reddito_capitale" and ishares["plus_minus"] == 1650, ishares
    btp = next(p for p in d["posizioni"] if p["isin"] == "IT0005454241")
    assert btp["aliquota"] == 12.5, btp
    rc, d, out = _importa(es("esempio-estratto.csv"), es("esempio-zainetto.csv"), "--anno", "2026")
    assert rc == 0 and d["analisi"]["zainetto_totale"] == 2000 and d["analisi"]["zainetto_in_scadenza"] == 1200, out[-400:]
    assert all(z["stato"] != "scaduta" for z in d["zainetto"]), "l'esempio distribuito non deve contenere minus già scadute"


@test("T2 importatore: casi limite (costo zero, migliaia italiane, azione DE, ETF USA, minus scaduta, 12,5/26)")
def t_t2_casi_limite():
    # REGRESSIONE F034/F001/F003: costo zero mandava in crash, «1.000» diventava 1,0 e
    # «1.234.567» spariva, gli ETF USA risultavano compensabili, il 12,5% era sommato nominale.
    rc, d, out = _importa(os.path.join(FIXTURES, "estratto-casi-limite.csv"),
                          os.path.join(FIXTURES, "zainetto-casi-limite.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    pos = {p["isin"]: p for p in d["posizioni"]}
    sap = pos["DE0007164600"]
    assert sap["categoria_fiscale"] == "reddito_diverso", sap          # azione tedesca, non un ETF
    assert sap["costo"] == 120_000 and sap["valore"] == 150_000, sap   # «1.000» e «150.000,00»
    assert pos["IE00BK5BQT80"]["valore"] == 1_234_567, pos["IE00BK5BQT80"]
    assert pos["US9229083632"]["categoria_fiscale"] == "reddito_capitale_irpef", pos["US9229083632"]
    assert pos["JE00B1VS3770"]["categoria_fiscale"] == "reddito_diverso", "ETC: reddito diverso"
    assert pos["IT0004965148"]["categoria_fiscale"] == "da_classificare", "nessun indizio → da classificare"
    assert pos["IT0005611659"]["categoria_fiscale"] == "da_classificare", "BOT: la plus è scarto di emissione"
    assert pos["IT0005436693"]["aliquota"] == 12.5 and pos["IT0005436693"]["categoria_fiscale"] == "reddito_diverso"
    gratuite = pos["IT0005218380"]
    assert gratuite["costo"] == 0 and gratuite["pct"] is None and gratuite["plus_minus"] == 250, gratuite
    assert "XS0000000000" not in pos and any("Riga senza prezzi" in av for av in d["avvisi"]), d["avvisi"]
    a = d["analisi"]
    assert a["plus_latenti_compensabili"] == 30_650, a                 # SAP + BTP + gratuite + ETC
    assert a["plus_irpef"] == 1_000 and a["plus_da_classificare"] == 125, a
    assert a["zainetto_totale"] == 3_000 and a["zainetto_scaduto"] == 1_000, a
    k = 12.5 / 26
    zeq = 2_000 + 1_000 * k
    assert abs(a["zainetto_26_equivalente"] - zeq) < 0.01, a
    # minus 26% assorbe 2,08 € di plus al 12,5% per euro: si coprono prima i €100 di BTP
    assert abs(a["plus_realizzabili_a_costo_zero"] - (100 + zeq - 100 * k)) < 0.02, a
    assert abs(a["imposta_risparmiabile"] - 0.26 * zeq) < 0.02, a
    rc, testo = run_script(IMPORTATORE, os.path.join(FIXTURES, "estratto-casi-limite.csv"),
                           os.path.join(FIXTURES, "zainetto-casi-limite.csv"), "--anno", "2026")
    assert rc == 0 and "Traceback" not in testo, testo[-400:]
    for atteso in ("31/12/2026", "scaduta", "da classificare", "non costituisce consulenza"):
        assert atteso in testo, f"report senza «{atteso}»"


@test("T2 importatore: zainetto per broker, formato inglese, --json su file completo, errori leggibili")
def t_t2_broker_json_errori():
    # REGRESSIONE F034/F001: la compensazione non attraversa i broker; il JSON era troncato
    # a 1.200 caratteri; file mancanti davano un traceback.
    rc, d, out = _importa(os.path.join(FIXTURES, "estratto-multibroker.csv"),
                          os.path.join(FIXTURES, "zainetto-multibroker.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    a = d["analisi"]
    assert a["plus_latenti_compensabili"] == 1_700, a                 # «12.40» letto all'inglese
    assert a["plus_realizzabili_a_costo_zero"] == 800, a               # 300 su Directa + 500 su Fineco
    assert set(a["per_broker"]) == {"Directa", "Fineco"}, a
    tmp = tempfile.mkdtemp()
    try:
        dest = os.path.join(tmp, "estratto.json")
        rc, out = run_script(IMPORTATORE, os.path.join(TAX, "assets", "esempio-estratto.csv"),
                             "--broker", "Fineco", "--anno", "2026", "--json", dest)
        assert rc == 0, out[-400:]
        dati = json.load(open(dest, encoding="utf-8"))
        assert len(dati["posizioni"]) == 4 and all(p["broker"] == "Fineco" for p in dati["posizioni"]), dati
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rc, out = run_script(IMPORTATORE, os.path.join(FIXTURES, "non-esiste.csv"))
    assert rc == 1 and "Traceback" not in out and "non trovato" in out, out[-300:]
    rc, out = run_script(IMPORTATORE, os.path.join(FIXTURES, "estratto-multibroker.csv"),
                         os.path.join(TAX, "assets", "esempio-zainetto.csv"))
    assert rc == 1 and "Traceback" not in out and "broker" in out, out[-300:]


@test("T3: quadro RW senza soglia per i titoli, stato dei broker esteri con data di verifica")
def t_t3_rw_broker():
    # REGRESSIONE F006/F053/F036: la soglia di €15.000 vale solo per conti e depositi; Trade
    # Republic e Scalable non sono più broker «senza sostituto d'imposta» per tutti.
    # Revisione T3: il controllo lavora sul paragrafo (o sulla riga di tabella), non sulla frase,
    # e riconosce anche la frase originale di F053 («non ha un sostituto d'imposta italiano»).
    senza_sostituto = re.compile(r"(senza|nessun|non ha(nno)?( un| alcun)?|privi? di)\s+(un |alcun )?sostitut", re.I)
    for rel, testo in _testi_regole().items():
        for blocco in _blocchi(testo):
            frasi = [blocco] if blocco.lstrip().startswith("|") else _frasi(blocco)
            if re.search(r"\bRW\b|monitoraggio", blocco):
                for frase in frasi:
                    if "15.000" in frase:
                        assert re.search(r"\bconti\b|conti? corrent|deposit", frase), f"{rel}: «{frase.strip()[:120]}»"
            for frase in frasi:
                if senza_sostituto.search(frase):
                    assert not re.search(r"Trade Republic|Scalable", frase), f"{rel}: «{frase.strip()[:120]}»"
                for clausola in re.split(r"[();]", frase):     # la description è una frase sola
                    if re.search(r"broker ester|dichiarativ", clausola) and re.search(r"Trade Republic|Scalable", clausola):
                        assert re.search(r"amministrat|succursale|verific", clausola), f"{rel}: «{clausola.strip()[:120]}»"
                if re.search(r"cripto", frase) and re.search(r"Trade Republic", frase):
                    assert re.search(r"verific", frase), f"{rel}: cripto su Trade Republic date per certe: «{frase.strip()[:120]}»"
                assert not re.search(r"broker ester\w*[^.\n]{0,40}\bobbligatori|regime di chi usa (un |i )?broker ester|"
                                     r"dichiarativ\w*\**\s*\(broker ester", frase), \
                    f"{rel}: broker estero = dichiarativo: «{frase.strip()[:120]}»"
    dich = open(os.path.join(TAX, "references", "regime-dichiarativo.md"), encoding="utf-8").read()
    rw = next(b for b in _blocchi(dich) if b.startswith("**Quadro RW"))
    assert re.search(r"[Pp]er titoli, ETF, fondi e cripto[^.]*qualunque sia l'importo", rw), "quadro RW: obbligo senza soglia per i titoli"
    stato = dich.split("## Quali broker")[1].split("\n## ")[0] if "## Quali broker" in dich else ""
    regimi = {}
    for riga in stato.splitlines():
        celle = [c.strip() for c in riga.strip().strip("|").split("|")]
        if len(celle) >= 3:
            regimi[celle[0]] = celle[1]
    for broker, regime in (("Interactive Brokers", "Dichiarativo"), ("Degiro", "Dichiarativo"),
                           ("Trade Republic", "Amministrato"), ("Scalable Capital", "Amministrato")):
        assert regimi.get(broker, "").startswith(regime), f"regime-dichiarativo.md: {broker} → «{regimi.get(broker)}»"
    assert "ottobre 2026" in stato, "tabella dei broker senza data di verifica"
    assert "non entrano nello zainetto del nuovo rapporto in amministrato" in dich, "minus RT e passaggio all'amministrato"
    assert not re.search(r"revoca[^.\n]{0,40}\(Pattern E\)", dich), "la revoca dell'amministrato è il Pattern D, la chiusura il Pattern E"
    # un conto Interactive Brokers o Degiro nell'importatore: avviso che i numeri per broker non valgono
    tmp = tempfile.mkdtemp()
    try:
        estratto = os.path.join(tmp, "ibkr.csv")
        with open(estratto, "w", encoding="utf-8") as f:
            f.write("Broker;ISIN;Descrizione;Quantità;Prezzo medio di carico;Controvalore\n"
                    "Interactive Brokers;US0378331005;Apple Inc;10;100,00;1.700,00\n")
        rc, d, out = _importa(estratto)
        assert rc == 0 and any("dichiarativo" in av and "Interactive Brokers" in av for av in d["avvisi"]), out[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    riga_tr = next((r for r in stato.splitlines() if r.startswith("| Trade Republic")), "")
    frasi_cripto = [f for f in re.split(r"(?<=\.)\s+", riga_tr) if "cripto" in f]
    assert frasi_cripto and all("verific" in f for f in frasi_cripto), \
        f"cripto su Trade Republic: va verificato se rientrano nell'amministrato: {frasi_cripto}"
    imp = open(os.path.join(TAX, "references", "import-dati-broker.md"), encoding="utf-8").read()
    assert "Scalable" in imp and "Interactive Brokers" in imp and "Verificato: 2026-10" in imp, \
        "import-dati-broker.md: stato dei broker esteri o marcatore mancanti"
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    assert "soglie RW" not in skill, "SKILL.md: «soglie RW» verificate (non esistono soglie per i titoli)"


@test("T3: dichiarativo con cambio del giorno, conti in valuta, minus in RT e plus di ETF nel quadro RM")
def t_t3_dichiarativo():
    # REGRESSIONE F053: plus in euro al cambio del giorno (art. 9 c. 2 TUIR), soglia di
    # €51.645,69 per 7 giorni lavorativi sui conti in valuta, minus da indicare in RT nell'anno.
    dich = open(os.path.join(TAX, "references", "regime-dichiarativo.md"), encoding="utf-8").read()
    for atteso in ("art. 9 c. 2", "51.645,69", "sette giorni lavorativi", "60/E", "quadro RM",
                   "anno di realizzo", "4043"):
        assert atteso in dich, f"regime-dichiarativo.md senza «{atteso}»"
    # l'esempio in dollari deve tornare con i numeri scritti nel testo (cambi, importi e segno)
    num = lambda x: float(x.replace(".", "").replace(",", "."))
    m = re.search(r"(\d+) azioni comprate a \$(\d+) con il cambio EUR/USD a (\d,\d+) \(costo €([\d.]+,\d\d)\) "
                  r"e vendute a \$(\d+) con il cambio a (\d,\d+) \(corrispettivo €([\d.]+,\d\d)\)"
                  r".*?in euro è una (minus|plus) di €([\d.]+,\d\d)", dich, re.S)
    assert m, "esempio USD non trovato"
    q, p0, c0, costo, p1, c1, ricavo, segno, diff = m.groups()
    q, costo_ok, ricavo_ok = int(q), int(q) * int(p0) / num(c0), int(q) * int(p1) / num(c1)
    assert abs(num(costo) - costo_ok) < 0.01 and abs(num(ricavo) - ricavo_ok) < 0.01, m.group(0)
    assert segno == ("minus" if ricavo_ok < costo_ok else "plus") and abs(num(diff) - abs(ricavo_ok - costo_ok)) < 0.01, m.group(0)
    # le minus di ETF e fondi sono redditi diversi: quadro RT, anche se le plus vanno nel quadro RM
    assert re.search(r"minus[^.\n]*(ETF|fondi)[^.\n]*quadro RT|quadro RT[^.\n]*minus[^.\n]*(ETF|fondi)", dich), "minus di ETF nel quadro RT"
    assert "Nel quadro RT vanno anche le minus da vendita di ETF e fondi, che sono redditi diversi" in dich.replace("**", "")
    assert not re.search(r"non vanno[^.\n]*minus|minus[^.\n]*(ETF|fondi)[^.\n]*redditi di capitale", dich), "minus di ETF negate nel quadro RT"
    for rel in ("skills/it-tax-optimization/references/regime-dichiarativo.md", "skills/it-tax-optimization/SKILL.md"):
        assert "sette giorni lavorativi continui" in open(os.path.join(ROOT, rel), encoding="utf-8").read(), rel
    checklist = dich.split("## Checklist")[1].split("\n## ")[0]
    for atteso in ("730", "30/9", "4047", "4048", "30/11"):
        assert atteso in checklist, f"checklist del dichiarativo senza «{atteso}»"
    assert re.search(r"(RT|quadro T)[^.\n]*(senza|non ha|nessun) acconti?", checklist), "l'imposta del quadro RT si versa a saldo, senza acconti"
    multi = open(os.path.join(TAX, "references", "multi-intermediario.md"), encoding="utf-8").read()
    assert "senza acconti" in multi and "e in acconto" not in multi and "(non 730)" not in multi and "730" in multi, \
        "multi-intermediario: 730 ammesso, imposta del quadro RT senza acconti"
    for rel, testo in _testi_regole().items():
        for m in re.finditer(r"quadro RT del Modello Redditi PF", testo):
            assert "730" in testo[m.end():m.end() + 60], f"{rel}: «{testo[m.start():m.end() + 60]}» senza il 730"
        for vecchio, nuovo in ((r"68 c\. 9-bis", "77 c. 11"), (r"68 c\. 5", "77 c. 6"),
                               (r"6 c\. 2 D\.Lgs\. 461/97", "306 c. 3"), (r"6 c\. 5 D\.Lgs\. 461/97", "306 c. 6")):
            for m in re.finditer(vecchio + r"[^\n]{0,40}?(?:→|dal 2027) art\. (\d+ c\. \d+)", testo):
                assert m.group(1) == nuovo, f"{rel}: «{m.group(0)}» (atteso art. {nuovo})"
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    pattern_d = skill.split("**Pattern D")[1].split("**Pattern E")[0]
    assert "cambio" in pattern_d and "entrambi i regimi" in pattern_d, "Pattern D: il cambio del giorno vale in entrambi i regimi"
    assert "continui" in pattern_d and "51.645,69" in pattern_d, "Pattern D: €51.645,69 per sette giorni lavorativi continui"
    calendario = skill.split("### Step 4")[1].split("## Formato output")[0]
    assert "dichiarativo" in calendario and "Redditi PF" in calendario, "calendario senza le scadenze del dichiarativo"
    assert "730" in calendario and "30/11" in calendario, "calendario: 730 e secondo acconto IVAFE"
    assert "quadro RT, senza acconti" in calendario, "calendario: l'imposta del quadro RT non ha acconti"
    # Revisione T3: il workflow non può trattare un conto in dichiarativo come un dossier in amministrato
    analisi = skill.split("### Step 2")[1].split("### Step 3")[0]
    ramo = analisi.split("**Broker in dichiarativo**")[1].split("\n\n")[0] if "**Broker in dichiarativo**" in analisi else ""
    for atteso in ("lotti", "cambio del giorno", "non calcolare", "Pattern A è cross-broker",
                   "Il Pattern D si valuta solo per i rapporti in amministrato",
                   "Pattern D (revoca dell'amministrato", "Pattern E (chiusura", "sezione 5"):
        assert atteso in ramo, f"Step 2, ramo dei broker in dichiarativo senza «{atteso}»"
    assert "indicative" not in ramo, "plus e minus dei conti in dichiarativo non sono «indicative» sul PMC in valuta"
    assert "### 5. (Solo con conti in dichiarativo) Adempimenti del dichiarativo" in skill
    assert re.search(r"### 4\. \(Solo se multi-broker[^)\n]*amministrato\)", skill), "sezione 4 solo con un rapporto in amministrato"
    ingest = skill.split("### Step 1")[1].split("### Step 2")[0]
    assert re.search(r"quadro RT[^.\n]*(per anno|non per broker)", ingest), "Step 1: minus riportabili dal quadro RT"
    disclaimer = skill.split("### Disclaimer")[1].split("\n## ")[0]
    assert "dichiarativo" in disclaimer, "disclaimer limitato all'amministrato"
    # F057: /minusvalenze è un alias della skill; i punti che chiedeva stanno nello Step 1
    assert re.search(r"(?i)regime[^.\n]*(ciascun|ogni) broker|(ciascun|ogni) broker[^.\n]*regime", ingest), \
        "Step 1 non chiede il regime di ogni broker"
    assert re.search(r"minus riportabili dal quadro RT", ingest), "Step 1: minus del quadro RT"
    assert re.search(r"[Nn]on (lanciare|usare) l'importatore[^.\n]*dichiarativo", ingest), "Step 1: importatore solo per l'amministrato"


@test("T3: cripto con leva ETN/ETC al 26% (con cautela) e reference marcate")
def t_t3_cripto():
    # REGRESSIONE F036: manca il confronto tra 33% della detenzione diretta e 26% degli
    # strumenti finanziari con sottostante cripto; pene e ravvedimento restano quelli verificati.
    cripto = open(os.path.join(TAX, "references", "criptovalute.md"), encoding="utf-8").read()
    leve = cripto.split("## Leve di pianificazione")[1].split("\n## ")[0]
    voce = next((r for r in leve.splitlines() if re.search(r"ETN|ETC|ETP", r)), "")
    assert re.search(r"al 26% invece del 33%", voce), f"leva ETN/ETC: {voce[:120]}"
    assert "zainetto ordinario" in voce and "non con le minus cripto" in voce, f"leva ETN/ETC: {voce[:120]}"
    assert "verificare" in voce.lower() and "rischio emittente" in voce, "leva ETN/ETC senza cautele"
    assert re.search(r"[Nn]é ETN[^.]*né ETP|ETC, ETN ed ETP[^.]*non sono citati", voce), \
        "la Circ. 30/E/2023 non cita ETN, ETC ed ETP"
    assert not re.search(r"circolare[^.]*(lo )?conferm", voce), "la circolare non conferma il trattamento di ETN ed ETC"
    assert re.search(r"\bW\b[^.\n]{0,30}dal 730/2024", cripto.replace("*", "")), "criptovalute: il quadro W c'è dal 730/2024"
    assert "l'AdE applica il LIFO" not in cripto
    avanzate = open(os.path.join(TAX, "references", "criptovalute-avanzate.md"), encoding="utf-8").read()
    assert "da 2 a 5 anni" in avanzate and "1-3 anni" not in avanzate, "pena dell'omessa dichiarazione"
    for f in ("criptovalute.md", "criptovalute-avanzate.md", "criptovalute-casi-speciali.md",
              "regime-dichiarativo.md", "import-dati-broker.md"):
        assert "Verificato: 2026-10" in open(os.path.join(TAX, "references", f), encoding="utf-8").read(), f


def _fx(nome):
    return os.path.join(FIXTURES, nome)


@test("T2 importatore: 12,5% a Stati white list, enti territoriali e sovranazionali; ETC e nomi di emittenti senza default rischiosi")
def t_t2_pubblici_etc():
    # REGRESSIONE revisione T2: Bund, Treasury e BEI uscivano al 26% senza avviso (art. 6 c. 1
    # D.Lgs. 461/97 → art. 306 c. 1 TU 2027); «WisdomTree Physical Gold» (JE) finiva a IRPEF
    # con quadro RL; «Vanguard … Inc» e «ISHARES III PLC» erano azioni con la plus compensabile.
    rc, d, out = _importa(_fx("estratto-pubblici-etc.csv"), _fx("zainetto-un-broker.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    pos = {p["descrizione"]: p for p in d["posizioni"]}
    for nome in ("Bund 0% 15/02/2032", "BEI 1,5% 15/11/2030", "US Treasury 4,5% 15/11/2033",
                 "Comune di Roma 5,345% 2048", "Land Berlin 1% 2030", "BTP 2,5% 01/12/2032"):
        assert pos[nome]["categoria_fiscale"] == "reddito_diverso" and pos[nome]["aliquota"] == 12.5, pos[nome]
    enel = pos["Enel Finance 3% 2030"]
    assert enel["categoria_fiscale"] == "reddito_diverso" and enel["aliquota"] == 26, enel
    avvisi_aliquota = [av for av in d["avvisi"] if "12,5%" in av]
    assert any("Enel Finance" in av for av in avvisi_aliquota), d["avvisi"]
    assert not any(re.search(r"Bund|BEI|Treasury|Comune|Land Berlin|BTP", av) for av in avvisi_aliquota), avvisi_aliquota
    for nome in ("WisdomTree Physical Gold", "iShares Physical Gold"):
        assert pos[nome]["categoria_fiscale"] == "reddito_diverso", pos[nome]
    assert pos["Vanguard FTSE All-World High Dividend Yield Inc"]["categoria_fiscale"] == "reddito_capitale"
    for nome in ("ISHARES III PLC", "WisdomTree Brent Crude Oil", "Fondo Esempio non armonizzato",
                 "Fondo Immobiliare Esempio", "HSBC MSCI World Inc", "SPDR S&P 500 Trust"):
        assert pos[nome]["categoria_fiscale"] == "da_classificare", pos[nome]
    assert not any(p["categoria_fiscale"] == "reddito_capitale_irpef" for p in d["posizioni"])
    a = d["analisi"]
    assert a["plus_latenti_compensabili"] == 1_050 and a["plus_non_compensabili"] == 100, a
    assert a["plus_da_classificare"] == 270 and a["plus_irpef"] == 0, a
    # 1.000 di minus al 26% coprono prima i 550 al 12,5% (264,42 in 26%-equivalente), poi i 500 al 26%
    assert a["plus_realizzabili_a_costo_zero"] == 1_050, a
    assert abs(a["imposta_risparmiabile"] - (550 * 0.125 + 500 * 0.26)) < 0.02, a
    assert set(a["per_broker"]) == {"Fineco"}, a
    # Revisione di T2: nomi che somigliano a emittenti pubblici, ETC o indici senza esserlo
    rc, d, out = _importa(_fx("estratto-falsi-positivi.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    pos = {p["descrizione"]: p for p in d["posizioni"]}
    for nome in ("UBS Bloomberg US Treasury Bond 1-10", "JPM BetaBuilders US Treasury Bond 0-1 yr",
                 "OATLY GROUP AB ADR", "ETFS Brent Crude", "Bundesrepublik Deutschland"):
        assert pos[nome]["categoria_fiscale"] == "da_classificare", pos[nome]
    for nome in ("BUNDESIMMOBILIENGESELLSCHAFT 3,375% 2030", "OESTERREICHISCHE BUNDESBAHNEN 3% 2033",
                 "OATLY GROUP 9,25% 2028"):
        assert pos[nome]["categoria_fiscale"] == "reddito_diverso" and pos[nome]["aliquota"] == 26, pos[nome]
    for nome in ("ETFS Physical Gold", "MSCI Inc", "S&P Global Inc", "World Kinect Corp"):
        assert pos[nome]["categoria_fiscale"] == "reddito_diverso", pos[nome]
    assert pos["Xtrackers FTSE Developed Europe Real Estate UCITS ETF"]["categoria_fiscale"] == "reddito_capitale"
    assert not any(p["aliquota"] == 12.5 or p["categoria_fiscale"] == "reddito_capitale_irpef" for p in d["posizioni"])


@test("T2 importatore: zainetto per anno di scadenza, residuo accanto al lordo, righe anomale")
def t_t2_zainetto_colonne():
    # REGRESSIONE revisione T2: «Anno di scadenza» era letto come anno di realizzo (+4 anni);
    # con «Minusvalenza» e «Residuo» vinceva il lordo; «-» nell'aliquota fermava tutto l'import.
    estratto = _fx("estratto-migliaia-it.csv")
    rc, d, out = _importa(estratto, _fx("zainetto-scadenza.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    z = sorted(d["zainetto"], key=lambda r: r["anno"])
    assert [r["anno"] for r in z] == [2022, 2023], z
    assert z[0]["scade_il"] == "31/12/2026" and z[0]["stato"] == "in_scadenza", z
    assert d["analisi"]["zainetto_in_scadenza"] == 1_000 and d["analisi"]["zainetto_totale"] == 1_800, d["analisi"]
    assert any("scadenza" in av for av in d["avvisi"]), d["avvisi"]
    rc, testo = run_script(IMPORTATORE, estratto, _fx("zainetto-scadenza.csv"), "--anno", "2026")
    assert rc == 0 and "Priorità" in testo, testo[-400:]
    # lordo 5.000, utilizzato 1.000 e residuo 500: vale il residuo, non lordo − utilizzato
    for nome in ("zainetto-lordo-residuo.csv", "zainetto-plurale.csv", "zainetto-utilizzato.csv",
                 "zainetto-compensabili.csv"):
        rc, d, out = _importa(estratto, _fx(nome), "--anno", "2026")
        assert rc == 0 and d, f"{nome}: {out[-300:]}"
        assert d["analisi"]["zainetto_totale"] == 500, f"{nome}: {d['analisi']}"
        if nome != "zainetto-plurale.csv":
            assert any("residu" in av.lower() for av in d["avvisi"]), f"{nome}: {d['avvisi']}"
    rc, d, out = _importa(estratto, _fx("zainetto-esercizio-scadenza.csv"), "--anno", "2026")
    assert rc == 0 and d["zainetto"][0]["anno"] == 2022 and d["zainetto"][0]["stato"] == "in_scadenza", out[-300:]
    # CSV con la virgola come delimitatore e importi interi all'italiana: «1.500» sono millecinquecento
    rc, d, out = _importa(estratto, _fx("zainetto-virgola-interi.csv"), "--anno", "2026")
    assert rc == 0 and d["analisi"]["zainetto_totale"] == 3_500, out[-300:]
    assert any(av.startswith("zainetto: formato numeri") for av in d["avvisi"]), d["avvisi"]
    rc, d, out = _importa(estratto, _fx("zainetto-anomalie.csv"), "--anno", "2026")
    assert rc == 0 and d, out[-400:]
    assert d["analisi"]["zainetto_totale"] == 1_000, d["analisi"]          # la riga senza anno resta fuori
    assert [r["stato"] for r in d["zainetto"]].count("anno_mancante") == 1, d["zainetto"]
    assert any("riga 3" in av and "aliquota" in av for av in d["avvisi"]), d["avvisi"]


@test("T2 importatore: numeri senza indizi di formato, colonna tipo fiscale, broker unico, errori di input")
def t_t2_numeri_colonne():
    # REGRESSIONE revisione T2: «1,000» in un CSV con la virgola come delimitatore diventava 1;
    # «Redditi diversi (capital gain)» diventava reddito di capitale; «Natura strumento» era
    # scambiata per il tipo fiscale; errori su aliquota e cartelle senza file né riga.
    for nome in ("estratto-migliaia-it.csv", "estratto-migliaia-en.csv"):
        rc, d, out = _importa(_fx(nome))
        assert rc == 0 and d, f"{nome}: {out[-300:]}"
        sap = d["posizioni"][0]
        assert sap["costo"] == 120_000 and sap["valore"] == 150_000, f"{nome}: {sap}"
        assert any("formato numeri" in av for av in d["avvisi"]), f"{nome}: {d['avvisi']}"
    rc, d, out = _importa(_fx("estratto-tipo-fiscale.csv"))
    assert rc == 0 and d, out[-400:]
    pos = {p["isin"]: p for p in d["posizioni"]}
    assert pos["IE00B4L5Y983"]["categoria_fiscale"] == "reddito_capitale_irpef", pos["IE00B4L5Y983"]
    assert pos["IE00B4L5Y983"]["costo"] == 10_000 and pos["IE00B4L5Y983"]["valore"] == 12_000, pos["IE00B4L5Y983"]
    assert pos["US0378331005"]["categoria_fiscale"] == "reddito_diverso", pos["US0378331005"]
    assert pos["IE00B5BMR087"]["categoria_fiscale"] == "reddito_capitale", pos["IE00B5BMR087"]
    assert any("boh" in av for av in d["avvisi"]), d["avvisi"]
    rc, d, out = _importa(_fx("estratto-migliaia-it.csv"), _fx("zainetto-un-broker.csv"), "--anno", "2026")
    assert rc == 0 and d["analisi"]["plus_realizzabili_a_costo_zero"] == 1_000, out[-400:]
    rc, out = run_script(IMPORTATORE, _fx("estratto-migliaia-it.csv"), _fx("zainetto-multibroker.csv"))
    assert rc == 1 and "Traceback" not in out and "broker" in out, out[-300:]
    tmp = tempfile.mkdtemp()
    try:
        natura = os.path.join(tmp, "natura.csv")
        with open(natura, "w", encoding="utf-8") as f:
            f.write("ISIN;Descrizione;Natura strumento;Quantità;Prezzo medio di carico;Controvalore\n"
                    "DE0007164600;SAP SE;Azione;10;100,00;1.500,00\n")
        rc, d, out = _importa(natura)
        assert rc == 0 and d["posizioni"][0]["categoria_fiscale"] == "reddito_diverso", out[-300:]
        assert d["posizioni"][0]["fonte_categoria"] == "descrizione", d["posizioni"][0]
        assert not any("tipo fiscale" in av for av in d["avvisi"]), d["avvisi"]
        ambiguo = os.path.join(tmp, "ambiguo.csv")
        with open(ambiguo, "w", encoding="utf-8") as f:
            f.write("Anno realizzo;Importo;Ammontare;Aliquota\n2024;5.000,00;500,00;26%\n")
        rc, out = run_script(IMPORTATORE, _fx("estratto-migliaia-it.csv"), ambiguo)
        assert rc == 1 and "Traceback" not in out and "ambigu" in out, out[-300:]
        vuota = os.path.join(tmp, "vuota.csv")
        with open(vuota, "w", encoding="utf-8") as f:
            f.write("Anno realizzo;Minusvalenza residua;Aliquota\n2024;1.000,00;\n")
        rc, d, out = _importa(_fx("estratto-migliaia-it.csv"), vuota)
        assert rc == 0 and any("riga 2" in av and "aliquota" in av for av in d["avvisi"]), out[-300:]
        zain = os.path.join(tmp, "zainetto.csv")
        with open(zain, "w", encoding="utf-8") as f:
            f.write("Anno realizzo;Minusvalenza residua;Aliquota\n2024;1.000,00;30%\n")
        rc, out = run_script(IMPORTATORE, _fx("estratto-migliaia-it.csv"), zain)
        assert rc == 1 and "Traceback" not in out and "zainetto.csv" in out and "riga 2" in out, out[-300:]
        rc, out = run_script(IMPORTATORE, tmp)
        assert rc == 1 and "Traceback" not in out, out[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ══════════════════════ T13: dividendi esteri, successione e donazione ══════════════════════

def _perc_t13(x):
    return float(x.replace(",", "."))


def _euro_t13(x):
    return float(x.replace(".", "").replace(",", "."))


@test("reference: ognuna è nell'indice della propria SKILL.md")
def t_reference_indicizzate():
    # REGRESSIONE revisione T13: due reference nuove non erano citate da nessun file, quindi
    # la skill non le caricava mai.
    mancanti = []
    for skill in sorted(os.listdir(SKILLS)):
        cartella = os.path.join(SKILLS, skill, "references")
        if not os.path.isdir(cartella):
            continue
        indice = open(os.path.join(SKILLS, skill, "SKILL.md"), encoding="utf-8").read().split("\n## Riferimenti")[1]
        indice = indice.split("\n## ")[0]
        mancanti += [f"{skill}/{f}" for f in sorted(os.listdir(cartella))
                     if f.endswith(".md") and f"references/{f}" not in indice]
    assert not mancanti, f"reference fuori dall'indice: {mancanti}"


@test("T13: dividendi esteri, prelievo r + 26% × (1 − r) in tabella ed esempi ricalcolati dal testo")
def t_t13_dividendi():
    # REGRESSIONE F021: i numeri della reference non erano vincolati da nessun test.
    div = open(os.path.join(TAX, "references", "dividendi-esteri.md"), encoding="utf-8").read()
    prelievo = lambda r: round((r + 0.26 * (1 - r)) * 100, 1)
    tabella = div.split("## Le ritenute nei principali Paesi")[1].split("\n\n(*)")[0]
    righe = [[c.strip() for c in r.strip().strip("|").split("|")] for r in tabella.splitlines() if r.startswith("| ")]
    paesi = {}
    for paese, interna, tetto, senza, con, _ in righe[1:]:
        pct = lambda cella: [_perc_t13(x) for x in re.findall(r"(\d+(?:,\d+)?)%", cella)]
        r = pct(interna)[0] / 100 if pct(interna) else 0.0
        paesi[paese] = r
        assert prelievo(r) in pct(senza), f"{paese}: senza rimborso {senza} ≠ {prelievo(r)}%"
        if pct(con):
            r_eff = 0.0 if "esent" in tetto else min(r, pct(tetto)[0] / 100)
            assert pct(con) == [prelievo(r_eff)], f"{paese}: con rimborso {con} ≠ {prelievo(r_eff)}%"
    assert {"Stati Uniti", "Francia", "Germania", "Svizzera", "Irlanda", "Paesi Bassi", "Regno Unito"} <= set(paesi), paesi
    assert paesi["Francia"] == 0.128, "Francia: ritenuta per le persone fisiche al 12,8%"
    nota = div.split("\n(*)")[1].split("\n\n")[0]
    assert "tutti i Paesi con tetto al 15%" not in nota and "Francia" in nota and "Irlanda" in nota, nota[:200]
    # esempio in amministrato: netto = lordo − r·lordo − 26% del netto frontiera
    rit = [_perc_t13(x) / 100 for x in re.findall(r"Ritenuta USA[^\n]*?\((\d+)%\)[^\n]*?\((\d+)%\)", div)[0]]
    netti = [_euro_t13(x) for x in re.search(r"Netto accreditato\s+([\d.]+,\d\d)\s+([\d.]+,\d\d)", div).groups()]
    assert netti == [round(1000 - 1000 * r - 0.26 * 1000 * (1 - r), 2) for r in rit], netti
    perdita = re.search(r"Senza W-8BEN si perdono €(\d+)", div).group(1)
    assert int(perdita) == round(netti[0] - netti[1]), perdita
    # esempio in dichiarativo: 26% sul lordo
    netto_dich = _euro_t13(re.search(r"Imposta sostitutiva 26% sul lordo[^\n]*\n\s*Netto\s+([\d.]+,\d\d)", div).group(1))
    assert netto_dich == 1000 - 150 - 260 and "41,0%" in div, netto_dich
    assert re.search(r"lordo[^.\n]*netto frontiera|netto frontiera[^.\n]*lordo", div.split("## Cosa resta da verificare")[1]), \
        "dichiarativo: la base del 26% (lordo o netto frontiera) tra le cose da verificare"
    francia = next(r for r in righe if r[0] == "Francia")
    assert "25%" in francia[5] and "rimborso" in francia[5], "Francia: il caso del 25% se il beneficiario non è documentato"


@test("T13: successione e donazione, esempi ricalcolati e costo fiscale degli eredi")
def t_t13_successione():
    # REGRESSIONE F054: esempi «vendo o lascio» non vincolati; zainetto e fondi/ETF.
    suc = open(os.path.join(TAX, "references", "successione-donazione.md"), encoding="utf-8").read()
    for pct, base, valore in re.findall(r"(\d+)% × ([\d.]+)\s+([\d.]+)", suc):
        assert int(pct) * _euro_t13(base) / 100 == _euro_t13(valore), f"{pct}% × {base} ≠ {valore}"
    for pct, a, b, valore in re.findall(r"(\d+)% × \(([\d.]+) − ([\d.]+)\)\s+([\d.]+)", suc):
        assert int(pct) * (_euro_t13(a) - _euro_t13(b)) / 100 == _euro_t13(valore), f"{pct}% × ({a} − {b}) ≠ {valore}"
    es2 = suc.split("**Esempio 2")[1].split("**I limiti")[0]
    netto_vendita = re.search(r"4% × \(([\d.]+) −", es2).group(1)
    assert _euro_t13(netto_vendita) == 3_000_000 - 260_000, netto_vendita
    totali = [_euro_t13(x) for x in re.findall(r"Totale imposte\s+([\d.]+)", es2)]
    differenza = _euro_t13(re.search(r"Differenza\s+([\d.]+)", es2).group(1))
    assert totali == [260_000 + 69_600, 80_000] and differenza == totali[0] - totali[1], (totali, differenza)
    es1 = suc.split("**Esempio 1")[1].split("**Esempio 2")[0]
    assert _euro_t13(re.search(r"Differenza\s+([\d.]+)", es1).group(1)) == 78_000
    assert "€1.000.000" in suc and "zainetto si estingue" in suc.replace("**", "")
    assert "da verificare sulla fonte ufficiale" not in suc and "va verificato sulla fonte ufficiale" not in suc, \
        "citazione non verificata dentro un file marcato «Verificato»"
    assert "`it-pianificazione-obiettivi/references/asset-location.md`" in suc and "(vedi `asset-location.md`)" not in suc
    skill = open(os.path.join(TAX, "SKILL.md"), encoding="utf-8").read()
    indice = skill.split("## Riferimenti")[1].split("\n## ")[0]
    for ref in ("dividendi-esteri.md", "successione-donazione.md"):
        assert f"- `references/{ref}` — " in indice, f"SKILL.md: {ref} non è nell'elenco dei Riferimenti"
    casi_limite = next(r for r in skill.splitlines() if "Casi limite" in r)
    assert "references/successione-donazione.md" in casi_limite, casi_limite
    costi = skill.split("### Costi fiscali non compensabili")[1].split("## Workflow")[0]
    assert "references/dividendi-esteri.md" in costi and "W-8BEN" in costi, "costi non compensabili senza le ritenute estere"
    # l'intervallo del prelievo nel bullet = minimo e massimo della tabella della reference
    div = open(os.path.join(TAX, "references", "dividendi-esteri.md"), encoding="utf-8").read()
    tabella = div.split("## Le ritenute nei principali Paesi")[1].split("\n\n(*)")[0]
    valori = [_perc_t13(x) for r in tabella.splitlines()[2:] for x in re.findall(r"(\d+,\d)%", "|".join(r.split("|")[4:6]))]
    bullet = next(r for r in costi.splitlines() if "Ritenute estere" in r)
    nel_bullet = [_perc_t13(x) for x in re.findall(r"(\d+,\d)%", bullet)]
    assert min(nel_bullet) == min(valori) and max(nel_bullet) == max(valori), (bullet[:200], min(valori), max(valori))
    # aliquote e franchigie: tabella della reference e copia cripto coincidono
    tab = suc.split("| Beneficiario |")[1].split("\n\n")[0]
    righe = {r.split("|")[1].strip(): [c.strip() for c in r.split("|")[2:4]] for r in tab.splitlines()[2:] if r.startswith("|")}
    assert righe["Coniuge e parenti in linea retta"] == ["€1.000.000", "4%"], righe
    assert righe["Fratelli e sorelle"] == ["€100.000", "6%"], righe
    assert righe["Altri soggetti"] == ["nessuna", "8%"], righe
    assert righe["Persona con disabilità grave (art. 3 c. 3 L. 104/1992)"][0] == "€1.500.000", righe
    assert any(k.startswith("Altri parenti fino al quarto grado, affini in linea retta, affini in linea collaterale fino al terzo grado")
               and v == ["nessuna", "6%"] for k, v in righe.items()), righe
    cripto_cs = open(os.path.join(TAX, "references", "criptovalute-casi-speciali.md"), encoding="utf-8").read()
    for atteso in ("4% per coniuge e parenti in linea retta oltre la franchigia di €1.000.000 ciascuno",
                   "6% per fratelli e sorelle oltre €100.000", "8% per gli altri soggetti",
                   "franchigia di €1.500.000 per i disabili gravi"):
        assert atteso in cripto_cs, f"criptovalute-casi-speciali: «{atteso}»"
    assert re.search(r"nella donazione non godono dell'esenzione: l'art\. 59", suc), "titoli di Stato in donazione"
    assert re.search(r"il testo vigente \*\*non esclude\*\* successioni e donazioni", suc), "OICR: l'eccezione per successione non c'è più"
    seq = open(os.path.join(SKILLS, "it-rebalance", "references", "sequenza-liquidazione.md"), encoding="utf-8").read()
    assert "netto frontiera" in seq and "it-tax-optimization/references/dividendi-esteri.md" in seq
    assert "Finalità successoria" in seq and "it-tax-optimization/references/successione-donazione.md" in seq
    obiettivi = os.path.join(SKILLS, "it-pianificazione-obiettivi")
    for rel in ("references/allocazione-capitale.md", "references/asset-location.md", "SKILL.md"):
        assert "it-tax-optimization/references/successione-donazione.md" in open(os.path.join(obiettivi, rel), encoding="utf-8").read(), rel
    alloc = open(os.path.join(obiettivi, "references", "allocazione-capitale.md"), encoding="utf-8").read()
    assert "€1.000.000" in alloc and re.search(r"[Ff]ondi ed ETF[^.]*non è garantit", alloc), "bucket Eredità senza la riserva sugli ETF"
    dich = open(os.path.join(TAX, "references", "regime-dichiarativo.md"), encoding="utf-8").read()
    assert re.search(r"dividendi[^.\n]*lordo[^\n]*dividendi-esteri\.md", dich), "regime-dichiarativo: dividendi esteri sul lordo nel quadro RM"
    cripto = open(os.path.join(TAX, "references", "criptovalute-casi-speciali.md"), encoding="utf-8").read()
    assert "successione-donazione.md" in cripto and not re.search(r"per gli altri parenti fino al quarto grado e per gli affini\b", cripto), \
        "criptovalute-casi-speciali: aliquote di successione diverse dalla reference"
    assert "per ciascun beneficiario" in alloc, "bucket Eredità: la franchigia è per ciascun beneficiario"
    assert re.search(r"lordo[^.\n]*dividendi esteri|dividendi esteri[^.\n]*lordo", dich.split("## In sintesi")[1]), \
        "regime-dichiarativo, sintesi: la base dei dividendi esteri cambia"


@test("T13: le regole su eredità di ETF, BTP in donazione e dividendi in dichiarativo valgono in ogni copia")
def t_t13_propagazione():
    # REGRESSIONE revisione T13: le regole erano vincolate solo nella reference; una copia
    # che le contraddice (ETF che «azzerano la plus» in eredità, BTP esenti anche in donazione,
    # dividendi in dichiarativo sul netto) passava.
    errori = []
    for rel, testo in _testi_regole().items():
        for blocco in _blocchi(testo):
            if re.search(r"\b(ETF|fondi)\b", blocco) and re.search(r"\bered|successione", blocco, re.I) \
                    and re.search(r"plusvalenz[ae][^.\n]*azzer|azzer[^.\n]*plusvalenz", blocco):
                if not re.search(r"\bcessione|non è garantit|da verificare|può (quindi )?non esistere|non vale con certezza", blocco):
                    errori.append(f"{rel}: ETF in eredità senza riserva: «{blocco.strip()[:120]}»")
            if re.search(r"\bBTP\b|titoli di Stato|PIR", blocco) and re.search(r"esent", blocco) and re.search(r"donazion", blocco):
                for frase in _frasi(blocco):
                    if re.search(r"esent[^.\n]*donazion|donazion[^.\n]*esent", frase) and not re.search(r"\bnon\b", frase):
                        errori.append(f"{rel}: esenzione in donazione: «{frase.strip()[:120]}»")
            if re.search(r"dividend", blocco) and re.search(r"lordo[^.\n]{0,40}come in amministrato|netto frontiera,? come in amministrato|in dichiarativo[^.\n]{0,40}sul netto frontiera", blocco):
                errori.append(f"{rel}: dividendi in dichiarativo: «{blocco.strip()[:120]}»")
    assert not errori, "\n  ".join(errori[:10])


# ══════════════════════ T13: riscatto della laurea (F055) ══════════════════════

@test("T13 riscatto della laurea: onere agevolato e ordinario, netto, rata, pensione in più e anticipo, valori chiusi")
def t_riscatto_laurea():
    # F055: la description prometteva il riscatto e la skill rimandava al patronato senza l'ordine di grandezza.
    # Agevolato: €18.808 × 33% = €6.206,64 l'anno (art. 2 c. 5-quater D.Lgs. 184/1997; Circ. INPS 14/2026)
    P = asset("it-pianificazione", "riscatto-laurea.py")
    tmp = tempfile.mkdtemp()
    try:
        j = os.path.join(tmp, "r.json")
        rc, out = run_script(P, "--json", j)
        assert rc == 0, out[-400:]
        r = json.load(open(j, encoding="utf-8"))
        assert r["onere_agevolato"] == 31033.2 and r["onere_ordinario"] == 59400.0, r      # 5 × 6.206,64; 5 × 36.000 × 33%
        assert r["rata_mensile"] == 258.61 and r["costo_netto"] == 20792.24, r              # 120 rate; deduzione al 33%
        assert r["delta_montante_al_pensionamento"] == 36403.28, r                          # × 1,005^32
        assert r["delta_pensione_lorda_annua"] == 1719.48 and r["anni_per_rientrare"] == 19.5, r   # × 4,7234%; netto/(× 0,62)
        assert r["coefficiente_trasformazione"] == 0.04723 and r["eta_pensionamento"] == 69.0, r
        assert r["eta_anticipata_senza_riscatto"] == 68.33 and r["eta_anticipata_con_riscatto"] == 63.33, r
        assert r["montante_attuale"] == 85000 + 31033.2 and r["modalita"] == "agevolato", r
        for atteso in ("€ 6.206,64 (€ 18.808 × 33%)", "€ 31.033", "€ 59.400", "€ 258,61", "€ 20.792", "€ 1.719",
                       "senza riscatto: a 68,3 anni", "con il riscatto: a 63,3 anni", "rendono allo stesso modo",
                       "Deduzione dell'anno con 120 rate: € 3.103", "requisito uomini dal 2028"):
            assert atteso in out, f"riscatto: manca «{atteso}»"
        # le due modalità rendono uguale per euro versato: stessi anni per rientrare
        assert re.search(r"rientrare\s+19,5\s+19,5", out), out
        # ordinario sotto il minimale: costa meno, e lo script lo dice
        rc, out = run_script(P, "--set", "RAL_ATTUALE=15_000")
        assert rc == 0 and "sotto il minimale" in out, out[-300:]
        # unica soluzione: rata = onere, deduzione dell'anno = onere
        rc, out = run_script(P, "--set", "RATE_MENSILI=1", "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["rata_mensile"] == r["onere_riscatto"] == 31033.2 and "unica soluzione" in out, out[-300:]
        # revisione T13: la deduzione di un anno esce dallo scaglione del 33% e lo script lo dice
        assert "Deduzione dell'anno con l'unica soluzione: € 31.033" in out and "il costo netto vero è più alto" in out, out[-600:]
        # le donne: requisito di 42 anni e 1 mese, l'anticipata un anno prima
        rc, out = run_script(P, "--set", "SESSO='F'", "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["eta_anticipata_senza_riscatto"] == 67.33 and r["eta_anticipata_con_riscatto"] == 62.33, r
        assert "requisito donne" in out, out[-900:]
        # anni di corso prima del 1996: l'onere conta solo gli anni dal 1996, l'anzianità tutti
        rc, out = run_script(P, "--set", "ANNI_PRIMA_DEL_1996=2", "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["onere_agevolato"] == 18619.92 and r["anzianita_con_riscatto"] == 17.0, r
        assert "cadono prima del 1996" in out and "riserva matematica" in out and "3 anni nel contributivo" in out, out[:900]
        # modalità ordinaria nella catena: il montante porta l'onere ordinario
        rc, out = run_script(P, "--set", "MODALITA='ordinario'", "--json", j)
        r = json.load(open(j, encoding="utf-8"))
        assert rc == 0 and r["onere_riscatto"] == 59400.0 and r["montante_attuale"] == 85000 + 59400.0, r
        # posizione mista: l'agevolato solo per gli anni dal 1996, con l'avviso sull'opzione
        rc, out = run_script(P, "--set", "CONTRIBUTI_SOLO_DAL_1996=True")
        assert rc == 0 and "posizione mista" in out and "art. 1 c. 23 L. 335/1995" in out, out[:700]
        # anche l'ordinario degli anni prima del 1996 non è stimabile qui (riserva matematica)
        assert "art. 2 c. 4 D.Lgs. 184/1997, art. 13 L. 1338/1962" in out, out[:700]
        # chi senza riscatto arriverebbe alla vecchiaia sotto i 20 anni di contributi
        rc, out = run_script(P, "--set", "ANZIANITA_ATTUALE=0", "--set", "ETA_ATTUALE=52", "--set", "ETA_PENSIONAMENTO=67")
        assert rc == 0 and "sotto i 20 della vecchiaia" in out, out[-500:]
        # errori nei dati: rc 1 con ERRORE su stderr
        for espr, atteso in (("ANNI_RISCATTO=0", "ANNI_RISCATTO"), ("RATE_MENSILI=121", "RATE_MENSILI"),
                             ("MODALITA='gratis'", "MODALITA"), ("ALIQUOTA_MARGINALE_IRPEF=33", "frazione"),
                             ("ETA_PENSIONAMENTO=30", "ETA_PENSIONAMENTO"), ("SESSO='X'", "SESSO"),
                             ("ANNI_PRIMA_DEL_1996=6", "ANNI_PRIMA_DEL_1996")):
            rc, so, se = run_script_split(P, "--set", espr)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and atteso in se and "Traceback" not in se, (espr, rc, se[-200:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T13 riscatto della laurea: catena importa-previdenza → riscatto → proiezione-inps, stessi numeri")
def t_riscatto_catena():
    P = lambda n: asset("it-pianificazione", n)
    tmp = tempfile.mkdtemp()
    try:
        imp, inps, ris = (os.path.join(tmp, f) for f in ("imp.json", "inps.json", "ris.json"))
        rc, out = run_script(P("importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-test.xml"), "--json", imp)
        assert rc == 0 and "ANZIANITA_ATTUALE = 2.0" in out, out[-400:]
        assert json.load(open(imp, encoding="utf-8"))["anzianita_contributiva"] == 2.0     # 104 settimane / 52
        # revisione T13: due rapporti nello stesso anno contano una volta per il diritto (al massimo 52 settimane)
        xml = open(os.path.join(FIXTURES, "estratto-inps-test.xml"), encoding="utf-8").read()
        riga = re.findall(r"      <RigaContributi>.*?</RigaContributi>\n", xml, re.S)[-1]
        doppio = os.path.join(tmp, "doppio.xml")
        open(doppio, "w", encoding="utf-8").write(xml.replace(riga, riga + riga.replace("AZIENDA TEST SRL", "SECONDO DATORE SRL")))
        rc, out = run_script(P("importa-previdenza.py"), doppio, "--json", os.path.join(tmp, "doppio.json"))
        assert rc == 0 and "settimane utili: 156" in out and "ANZIANITA_ATTUALE = 2.0" in out, out[-600:]
        rc, out = run_script(P("proiezione-inps.py"), "--from", imp, "--json", inps)
        assert rc == 0, out[-300:]
        base = json.load(open(inps, encoding="utf-8"))
        rc, out = run_script(P("riscatto-laurea.py"), "--from", imp, "--from", inps, "--json", ris)
        assert rc == 0 and "ANZIANITA_ATTUALE=2.0" in out and "COEFF_TRASFORMAZIONE=" in out, out[:600]
        r = json.load(open(ris, encoding="utf-8"))
        m0 = json.load(open(imp, encoding="utf-8"))["montante_attuale"]
        assert r["montante_attuale"] == round(m0 + r["onere_riscatto"], 2) and r["anzianita_con_riscatto"] == 7.0, r
        # l'anticipata arriva comunque dopo l'uscita ipotizzata: il riscatto non anticipa
        assert "il riscatto non anticipa" in out and "posizione mista" not in out, out[-900:]
        # revisione T13: la posizione mista attraversa la catena (importatore → riscatto → proiezione)
        mista = os.path.join(tmp, "mista.json")
        json.dump(dict(json.load(open(imp, encoding="utf-8")), contributi_solo_dal_1996=True), open(mista, "w", encoding="utf-8"))
        rm = os.path.join(tmp, "ris-mista.json")
        rc, out_m = run_script(P("riscatto-laurea.py"), "--from", mista, "--from", inps, "--json", rm)
        assert rc == 0 and out_m.index("posizione mista") < out_m.index("Onere lordo"), out_m[:700]
        assert json.load(open(rm, encoding="utf-8"))["contributi_solo_dal_1996"] is True
        rc, out_m = run_script(P("proiezione-inps.py"), "--from", rm)
        assert rc == 0 and out_m.index("posizione mista") < out_m.index("PENSIONE LORDA ANNUA"), out_m[:700]
        # un --set di età dopo il JSON della proiezione: anni e coefficiente non valgono più, errore con il rimedio
        for espr in ("ETA_PENSIONAMENTO=64", "ETA_ATTUALE=50"):
            rc, so, se = run_script_split(P("riscatto-laurea.py"), "--from", imp, "--from", inps, "--set", espr)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and "proiezione-inps.py" in se and "Traceback" not in se, (espr, se[-300:])
        rc, out = run_script(P("proiezione-inps.py"), "--from", ris, "--json", inps)
        assert rc == 0, out[-300:]
        con = json.load(open(inps, encoding="utf-8"))
        # la proiezione completa con il riscatto e la pensione in più dello script coincidono (arrotondamenti)
        delta = con["pensione_inps_lorda_annua"] - base["pensione_inps_lorda_annua"]
        assert abs(delta - r["delta_pensione_lorda_annua"]) < 2, (delta, r["delta_pensione_lorda_annua"])
        # senza il JSON della proiezione il coefficiente è quello di proiezione-inps.py alla stessa età di uscita,
        # e la catena con un'uscita diversa dai default resta coerente (revisione T13: era fisso a 69 anni)
        b64, r64, c64 = (os.path.join(tmp, f) for f in ("b64.json", "r64.json", "c64.json"))
        rc, out = run_script(P("proiezione-inps.py"), "--from", imp, "--set", "ETA_PENSIONAMENTO=64", "--json", b64)
        rc2, out2 = run_script(P("riscatto-laurea.py"), "--from", imp, "--set", "ETA_PENSIONAMENTO=64", "--json", r64)
        assert rc == rc2 == 0, (out[-300:], out2[-300:])
        r = json.load(open(r64, encoding="utf-8"))
        assert r["coefficiente_trasformazione"] == json.load(open(b64, encoding="utf-8"))["coefficiente_trasformazione"], r
        rc, out = run_script(P("proiezione-inps.py"), "--from", r64, "--json", c64)
        assert rc == 0 and "ETA_PENSIONAMENTO=64" in out, out[:400]      # l'età di uscita viaggia nel JSON
        delta = json.load(open(c64, encoding="utf-8"))["pensione_inps_lorda_annua"] - json.load(open(b64, encoding="utf-8"))["pensione_inps_lorda_annua"]
        assert abs(delta - r["delta_pensione_lorda_annua"]) < 2, (delta, r["delta_pensione_lorda_annua"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T13 riscatto della laurea: reference e skill con lo stesso onere, fonti nel marcatore, description")
def t_riscatto_testi():
    ref = open(os.path.join(SKILLS, "it-pianificazione", "references", "previdenza-obbligatoria.md"), encoding="utf-8").read()
    sezione = ref.split("\n## Riscatto della laurea\n")[1].split("\n## ")[0]
    for atteso in ("€18.808 × 33% = **€6.206,64**", "120 rate mensili senza interessi", "art. 10 c. 1 lett. e TUIR",
                   "dal 2027 art. 10 c. 1 lett. f D.Lgs. 117/2026", "c. 5-quater", "art. 20 c. 6 DL 4/2019",
                   "riserva matematica", "art. 1 c. 23 L. 335/1995", "€31.033", "€20.792", "€258,61", "€1.719",
                   "circa 19 anni e mezzo", "€29.200 circa", "del 38%", "Circ. INPS 14/2026", "Verificato: 2026-10", "(c. 5-ter) e, poiché",
                   "dal 2027 art. 10 c. 1 lett. u e art. 14 c. 1 lett. i D.Lgs. 117/2026", "per le donne 42 anni e 1 mese",
                   "ripetuti"):
        assert atteso in sezione, f"previdenza-obbligatoria.md, Riscatto della laurea: manca «{atteso}»"
    # lo stesso minimale nella reference, nello script e nella Gestione Separata degli autonomi
    sorgente = open(asset("it-pianificazione", "riscatto-laurea.py"), encoding="utf-8").read()
    assert re.search(r"^MINIMALE_ARTIGIANI_COMMERCIANTI = 18_808\.0\b", sorgente, re.M)
    gs = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "references", "previdenza-gestione-separata.md"), encoding="utf-8").read()
    assert "€18.808" in gs, "minimale 2026 diverso tra le reference"
    skill = open(os.path.join(SKILLS, "it-pianificazione", "SKILL.md"), encoding="utf-8").read()
    assert "Pattern P7 — Riscattare la laurea" in skill and "assets/riscatto-laurea.py" in skill
    assert "Non gestisce ricongiunzione, totalizzazione, riscatto laurea" not in skill
    p7 = skill.split("**Pattern P7")[1].split("\n")[0]
    for atteso in ("ANNI_RISCATTO", "ANNI_PRIMA_DEL_1996", "SESSO='F'", "RATE_MENSILI", "ANZIANITA_ATTUALE"):
        assert atteso in p7, f"Pattern P7: manca «{atteso}» tra i dati da chiedere"
    assert 'riscatto-laurea.py"     --from dati.json --from inps.json' in skill, "Step 1: il riscatto nella catena"
    mappa = open(os.path.join(SKILLS, "it-tax-optimization", "references", "mappa-nuovo-tuir.md"), encoding="utf-8").read()
    assert "art. 2 c. 5-bis D.Lgs. 184/1997, ultimo periodo" in mappa and "art. 10 c. 1 lett. u e art. 14 c. 1 lett. i" in mappa


def _it(x, dec=2):
    """Importo in formato italiano, come nelle reference: 17760.92 → «17.760,92»."""
    return f"{x:,.{dec}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


@test("T13 freelance: rivalsa del 4%, saldo e acconti, il secondo anno ricalcolato, eccedenza LM49 → RP21")
def t_freelance_flussi():
    # F063: rivalsa, shock del secondo anno ed eccedenza dei contributi non comparivano nella skill.
    # L'esempio si ricalcola da capo: compensi €40.000, coefficiente 78%, Gestione Separata 26,07%,
    # acconti dei contributi 40% + 40% (art. 1 c. 212 L. 662/1996), dell'imposta 50% + 50% (art. 58 DL 124/2019)
    A = os.path.join(SKILLS, "it-pianificazione-autonomi")
    gs = open(os.path.join(A, "references", "previdenza-gestione-separata.md"), encoding="utf-8").read()
    sezione = gs.split("\n## Flussi di cassa: rivalsa del 4%, saldo e acconti\n")[1].split("\n## ")[0]
    lordo = 40_000 * 0.78
    contributi = round(lordo * 0.2607, 2)
    rata_c = round(contributi * 0.40, 2)
    versati_c = contributi + 2 * rata_c
    imponibile2 = lordo - versati_c
    attesi = {f"€{_it(contributi)}", f"€{_it(versati_c)}", f"2 × €{_it(rata_c)}", f"€{_it(imponibile2)}"}
    totali = {}
    for aliquota in (0.05, 0.15):
        imposta1 = round(lordo * aliquota, 2)
        giugno = contributi + rata_c + imposta1 * 1.5
        novembre = rata_c + imposta1 * 0.5
        totali[aliquota] = round(giugno + novembre, 2)
        regime = contributi + round((lordo - contributi) * aliquota, 2)
        if aliquota == 0.05:
            imposta2 = round(imponibile2 * aliquota, 2)
            attesi |= {f"€{_it(giugno)}", f"€{_it(novembre)}", f"€{_it(imposta2)}", f"€{_it(imposta1 - imposta2)}",
                       f"€{_it(round((lordo - contributi) * aliquota, 2))}", f"**€{_it(totali[aliquota])}**",
                       f"circa {_it(totali[aliquota] / regime, 1)} volte", f"il {round(totali[aliquota] / 40_000 * 100)}% dei compensi"}
        else:
            attesi |= {f"€{_it(totali[aliquota])}", f"il {round(totali[aliquota] / 40_000 * 100)}% dei compensi"}
    for atteso in sorted(attesi):
        assert atteso in sezione, f"previdenza-gestione-separata.md, Flussi di cassa: manca «{atteso}»"
    for atteso in ("art. 1 c. 212 L. 662/1996", "due rate del 40%", "due rate del 50%", "Ris. AdE 93/E/2019",
                   "dal 2027 art. 235 c. 1 D.Lgs. 117/2026", "dal 2027 art. 72 c. 4 D.Lgs. 33/2025", "100%",
                   "Circ. INPS 8/2026", "abrogato dalla L. 113/2026", "parte integrante dei compensi",
                   "integrativo delle casse", "metodo previsionale", "Verificato: 2026-10"):
        assert atteso in sezione, f"previdenza-gestione-separata.md, Flussi di cassa: manca «{atteso}»"
    assert "prorogate al 20 luglio con D.L. 89/2026" not in gs, "il rinvio del 2026 presentato come regola"
    # nel testo, non solo nel marcatore delle fonti: il rinvio del 2026 è datato e il decreto abrogato
    corpo = sezione.split("\n*Rivalsa del 4%")[0]
    assert "abrogato dalla L. 113/2026 che ne ha fatto salvi gli effetti" in corpo and "non la regola" in corpo, corpo[-600:]
    ff = open(os.path.join(A, "references", "fiscalita-forfettario.md"), encoding="utf-8").read()
    for atteso in ("rivalsa INPS del 4%", "è un compenso, non un contributo", "integrativo", "**versati**",
                   "rigo LM49", "rigo RP21", "art. 1 c. 64 L. 190/2014, dal 2027 art. 235 c. 1 D.Lgs. 117/2026",
                   "per il forfettario puro quell'eccedenza va persa"):
        assert atteso in ff, f"fiscalita-forfettario.md: manca «{atteso}»"
    # la skill riporta gli stessi numeri della reference
    skill = open(os.path.join(A, "SKILL.md"), encoding="utf-8").read()
    a6 = skill.split("**Pattern A6")[1].split("\n")[0]
    for atteso in (f"€{_it(totali[0.05])}", f"€{_it(totali[0.15])}", "1,9 volte", "44%", "rivalsa del 4%"):
        assert atteso in a6, f"Pattern A6: manca «{atteso}»"
    assert "pattern A1-A6" in skill and "rigo LM49" in skill and "Trattare la rivalsa INPS del 4% come un contributo" in skill
    # revisione T13: i contributi si versano nella sezione INPS dell'F24 con le causali PXX o P10, non con il 1299
    for testo, nome in ((skill, "SKILL.md"), (gs, "previdenza-gestione-separata.md")):
        assert "PXX" in testo and "P10" in testo and "1299" not in testo, f"{nome}: causali F24 della Gestione Separata"

# ══════════════════════ T11: testi unici dal 2027 ══════════════════════

# Norme abrogate o rinumerate dal 1/1/2027 (mappa in it-tax-optimization/references/mappa-nuovo-tuir.md).
# Restano in vigore, e non servono qui: art. 24 c. 11 DL 201/2011, gli altri articoli del D.Lgs.
# 252/2005, art. 34 DPR 601/1973, art. 3 DL 66/2014.
_ART = r"(?i:\bartt?)\."
_NORME_2027 = re.compile(
    _ART + r"\s?\d+[\w-]*(?:[^;\n()]{0,30}?)(?<!nuovo)\s(?:TUIR|DPR 917/1986)\b"
    r"|" + _ART + r"\s?6[78]\b[^;\n()]{0,15}?\bc-(?:bis|ter|quater|quinquies|sexies)\b|\((?i:art)\.\s?44\)"
    r"|D\.\s?Lgs\.\s?461/(?:19)?97|L\.\s?77/1983|26-quinquies|DL 167/1990|D\.\s?Lgs\.\s?472/(?:19)?97"
    r"|D\.\s?Lgs\.\s?74/2000|L\.\s?228/2012|DPR 642/(?:19)?72|" + _ART + r"\s?19\b[^;\n]{0,20}?DL 201/2011|D\.\s?Lgs\.\s?346/(?:19)?90"
    r"|" + _ART + r"\s?(?:17|14 c\.\s?[45]|11 c\.\s?(?:6|4-ter|4-quater|4-quinquies))\b[^;\n()]{0,40}?D\.\s?Lgs\.\s?252/2005"
    r"|" + _ART + r"\s?27\b[^;\n()]{0,30}?DPR 600/(?:19)?73"
    r"|L\.\s?232/2016,?\s?c\.\s?(?:153 e )?158\b|\bc\.\s?158\b[^;\n]{0,10}L\.\s?232/2016"
    r"|L\.\s?190/2014|L\.\s?383/2001|L\.\s?207/2024[^.;\n]{0,10}c\.\s?24\b|1 c\.\s?(?:24|6) L\.\s?207/2024"
    r"|" + _ART + r"\s?11 c\.\s?3 D\.\s?Lgs\.\s?47/2000|D\.\s?Lgs\.\s?47/2000,? art\.\s?11 c\.\s?3\b"
    r"|lett(?:era|\.)\s?c-(?:bis|ter|quater|quinquies|sexies)"
    r"|c\.\s?5-bis,?(?: ultimo periodo,?)? D\.\s?Lgs\.\s?184/1997"
    r"|c\.\s?679-680 L\.\s?160/2019")
# il riferimento dal 2027: «dal 2027», una freccia o il numero di uno dei testi unici (non l'anno nudo,
# che è anche una data)
_SUCCESSORE_2027 = re.compile(r"(?i:dal (?:1/1/|1° gennaio )?2027)|→|TU 2027|117/2026|141/2026|173/2024|174/2024"
                              r"|33/2025|123/2025")


_ABBREVIAZIONI = {"art", "artt", "co", "lett", "conv", "circ", "risp", "par", "cfr", "es", "all", "mod", "fasc",
                   "ris", "lgs", "dpr", "tab", "sez", "cass", "nt", "pag", "ss"}


def _fine_frase(testo, da, a):
    """Posizione della fine della prima frase in testo[da:a] (un punto che non chiude un'abbreviazione)."""
    for f in re.finditer(r"\.\s+(?=[A-Z«])", testo[da:a]):
        parola = re.search(r"(\w+)[)»\]]*$", testo[da:da + f.start()])
        if parola and len(parola.group(1)) > 1 and parola.group(1).lower() not in _ABBREVIAZIONI:
            return da + f.start()
    return a


def _citazioni_scoperte(testo, fino=None):
    """Citazioni di norme che cambiano dal 2027 senza il successore, citazione per citazione.
    Citazioni contigue («art. 67 TUIR, lettera c-sexies») formano un gruppo. Il successore va
    cercato nella parentesi che contiene il gruppo (elenchi delle fonti: «(A, B; dal 2027 a, b)»)
    o, fuori parentesi, tra il gruppo e la citazione successiva, entro la frase. Con `fino`, solo i
    gruppi che iniziano prima di quella posizione (testo di una riga unito alla successiva)."""
    chiusa, pila = {}, []          # apertura → chiusura delle parentesi della riga
    for k, ch in enumerate(testo):
        if ch == "(":
            pila.append(k)
        elif ch == ")" and pila:
            chiusa[pila.pop()] = k
    for k in pila:
        chiusa[k] = len(testo)

    def parentesi(pos):            # la parentesi più interna che contiene pos
        dentro = [(a, c) for a, c in chiusa.items() if a < pos <= c]
        return max(dentro) if dentro else None

    m = list(_NORME_2027.finditer(testo))
    scoperte, i = [], 0
    while i < len(m):
        j = i
        while j + 1 < len(m):
            tra = testo[m[j].end():m[j + 1].start()]
            if len(tra) > 12 or "(" in tra or ")" in tra or _SUCCESSORE_2027.search(tra):
                break
            j += 1
        par = parentesi(m[i].start())
        if par:
            fine = par[1]
        else:
            fine = _fine_frase(testo, m[j].end(), m[j + 1].start() if j + 1 < len(m) else len(testo))
        if (fino is None or m[i].start() < fino) and not _SUCCESSORE_2027.search(testo, m[i].start(), fine):
            scoperte.append(testo[m[i].start():m[j].end()])
        i = j + 1
    return scoperte


def _righe_scoperte(testo, unisci=False):
    """[(numero di riga, citazione)] delle citazioni senza successore. Con `unisci` (commenti e
    docstring degli script, che vanno a capo) ogni riga si legge unita alla successiva: la
    citazione spezzata su due righe si riconosce, e il successore può stare a capo."""
    righe = testo.splitlines()
    errori = []
    for n, riga in enumerate(righe):
        if unisci and n + 1 < len(righe):
            unite = riga.rstrip() + " " + re.sub(r"^\s*#?\s*", "", righe[n + 1])
            errori += [(n + 1, c) for c in _citazioni_scoperte(unite, fino=len(riga.rstrip()))]
        else:
            errori += [(n + 1, c) for c in _citazioni_scoperte(riga)]
    return errori


_RINVIATI_T11 = ()


def _celle_scoperte(path):
    """Le celle di testo di un Excel con citazioni senza il riferimento dal 2027."""
    import openpyxl
    errori = []
    for ws in openpyxl.load_workbook(path).worksheets:
        for row in ws.iter_rows():
            for cella in row:
                if isinstance(cella.value, str) and not cella.value.startswith("="):
                    errori += [f"{os.path.basename(path)}!{ws.title}!{cella.coordinate}: «{c}»"
                               for _, c in _righe_scoperte(cella.value)]
    return errori


@test("T11: ogni norma che cambia dal 2027 è citata anche col testo unico che la sostituisce")
def t_t11_doppie_citazioni():
    # REGRESSIONE F035: dal 1/1/2027 i testi unici abrogano e rinumerano le norme citate; la
    # roadmap chiede la doppia citazione. Riga per riga, su skill, comandi e README.
    # REVISIONE T11: il controllo era per riga (un successore copriva tutte le citazioni della riga)
    # e accettava l'anno nudo; ora è per citazione, anche spezzata su due righe e negli Excel.
    for caso, atteso in (("art. 68 c. 5 TUIR, comunicati entro il 30/6/2027", 1),
                         ("art. 44 TUIR per i proventi, e l'art. 67 TUIR (dal 2027 art. 76)", 1),
                         ("art. 44 e art. 67 TUIR (dal 2027 artt. 46 e 76)", 0),
                         ("Art. 13 co. 3 TUIR, struttura vigente", 1), ("artt. 44-45 e 68 c. 7 TUIR", 1),
                         ("(art. 67 c-sexies)", 1), ("art. 27 c. 4 lett. b DPR 600/73", 1), ("L. 232/2016, c. 158", 1)):
        assert len(_citazioni_scoperte(caso)) == atteso, (caso, _citazioni_scoperte(caso))
    assert _righe_scoperte("coefficiente 48,08%, art. 6 c. 1 D.Lgs.\n    461/97): una minus", unisci=True), "citazione spezzata"
    assert not _righe_scoperte("# fondo pensione (art. 17 D.Lgs. 252/2005; L. 190/2014\n# c. 622, dal 2027 art. 257 c. 10)", unisci=True)
    assert len(_citazioni_scoperte("l'art. 6 c. 1 D.Lgs. 461/97 (conv. L. 89/2014). Dal 2027 art. 306 c. 1")) == 1, "la frase finisce"
    errori = []
    for rel, testo in sorted(_testi_regole().items()):
        if rel.startswith(_RINVIATI_T11) or rel.endswith("mappa-nuovo-tuir.md"):
            continue
        errori += [f"{rel}:{n}: «{c}»" for n, c in _righe_scoperte(testo, unisci=rel.endswith(".py"))]
    import openpyxl
    tmp = tempfile.mkdtemp()
    try:                           # il controllo delle celle trova davvero una cella scoperta
        wb = openpyxl.Workbook()
        wb.active["B3"] = "Detrazione pensionati (art. 13 c. 3 TUIR)"
        wb.save(os.path.join(tmp, "prova.xlsx"))
        assert _celle_scoperte(os.path.join(tmp, "prova.xlsx")) == ["prova.xlsx!Sheet!B3: «art. 13 c. 3 TUIR»"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for cartella, _, files in os.walk(SKILLS):
        for f in files:
            if f.endswith(".xlsx"):
                errori += _celle_scoperte(os.path.join(cartella, f))
    assert not errori, f"{len(errori)} citazioni senza il riferimento dal 2027:\n  " + "\n  ".join(errori[:25])
    # il +€50 dei pensionati: dal 2027 è il c. 4 dell'art. 13, non il 3-bis
    pian = os.path.join(SKILLS, "it-pianificazione")
    for rel in ("SKILL.md", "references/previdenza-obbligatoria.md"):
        for riga in open(os.path.join(pian, rel), encoding="utf-8").read().splitlines():
            if "+€50" in riga and "3-bis" in riga:
                assert "c. 4" in riga, f"it-pianificazione/{rel}: «{riga.strip()[:90]}»"
    tax = os.path.join(SKILLS, "it-tax-optimization")
    mappa = open(os.path.join(tax, "references", "mappa-nuovo-tuir.md"), encoding="utf-8").read()
    assert "## Da verificare" in mappa and mappa.rstrip().endswith("Verificato: 2026-10.*"), "mappa: sezione «Da verificare» e marcatore"
    assert "GU n. 152 del 3/7/2026" in mappa, "mappa: riferimento alla Gazzetta Ufficiale"
    # la regex conosce tutte le norme della colonna «fino al 31/12/2026» della mappa
    for riga in mappa.splitlines():
        celle = [c.strip() for c in riga.strip().strip("|").split("|")]
        if riga.startswith("| ") and len(celle) == 2 and not celle[0].startswith(("Fino al", "---")) \
                and not celle[1].startswith("invariat"):
            assert _NORME_2027.search(celle[0].replace("*", "")), f"mappa: _NORME_2027 non riconosce «{celle[0]}»"
    for riga in ("| art. 68 c. 9-bis TUIR (cripto: costo zero, proventi da detenzione) | art. 77 c. 11 |",
                 "| art. 6 D.Lgs. 461/1997 (amministrato): c. 1 (48,08%) / 1-bis / 2 / 4 / 5 / 6 / 7 | art. 306: c. 1 / 2 / 3 / 5 / 6 / 7 / 8 |"):
        assert riga in mappa, f"mappa: «{riga}»"
    skill = open(os.path.join(tax, "SKILL.md"), encoding="utf-8").read()
    assert "- `references/mappa-nuovo-tuir.md` — " in skill.split("## Riferimenti")[1], "SKILL.md: mappa fuori dall'elenco dei Riferimenti"
    regole = skill.split("## Regole fiscali fondamentali")[1].split("\n### ")[0]
    assert "references/mappa-nuovo-tuir.md" in regole, "SKILL.md: le regole fondamentali non rimandano alla mappa del 2027"


# ══════════════════════ fiscalità e tracker ══════════════════════

@test("netto-pensione: IRPEF 2026, detrazioni e aliquota rendita FP (valori chiusi)")
def t_netto():
    d = os.path.join(SKILLS, "it-pianificazione", "assets")
    sys.path.insert(0, d)
    try:
        m = carica_modulo(os.path.join(d, "netto-pensione.py"))
    finally:
        sys.path.remove(d)
    assert abs(m.irpef_lorda(30_000) - 7_100) < 0.01      # 6.440 + 660 (scaglione 33%, L.199/2025)
    assert abs(m.irpef_lorda(50_000) - 13_700) < 0.01
    assert abs(m.detrazione_pensione(8_500) - 1_955) < 0.01
    assert m.detrazione_pensione(60_000) == 0.0
    assert m.aliquota_rendita_fp(15) == 0.15
    assert abs(m.aliquota_rendita_fp(20) - 0.135) < 1e-9
    assert m.aliquota_rendita_fp(37) == 0.09              # floor
    # valore chiuso: pensione 27.138 → IRPEF 6.241,74 − detr 755,48; addizionali 2,23%
    netto, irpef, addiz = m.netto_pensionato(27_138, 0.0173, 0.005)
    att_irpef = 27_138 * 0.23 - (700 + 1_255 * (28_000 - 27_138) / 19_500)
    assert abs(irpef - att_irpef) < 0.01 and abs(addiz - 27_138 * 0.0223) < 0.01
    assert abs(netto - (27_138 - att_irpef - 27_138 * 0.0223)) < 0.01


@test("netto-pensione: ritenuta del fondo sulla sola quota imponibile della rendita (TFR e dedotti)")
def t_netto_quota_imponibile():
    # Revisione T4: lo script tassava l'intera rendita mentre le reference dicevano «come in netto-pensione.py».
    m = _modulo_previdenza("netto-pensione.py")
    assert m.QUOTA_IMPONIBILE_FP == 1.0, "default prudente: tutta la rendita"
    assert abs(m.rendita_netta_fp(10_000, 37, 0.6) - 10_000 * (1 - 0.09 * 0.6)) < 1e-9
    assert abs(m.rendita_netta_fp(10_000, 20, 1.0) - 10_000 * (1 - 0.135)) < 1e-9
    tmp = tempfile.mkdtemp()
    try:
        out_json = os.path.join(tmp, "n.json")
        rc, out = run_script(asset("it-pianificazione", "netto-pensione.py"), "--set", "QUOTA_IMPONIBILE_FP=0.6",
                             "--set", "ANNI_ISCRIZIONE_FP=37", "--json", out_json)
        assert rc == 0, out[-300:]
        d = json.load(open(out_json, encoding="utf-8"))
        assert d["quota_imponibile_fp"] == 0.6
        for sc in d["scenari"]:
            assert abs(sc["rendita_netta"] - round(sc["rendita_lorda"] * (1 - 0.09 * 0.6), 2)) < 0.011, sc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tv = " ".join(open(os.path.join(SKILLS, "it-pianificazione", "references", "proiezione-tenore-vita.md"),
                       encoding="utf-8").read().split())
    assert "come in netto-pensione.py" not in tv and "QUOTA_IMPONIBILE_FP" in tv, \
        "proiezione-tenore-vita.md: il rimando allo script deve nominare il parametro della quota imponibile"


@test("proiezione-pensione.xlsx: detrazione pensionati = netto-pensione.py (art. 13 c. 3 TUIR)")
def t_excel_detrazione():
    # REGRESSIONE F008: Pubblica!B64 usava una formula inventata (1.880 € fissi oltre 28.000).
    from openpyxl import load_workbook
    orig = asset("it-pianificazione", "proiezione-pensione.xlsx")
    ws = load_workbook(xlsx_ricalcolati()[orig], data_only=True)["Pubblica"]
    cartella = os.path.dirname(orig)
    sys.path.insert(0, cartella)  # netto-pensione importa motore_bootstrap
    try:
        netto = carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    finally:
        sys.path.remove(cartella)
    lorda, detrazione = ws["B61"].value, ws["B64"].value
    attesa = netto.detrazione_pensione(lorda)
    assert abs(detrazione - attesa) < 0.01, f"B64 = {detrazione:.2f} su lorda {lorda:,.0f}, attesa {attesa:.2f}"


@test("parametri previdenziali: nessun valore superato né dato personale dell'autore")
def t_parametri_superati():
    # REGRESSIONE F002/F009/F051: massimale 2025 spacciato per 2026, plafond "era €5.300",
    # "Quota 104" (mai esistita), riferimenti all'autore nelle reference.
    vietati = ("~€120.607", "era €5.300", "Quota 104", "Eugenio", "Calabria", "no, attenzione")
    for base in (SKILLS, os.path.join(ROOT, "commands")):
        for cartella, _, files in os.walk(base):
            for f in files:
                if f.endswith((".md", ".py")):
                    testo = open(os.path.join(cartella, f), encoding="utf-8").read()
                    for v in vietati:
                        assert v not in testo, f"{os.path.relpath(os.path.join(cartella, f), ROOT).replace(os.sep, '/')}: «{v}»"


@test("tracker-secchielli: fogli, formule vive, semaforo demo funzionante")
def t_tracker():
    from openpyxl import load_workbook
    p = asset("it-revisione", "tracker-secchielli.xlsx")
    wb = load_workbook(p)
    for foglio in ("Leggimi", "Impostazioni", "Glide", "Posizioni", "Controllo", "Versamenti"):
        assert foglio in wb.sheetnames, f"foglio mancante: {foglio}"
    assert str(wb["Controllo"]["B5"].value).startswith("=IF") and "SUMIFS" in str(wb["Controllo"]["B5"].value)
    assert len(wb["Posizioni"].data_validations.dataValidation) >= 2, "tendine mancanti"
    wv = load_workbook(p, data_only=True)  # il file è recalcolato: i valori demo devono esserci
    c = wv["Controllo"]
    assert c["G7"].value == "RIBILANCIA", "il semaforo demo (Lungo termine oltre banda) non scatta"
    assert c["G6"].value == "OK" and c["B18"].value and c["B18"].value > 100_000


@test("ponte-pensione: proprietà limite (capitale enorme, spesa zero, RITA copre tutto)")
def t_ponte():
    sc = asset("it-pianificazione", "ponte-pensione.py")
    def prob(*sets):
        rc, out = run_script(sc, *sets)
        assert rc == 0, out[-300:]
        m = re.search(r"PROBABILITÀ di coprire il ponte: ([\d,]+)%", out)
        return _da_it(m.group(1))
    assert prob("--set", "CAPITALE_PONTE=10_000_000.0") == 100.0
    assert prob("--set", "SPESA_ANNUA_PONTE=0.0", "--set", "CAPITALE_PONTE=0.0") == 100.0
    # RITA dall'uscita con rata netta > spesa: il capitale non serve
    assert prob("--set", "CAPITALE_PONTE=0.0", "--set", "ANNI_MAX_RITA=10",
                "--set", "SPESA_ANNUA_PONTE=20000.0") == 100.0
    # e il capitale necessario per confidenza è monotono nel senso giusto: con RITA
    # ordinaria (5 anni) e capitale 0, la probabilità NON può essere 100
    assert prob("--set", "CAPITALE_PONTE=0.0", "--set", "ANNI_MAX_RITA=5") < 100.0
    # REGRESSIONE F056: rendimento reale del fondo a zero → ZeroDivisionError. A r = 0 i
    # versamenti mancati valgono versamento × anni (annuità lineare).
    rc, out = run_script(sc, "--set", "RENDIMENTO_FP_REALE=0.0", "--set", "VERSAMENTO_FP_ANNUO=1000.0",
                         "--set", "COEFF_TRASFORMAZIONE=0.05")
    assert rc == 0, out[-300:]
    anni = int(re.search(r"\((\d+) anni di contributi in meno", out).group(1))
    assert euro(out, "Rendita fondo:") == 50 * anni, "rendita persa a r = 0 ≠ versamento × anni × coeff."


@test("obiettivi: il fondo pensione al plafond di €5.300 presuppone nessun contributo del datore (plafond condiviso)")
def t_obiettivi_plafond_condiviso():
    # Nota del § 4 dell'handoff (dopo T4 e T8): «€5.300 al 33%» vale solo senza contributo del datore,
    # che conta nel plafond insieme al dovuto del lavoratore (art. 8 c. 4 D.Lgs. 252/2005).
    cartella = os.path.join(SKILLS, "it-pianificazione-obiettivi")
    for rel in ("SKILL.md", "references/asset-location.md", "assets/asset-location-optimizer.py"):
        testo = open(os.path.join(cartella, rel), encoding="utf-8").read()
        for par in testo.split("\n\n"):
            if re.search(r"5\.300|CONTRIBUTO_ANNUO_FP = 5300", par):
                assert "datore" in par, f"{rel}: €5.300 senza dire che il plafond è condiviso col datore: {par.strip()[:90]}"
    rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"))
    assert rc == 0 and re.search(r"plafond[^\n]*datore", out), "lo stdout deve ricordare il plafond condiviso"
    # oltre il plafond niente deduzione: con 8.000 €/anno il risparmio IRPEF è quello di 5.300 (revisione)
    al = _modulo_obiettivi("asset-location-optimizer.py")
    def driver(*sets):
        rc, out = run_script(asset("it-pianificazione-obiettivi", "asset-location-optimizer.py"),
                             "--set", "REINVESTI_RISPARMIO_IRPEF=False", *sets)
        assert rc == 0, out[-300:]
        return out, float(re.search(r"Driver: la deduzione IRPEF \(€([\d.]+)\)", out).group(1).replace(".", ""))
    out8, d8 = driver("--set", "CONTRIBUTO_ANNUO_FP=8000")
    _, d53 = driver("--set", "CONTRIBUTO_ANNUO_FP=5300")
    atteso = 5_300 * al.ALIQUOTA_IRPEF_MARGINALE * al.ANNI_A_PENSIONE
    assert abs(d8 - atteso) <= 1 and abs(d53 - atteso) <= 1, f"deduzione oltre il plafond: {d8} e {d53}, attesi {atteso:,.0f}"
    assert "dedotti solo €5.300/anno" in out8


@test("ponte-pensione: serie storica deflazionata anno per anno con la CPI USA, come il decumulo")
def t_ponte_reale():
    # Nota del § 4 dell'handoff (dopo T8): il ponte confrontava rendimenti NOMINALI in dollari con una
    # spesa in euro di oggi. Sui default la probabilità scende da circa 44% a circa 21%.
    righe = open(asset("it-pianificazione", "rendimenti-storici.csv"), encoding="utf-8").read().splitlines()
    dati = {int(r.split(",")[0]): [float(x) / 100 for x in r.split(",")[1:]] for r in righe if r and r[0].isdigit()}
    mod = _modulo_previdenza("ponte-pensione.py")
    assert mod.INFLAZIONE is None and mod.INFLAZIONE_RIPIEGO == 0.02
    peso = mod.PESO_AZIONARIO_PONTE
    port = mod.rendimenti_reali_ponte()
    for anno in (1974, 1980, 2008, 2022):
        az, ob, inf = dati[anno]
        atteso = peso * ((1 + az) / (1 + inf) - 1) + (1 - peso) * ((1 + ob) / (1 + inf) - 1)
        assert abs(port[anno - 1928] - atteso) < 1e-12, f"{anno}: reale {port[anno - 1928]:.4f}, atteso {atteso:.4f}"
    mod.INFLAZIONE = 0.02  # override esplicito: inflazione costante
    az, ob, _ = dati[1974]
    assert abs(mod.rendimenti_reali_ponte()[1974 - 1928] - (peso * ((1 + az) / 1.02 - 1) + (1 - peso) * ((1 + ob) / 1.02 - 1))) < 1e-12
    # valore chiuso sui default (seed 42): la serie reale, non quella nominale
    rc, out = run_script(asset("it-pianificazione", "ponte-pensione.py"))
    assert rc == 0, out[-300:]
    prob = _da_it(re.search(r"PROBABILITÀ di coprire il ponte: ([\d,]+)%", out).group(1))
    assert prob == PROB_PONTE_DEFAULT, f"probabilità sui default {prob}% ≠ {PROB_PONTE_DEFAULT}%"
    assert "CPI" in out, "lo stdout deve dire con quale inflazione è deflazionata la serie"


PROB_PONTE_DEFAULT = 21.1


@test("pensione: la serie storica è dichiarata nominale in dollari, non «reale», in script, SKILL e reference")
def t_serie_pensione_nominale():
    # Nota del § 4 dell'handoff (critica dell'audit a T8): montecarlo-pensione e it-pianificazione
    # chiamavano «reale» una serie nominale in USD.
    for rel in ("assets/montecarlo-pensione.py", "SKILL.md", "references/montecarlo-pensione.md"):
        testo = " ".join(open(os.path.join(SKILLS, "it-pianificazione", rel), encoding="utf-8").read().split())
        assert "serie storica reale" not in testo and "FORMA reale" not in testo, f"{rel}: serie storica detta reale"
        assert re.search(r"nominale in dollari", testo, re.I) and "ricentrat" in testo, \
            f"{rel}: dire che la serie è nominale in dollari e che se ne usa solo la forma (media ricentrata)"
    # senza ricentratura la serie si deflaziona: mai la media nominale in dollari contro euro di oggi
    import numpy as np
    mc = _modulo_previdenza("montecarlo-pensione.py")
    righe = open(asset("it-pianificazione", "rendimenti-storici.csv"), encoding="utf-8").read().splitlines()
    dati = np.array([[float(x) / 100 for x in r.split(",")[1:]] for r in righe if r and r[0].isdigit()])
    az, ob, inf = dati[:, 0], dati[:, 1], dati[:, 2]
    w = mc.FP_PESO_AZIONARIO
    assert abs(mc.serie_portafoglio(az, ob).mean() - mc.FP_RENDIMENTO_ATTESO_REALE) < 1e-12, "media ricentrata"
    mc.RICENTRA_MEDIA = False
    reale = w * ((1 + az) / (1 + inf) - 1) + (1 - w) * ((1 + ob) / (1 + inf) - 1)
    assert np.allclose(mc.serie_portafoglio(az, ob), reale, atol=1e-12), "RICENTRA_MEDIA=False: serie non deflazionata"


@test("cruscotto TWR: ultima riga dinamica (5 o 14 rilevazioni), righe vuote senza −100%")
def t_twr_dinamico():
    # REGRESSIONE F049: il foglio funzionava solo con 13 righe esatte (meno → −100%,
    # di più → TWR, XIRR e flusso terminale fermi alla riga 18).
    import datetime
    from openpyxl import load_workbook
    mod = ricalcolatore()
    tmp = tempfile.mkdtemp()
    try:
        orig = asset("it-revisione", "cruscotto-patrimoniale.xlsx")
        corta, lunga = os.path.join(tmp, "corta.xlsx"), os.path.join(tmp, "lunga.xlsx")
        wb = load_workbook(orig)
        for r in range(11, 19):  # compilati solo i primi 5 mesi
            for col in "ABC":
                wb["Rendimento TWR"][f"{col}{r}"] = None
        wb.save(corta)
        wb = load_workbook(orig)
        ws = wb["Rendimento TWR"]
        ws["A19"], ws["B19"], ws["C19"] = datetime.datetime(2026, 2, 1), 90500, 750
        wb.save(lunga)
        out_corta, out_lunga = mod.ricalcola([corta, lunga], os.path.join(tmp, "out"))
        c = load_workbook(out_corta, data_only=True)["Rendimento TWR"]
        assert c["I5"].value == 5, f"rilevazioni contate: {c['I5'].value!r}"
        assert abs(c["I6"].value - (c["E10"].value - 1)) < 1e-9, "TWR non legge l'ultima riga compilata"
        assert isinstance(c["I9"].value, float), f"XIRR su 5 righe: {c['I9'].value!r}"
        for r in range(11, 19):
            for col in "DEF":
                assert c[f"{col}{r}"].value in (None, ""), f"{col}{r} = {c[f'{col}{r}'].value!r} su riga vuota"
        lw = load_workbook(out_lunga, data_only=True)["Rendimento TWR"]
        assert lw["I5"].value == 14 and abs(lw["I6"].value - (lw["E19"].value - 1)) < 1e-9, "la 14ª riga non entra"
        assert lw["F18"].value == -750 and lw["F19"].value == -750 + 90500, "flusso terminale non spostato"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("cruscotto: Leggimi, Sintesi con soglia per priorità, bande 5/25, costi e riga ISC")
def t_cruscotto_revisione():
    # REGRESSIONE F064 (soglie fisse 70/50), F030 (banda ±5 uguale per tutte le classi),
    # F050 (nessun controllo dei costi), F049 (limiti non dichiarati).
    from openpyxl import load_workbook
    wb = load_workbook(xlsx_ricalcolati()[asset("it-revisione", "cruscotto-patrimoniale.xlsx")], data_only=True)
    assert wb.sheetnames[0] == "Leggimi", f"fogli: {wb.sheetnames}"
    assert any("120" in str(c.value) for r in wb["Leggimi"].iter_rows() for c in r), "Leggimi senza i limiti"
    s = wb["Sintesi"]
    assert (s["G5"].value, s["H5"].value) == ("Priorità", "Soglia"), (s["G5"].value, s["H5"].value)
    assert s["F6"].value == "On track" and s["F7"].value == "A rischio", (s["F6"].value, s["F7"].value)
    a = wb["Allocazione"]
    assert a["F5"].value == 0.05 and abs(a["F7"].value - 0.0375) < 1e-12, (a["F5"].value, a["F7"].value)
    assert str(a["E9"].value).startswith("Sottopeso"), f"alternativi 0% vs target 5%: {a['E9'].value!r}"
    an = wb["Andamento"]
    etichette = {str(an[f"A{r}"].value): r for r in range(1, 40) if an[f"A{r}"].value}
    assert any(e.startswith("COSTI DELL'ANNO") for e in etichette), "blocco costi assente"
    bollo = next(r for e, r in etichette.items() if e.startswith("Bollo"))
    assert abs(an[f"B{bollo}"].value - 88000 * 0.002) < 1e-9, f"bollo: {an[f'B{bollo}'].value!r}"
    assert any("ISC" in str(wb["Azioni"][f"A{r}"].value) for r in range(5, 12)), "manca la riga demo sull'ISC"


@test("bande di ribilanciamento: regola 5/25 in cruscotto, tracker e IPS")
def t_bande_5_25():
    # REGRESSIONE F030: stesso portafoglio «in banda» nel cruscotto e fuori banda nello script.
    from openpyxl import load_workbook
    def formula(nome, foglio, cella):
        return str(load_workbook(asset("it-revisione", nome))[foglio][cella].value)
    assert "MIN($B$12" in formula("cruscotto-patrimoniale.xlsx", "Allocazione", "F5")
    assert "MIN(Impostazioni!$B$14" in formula("tracker-secchielli.xlsx", "Controllo", "F15")
    assert "MIN(0.05" in formula("investment-policy-statement.xlsx", "IPS", "C21")


@test("revisione: costi dell'anno nel metodo e nel template, nessun percorso di sandbox")
def t_revisione_testi():
    cartella = os.path.join(SKILLS, "it-revisione")
    for rel in ("references/metodo-revisione.md", "assets/template-revisione.md"):
        assert "Costi dell'anno" in open(os.path.join(cartella, rel), encoding="utf-8").read(), rel
    for nome in sorted(os.listdir(SKILLS)):
        f = os.path.join(SKILLS, nome, "SKILL.md")
        if os.path.exists(f):
            assert "/mnt/skills" not in open(f, encoding="utf-8").read(), f"{nome}/SKILL.md cita recalc.py del sandbox claude.ai"


@test("revisione: spazio deducibile residuo del fondo (plafond − datore − dovuto) e perdita sui non dedotti non comunicati")
def t_revisione_spazio_deducibile():
    # Nota del § 4 dell'handoff (T10 dopo T4): la revisione di fine anno deve dire quanto resta
    # deducibile e quanto costa non comunicare i non dedotti.
    for rel in ("skills/it-revisione/SKILL.md", "skills/it-revisione/references/metodo-revisione.md",
                "skills/it-revisione/assets/template-revisione.md"):
        testo = " ".join(open(os.path.join(ROOT, rel), encoding="utf-8").read().split())
        assert "spazio deducibile residuo" in testo, f"{rel}: manca lo spazio deducibile residuo"
        assert "max(0, €5.300 − datore − dovuto − volontari già versati nell'anno)" in testo, \
            f"{rel}: lo spazio residuo è max(0, plafond − datore − dovuto − volontari già versati)"
        assert "forfettario" in testo and "altri redditi IRPEF" in testo, f"{rel}: manca il caso del forfettario"
        assert re.search(r"non dedott[^.]*9-15%[^.]*23%", testo), \
            f"{rel}: perdita sui non dedotti non comunicati: 9-15%, 23% con anticipazioni e riscatti per altre cause"


@test("scadenze di fine anno: ovunque c'è il fondo pensione c'è anche la comunicazione dei non dedotti")
def t_non_dedotti():
    # REGRESSIONE F020: senza comunicazione al fondo entro il 31/12 dell'anno successivo,
    # i contributi non dedotti vengono tassati di nuovo in uscita.
    from openpyxl import load_workbook
    for rel in ("skills/it-revisione/SKILL.md", "skills/it-revisione/references/metodo-revisione.md",
                "skills/it-revisione/assets/template-revisione.md",
                "skills/it-revisione/references/investment-policy-statement.md",
                "skills/it-revisione/assets/genera-ips.py",
                "skills/it-pianificazione-autonomi/references/fiscalita-forfettario.md"):
        assert "non dedott" in open(os.path.join(ROOT, rel), encoding="utf-8").read(), f"{rel}: manca la comunicazione"
    for nome, foglio, cella in (("cruscotto-patrimoniale.xlsx", "Azioni", "A2"),
                                ("investment-policy-statement.xlsx", "IPS", "A47")):
        testo = load_workbook(asset("it-revisione", nome))[foglio][cella].value
        assert "non dedott" in testo, f"{nome} {foglio}!{cella}: manca la comunicazione"


@test("autonomi: artigiani e commercianti fuori perimetro, casse CIPAG ed ENPAM aggiornate")
def t_autonomi_perimetro():
    # REGRESSIONE F016/F038/F009: artigiani-commercianti accettati e trattati come Gestione
    # Separata; CIPAG integrativo al 4%; ENPAM senza aliquota di Quota B; soglie superate.
    cartella = os.path.join(SKILLS, "it-pianificazione-autonomi")
    skill = open(os.path.join(cartella, "SKILL.md"), encoding="utf-8").read()
    assert "/ artigiani-commercianti" not in skill, "artigiani-commercianti ancora tra i tipi di cassa in input"
    assert re.search(r"description:[^\n]*artigian", skill), "description senza l'esclusione di artigiani e commercianti"
    comando = open(os.path.join(ROOT, "commands", "pensione-autonomi.md"), encoding="utf-8").read()
    assert "artigian" in comando, "il comando non esclude artigiani e commercianti"
    casse = open(os.path.join(cartella, "references", "casse-professionali.md"), encoding="utf-8").read()
    cipag = next(r for r in casse.splitlines() if r.startswith("| **CIPAG**"))
    enpam = next(r for r in casse.splitlines() if r.startswith("| **ENPAM**"))
    assert "5%" in cipag and "Verificato: 2026-10" in cipag, f"riga CIPAG: {cipag[:120]}"
    assert "19,5" in enpam and "Verificato: 2026-10" in enpam, f"riga ENPAM: {enpam[:120]}"
    ff = open(os.path.join(cartella, "references", "fiscalita-forfettario.md"), encoding="utf-8").read()
    for testo, rel in ((skill, "SKILL.md"), (ff, "fiscalita-forfettario.md")):
        avvisi = [r for p in testo.split("\n\n") for r in p.splitlines() if "artigian" in r and re.search(r"coefficient\w* (?:di redditività )?del \d+%", r)]
        assert avvisi, f"{rel}: manca l'avviso su artigiani e commercianti accanto ai coefficienti"
        for avviso in avvisi:
            for coeff in ("40%", "54%", "62%", "86%"):
                assert coeff in avviso, f"{rel}: l'avviso «{avviso.strip()[:60]}…» non cita il coefficiente {coeff}"
    gs = open(os.path.join(cartella, "references", "previdenza-gestione-separata.md"), encoding="utf-8").read()
    assert "Σ (reddito_anno × 0,25)" in gs and "0,2607) rivalutato" not in gs, "Gestione Separata: a montante va il 25% IVS"
    assert "× 0,25 fino al pensionamento" in skill, "SKILL.md: montante al 26,07% invece del 25% di IVS"
    for rel, testo in _file_testo(cartella, os.path.join(SKILLS, "it-pianificazione"), os.path.join(ROOT, "commands")):
        for riga in testo.splitlines():
            assert not re.search(r"aliquota 26,07% vs 33%|separata ~0,2607", riga), f"{rel}: 26,07% come aliquota del montante: {riga.strip()[:100]}"
    for superato in ("1,5× assegno sociale", "considerabile anche la rendita della complementare"):
        assert superato not in gs, f"previdenza-gestione-separata.md: «{superato}»"


# ═══════════════════════════ T15: capitale umano ═══════════════════════════

CU = ("it-pianificazione-obiettivi", "capitale-umano.py")


@test("T15 capitale umano: valori chiusi della valutazione")
def t_cu_valutazione():
    m = carica_modulo(asset(*CU))
    # rendita: g = 0, frazione 1, ν = 0 → formula chiusa
    assert abs(m.valore_capitale_umano(32000, 0, 32, 0.01, 0, 1) - 32000 * (1 - 1.01 ** -32) / 0.01) < 0.01
    assert m.valore_capitale_umano(32000, 0.01, 0, 0.01, 0.03, 1) == 0
    assert abs(m.frazione_lavorata(0.08, 0.5, 0.6) - 0.984) < 1e-12
    assert abs(m.valore_pensione(18000, 32, 55, 0.01, 0.0075) - 194248.56) < 0.01
    assert m.quota_azionaria_effettiva(0.3, 1) == 1 and abs(m.quota_azionaria_effettiva(0.3, 0.5) - 0.65) < 1e-12
    # invarianti: il capitale umano decresce con ν e con p_u, cresce con g
    base = m.valore_capitale_umano(35000, 0.01, 32, 0.01, 0.03, 0.984)
    assert abs(base - 705036.01) < 0.01, base
    assert m.valore_capitale_umano(35000, 0.01, 32, 0.01, 0.04, 0.984) < base
    assert m.valore_capitale_umano(35000, 0.01, 32, 0.01, 0.03, m.frazione_lavorata(0.16, 0.5, 0.6)) < base
    assert m.valore_capitale_umano(35000, 0.02, 32, 0.01, 0.03, 0.984) > base


@test("T15 capitale umano: profili con fonte, natura e valori plausibili")
def t_cu_profili():
    m = carica_modulo(asset(*CU))
    p = m.carica_profili()
    assert p == m.carica_profili(asset("it-pianificazione-obiettivi", "profili-capitale-umano.csv"))
    assert set(p) == {"pubblico", "privato_stabile", "privato_ciclico", "finanza", "autonomo", "imprenditore"}, set(p)
    assert p["privato_ciclico"]["quota_azionaria_hc"] == 0.30 and p["privato_ciclico"]["nu"] == 0.03
    assert p["finanza"]["settore_default"] == "Financials"
    for nome, r in p.items():
        assert r["fonte"].strip() and r["natura"].strip(), nome
        assert 0 <= r["quota_azionaria_hc"] <= 1 and 0 <= r["nu"] <= 0.10 and -1 <= r["rho"] <= 1, nome
        assert 0 <= r["sigma_h"] <= 0.5 and 0 <= r["p_u"] <= 0.5 and 0 <= r["sostituzione_naspi"] <= 1, nome
        assert r["settore_default"] in (None, *m.SETTORI_GICS), nome
    e = m.profilo_effettivo({"profilo": "privato_ciclico", "override": {"p_u": 0.08}}, p)
    assert e["p_u"] == 0.08 and p["privato_ciclico"]["p_u"] == 0.05   # l'override non tocca la tabella


@test("T15 capitale umano: pesi MSCI ACWI della scheda del 30/10/2026, marcatore «Verificato» obbligatorio")
def t_cu_pesi_mondo():
    m = carica_modulo(asset(*CU))
    assert m.PESI_MONDO == {
        "Information Technology": 0.3118, "Financials": 0.1663, "Industrials": 0.1023, "Health Care": 0.0936,
        "Consumer Discretionary": 0.0857, "Communication Services": 0.0704, "Consumer Staples": 0.0509,
        "Energy": 0.0449, "Materials": 0.0345, "Utilities": 0.0244, "Real Estate": 0.0153}, m.PESI_MONDO
    sorgente = open(asset(*CU), encoding="utf-8").read()
    commento = sorgente.split("PESI_MONDO = {")[0][-600:]
    assert "30/10/2026" in commento and re.search(r"Verificato: \d{4}-\d{2}", commento), commento
    assert "it-pianificazione-obiettivi/assets/capitale-umano.py" in OBBLIGATI_FRESHNESS


def _cu(*args, cwd=None):
    return run_script_split(asset(*CU), *args, cwd=cwd)


def _cu_esempio():
    return json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), encoding="utf-8"))


def _scrivi_json(path, dati):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dati, f)
    return path


@test("T15 capitale umano: bilancio, esposizione ed equivalenza sull'esempio")
def t_cu_bilancio():
    tmp = tempfile.mkdtemp()
    try:
        out_json = os.path.join(tmp, "cu.json")
        rc, so, se = _cu("--json", out_json, cwd=tmp)
        assert rc == 0 and "dati d'esempio" in so, se[-300:]
        j = json.load(open(out_json, encoding="utf-8"))
        b = j["bilancio"]
        assert abs(b["HC"] - 705036.01) < 0.01 and abs(b["PP"] - 194248.56) < 0.01 and b["F"] == 113000, b
        assert abs(j["esposizione_finanziaria"] - 0.610619) < 1e-5 and abs(j["esposizione_totale"] - 0.277107) < 1e-5
        assert j["equivalenza"] is None
        m = carica_modulo(asset(*CU))
        assert m.equivalenza(0.5, b)["limite"] == "max" and m.equivalenza(0.5, b)["x"] == 1
        assert m.equivalenza(0.1, b)["limite"] == "min" and m.equivalenza(0.1, b)["x"] == 0
        assert abs(m.equivalenza(0.25, b)["x"] - 0.361781) < 1e-5
        assert "calcolo, non target" in m.equivalenza(0.25, b)["messaggio"]
        # s = 0 con un portafoglio azionario: esposizione totale < finanziaria
        dati = _cu_esempio()
        dati["persona"]["override"]["quota_azionaria_hc"] = 0
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "s0.json"), dati), "--json", out_json, cwd=tmp)
        j = json.load(open(out_json, encoding="utf-8"))
        assert rc == 0 and j["esposizione_totale"] < j["esposizione_finanziaria"], se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T15 capitale umano: dati incoerenti respinti con rc 1, casi limite gestiti")
def t_cu_errori():
    tmp = tempfile.mkdtemp()
    def con(modifica):
        d = _cu_esempio()
        modifica(d)
        return _scrivi_json(os.path.join(tmp, "d.json"), d)
    try:
        for modifica, atteso in [
            (lambda d: d["persona"].update(profilo="astronauta"), "profilo"),
            (lambda d: d["persona"].update(eta=95), "eta_fine"),
            (lambda d: d["persona"].update(eta_pensione=30), "eta_pensione"),
            (lambda d: d["fondo_pensione"].update(quota_azionaria=60), "quota"),
            (lambda d: d.update(liquidita=-1), "negativ"),
            (lambda d: d.update(persone=[d.pop("persona")]), "dentro ciascuna persona"),
            (lambda d: d["persona"].update(tfr_nel_fondo="sì"), "tfr_nel_fondo"),
        ]:
            rc, so, se = _cu("--dati", con(modifica), cwd=tmp)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and atteso in se, (atteso, rc, se[-200:])
        # portafoglio vuoto con l'equivalenza richiesta: niente divisione per zero
        def vuoto(d):
            d.update(posizioni=[], liquidita=0, esposizione_totale_desiderata=0.3)
        rc, so, se = _cu("--dati", con(vuoto), "--json", os.path.join(tmp, "o.json"), cwd=tmp)
        assert rc == 0, se[-300:]
        j = json.load(open(os.path.join(tmp, "o.json"), encoding="utf-8"))
        assert j["equivalenza"]["x"] is None and "nessun portafoglio" in j["equivalenza"]["messaggio"]
        # asset_class sconosciuta: non azionaria, con un avviso che la nomina
        rc, so, se = _cu("--dati", con(lambda d: d["posizioni"].append({"asset_class": "oro", "valore": 5000})), cwd=tmp)
        assert rc == 0 and "oro" in so and "non azionari" in so, so[-400:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T15 capitale umano: proiezione, fascia Monte Carlo e caso di Ibbotson")
def t_cu_proiezione():
    m = carica_modulo(asset(*CU))
    dati = _cu_esempio()
    prof = m.profilo_effettivo(dati["persona"], m.carica_profili())
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000}
    p = m.proiezione(dati, prof, c, None, 500, 7)
    righe = {r["eta"]: r for r in p["anni"]}
    assert min(righe) == 35 and max(righe) == 72, sorted(righe)[:3]
    hc = [righe[e]["HC"] for e in range(35, 68)]
    assert all(a > b for a, b in zip(hc, hc[1:])) and righe[67]["HC"] == 0 and righe[70]["HC"] == 0
    assert righe[66]["PP"] > righe[35]["PP"] and righe[72]["PP"] < righe[67]["PP"]
    assert all(r["p10"] <= r["p50"] <= r["p90"] for r in p["anni"])
    assert p == m.proiezione(dati, prof, c, None, 500, 7)                      # riproducibile col seme
    # ρ = σ_h = 0 e σ_S = 0: nessuna dispersione, fascia sul deterministico
    m.SIGMA_AZ = 0.0
    piatto = dict(prof, rho=0.0, sigma_h=0.0)
    for r in m.proiezione(dati, piatto, c, None, 200, 7)["anni"]:
        assert abs(r["p10"] - r["p90"]) < 1e-9 and abs(r["p50"] - r["esposizione"]) < 1e-9, r
    m.SIGMA_AZ = 0.18
    # glide path più corto della proiezione: si tiene l'ultima quota, dicendolo
    g = m.proiezione(dati, prof, c, [0.6, 0.5, 0.4], 200, 7)
    assert any("più corto" in a for a in g["avvisi"])
    # già in pensione
    pens = _cu_esempio()
    pens["persona"].update(eta=68, netto_annuo=0, tfr_annuo=0)
    r = m.proiezione(pens, prof, dict(c), None, 200, 7)
    assert r["eta_sorpasso"] is None and all(x["HC"] == 0 for x in r["anni"])
    # Ibbotson et al. 2007, fig. 2.3: (HC + PP)/W ≈ 94% a 25 anni (tolleranza larga: letto da un grafico)
    ib = {"persona": {"profilo": "pubblico", "eta": 25, "eta_pensione": 65, "netto_annuo": 50000, "crescita_reale": 0,
                      "tfr_annuo": 0, "contributo_datore_fp": 0, "quota_reddito_azioni_datore": 0,
                      "override": {"p_u": 0, "nu": 0.04}},
          "pensione": {"netta_annua": 10000, "eta_fine": 85}, "posizioni": [], "liquidita": 50000,
          "fondo_pensione": {"valore": 0, "quota_azionaria": 0}, "tfr_maturato_azienda": 0, "risparmio_annuo": 5000}
    pi = m.profilo_effettivo(ib["persona"], m.carica_profili())
    b = m.bilancio(ib, pi, {"R_F": 0.02, "NU_PENSIONE": 0.04, "ETA_FINE": 85, "ETA_PENSIONE": 65, "PENSIONE_NETTA": 10000})
    assert 0.92 <= (b["HC"] + b["PP"]) / b["W"] <= 0.96, (b["HC"], b["PP"], b["W"])


@test("T15 capitale umano: sovrapposizione settoriale e CSV da Excel italiano")
def t_cu_settore():
    m = carica_modulo(asset(*CU))
    assert set(m.PESI_MONDO) == set(m.SETTORI_GICS) and 0.99 <= sum(m.PESI_MONDO.values()) <= 1.01
    tmp = tempfile.mkdtemp()
    try:
        p = os.path.join(tmp, "comp.csv")
        with open(p, "w", encoding="utf-8-sig") as f:              # BOM, «;» e percento con la virgola
            f.write("strumento;settore;peso\nA;Information Technology;50,0\nA;Financials;50,0\n"
                    "B;Health Care;1,0\n")
        comp = m.leggi_composizione(p)
        assert comp == {"A": {"Information Technology": 0.5, "Financials": 0.5}, "B": {"Health Care": 1.0}}, comp
        pos = [{"asset_class": "azionario", "valore": 30000, "strumento": "A"},
               {"asset_class": "azionario", "valore": 10000, "strumento": "B"},
               {"asset_class": "azionario", "valore": 10000, "strumento": "C"}]
        s = m.sovrapposizione(pos, comp, "Information Technology", 40000, 60000,
                              {**m.PESI_MONDO, "Information Technology": 0.25})
        assert abs(s["quota_settore_fin"] - 15000 / 40000) < 1e-12 and s["mancanti"] == ["C"], s
        assert abs(s["esposizione_combinata"] - (40000 * 0.375 + 60000) / 100000) < 1e-12
        assert abs(s["rapporto"] - 1.5) < 1e-12 and s["sovrappeso"] is False
        # l'esempio del plugin passa da riga di comando
        rc, so, se = run_script_split(asset(*CU), "--composizione",
                                      asset("it-pianificazione-obiettivi", "esempio-composizione.csv"), cwd=tmp)
        assert rc == 0 and "4. SOVRAPPOSIZIONE" in so, se[-300:]
        with open(p, "w", encoding="utf-8") as f:
            f.write("strumento;settore;peso\nA;Tecnologia;100\n")
        rc, so, se = run_script_split(asset(*CU), "--composizione", p, cwd=tmp)
        assert rc == 1 and "Information Technology" in se, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T15 capitale umano: sensibilità ordinata e catena --from dagli script previdenziali")
def t_cu_sensibilita_catena():
    m = carica_modulo(asset(*CU))
    dati = _cu_esempio()
    prof = m.profilo_effettivo(dati["persona"], m.carica_profili())
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000}
    righe = m.sensibilita(dati, prof, c)
    assert {r["parametro"] for r in righe} == {"s", "nu", "g", "p_u", "r_f"} and len(righe) == 9, righe
    ampiezze = []
    for r in righe:
        if not ampiezze or ampiezze[-1][0] != r["parametro"]:
            ampiezze.append([r["parametro"], 0])
        ampiezze[-1][1] = max(ampiezze[-1][1], abs(r["delta"]))
    assert [a[1] for a in ampiezze] == sorted((a[1] for a in ampiezze), reverse=True), ampiezze
    assert len(ampiezze) == 5, "le varianti dello stesso parametro devono essere adiacenti"
    assert next(r for r in righe if r["parametro"] == "nu" and r["variante"] == "+1,5 punti")["HC"] < m.bilancio(dati, prof, c)["HC"]
    tmp = tempfile.mkdtemp()
    try:
        A = "it-pianificazione"
        assert run_script(asset(A, "proiezione-inps.py"), "--json", os.path.join(tmp, "inps.json"), cwd=tmp)[0] == 0
        assert run_script(asset(A, "netto-pensione.py"), "--json", os.path.join(tmp, "netto.json"), cwd=tmp)[0] == 0
        senza = _cu_esempio()
        senza["persona"].pop("eta_pensione")
        senza.pop("pensione")
        p = _scrivi_json(os.path.join(tmp, "d.json"), senza)
        rc, so, se = run_script_split(asset(*CU), "--dati", p, "--from", os.path.join(tmp, "inps.json"),
                                      "--from", os.path.join(tmp, "netto.json"), "--json", os.path.join(tmp, "cu.json"), cwd=tmp)
        assert rc == 0, se[-300:]
        j = json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8"))
        inps = json.load(open(os.path.join(tmp, "inps.json"), encoding="utf-8"))
        netto = json.load(open(os.path.join(tmp, "netto.json"), encoding="utf-8"))
        assert j["profilo_usato"]["eta_pensione"] == int(inps["eta_pensionamento"]), j["profilo_usato"]
        assert j["profilo_usato"]["pensione_netta"] == netto["netto_pensione_inps"]
        assert j["sensibilita"] and len(j["sensibilita"]) == 9
        # --set prevale su --dati
        rc, so, se = run_script_split(asset(*CU), "--set", "ETA_PENSIONE=70", "--json", os.path.join(tmp, "cu.json"), cwd=tmp)
        assert rc == 0 and json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8"))["profilo_usato"]["eta_pensione"] == 70
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T15 capitale umano: input realistici dalla revisione finale (età frazionarie, CSV da Excel, --from scartato)")
def t_cu_revisione_finale():
    m = carica_modulo(asset(*CU))
    tmp = tempfile.mkdtemp()
    def con(modifica, nome="d.json"):
        d = _cu_esempio()
        modifica(d)
        return _scrivi_json(os.path.join(tmp, nome), d)
    try:
        # età frazionarie (proiezione-inps.py le accetta): arrotondate per difetto, senza traceback
        rc, so, se = _cu("--dati", con(lambda d: d["persona"].update(eta=35.5, eta_pensione=67.5)), cwd=tmp)
        assert rc == 0 and "Traceback" not in se and "per difetto" in so, (rc, se[-300:])
        # la frase della diagnosi 2 nomina il blocco più grande: per un pensionato è la pensione
        def pensionato(d):
            d["persona"].update(eta=68, netto_annuo=0, tfr_annuo=0)
        rc, so, se = _cu("--dati", con(pensionato), cwd=tmp)
        assert rc == 0 and "gli somiglia" not in so and "capitale pensionistico" in so.split("2. ESPOSIZIONE")[1].split("3. ")[0], so[-900:]
        # CSV da Excel italiano: righe «;;», «;» finale, cp1252 con accenti, celle in percento
        comp = os.path.join(tmp, "comp.csv")
        with open(comp, "w", encoding="cp1252") as f:
            f.write("strumento;settore;peso;\nETF Società;Information Technology;60,0%;\n"
                    "ETF Società;Financials;40,0%;\n;;;\n")
        assert m.leggi_composizione(comp) == {"ETF Società": {"Information Technology": 0.6, "Financials": 0.4}}
        # --dati che scavalca un valore letto con --from: lo dice
        A = "it-pianificazione"
        assert run_script(asset(A, "netto-pensione.py"), "--json", os.path.join(tmp, "netto.json"), cwd=tmp)[0] == 0
        rc, so, se = _cu("--from", os.path.join(tmp, "netto.json"), cwd=tmp)
        assert rc == 0 and "togli la chiave" in so, so[:900]
        # nessuna composizione che combaci: niente esposizione combinata fittizia; nomi confrontati senza spazi
        pos = [{"asset_class": "azionario", "valore": 1000, "strumento": " A "}]
        z = m.sovrapposizione(pos, {"B": {"Financials": 1.0}}, "Financials", 0, 500, m.PESI_MONDO)
        assert z["quota_settore_fin"] is None and z["esposizione_combinata"] is None, z
        z = m.sovrapposizione(pos, {"A": {"Financials": 1.0}}, "Financials", 1000, 500, m.PESI_MONDO)
        assert z["quota_settore_fin"] == 1.0, z
        # override fuori dominio: ERRORE pulito, e nessun pezzo di report prima dell'errore
        rc, so, se = _cu("--dati", con(lambda d: d["persona"]["override"].update(rho=1.5)), cwd=tmp)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "rho" in se and "1. BILANCIO" not in so, (rc, so[-200:], se[-200:])
        rc, so, se = _cu("--dati", con(lambda d: d["persona"].update(crescita_reale="1%")), cwd=tmp)
        assert rc == 1 and "crescita_reale" in se and "Traceback" not in se, se[-300:]
        with open(comp, "w", encoding="utf-8") as f:
            f.write("strumento;settore;peso\nA;Tecnologia;100\n")
        rc, so, se = _cu("--composizione", comp, cwd=tmp)
        assert rc == 1 and "1. BILANCIO" not in so, so[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T15 capitale umano: proiezione a tre contenitori, TFR e contributi trasferiti, orizzonte dei pensionati")
def t_cu_contenitori():
    m = carica_modulo(asset(*CU))
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000}
    dati = _cu_esempio()
    prof = m.profilo_effettivo(dati["persona"], m.carica_profili())
    b = m.bilancio(dati, prof, c)
    # l'anno 0 è la fotografia di oggi, anche con un glide path: coincide con la diagnosi 2
    for glide in (None, [0.9, 0.9, 0.5]):
        r0 = m.proiezione(dati, prof, c, glide, 50, 1)["anni"][0]
        assert abs(r0["esposizione"] - b["esposizione_totale"]) < 1e-12, (glide, r0["esposizione"], b["esposizione_totale"])
    # il glide path agisce solo sul portafoglio, dall'anno 1: fondo pensione e TFR tengono la loro quota
    g1 = m.proiezione(dati, prof, c, [0.0, 0.0], 50, 1)["anni"][1]
    assert g1["az_fondo"] > 0 and g1["az_portafoglio"] == 0, g1
    # con rendimenti, crescita e risparmio a zero il TFR fa crescere il patrimonio di tfr_annuo l'anno
    m.REND_AZ_REALE, m.REND_OBB_REALE, m.SIGMA_AZ = 0.0, 0.0, 0.0
    try:
        d = _cu_esempio()
        d["persona"].update(crescita_reale=0, tfr_annuo=3000, contributo_datore_fp=1000)
        d["risparmio_annuo"] = 0
        righe = m.proiezione(d, prof, c, None, 20, 1)["anni"]
        assert abs((righe[1]["F"] - righe[0]["F"]) - 4000) < 1e-6, righe[1]["F"] - righe[0]["F"]
        assert abs((righe[1]["tfr"] - righe[0]["tfr"]) - 3000) < 1e-6 and abs((righe[1]["fondo"] - righe[0]["fondo"]) - 1000) < 1e-6
        d["persona"]["tfr_nel_fondo"] = True
        righe = m.proiezione(d, prof, c, None, 20, 1)["anni"]
        assert righe[1]["tfr"] == righe[0]["tfr"] and abs((righe[1]["fondo"] - righe[0]["fondo"]) - 4000) < 1e-6
        # dopo la pensione non entra più niente
        ultimi = [r for r in righe if r["eta"] >= 67]
        assert all(abs(x["F"] - ultimi[0]["F"]) < 1e-6 for x in ultimi)
    finally:
        m.REND_AZ_REALE, m.REND_OBB_REALE, m.SIGMA_AZ = 0.03, 0.005, 0.18
    # un pensionato di 80 anni: cinque anni di proiezione, senza superare l'età finale
    pens = _cu_esempio()
    pens["persona"].update(eta=80, netto_annuo=0, tfr_annuo=0)
    eta = [r["eta"] for r in m.proiezione(pens, prof, c, None, 20, 1)["anni"]]
    assert eta == list(range(80, 86)), eta
    pens["persona"]["eta"] = 87
    eta = [r["eta"] for r in m.proiezione(pens, prof, c, None, 20, 1)["anni"]]
    assert eta[0] == 87 and eta[-1] <= 89 and len(eta) > 1, eta


@test("T15 capitale umano: report leggibile (sensibilità in punti, P50, stato del sorpasso, chiavi sconosciute)")
def t_cu_report():
    m = carica_modulo(asset(*CU))
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000}
    dati = _cu_esempio()
    prof = m.profilo_effettivo(dati["persona"], m.carica_profili())
    varianti = {(r["parametro"], r["variante"]) for r in m.sensibilita(dati, prof, c)}
    assert varianti == {("s", "+10 punti"), ("s", "-10 punti"), ("nu", "+1,5 punti"), ("nu", "-1,5 punti"),
                        ("g", "0%"), ("g", "2%"), ("p_u", "× 2"), ("r_f", "+1 punto"), ("r_f", "-1 punto")}, varianti
    assert m.punti(-0.0002) == "0,0 punti" and m.punti(0.0123) == "+1,2 punti" and m.punti(-0.07) == "-7,0 punti"
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "cu.json")
        rc, so, se = _cu("--json", out, cwd=tmp)
        assert rc == 0 and "P10 · P50 · P90" in so and "-0,0 punti" not in so, so[-1500:]
        j = json.load(open(out, encoding="utf-8"))
        assert j["stato_sorpasso"] == "entro_la_proiezione" and j["eta_sorpasso"] is not None
        pens = _cu_esempio()
        pens["persona"].update(eta=68, netto_annuo=0, tfr_annuo=0)
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "p.json"), pens), "--json", out, cwd=tmp)
        assert rc == 0 and json.load(open(out, encoding="utf-8"))["stato_sorpasso"] == "gia_superato"
        povero = _cu_esempio()
        povero.update(posizioni=[], liquidita=0, risparmio_annuo=0, tfr_maturato_azienda=0)
        povero["fondo_pensione"]["valore"] = 0
        povero["persona"].update(tfr_annuo=0, contributo_datore_fp=0)
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "n.json"), povero), "--json", out, cwd=tmp)
        j = json.load(open(out, encoding="utf-8"))
        assert rc == 0 and j["stato_sorpasso"] == "non_prima_della_fine" and j["eta_sorpasso"] is None, j["stato_sorpasso"]
        # chiavi sconosciute: avviso che le nomina; «_nota» e i campi extra delle posizioni sono ammessi
        refuso = _cu_esempio()
        refuso["liquidta"] = 5000
        refuso["persona"]["netto_anuo"] = 1
        refuso["posizioni"][0]["broker"] = "Fineco"
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "r.json"), refuso), cwd=tmp)
        assert rc == 0 and "liquidta" in so and "persona.netto_anuo" in so, so[:1200]
        assert "_nota" not in so and "broker" not in so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _cu_nucleo():
    return json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), encoding="utf-8"))


def _cu_come_persone(d):
    """L'esempio di una persona riscritto nella forma `persone`: pensione, fondo e TFR dentro la persona."""
    d = copy.deepcopy(d)
    p = d.pop("persona")
    for k in ("pensione", "fondo_pensione", "tfr_maturato_azienda"):
        if k in d:
            p[k] = d.pop(k)
    d["persone"] = [p]
    return d


@test("O2 nucleo: `persone` con una persona dà lo stesso JSON di `persona`; l'esempio del nucleo gira")
def t_o2_nucleo_ingresso():
    tmp = tempfile.mkdtemp()
    try:
        # due cartelle e lo stesso nome relativo per il JSON: il report stampa il percorso scritto, e deve coincidere
        cartelle = []
        # un euro in più: identico all'esempio, il report della prima forma direbbe «dati d'esempio» e quello della seconda no
        mio = _cu_esempio(); mio["risparmio_annuo"] += 1
        for nome, dati in (("a", mio), ("b", _cu_come_persone(mio))):
            cartella = os.path.join(tmp, nome)
            os.mkdir(cartella)
            cartelle.append(cartella)
            _scrivi_json(os.path.join(cartella, "dati.json"), dati)
        uscite = []
        for cartella in cartelle:
            rc, so, se = _cu("--dati", "dati.json", "--json", "cu.json", cwd=cartella); assert rc == 0, se
            uscite.append(so)
        assert uscite[0] == uscite[1]
        ja, jb = (os.path.join(c, "cu.json") for c in cartelle)
        assert json.load(open(ja, encoding="utf-8")) == json.load(open(jb, encoding="utf-8"))
        rc, so, se = _cu("--dati", asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), cwd=tmp)
        assert rc == 0 and "persona 1" in so and "persona 2" in so, se
        # età non intera di una delle due: arrotondata dicendo di chi
        d = _cu_nucleo(); d["persone"][1]["eta"] = 38.6
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "eta.json"), d), cwd=tmp)
        assert rc == 0 and "38,6" in so and "persona 2" in so
        # la vista interna è la stessa per le due forme
        m = carica_modulo(asset(*CU))
        c1 = {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000}
        d1 = _cu_esempio()
        pr = m.profilo_effettivo(d1["persona"], m.carica_profili())
        v1 = m.vista_nucleo(d1, pr, c1)
        d2 = _cu_come_persone(_cu_esempio())
        v2 = m.vista_nucleo(d2, [pr], {"R_F": 0.01, "NU_PENSIONE": 0.0075, "persone": [
            {"ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000, "ETA_FINE": 90}]})
        assert set(v1) == {"persone", "R_F", "NU_PENSIONE", "correlazione"}
        assert v1["persone"][0]["n"] == 1 and v1["persone"][0]["persona"] is d1["persona"]
        assert v1["persone"][0]["fondo"] == {"valore": 15000, "quota_azionaria": 0.6} and v1["persone"][0]["tfr"] == 8000
        assert (v1["persone"][0]["eta_pensione"], v1["persone"][0]["pensione_netta"], v1["persone"][0]["eta_fine"]) == (67, 18000, 90)
        assert v1["correlazione"] is None and v1["R_F"] == 0.01 and v1["NU_PENSIONE"] == 0.0075
        assert set(v1["persone"][0]) == {"n", "persona", "profilo", "eta_pensione", "pensione_netta", "eta_fine", "fondo", "tfr"}
        for k in ("n", "profilo", "eta_pensione", "pensione_netta", "eta_fine", "fondo", "tfr"):
            assert v1["persone"][0][k] == v2["persone"][0][k], k
        # due persone: ciascuna con le sue costanti, il suo fondo e il suo TFR; la correlazione dal nucleo
        dn = _cu_nucleo()
        dn["nucleo"] = {"correlazione_redditi": 0.3}
        profili = [m.profilo_effettivo(p, m.carica_profili()) for p in dn["persone"]]
        vn = m.vista_nucleo(dn, profili, {"R_F": 0.02, "NU_PENSIONE": 0.01, "persone": [
            {"ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000, "ETA_FINE": 90},
            {"ETA_PENSIONE": 65, "PENSIONE_NETTA": 17000, "ETA_FINE": 88}]})
        assert [p["n"] for p in vn["persone"]] == [1, 2] and vn["correlazione"] == 0.3 and vn["R_F"] == 0.02
        assert [p["eta_pensione"] for p in vn["persone"]] == [67, 65] and [p["eta_fine"] for p in vn["persone"]] == [90, 88]
        assert [p["pensione_netta"] for p in vn["persone"]] == [18000, 17000]
        assert [p["fondo"]["valore"] for p in vn["persone"]] == [15000, 6000]
        assert [p["fondo"]["quota_azionaria"] for p in vn["persone"]] == [0.6, 0.3] and [p["tfr"] for p in vn["persone"]] == [8000, 0]
        assert vn["persone"][1]["profilo"]["nome"] == "pubblico"
        # età non intera di una delle due, chiavi sconosciute con l'indice: dicono di chi
        dn = _cu_nucleo()
        dn["persone"][1]["eta"] = 38.6
        dn["persone"][1]["netto_anuo"] = 1
        dn["persone"][0]["pensione"]["eta_fnie"] = 1
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "n.json"), dn), cwd=tmp)
        assert rc == 0 and "38,6 (persona 2)" in so, se
        assert "persone[0].pensione.eta_fnie" in so and "persone[1].netto_anuo" in so, so[:1500]
        assert m.chiavi_sconosciute(dn) == ["persone[0].pensione.eta_fnie", "persone[1].netto_anuo"], m.chiavi_sconosciute(dn)
        note = []
        assert m.eta_intera(38.6, "età", note, " (persona 2)") == 38 and "38,6 (persona 2)" in note[0], note
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 nucleo: ingressi incoerenti respinti con rc 1 e il messaggio che dice dove correggere")
def t_o2_nucleo_errori():
    tmp = tempfile.mkdtemp()
    try:
        def prova(d, atteso, *args):
            rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "d.json"), d), *args, cwd=tmp)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and atteso in se, (atteso, rc, se[-300:])
        n = _cu_nucleo
        d = n(); d["persona"] = d["persone"][0]; prova(d, "insieme")
        d = n(); d["persone"] = []; prova(d, "una o due")
        d = n(); d["persone"] = d["persone"] * 2; prova(d, "una o due")
        for chiave, valore in (("pensione", {"netta_annua": 1}), ("fondo_pensione", {"valore": 1}), ("tfr_maturato_azienda", 1)):
            d = n(); d[chiave] = valore; prova(d, "dentro ciascuna persona")
        d = _cu_esempio(); d["persone"] = [d.pop("persona")]; prova(d, "dentro ciascuna persona")   # il JSON vecchio trasformato a mano
        prova(n(), "dentro ciascuna persona", "--set", "ETA_PENSIONE=67")
        prova(n(), "dentro ciascuna persona", "--set", "PENSIONE_NETTA=18000")
        d = n(); del d["persone"][1]["eta_pensione"]; prova(d, "persone[1].eta_pensione")
        d = n(); del d["persone"][1]["pensione"]; prova(d, "persone[1].pensione.netta_annua")
        d = n(); d["persone"] = d["persone"] + d["persone"][:1]; prova(d, "una o due")
        d = n(); d["persone"][1]["eta"] = 95; prova(d, "persone[1].eta (95)")
        # oltre l'età finale: nel nucleo il messaggio dice come tenerla; con una persona, nelle due forme, quello di sempre
        d = n(); d["persone"][1]["eta"] = 92
        prova(d, "ERRORE: persone[1].eta (92) non è minore di eta_fine (90): per tenerla nel nucleo alza persone[1].pensione.eta_fine\n")
        d = _cu_esempio(); d["persona"]["eta"] = 92
        prova(d, "ERRORE: eta (92) non è minore di eta_fine (90): non resta nulla da valutare\n")
        d = _cu_come_persone(_cu_esempio()); d["persone"][0]["eta"] = 92
        prova(d, "ERRORE: persone[0].eta (92) non è minore di eta_fine (90): non resta nulla da valutare\n")
        prova(n(), "dentro ciascuna persona", "--from", _scrivi_json(os.path.join(tmp, "da.json"), {"eta_pensionamento": 67}))
        prova(n(), "dentro ciascuna persona", "--from", _scrivi_json(os.path.join(tmp, "da.json"), {"netto_pensione_inps": 18000}))
        d = n(); d["persone"][1]["fondo_pensione"]["quota_azionaria"] = 60; prova(d, "persone[1].fondo_pensione.quota_azionaria")
        d = n(); d["nucleo"] = {"correlazione_redditi": 1.5}; prova(d, "tra -1 e 1")
        d = n(); d["persone"] = d["persone"][:1]; d["nucleo"] = {"correlazione_redditi": 0.3}; prova(d, "due persone")
        d = _cu_esempio(); d["nucleo"] = {"correlazione_redditi": 0.3}; prova(d, "due persone")
        # un blocco scritto come numero o lista: errore con il percorso, non un traceback, nelle due forme
        for chiave, valore in (("pensione", 18000), ("fondo_pensione", 6000), ("override", [{"sigma_h": 0.03}])):
            d = n(); d["persone"][1][chiave] = valore
            prova(d, f"ERRORE: persone[1].{chiave}: serve un oggetto")
            d = _cu_esempio()
            if chiave == "override":
                d["persona"][chiave] = valore
                prova(d, "ERRORE: persona.override: serve un oggetto")
            else:
                d[chiave] = valore
                prova(d, f"ERRORE: {chiave}: serve un oggetto")
        d = n(); d["nucleo"] = 0.3; prova(d, '"nucleo" deve essere un oggetto')
        d = n(); d["nucleo"] = [0.3]; prova(d, '"nucleo" deve essere un oggetto')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _cu_calcola(d):
    """bilancio/proiezione/sensibilità su un JSON `persone`, con profili e costanti come li prepara main()."""
    m = _modulo_obiettivi("capitale-umano.py")
    profili = [m.profilo_effettivo(p, m.carica_profili()) for p in d["persone"]]
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075,
         "persone": [{"ETA_PENSIONE": p["eta_pensione"], "PENSIONE_NETTA": p["pensione"]["netta_annua"],
                      "ETA_FINE": p["pensione"].get("eta_fine", 90)} for p in d["persone"]]}
    return m, profili, c


@test("O2 nucleo: bilancio ed esposizione sono la somma, ricalcolata dalle funzioni chiuse; scambiare le persone non cambia nulla")
def t_o2_nucleo_bilancio():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    b = m.bilancio(d, prof, c)
    HC, HC_az, PP, fondo, fondo_az, tfr = [], [], [], 0, 0, 0
    for p, pr, cc in zip(d["persone"], prof, c["persone"]):
        h0 = p.get("netto_annuo", 0) + p.get("tfr_annuo", 0) + p.get("contributo_datore_fp", 0)
        fr = m.frazione_lavorata(pr["p_u"], pr["durata_anni"], pr["sostituzione_naspi"])
        hc = m.valore_capitale_umano(h0, p.get("crescita_reale", 0.01), cc["ETA_PENSIONE"] - p["eta"], 0.01, pr["nu"], fr)
        HC.append(hc); HC_az.append(hc * m.quota_azionaria_effettiva(pr["quota_azionaria_hc"], p.get("quota_reddito_azioni_datore", 0)))
        PP.append(m.valore_pensione(cc["PENSIONE_NETTA"], cc["ETA_PENSIONE"] - p["eta"], cc["ETA_FINE"] - p["eta"], 0.01, 0.0075))
        fondo += p["fondo_pensione"]["valore"]; fondo_az += p["fondo_pensione"]["valore"] * p["fondo_pensione"]["quota_azionaria"]
        tfr += p["tfr_maturato_azienda"]
    pos = sum(x["valore"] for x in d["posizioni"]); pos_az = sum(x["valore"] for x in d["posizioni"] if x["asset_class"] == "azionario")
    F = pos + d["liquidita"] + fondo + tfr
    W = F + sum(HC) + sum(PP)
    assert abs(b["W"] - W) < 0.01 and abs(b["F"] - F) < 0.01 and abs(b["HC"] - sum(HC)) < 0.01 and abs(b["PP"] - sum(PP)) < 0.01
    assert abs(b["esposizione_totale"] - (pos_az + fondo_az + sum(HC_az)) / W) < 1e-12
    assert abs(b["s"] - sum(HC_az) / sum(HC)) < 1e-12 and b["n_persone"] == 2
    assert [x["persona"] for x in b["persone"]] == [1, 2] and abs(b["persone"][1]["HC"] - HC[1]) < 0.01
    nomi = [v["nome"] for v in b["voci"]]
    assert nomi[:3] == ["Portafoglio", "Fondo pensione (persona 1)", "Fondo pensione (persona 2)"] and len(nomi) == 12
    assert nomi[-1] == "Capitale pensionistico (INPS) (persona 2)" and abs(sum(v["valore"] for v in b["voci"]) - W) < 0.01
    inv = copy.deepcopy(d); inv["persone"].reverse()
    m2, prof2, c2 = _cu_calcola(inv)
    b2 = m2.bilancio(inv, prof2, c2)
    assert abs(b2["W"] - b["W"]) < 1e-6 and abs(b2["esposizione_totale"] - b["esposizione_totale"]) < 1e-12
    eq = m.equivalenza(0.30, b)
    fermo = sum(HC_az) + fondo_az
    assert abs(eq["x"] - (0.30 * W - fermo) / (pos + d["liquidita"])) < 1e-9 or eq["limite"] in ("min", "max")
    # una persona: le chiavi nuove ci sono, con i valori di oggi
    uno = _cu_esempio()
    pr1 = m.profilo_effettivo(uno["persona"], m.carica_profili())
    b1 = m.bilancio(uno, pr1, {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000})
    assert b1["n_persone"] == 1 and len(b1["persone"]) == 1 and len(b1["voci"]) == 7 and b1["s"] == pr1["quota_azionaria_hc"]


@test("O2 nucleo: stampa_bilancio con due persone, voci per persona e quota azionaria aggregata")
def t_o2_nucleo_stampa_bilancio():
    import contextlib
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    b = m.bilancio(d, prof, c)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.stampa_bilancio(b, None)
    righe = buf.getvalue().splitlines()
    assert any("Fondo pensione (persona 2)" in r for r in righe) and any("Capitale umano, parte obbligazionaria (persona 1)" in r for r in righe)
    colonne = {len(r) for r in righe if r.lstrip().startswith(("Portafoglio", "Liquidità", "Capitale pensionistico (INPS) (persona 2)"))}
    assert len(colonne) == 1, "i valori non sono allineati"
    assert f"sua quota azionaria: {m.pct(b['s'], 0)}." in buf.getvalue()
    # capitale umano nullo: nessuna quota azionaria da mostrare, nessun crollo
    b["s"] = None
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.stampa_bilancio(b, None)
    assert "sua quota azionaria: n/d." in buf.getvalue()


@test("O2 nucleo: proiezione con due pensioni in anni diversi, risparmio in proporzione ai redditi in corso, seconda persona vuota uguale alla persona sola")
def t_o2_nucleo_proiezione():
    d = _cu_nucleo()
    d["persone"][1].update(contributo_datore_fp=1500, tfr_nel_fondo=True)      # i flussi del fondo della persona 2
    m, prof, c = _cu_calcola(d)
    p = m.proiezione(d, prof, c, None, 300, 7)
    righe = p["anni"]
    # fondo e TFR di ciascuno ricalcolati a mano: i flussi di una persona vanno nel suo fondo (quote azionarie
    # diverse, 60% e 30%: un fondo scambiato cambia az_fondo)
    FP = [x["fondo_pensione"]["valore"] for x in d["persone"]]
    TFR = [x["tfr_maturato_azienda"] for x in d["persone"]]
    q_fp = [x["fondo_pensione"]["quota_azionaria"] for x in d["persone"]]
    assert q_fp[0] != q_fp[1]
    for t in range(12):
        assert abs(righe[t]["az_fondo"] - sum(q * f for q, f in zip(q_fp, FP))) < 1e-6, (t, righe[t]["az_fondo"])
        assert abs(righe[t]["fondo"] - sum(FP)) < 1e-6 and abs(righe[t]["tfr"] - sum(TFR)) < 1e-6, t
        for i, x in enumerate(d["persone"]):
            FP[i] *= 1 + q_fp[i] * m.REND_AZ_REALE + (1 - q_fp[i]) * m.REND_OBB_REALE
            TFR[i] *= 1 + m.REND_OBB_REALE
            if x["eta"] + t < x["eta_pensione"]:
                crescita = (1 + x.get("crescita_reale", 0.01)) ** t
                nel_fondo = x.get("tfr_nel_fondo", False)
                FP[i] += (x.get("contributo_datore_fp", 0) + (x["tfr_annuo"] if nel_fondo else 0)) * crescita
                TFR[i] += (0 if nel_fondo else x["tfr_annuo"]) * crescita
    e1, e2 = d["persone"][0]["eta"], d["persone"][1]["eta"]
    assert righe[0]["eta"] == e1 and righe[0]["eta_2"] == e2
    assert righe[-1]["eta"] - e1 == max(67 + 5 - e1, 67 + 5 - e2)              # cinque anni dopo la pensione più lontana
    b = m.bilancio(d, prof, c)
    assert abs(righe[0]["esposizione"] - b["esposizione_totale"]) < 1e-12 and abs(righe[0]["HC"] - b["HC"]) < 0.01
    assert p == m.proiezione(d, prof, c, None, 300, 7)
    # il risparmio scende quando la persona 2 (più vecchia di 3 anni) va in pensione: la crescita del portafoglio
    # al netto dei rendimenti passa da risparmio × (h1+h2)/(h1(0)+h2(0)) a risparmio × h1/(h1(0)+h2(0))
    def versato(t):
        q = righe[t]["az_portafoglio"] / righe[t]["portafoglio"]
        return righe[t + 1]["portafoglio"] - righe[t]["portafoglio"] * (1 + q * m.REND_AZ_REALE + (1 - q) * m.REND_OBB_REALE)
    h0 = [x.get("netto_annuo", 0) + x.get("tfr_annuo", 0) + x.get("contributo_datore_fp", 0) for x in d["persone"]]
    g = [x.get("crescita_reale", 0.01) for x in d["persone"]]
    t_prima, t_dopo = 67 - e2 - 1, 67 - e2
    atteso = lambda t, chi: d["risparmio_annuo"] * sum(h0[i] * (1 + g[i]) ** t for i in chi) / sum(h0)   # noqa: E731
    assert abs(versato(t_prima) - atteso(t_prima, (0, 1))) < 0.01 and abs(versato(t_dopo) - atteso(t_dopo, (0,))) < 0.01
    # seconda persona senza reddito, pensione, fondo e TFR, con le stesse età: gli stessi numeri della persona sola, fascia compresa
    solo = _cu_come_persone(_cu_esempio())
    vuota = {"profilo": "pubblico", "eta": solo["persone"][0]["eta"], "eta_pensione": solo["persone"][0]["eta_pensione"],
             "netto_annuo": 0, "pensione": {"netta_annua": 0}, "fondo_pensione": {"valore": 0, "quota_azionaria": 0},
             "tfr_maturato_azienda": 0}
    due = copy.deepcopy(solo); due["persone"].append(vuota)
    ma, pa, ca = _cu_calcola(solo); mb, pb, cb = _cu_calcola(due)
    ra, rb = ma.proiezione(solo, pa, ca, None, 300, 7)["anni"], mb.proiezione(due, pb, cb, None, 300, 7)["anni"]
    assert len(ra) == len(rb)
    for x, y in zip(ra, rb):
        assert all(abs(x[k] - y[k]) < 1e-9 for k in ("F", "HC", "PP", "esposizione", "p10", "p50", "p90")), (x, y)
    # nessuno dei due lavora: nessuna divisione per zero, risparmio a zero
    fermi = copy.deepcopy(d)
    for x in fermi["persone"]:
        x.update(netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0, eta=70, eta_pensione=67)
    mf, pf, cf = _cu_calcola(fermi)
    rf = mf.proiezione(fermi, pf, cf, None, 50, 1)["anni"]
    assert len(rf) >= 1 and all(r["HC"] == 0 for r in rf)
    # una è già in pensione: orizzonte guidato dall'altra
    mista = copy.deepcopy(d); mista["persone"][1].update(netto_annuo=0, tfr_annuo=0, eta=70, eta_pensione=67)
    mm, pm, cm = _cu_calcola(mista)
    rm = mm.proiezione(mista, pm, cm, None, 50, 1)["anni"]
    assert rm[-1]["eta"] == 67 + 5 and rm[-1]["eta_2"] == 70 + (67 + 5 - e1)   # oltre l'età finale della persona 2: resta con pensione a zero
    solo1 = copy.deepcopy(mista); solo1["persone"][1]["pensione"]["netta_annua"] = 0
    ms, ps, cs = _cu_calcola(solo1)
    assert abs(rm[-1]["PP"] - ms.proiezione(solo1, ps, cs, None, 50, 1)["anni"][-1]["PP"]) < 1e-9


@test("O2 nucleo: correlazione tra i redditi, default attraverso la borsa, fascia più larga con due redditi uguali e correlazione 1, intervallo ammesso")
def t_o2_nucleo_correlazione():
    m = _modulo_obiettivi("capitale-umano.py")
    assert m.correlazione_propria(None, 0.3, 0.5) == 0
    assert abs(m.correlazione_propria(0.15, 0.3, 0.5)) < 1e-12                  # 0,3 × 0,5: solo la borsa
    assert abs(m.correlazione_propria(1.0, 0.3, 0.3) - 1) < 1e-12
    assert m.correlazione_propria(1.0, 1.0, 1.0) == 0                           # rho = 1: nessuna divisione per zero
    d = _cu_nucleo()
    d["persone"][0]["override"] = {"p_u": 0.08, "sigma_h": 0.30}                # reddito molto volatile: lo shock proprio pesa sulla fascia
    d["persone"][1] = copy.deepcopy(d["persone"][0])                            # due redditi uguali
    larghezze = {}
    for corr in (None, 1.0):
        d["nucleo"] = {"correlazione_redditi": corr}
        mm, prof, c = _cu_calcola(d)
        r = mm.proiezione(d, prof, c, None, 2000, 42)["anni"][20]
        larghezze[corr] = r["p90"] - r["p10"]
    assert larghezze[1.0] > larghezze[None] * 1.02, larghezze
    tmp = tempfile.mkdtemp()
    try:
        d = _cu_nucleo(); d["nucleo"] = {"correlazione_redditi": -0.99}
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "c.json"), d), cwd=tmp)
        assert rc == 1 and "con questi due profili sta tra" in se and so == "", se
        # valore com'è scritto, limiti con tre decimali: un valore appena fuori non si legge uguale al limite
        assert "= -0,99:" in se and "tra -0,954 e 0,954" in se, se                 # ρ 0,3 e 0: ±√0,91
        d["nucleo"] = {"correlazione_redditi": 0.9541}
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "c.json"), d), cwd=tmp)
        assert rc == 1 and "= 0,9541:" in se and "tra -0,954 e 0,954" in se, se
        d = _cu_nucleo(); d["persone"][0]["override"]["rho"] = 1; d["nucleo"] = {"correlazione_redditi": 0.5}
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "r.json"), d), cwd=tmp)
        assert rc == 1 and "ZeroDivisionError" not in se and "con questi due profili sta tra" in se
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 nucleo: sovrapposizione per settore distinto, stesso settore sommato, persona senza settore nel denominatore")
def t_o2_nucleo_settori():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    comp = {"IE00B4L5Y983": {"Information Technology": 0.25, "Financials": 0.15, "Health Care": 0.60}}
    b = m.bilancio(d, prof, c)
    A = 60000
    HC_az = [x["HC_az"] for x in b["persone"]]
    righe, senza = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert [r["settore"] for r in righe] == ["Information Technology"] and senza == [2]      # il pubblico non ha settore
    assert abs(righe[0]["esposizione_combinata"] - (A * 0.25 + HC_az[0]) / (A + sum(HC_az))) < 1e-12
    d["persone"][1]["settore"] = "Financials"
    righe, senza = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert [(r["settore"], r["persone"]) for r in righe] == [("Information Technology", [1]), ("Financials", [2])] and senza == []
    assert abs(righe[1]["esposizione_combinata"] - (A * 0.15 + HC_az[1]) / (A + sum(HC_az))) < 1e-12
    d["persone"][1]["settore"] = "Information Technology"
    righe, _ = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert len(righe) == 1 and righe[0]["persone"] == [1, 2]
    assert abs(righe[0]["esposizione_combinata"] - (A * 0.25 + sum(HC_az)) / (A + sum(HC_az))) < 1e-12
    # due settori, il secondo più sovrappesato (Financials 15% / 16,6% contro IT 25% / 31,2%): il JSON porta in
    # «settore» la voce che decide l'avviso, non la prima; il report ha una sezione per settore
    tmp = tempfile.mkdtemp()
    try:
        d["persone"][1]["settore"] = "Financials"
        csv_comp = os.path.join(tmp, "comp.csv")
        open(csv_comp, "w", encoding="utf-8").write("strumento;settore;peso\nIE00B4L5Y983;Information Technology;25\n"
                                                    "IE00B4L5Y983;Financials;15\nIE00B4L5Y983;Health Care;60\n")
        out = os.path.join(tmp, "o.json")
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "d.json"), d), "--composizione", csv_comp, "--json", out, cwd=tmp)
        assert rc == 0, se
        j = json.load(open(out, encoding="utf-8"))
        assert [z["settore"] for z in j["settori"]] == ["Information Technology", "Financials"]
        assert j["settore"]["settore"] == "Financials" and j["settore"] == max(j["settori"], key=lambda z: z["rapporto"])
        assert "(Information Technology), persona 1:" in so and "(Financials), persona 2:" in so and "Senza settore" not in so, so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 nucleo: sensibilità per persona e «il reddito si ferma» uguale al bilancio ricalcolato; assente con una persona")
def t_o2_nucleo_sensibilita():
    d = _cu_nucleo()
    d["persone"][1].update(contributo_datore_fp=1500, tfr_nel_fondo=True)      # «il reddito si ferma» azzera anche il contributo
    m, prof, c = _cu_calcola(d)
    righe = m.sensibilita(d, prof, c)
    base = m.bilancio(d, prof, c)
    assert {(r["parametro"], r["persona"]) for r in righe} == {(p, n) for p in ("s", "nu", "g", "p_u", "reddito_fermo") for n in (1, 2)} | {("r_f", None)}
    assert len(righe) == 2 * 7 + 2 + 2
    for n in (1, 2):
        fermo = copy.deepcopy(d)
        fermo["persone"][n - 1].update(netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0)
        atteso = m.bilancio(fermo, prof, c)
        r = next(x for x in righe if x["parametro"] == "reddito_fermo" and x["persona"] == n)
        assert abs(r["HC"] - atteso["HC"]) < 0.01 and abs(r["delta"] - (atteso["esposizione_totale"] - base["esposizione_totale"])) < 1e-12
        assert abs(r["HC"] - base["persone"][2 - n]["HC"]) < 0.01                # resta il capitale umano dell'altra
    gruppi = [(r["parametro"], r["persona"]) for r in righe]
    assert all(gruppi.index(g) + gruppi.count(g) - 1 == len(gruppi) - 1 - gruppi[::-1].index(g) for g in set(gruppi))   # varianti vicine
    # una persona già in pensione: la sua riga «il reddito si ferma» ha differenza zero
    mista = copy.deepcopy(d); mista["persone"][1].update(netto_annuo=0, tfr_annuo=0, eta=70, eta_pensione=67)
    mm, pm, cm = _cu_calcola(mista)
    r = next(x for x in mm.sensibilita(mista, pm, cm) if x["parametro"] == "reddito_fermo" and x["persona"] == 2)
    assert r["delta"] == 0
    uno = _cu_esempio()
    pr1 = m.profilo_effettivo(uno["persona"], m.carica_profili())
    r1 = m.sensibilita(uno, pr1, {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000})
    assert len(r1) == 9 and all(r["parametro"] != "reddito_fermo" for r in r1)


@test("O2 nucleo: report e JSON dell'esempio del nucleo, con e senza composizione")
def t_o2_nucleo_report():
    tmp = tempfile.mkdtemp()
    try:
        N = asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json")
        comp = os.path.join(tmp, "composizione.csv")
        open(comp, "w", encoding="utf-8").write("strumento;settore;peso\nIE00B4L5Y983;Information Technology;25\n"
                                                "IE00B4L5Y983;Financials;15\nIE00B4L5Y983;Health Care;60\n")
        out = os.path.join(tmp, "o.json")
        rc, so, se = _cu("--dati", N, "--composizione", comp, "--json", out, cwd=tmp)
        assert rc == 0, se
        for testo in ("Nucleo di due redditi", "persona 1: profilo privato_ciclico", "persona 2: profilo pubblico",
                      "Fondo pensione (persona 2)", "il reddito si ferma", "nella realtà sarebbe più bassa",
                      "Senza settore, fuori da questa diagnosi: persona 2", "non modifica i target"):
            assert testo in so, testo
        j = json.load(open(out, encoding="utf-8"))
        assert j["n_persone"] == 2 and [p["persona"] for p in j["persone"]] == [1, 2]
        assert j["persone"][1]["profilo_usato"]["nome"] == "pubblico" and j["profilo_usato"]["nome"] == "privato_ciclico"
        assert len(j["settori"]) == 1 and j["settore"] == j["settori"][0] and "eta_2" in j["proiezione"][0]
        assert all("persona" in r for r in j["sensibilita"]) and j["bilancio"]["n_persone"] == 2
        # la proiezione con due persone: età «35/38» nella colonna e sorpasso con le età di tutte e due
        proiezione = so.split("3. PROIEZIONE")[1].split("4. ")[0]
        assert re.search(r"^\s+35/38\s+€", proiezione, re.M) and re.search(r"^\s+40/43\s+€", proiezione, re.M), proiezione
        assert j["stato_sorpasso"] == "entro_la_proiezione", j["stato_sorpasso"]
        assert (f"supera il capitale umano a {j['eta_sorpasso']} anni della persona 1 "
                f"({j['eta_sorpasso_2']} della persona 2)") in proiezione, proiezione
        assert j["eta_sorpasso_2"] == j["eta_sorpasso"] + 3
        rc, so, se = _cu("--dati", N, "--json", out, cwd=tmp)
        j = json.load(open(out, encoding="utf-8"))
        assert rc == 0 and j["settori"] == [] and j["settore"] is None
        # con --composizione e nessun settore nel nucleo: l'errore di oggi
        d = _cu_nucleo(); d["persone"][0].pop("settore"); d["persone"][0]["profilo"] = "privato_stabile"
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "s.json"), d), "--composizione", comp, cwd=tmp)
        assert rc == 1 and "settore" in se
        # --set ETA_FINE vale per tutti; chiavi sconosciute dentro una persona segnalate
        d = _cu_nucleo(); d["persone"][0]["etaa"] = 1
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "k.json"), d), "--set", "ETA_FINE=88", "--json", out, cwd=tmp)
        assert rc == 0 and "persone[0].etaa" in so, se
        assert [p["profilo_usato"]["eta_fine"] for p in json.load(open(out, encoding="utf-8"))["persone"]] == [88, 88]
        # una persona: chiavi nuove con i valori di oggi
        rc, so, se = _cu("--json", out, cwd=tmp)
        j = json.load(open(out, encoding="utf-8"))
        assert rc == 0 and j["n_persone"] == 1 and len(j["persone"]) == 1 and j["settori"] == [] and j["eta_sorpasso_2"] is None
        assert "eta_2" not in j["proiezione"][0] and "Nucleo" not in so
        # grande differenza d'età: chi ha passato la sua età finale si legge «—» nella colonna; il JSON non cambia
        d = _cu_nucleo()
        d["persone"][1].update(eta=75, netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0)
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "v.json"), d), "--json", out, cwd=tmp)
        assert rc == 0, se
        proiezione = so.split("3. PROIEZIONE")[1].split("5. ")[0]
        assert re.search(r"^\s+35/75\s+€", proiezione, re.M) and re.search(r"^\s+50/90\s+€", proiezione, re.M), proiezione
        assert re.search(r"^\s+55/—\s+€", proiezione, re.M) and re.search(r"^\s+72/—\s+€", proiezione, re.M), proiezione
        assert not re.search(r"/(9[1-9]|1\d\d)\b", proiezione), proiezione
        j = json.load(open(out, encoding="utf-8"))
        assert [(r["eta"], r["eta_2"]) for r in j["proiezione"]][-1] == (72, 112)
        # lo stesso nella frase del sorpasso
        m = _modulo_obiettivi("capitale-umano.py")
        riga = {"eta": 60, "eta_2": 95, "F": 1, "HC": 0, "PP": 0, "quota_hc": 0, "esposizione": 0.5, "p10": 0.4, "p50": 0.5, "p90": 0.6}
        p = {"anni": [riga], "stato_sorpasso": "entro_la_proiezione", "eta_sorpasso": 60, "eta_sorpasso_2": 95, "avvisi": []}
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            m.stampa_proiezione(p, [90, 90])
        assert "60/—" in buf.getvalue() and "a 60 anni della persona 1 (— della persona 2)." in buf.getvalue(), buf.getvalue()
        riga.update(eta=95, eta_2=60); p.update(eta_sorpasso=95, eta_sorpasso_2=60)   # vale anche per la persona 1
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            m.stampa_proiezione(p, [90, 90])
        assert "—/60" in buf.getvalue() and "a — anni della persona 1 (60 della persona 2)." in buf.getvalue(), buf.getvalue()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 nucleo: il look-through legge le posizioni dal file del nucleo; reference, skill e comando parlano di due redditi")
def t_o2_nucleo_documenti():
    LT = asset("it-pianificazione-obiettivi", "look-through-portafoglio.py")
    N = asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json")
    rc, out = run_script(LT, "--composizione", os.path.join(FIXTURES, "composizione-look-through.csv"), "--posizioni", N)
    assert rc == 0, out[-400:]
    ref = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "references", "capitale-umano.md"), encoding="utf-8").read()
    for testo in ("persone", "correlazione_redditi", "il reddito si ferma", "override.sigma_h", "Carroll",
                  "esempio-capitale-umano-nucleo.json"):
        assert testo in ref, testo
    assert "Un solo reddito" not in ref
    skill = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "SKILL.md"), encoding="utf-8").read()
    assert "esempio-capitale-umano-nucleo.json" in skill and "nucleo" in skill
    assert "due redditi" in open(os.path.join(ROOT, "commands", "capitale-umano.md"), encoding="utf-8").read()


# ═══════════════════════════ T16: composizione degli ETF ═══════════════════════════

CE = ("it-pianificazione-obiettivi", "importa-composizione-etf.py")


@test("O4 lente: il JSON porta costanti, dati per persona e flussi annui; report e numeri di prima invariati")
def t_o4_lente_campi():
    CU = asset("it-pianificazione-obiettivi", "capitale-umano.py")
    m = carica_modulo(CU)
    for esempio, n in (("esempio-capitale-umano.json", 1), ("esempio-capitale-umano-nucleo.json", 2)):
        tmp = tempfile.mkdtemp()
        rc, out = run_script(CU, "--dati", asset("it-pianificazione-obiettivi", esempio), "--json", "cu.json", cwd=tmp)
        assert rc == 0, out[-300:]
        d = json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8"))
        assert d["costanti"] == {"R_F": m.R_F, "NU_PENSIONE": m.NU_PENSIONE}
        assert len(d["persone"]) == n
        for i, p in enumerate(d["persone"]):
            for k in ("eta", "eta_pensione", "eta_fine", "pensione_netta", "netto_annuo", "crescita_reale", "nu", "frazione_lavorata"):
                assert k in p, k
            N = p["eta_pensione"] - p["eta"]
            flussi = [r["persone"][i]["reddito"] for r in d["proiezione"]]
            assert flussi[0] == 0 and all(f > 0 for f in flussi[1:N + 1]) and all(f == 0 for f in flussi[N + 1:])
            # i flussi, scontati come nella lente, ridanno il capitale umano del bilancio
            hc = sum(f / (1 + m.R_F + p["nu"]) ** k for k, f in enumerate(flussi))
            assert abs(hc - d["bilancio"]["persone"][i]["HC"]) < 0.01, (hc, d["bilancio"]["persone"][i]["HC"])
            assert d["proiezione"][0]["persone"][i]["HC"] == d["bilancio"]["persone"][i]["HC"]
        assert all(abs(sum(x[k] for x in r["persone"]) - r[k]) < 0.01
                   for r in d["proiezione"] for k in ("HC", "PP", "fondo", "tfr"))
        ingresso = json.load(open(asset("it-pianificazione-obiettivi", esempio), encoding="utf-8"))
        grezze = [(x, x) for x in ingresso["persone"]] if n == 2 else [(ingresso["persona"], ingresso)]
        for p, (persona, sede) in zip(d["persone"], grezze):
            pensione = sede["pensione"]
            assert (p["eta"], p["eta_pensione"]) == (persona["eta"], persona["eta_pensione"]), p
            assert p["pensione_netta"] == pensione["netta_annua"], p
            assert p["eta_fine"] == pensione.get("eta_fine", m.ETA_FINE), p

    # la crescita scritta nel JSON è quella di ciascuna persona, non il default: da lì dipende il montante
    tmp = tempfile.mkdtemp()
    ingresso = json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), encoding="utf-8"))
    ingresso["persone"][0]["crescita_reale"], ingresso["persone"][1]["crescita_reale"] = 0.0, 0.03
    rc, out = run_script(CU, "--dati", _scrivi_json(os.path.join(tmp, "in.json"), ingresso), "--json", "cu.json", cwd=tmp)
    assert rc == 0, out[-300:]
    d = json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8"))
    assert [p["crescita_reale"] for p in d["persone"]] == [0.0, 0.03], d["persone"]
    # --json - scrive il solo JSON su stdout, uguale a quello del file, e non crea un file di nome «-»; le note vanno su stderr
    ingresso["refuso"] = 1
    rc, stdout, stderr = run_script_split(CU, "--dati", _scrivi_json(os.path.join(tmp, "in.json"), ingresso), "--json", "-", cwd=tmp)
    assert rc == 0 and json.loads(stdout) == d and not os.path.exists(os.path.join(tmp, "-")), (stdout[:200], stderr[-300:])
    assert "chiavi non riconosciute" in stderr and "refuso" in stderr, stderr[-300:]


# ── O3 calibrazione ─────────────────────────────────────────────────────────
@test("O3 profili: valori chiusi di p_u e sigma_h, fonte e natura per ogni parametro")
def t_o3_profili():
    p = carica_modulo(asset(*CU)).carica_profili(asset("it-pianificazione-obiettivi", "profili-capitale-umano.csv"))
    attesi = {"pubblico": (0.005, 0.05), "privato_stabile": (0.02, 0.10), "privato_ciclico": (0.05, 0.15),
              "finanza": (0.04, 0.15), "autonomo": (0.0, 0.20), "imprenditore": (0.0, 0.25)}
    assert {k: (r["p_u"], r["sigma_h"]) for k, r in p.items()} == attesi, p
    dipendenti = ("pubblico", "privato_stabile", "privato_ciclico", "finanza")
    nature = {}
    for nome, r in p.items():
        assert r["durata_anni"] == (0.5 if nome in dipendenti else 0), (nome, r["durata_anni"])
        assert r["fonte"].strip(), nome
        n = nature[nome] = dict(voce.strip().split(":", 1) for voce in r["natura"].split(";"))
        assert {"s", "nu", "rho", "sigma_h", "p_u", "durata"} <= set(n) and all(v.strip() for v in n.values()), (nome, n)
        assert all("da verificare" not in v for k, v in n.items() if k != "naspi"), (nome, n)
        # la natura di ogni voce comincia con una di quelle spiegate nell'intestazione del CSV
        assert all(v.startswith(("letteratura", "giudizio", "calcolo su dati", "da verificare", "non applicabile"))
                   for v in n.values()), (nome, n)
        # un calcolo nostro non si presenta mai come fonte primaria, e dice da quale ente vengono i dati
        assert "fonte primaria" not in r["natura"], nome
        assert all(re.search(r"ISTAT|GRID", v) for v in n.values() if v.startswith("calcolo su dati")), (nome, n)
    stabile = nature["privato_stabile"]
    assert stabile["p_u"].startswith("calcolo su dati ISTAT") and stabile["sigma_h"].startswith("calcolo su dati GRID"), stabile
    assert "ISTAT" in p["privato_stabile"]["fonte"] and "GRID" in p["privato_stabile"]["fonte"]
    assert nature["privato_ciclico"]["sigma_h"].startswith("calcolo su dati GRID"), nature["privato_ciclico"]
    assert all(nature[k]["p_u"].startswith("giudizio") for k in ("pubblico", "privato_ciclico", "finanza"))
    assert all(nature[k]["sigma_h"].startswith("giudizio") for k in ("pubblico", "finanza", "autonomo", "imprenditore"))
    assert all("durata:giudizio" in p[k]["natura"] for k in dipendenti)


@test("O3 profili: il CSV ha il marcatore ed è tra i file obbligati")
def t_o3_profili_freshness():
    rel = "it-pianificazione-obiettivi/assets/profili-capitale-umano.csv"
    assert rel in OBBLIGATI_FRESHNESS
    assert any(r == rel and (a, m) >= (2026, 12) for r, a, m in marcatori_freshness())


@test("O3 lente: privato_stabile senza override, frazione lavorata 0,996; l'override vince sul profilo")
def t_o3_lente_stabile():
    dati = {"persona": {"profilo": "privato_stabile", "eta": 40, "eta_pensione": 60, "netto_annuo": 30000, "tfr_annuo": 0,
                        "contributo_datore_fp": 0, "crescita_reale": 0, "quota_reddito_azioni_datore": 0},
            "pensione": {"netta_annua": 12000, "eta_fine": 85},
            "posizioni": [{"asset_class": "azionario", "valore": 50000}], "liquidita": 10000,
            "fondo_pensione": {"valore": 0, "quota_azionaria": 0}, "tfr_maturato_azienda": 0, "risparmio_annuo": 5000}
    tmp = tempfile.mkdtemp()
    try:
        def lente(override=None):
            d = json.loads(json.dumps(dati))
            if override:
                d["persona"]["override"] = override
            out = os.path.join(tmp, "o.json")
            rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "d.json"), d), "--json", out, cwd=tmp)
            assert rc == 0, se[-300:]
            j = json.load(open(out, encoding="utf-8"))
            return j, {r["eta"]: (r["p10"], r["p50"], r["p90"]) for r in j["proiezione"]}
        # rendita di 20 anni a 1% + 2% = 3% senza crescita: 30.000 × f × (1 − 1,03^−20) / 0,03
        rendita = 30000 * (1 - 1.03 ** -20) / 0.03
        j, fascia = lente()
        assert j["profilo_usato"]["p_u"] == 0.02 and j["profilo_usato"]["sigma_h"] == 0.10, j["profilo_usato"]
        assert abs(j["bilancio"]["HC"] - rendita * 0.996) < 0.01 and abs(j["bilancio"]["HC"] - 444538.94) < 0.01, j["bilancio"]["HC"]
        # con i valori di prima in override il risultato è quello del commit 5fa14e4 sullo stesso input
        v, vecchia = lente({"p_u": 0.03, "sigma_h": 0.05})
        assert abs(v["bilancio"]["HC"] - rendita * 0.994) < 0.01 and abs(v["bilancio"]["HC"] - 443646.30) < 0.01, v["bilancio"]["HC"]
        assert abs(v["bilancio"]["W"] - 674206.88) < 0.01 and abs(v["esposizione_totale"] - 0.172865) < 1e-6, v["bilancio"]
        for ottenuta, attese in (
            (vecchia, {50: (0.202509, 0.257200, 0.327225), 60: (0.288021, 0.412676, 0.545072), 65: (0.324540, 0.480046, 0.623790)}),
            (fascia, {50: (0.201551, 0.257048, 0.327063), 60: (0.287718, 0.416667, 0.549890), 65: (0.322838, 0.483389, 0.627182)}),
        ):
            for eta, attesa in attese.items():
                assert all(abs(x - y) < 1e-6 for x, y in zip(ottenuta[eta], attesa)), (eta, ottenuta[eta])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 lente: i due esempi tengono bilancio ed esposizione, i percentili della fascia sono quelli dei profili nuovi")
def t_o3_lente_esempi():
    tmp = tempfile.mkdtemp()
    try:
        for file, bilancio, esposizione, fasce in (
            ("esempio-capitale-umano.json", {"HC": 705036.01, "PP": 194248.56, "F": 113000}, 0.277107,
             {50: (0.27702, 0.365263), 67: (0.291488, 0.503615), 72: (0.327898, 0.540677)}),
            ("esempio-capitale-umano-nucleo.json", {"HC": 1361037.28, "PP": 387506.55, "F": 119000}, 0.168730,
             {50: (0.181839, 0.277953), 67: (0.239102, 0.44946), 72: (0.274716, 0.496556)}),
        ):
            out = os.path.join(tmp, "o.json")
            rc, so, se = _cu("--dati", asset("it-pianificazione-obiettivi", file), "--json", out, cwd=tmp)
            assert rc == 0, se[-300:]
            j = json.load(open(out, encoding="utf-8"))
            assert all(abs(j["bilancio"][k] - v) < 0.01 for k, v in bilancio.items()), (file, j["bilancio"])
            assert abs(j["esposizione_totale"] - esposizione) < 1e-6, (file, j["esposizione_totale"])
            righe = {r["eta"]: (r["p10"], r["p90"]) for r in j["proiezione"]}
            for eta, attesa in fasce.items():
                assert all(abs(x - y) < 1e-6 for x, y in zip(righe[eta], attesa)), (file, eta, righe[eta])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 R_F: default 1%, misura e marcatore nello script e nella reference")
def t_o3_rf():
    src = open(asset(*CU), encoding="utf-8").read()
    riga = next(r for r in src.splitlines() if r.startswith("R_F = "))
    assert riga.startswith("R_F = 0.01")
    blocco = src.split("R_F = 0.01")[0][-900:] + riga      # commento sopra o accanto alla costante
    for pezzo in ("SR_10Y", "Survey of Professional Forecasters", "3,338%", "2,019%", "29/12/2026", "Verificato: 2026-12"):
        assert pezzo in blocco, pezzo
    ref = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "references", "capitale-umano.md"), encoding="utf-8").read()
    sez = ref.split("## Dove leggere il tasso privo di rischio")[1].split("\n## ")[0]
    # il codice SPF è spezzato: scritto intero, --tabella-test lo scambia per la costante del look-through
    for pezzo in ("YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y", "SPF.Q.U2.HICP.POINT.L" "T.Q.AVG", "--set R_F=", "BTP€i",
                  "3,338%", "2,019%", "1,32%", "0,14%", "2,42%", "Verificato: 2026-12"):
        assert pezzo in sez, pezzo
    assert "- Dove leggere il tasso privo di rischio\n" in ref.split("## Indice")[1].split("\n## ")[0]
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "o.json")
        rc, so, se = _cu("--dati", asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), "--json", out, cwd=tmp)
        assert rc == 0, se[-300:]
        assert json.load(open(out, encoding="utf-8"))["costanti"]["R_F"] == 0.01
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ── O3 importatore dei rendimenti di French ─────────────────────────────────
IR = asset("it-pianificazione-obiettivi", "importa-rendimenti.py")
FRENCH = os.path.join(FIXTURES, "french-3-factors-sintetico.csv")
SERIE_PLUGIN = tuple(asset(s, "rendimenti-storici.csv") for s in ("it-pianificazione-obiettivi", "it-pianificazione"))


def _righe_serie(path):
    """{anno: [azionario, obbligazionario, inflazione]} come testo, da un CSV nel formato della serie del plugin."""
    righe = [r.strip().split(",") for r in open(path, encoding="utf-8") if r.strip() and not r.startswith("#")]
    assert righe[0] == ["anno", "azionario", "obbligazionario", "inflazione"], righe[0]
    return {int(r[0]): r[1:] for r in righe[1:]}


def _french_variante(dove, nome="french.csv", modifica=None):
    """Copia della fixture (righe CRLF conservate) con `modifica(righe)`: la sezione annuale segue «Annual Factors»."""
    righe = open(FRENCH, encoding="utf-8", newline="").read().split("\r\n")
    if modifica:
        righe = modifica(righe) or righe
    path = os.path.join(dove, nome)
    open(path, "w", encoding="utf-8", newline="").write("\r\n".join(righe))
    return path


def _annuale(anno, colonna=None, valore=None):
    """Modifica per _french_variante: nella riga annuale di `anno` sostituisce una colonna (1 Mkt-RF … 4 RF)
    oppure, senza colonna, toglie la riga."""
    def modifica(righe):
        inizio = next(i for i, r in enumerate(righe) if "Annual Factors" in r)
        i = next(i for i in range(inizio, len(righe)) if righe[i].startswith(str(anno)))
        if colonna is None:
            del righe[i]
        else:
            celle = righe[i].split(",")
            celle[colonna] = f"  {valore}  "
            righe[i] = ",".join(celle)
    return modifica


def _righe_set(path):
    """Le due righe --set attese in coda: il percorso va tra virgolette se la console lo spezzerebbe
    (spazi, o le «\\» di Windows), con la stessa regola di riga_set dell'importatore."""
    valore = f"FILE_STORICO={path}"
    if re.search(r"[^\w./:=-]", valore):
        valore = f'"{valore}"'
    return [f"--set {valore}", f"--set MODELLO=bootstrap --set {valore}"]


@test("O3 importatore: azionario = Mkt-RF + RF, obbligazioni e inflazione USA allineate per anno")
def t_o3_importa():
    assert b"\r\n" in open(FRENCH, "rb").read(), "la fixture deve avere righe CRLF come il file di French"
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "serie.csv")
        rc, so, se = run_script_split(IR, FRENCH, "--out", "serie.csv", cwd=tmp)
        assert rc == 0, se[-300:]
        serie, plugin = _righe_serie(out), _righe_serie(SERIE_PLUGIN[0])
        assert list(serie) == list(range(1991, 2016)), list(serie)
        assert [float(serie[a][0]) for a in (1991, 2000, 2015)] == [15.50, -6.25, 3.12], serie
        assert all(serie[a][1:] == plugin[a][1:] for a in serie), "obbligazioni e inflazione non allineate per anno"
        motore = carica_modulo(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"))
        az, ob = motore.carica_storico(out)
        inflazione = motore.carica_inflazione(out)
        assert len(az) == len(ob) == 25 and inflazione is not None and len(inflazione) == 25
        assert abs(az[0] - 0.155) < 1e-12 and abs(inflazione[0] - float(plugin[1991][2]) / 100) < 1e-12
        commenti = "".join(r for r in open(out, encoding="utf-8") if r.startswith("#"))
        for pezzo in ("french-3-factors-sintetico.csv", "Kenneth French", "dollari", "Mkt-RF + RF",
                      "obbligazionario e inflazione: USA", "rendimenti-storici.csv", "1991-2015", "25 anni"):
            assert pezzo in commenti, (pezzo, commenti)
        assert re.search(r"Importato il \d\d/\d\d/\d{4}", commenti), commenti
        righe = so.strip().splitlines()
        assert righe[-2:] == _righe_set(os.path.realpath(out)), righe[-4:]
        assert "25 anni (1991-2015)" in so and "non costituisce consulenza" in so, so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: zip e CSV danno lo stesso file; --out e --json")
def t_o3_importa_zip():
    import zipfile
    tmp = tempfile.mkdtemp()
    try:
        nome = "Developed_ex_US_3_Factors.csv"
        csv_ = _french_variante(tmp, nome)
        zip_ = os.path.join(tmp, "Developed_ex_US_3_Factors_CSV.zip")
        with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(csv_, nome)
        uscite = {}
        for etichetta, ingresso in (("csv", csv_), ("zip", zip_)):
            cartella = os.path.join(tmp, etichetta)
            os.mkdir(cartella)
            rc, so, se = run_script_split(IR, ingresso, "--json", "r.json", cwd=cartella)
            assert rc == 0, se[-300:]
            # senza --out: rendimenti-<nome del file di French>.csv nella cartella corrente
            out = os.path.join(cartella, "rendimenti-Developed_ex_US_3_Factors.csv")
            uscite[etichetta] = open(out, "rb").read()
            j = json.load(open(os.path.join(cartella, "r.json"), encoding="utf-8"))
            assert j == {"file_origine": os.path.basename(ingresso), "out": os.path.realpath(out), "anni": 25,
                         "primo": 1991, "ultimo": 2015, "anni_esclusi": []}, j
        assert uscite["csv"] == uscite["zip"]
        # su un altro file esistente --out sovrascrive quel file e dice dove ha scritto
        altro = os.path.join(tmp, "mio.csv")
        open(altro, "w", encoding="utf-8").write("vecchio\n")
        rc, so, se = run_script_split(IR, zip_, "--out", altro, cwd=tmp)
        assert rc == 0 and len(_righe_serie(altro)) == 25 and os.path.realpath(altro) in so, (rc, so, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: anni che la serie del plugin non ha escono con una riga che lo dice")
def t_o3_importa_anni_esclusi():
    tmp = tempfile.mkdtemp()
    try:
        def aggiungi(righe):
            i = next(i for i, r in enumerate(righe) if r.startswith("Copyright"))
            righe.insert(i - 1, "2099    ,    1.00   ,    0.00   ,    0.00   ,    2.00")
        rc, so, se = run_script_split(IR, _french_variante(tmp, modifica=aggiungi), "--out", "s.csv",
                                      "--json", "r.json", cwd=tmp)
        assert rc == 0, se[-300:]
        j = json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
        assert [e["anno"] for e in j["anni_esclusi"]] == [2099] and "serie del plugin" in j["anni_esclusi"][0]["motivo"], j
        assert any("2099" in r and "serie del plugin" in r for r in so.splitlines()), so
        assert 2099 not in _righe_serie(os.path.join(tmp, "s.csv")) and j["anni"] == 25 and j["ultimo"] == 2015, j
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: errori con rc 1")
def t_o3_importa_errori():
    import pathlib
    import zipfile
    tmp = tempfile.mkdtemp()
    originali = [open(p, "rb").read() for p in SERIE_PLUGIN]
    try:
        def errore(atteso, *args, cwd=tmp):
            rc, so, se = run_script_split(IR, *args, cwd=cwd)
            assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (args, rc, so[-200:], se[-400:])
            assert atteso in se, (atteso, se)
            assert not [f for f in os.listdir(tmp) if f.startswith(("rendimenti-", "s.csv"))], (args, os.listdir(tmp))

        def variante(atteso, modifica):
            errore(atteso, _french_variante(tmp, modifica=modifica), "--out", "s.csv")

        def senza_annuale(righe):
            return righe[:next(i for i, r in enumerate(righe) if "Annual Factors" in r)]

        def senza_rf(righe):
            return [r.rsplit(",", 1)[0] if "," in r else r for r in righe]
        variante("Annual Factors", senza_annuale)
        variante("Mkt-RF,SMB,HML,RF", senza_rf)

        def cinque_fattori(righe):   # originale e intatto, ma con altre colonne: il messaggio non dà per certo un ritocco
            return [r.replace(",Mkt-RF,SMB,HML,RF", ",Mkt-RF,SMB,HML,RMW,CMA,RF") for r in righe]
        variante("oppure non è un file «3 Factors»", cinque_fattori)
        variante("-99.99 nel 2000", _annuale(2000, 1, "-99.99"))
        variante("-99.99 nel 2000", _annuale(2000, 4, "-99.99"))
        variante("2000", _annuale(2000))                       # anno mancante in mezzo alla serie
        variante("non è un numero", _annuale(2000, 1, "n.d."))
        variante("non è un numero", _annuale(2000, 1, "nan"))

        def diciannove(righe):
            return [r for r in righe if not r.startswith(tuple(str(a) for a in range(2010, 2016)))]
        variante("19 anni", diciannove)                        # 1991-2009
        errore("non trovato", os.path.join(tmp, "non-esiste.csv"))
        for nome, membri in (("vuoto.zip", ()), ("due.zip", ("a.csv", "b.csv"))):
            with zipfile.ZipFile(os.path.join(tmp, nome), "w") as z:
                for m in membri:
                    z.writestr(m, "x")
            errore("un solo file .csv", os.path.join(tmp, nome))
        open(os.path.join(tmp, "pagina.zip"), "w", encoding="utf-8").write("<html></html>")
        errore("zip", os.path.join(tmp, "pagina.zip"))
        for serie in SERIE_PLUGIN:
            errore("serie del plugin", FRENCH, "--out", serie)
            # percorso relativo, dalla cartella degli asset: tra il checkout e la cartella temporanea può non
            # esistere un percorso relativo (Windows, dischi diversi)
            errore("serie del plugin", FRENCH, "--out", os.path.join("..", "assets", os.path.basename(serie)),
                   cwd=os.path.dirname(serie))
        errore("impossibile scrivere", FRENCH, "--out", os.path.join(tmp, "non", "esiste.csv"))
        assert [open(p, "rb").read() for p in SERIE_PLUGIN] == originali
    finally:
        for p, contenuto in zip(SERIE_PLUGIN, originali):
            if open(p, "rb").read() != contenuto:
                pathlib.Path(p).write_bytes(contenuto)
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: -99.99 in testa o in coda alla serie toglie solo quell'anno")
def t_o3_importa_estremi():
    tmp = tempfile.mkdtemp()
    try:
        def estremi(righe):
            _annuale(1991, 1, "-99.99")(righe)
            _annuale(2014, 4, "-99.99")(righe)
            _annuale(2015, 1, "-99.99")(righe)
            _annuale(2000, 2, "-99.99")(righe)   # SMB non si usa: il 2000 resta
        rc, so, se = run_script_split(IR, _french_variante(tmp, modifica=estremi), "--out", "s.csv",
                                      "--json", "r.json", cwd=tmp)
        assert rc == 0, se[-300:]
        j = json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
        assert [e["anno"] for e in j["anni_esclusi"]] == [1991, 2014, 2015], j
        assert all("-99.99" in e["motivo"] for e in j["anni_esclusi"]), j
        assert list(_righe_serie(os.path.join(tmp, "s.csv"))) == list(range(1992, 2014)), j
        # 20 anni utili bastano
        def venti(righe):
            return [r for r in righe if not r.startswith(tuple(str(a) for a in range(2011, 2016)))]
        rc, so, se = run_script_split(IR, _french_variante(tmp, modifica=venti), "--out", "v.csv", cwd=tmp)
        assert rc == 0 and len(_righe_serie(os.path.join(tmp, "v.csv"))) == 20, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: la riga --set va tra virgolette se il percorso ha spazi o «\\»")
def t_o3_importa_virgolette():
    m = carica_modulo(IR)
    assert m.riga_set("/a/b.csv") == "--set FILE_STORICO=/a/b.csv"
    assert m.riga_set("C:\\dati\\b.csv", "MODELLO=bootstrap") == \
        '--set MODELLO=bootstrap --set "FILE_STORICO=C:\\dati\\b.csv"'
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        out = os.path.join(tmp, "serie con spazi.csv")
        rc, so, se = run_script_split(IR, FRENCH, "--out", out, cwd=tmp)
        assert rc == 0, se[-300:]
        assert so.strip().splitlines()[-2:] == [f'--set "FILE_STORICO={out}"',
                                                f'--set MODELLO=bootstrap --set "FILE_STORICO={out}"'], so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: sezione annuale spezzata, virgola decimale e --out sul file da importare sono errori")
def t_o3_importa_file_alterato():
    import zipfile
    tmp = tempfile.mkdtemp()
    try:
        def errore(ingresso, out, *attesi):
            prima = open(ingresso, "rb").read()
            rc, so, se = run_script_split(IR, ingresso, "--out", out, cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (rc, so[-200:], se[-400:])
            assert all(a in se for a in attesi), (attesi, se)
            assert open(ingresso, "rb").read() == prima and not os.path.exists(os.path.join(tmp, "s.csv"))

        # una riga vuota o estranea in mezzo agli anni: la serie non si tronca in silenzio
        for estranea in ("", "nota a margine"):
            def spezza(righe):
                i = next(i for i, r in enumerate(righe) if r.startswith("2013    ,"))
                righe.insert(i, estranea)
            ingresso = _french_variante(tmp, modifica=spezza)
            numero = next(n for n, r in enumerate(open(ingresso, encoding="utf-8"), 1) if r.startswith("2013    ,")) - 1
            errore(ingresso, "s.csv", f"riga {numero}", repr(estranea), "2013")

        def subito(righe):   # anche subito sotto l'intestazione
            i = next(i for i, r in enumerate(righe) if r.startswith("1991    ,"))
            righe.insert(i, "")
        errore(_french_variante(tmp, modifica=subito), "s.csv", "1991", "originale")
        errore(_french_variante(tmp, modifica=_annuale(2000, 1, "-12,25")), "s.csv", "2000", "originale", "risalvato")

        def punto_e_virgola(righe):
            return [r.replace(",", ";") for r in righe]
        errore(_french_variante(tmp, modifica=punto_e_virgola), "s.csv", "Mkt-RF,SMB,HML,RF", "originale")

        # --out non sovrascrive lo scaricamento: CSV o zip, scritto in un modo o nell'altro
        csv_ = _french_variante(tmp)
        errore(csv_, csv_, "file da importare")
        errore(csv_, os.path.join(".", os.path.basename(csv_)), "file da importare")
        zip_ = os.path.join(tmp, "french.zip")
        with zipfile.ZipFile(zip_, "w") as z:
            z.write(csv_, "french.csv")
        errore(zip_, zip_, "file da importare")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 importatore: --json sul file da importare, su --out o sulla serie del plugin è un errore, prima di scrivere")
def t_o3_importa_json_protetto():
    import pathlib
    import zipfile
    tmp = tempfile.mkdtemp()
    originali = [open(p, "rb").read() for p in SERIE_PLUGIN]
    try:
        csv_ = _french_variante(tmp)
        zip_ = os.path.join(tmp, "french.zip")
        with zipfile.ZipFile(zip_, "w") as z:
            z.write(csv_, "french.csv")
        prima = {f: open(os.path.join(tmp, f), "rb").read() for f in os.listdir(tmp)}

        def errore(ingresso, json_, atteso, *args):
            rc, so, se = run_script_split(IR, ingresso, *args, "--json", json_, cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (json_, rc, so[-300:], se[-400:])
            assert "--json" in se and atteso in se, (atteso, se)
            assert "--set" not in so and "Serie scritta" not in so, so
            assert {f: open(os.path.join(tmp, f), "rb").read() for f in os.listdir(tmp)} == prima, os.listdir(tmp)

        for ingresso in (csv_, zip_):
            errore(ingresso, ingresso, "file da importare", "--out", "s.csv")
            errore(ingresso, os.path.join(".", os.path.basename(ingresso)), "file da importare", "--out", "s.csv")
        errore(csv_, "s.csv", "--out", "--out", "s.csv")
        errore(csv_, os.path.join(tmp, "s.csv"), "--out", "--out", "s.csv")
        errore(csv_, "rendimenti-french.csv", "--out")   # anche sul nome di default, senza --out
        for serie in SERIE_PLUGIN:
            errore(csv_, serie, "serie del plugin", "--out", "s.csv")
        assert [open(p, "rb").read() for p in SERIE_PLUGIN] == originali
        rc, so, se = run_script_split(IR, csv_, "--out", "s.csv", "--json", "s.json", cwd=tmp)
        assert rc == 0 and len(_righe_serie(os.path.join(tmp, "s.csv"))) == 25, se[-300:]
        assert json.load(open(os.path.join(tmp, "s.json"), encoding="utf-8"))["anni"] == 25
    finally:
        for p, contenuto in zip(SERIE_PLUGIN, originali):
            if open(p, "rb").read() != contenuto:
                pathlib.Path(p).write_bytes(contenuto)
        shutil.rmtree(tmp, ignore_errors=True)


# ── O3 serie storica letta dai quattro script ───────────────────────────────
MC_OB = asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py")
DEC_OB = asset("it-pianificazione-obiettivi", "decumulo-obiettivi.py")
MC_PE = asset("it-pianificazione", "montecarlo-pensione.py")
PONTE = asset("it-pianificazione", "ponte-pensione.py")
SERIE_IMPORTATA = {"file": "serie.csv", "anni": 25, "primo": 1991, "ultimo": 2015}
RIGA_IMPORTATA = "Serie storica: serie.csv (25 anni, 1991-2015), serie propria"


@contextlib.contextmanager
def _serie_importata():
    """(cartella temporanea, percorso della serie che l'importatore scrive dalla fixture)."""
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        rc, so, se = run_script_split(IR, FRENCH, "--out", "serie.csv", cwd=tmp)
        assert rc == 0, se[-300:]
        yield tmp, os.path.join(tmp, "serie.csv")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _scrivi_serie(path, righe):
    open(path, "w", encoding="utf-8").write("anno,azionario,obbligazionario,inflazione\n" + "\n".join(righe) + "\n")
    return path


@test("O3 serie: motore, serie_propria e righe (due copie identiche)")
def t_o3_serie_motore():
    copie = [asset(s, "motore_bootstrap.py") for s in ("it-pianificazione-obiettivi", "it-pianificazione")]
    assert open(copie[0], "rb").read() == open(copie[1], "rb").read()
    m = carica_modulo(copie[0])
    assert (m.SERIE_DEFAULT, m.SOGLIA_SERIE_CORTA) == ("rendimenti-storici.csv", 50)
    assert m.serie_propria("rendimenti-storici.csv") is None
    with _serie_importata() as (tmp, serie):
        info = m.serie_propria(serie)
        assert info == SERIE_IMPORTATA, info
        righe = m.righe_serie_propria(info)
        assert righe[0] == RIGA_IMPORTATA and len(righe) > 1, righe
        avviso = " ".join(righe[1:])
        for pezzo in ("25 anni", "anni '30", "anni '70", "meno severe"):
            assert pezzo in avviso, (pezzo, avviso)
        # una serie lunga con un valore diverso da quella del plugin: propria, senza avviso
        lunga = _scrivi_serie(os.path.join(tmp, "lunga.csv"), [
            f"{a},{'43.82' if a == 1928 else v[0]},{v[1]},{v[2]}" for a, v in _righe_serie(SERIE_PLUGIN[0]).items()])
        info = m.serie_propria(lunga)
        assert info == {"file": "lunga.csv", "anni": 98, "primo": 1928, "ultimo": 2025}, info
        assert m.righe_serie_propria(info) == ["Serie storica: lunga.csv (98 anni, 1928-2025), serie propria"]
        # la soglia è 50 anni esclusi; dei decenni si nominano solo quelli che mancano davvero
        base = {"file": "x.csv", "primo": 1951, "ultimo": 2000}
        assert len(m.righe_serie_propria({**base, "anni": 50})) == 1
        avviso = " ".join(m.righe_serie_propria({**base, "anni": 49, "ultimo": 1999})[1:])
        assert "49 anni" in avviso and "'30" in avviso and "'70" not in avviso, avviso
        avviso = " ".join(m.righe_serie_propria({**base, "anni": 48, "primo": 1928, "ultimo": 1975})[1:])
        assert "48 anni" in avviso and "'30" not in avviso and "meno severe" not in avviso, avviso
        # file che non si leggono come serie: errore, mai un'eccezione
        cattivi = [os.path.join(tmp, "manca.csv"), tmp, "", 3,
                   _scrivi_serie(os.path.join(tmp, "vuota.csv"), []),
                   _scrivi_serie(os.path.join(tmp, "corta.csv"), ["1991,1.0"]),
                   _scrivi_serie(os.path.join(tmp, "testo.csv"), ["1991,1.0,2.0,3.0", "1992,n.d.,2.0,3.0"]),
                   _scrivi_serie(os.path.join(tmp, "nan.csv"), ["1991,nan,2.0,3.0"]),
                   _scrivi_serie(os.path.join(tmp, "infl.csv"), ["1991,1.0,2.0,x"])]
        for cattivo in cattivi:
            try:
                m.serie_propria(cattivo)
            except SystemExit as e:
                assert str(e).startswith("ERRORE:"), (cattivo, e)
            else:
                raise AssertionError(f"{cattivo!r}: atteso un errore")
        # una serie propria può fermarsi a due colonne (senza inflazione)
        due = _scrivi_serie(os.path.join(tmp, "due.csv"), ["1991,1.0,2.0", "1992,3.0,4.0"])
        assert m.serie_propria(due) == {"file": "due.csv", "anni": 2, "primo": 1991, "ultimo": 1992}


@test("O3 serie: i quattro script con la serie importata la dichiarano")
def t_o3_serie_script():
    with _serie_importata() as (tmp, serie):
        def lancia(script, *args, con_json=True):
            coda = ("--json", "r.json") if con_json else ()
            rc, so, se = run_script_split(script, "--set", f"FILE_STORICO={serie}", *args, *coda, cwd=tmp)
            assert rc == 0, (script, args, se[-400:])
            assert so.count(RIGA_IMPORTATA) == 1, (script, args, so[:900])
            assert "anni '30" in so and "anni '70" in so, (script, so[:900])
            for vietato in ("S&P 500", "storica USA", "storici USA", "USA storica", "mercato USA"):
                assert vietato not in so, (script, args, vietato)
            if con_json:
                j = json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
                assert j["serie_storica"] == SERIE_IMPORTATA, (script, j.get("serie_storica"))
                assert "USA" not in str(j.get("inflazione")), j["inflazione"]
            return so
        so = lancia(MC_OB, "--set", "MODELLO=bootstrap", "--set", "N_SIM=500")
        assert "BOOTSTRAP storico (25 anni" in so and "si usa solo con" not in so, so[:900]
        so = lancia(DEC_OB, "--set", "N_SIM=300", con_json=False)
        assert "LENTE USA vs GLOBALE" not in so and "scenario globale" not in so, so
        assert "serie propria: la correzione da USA a mondo non si applica" in so, so[-600:]
        dati = [r for r in so.splitlines() if r.startswith("Dati:")]
        assert len(dati) == 1 and "serie.csv" in dati[0], dati
        so = lancia(PONTE, "--set", "N_SIM=500")
        assert "serie.csv, nominale, deflazionata con" in so, so
        lancia(MC_PE, "--set", "N_SIM=500")
        so = lancia(MC_PE, "--set", "N_SIM=500", "--set", "RICENTRA_MEDIA=False")
        assert "rendimenti reali di serie.csv (serie deflazionata, media non ricentrata)" in so, so


@test("O3 serie: con la serie di default report e JSON identici a prima")
def t_o3_serie_default():
    # valori copiati dai report e dai JSON di 5fa14e4 (seed 42, costanti di default)
    tmp = tempfile.mkdtemp()
    try:
        def lancia(script, *args, righe=(), chiavi=None):
            coda = ("--json", "r.json") if chiavi else ()
            rc, so, se = run_script_split(script, *args, *coda, cwd=tmp)
            assert rc == 0 and not se, (script, se[-300:])
            assert "Serie storica:" not in so and "serie propria" not in so, (script, so[:900])
            for r in righe:
                assert r in so.splitlines(), (script, args, r)
            if chiavi:
                j = json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
                assert list(j) == chiavi.split(), (script, list(j))
                return j
        chiavi_mc = ("modello n_sim seed capacita_mensile inflazione finestra glide scarti_dal_foglio obiettivi "
                     "totale_versamento_deterministico totale_versamento_confidenza rischio_sistemico")
        j = lancia(MC_OB, chiavi=chiavi_mc, righe=("Modello rendimenti: Normale i.i.d.",))
        assert j["modello"] == "normale", j
        j = lancia(MC_OB, "--set", "MODELLO=bootstrap", chiavi=chiavi_mc, righe=(
            "Modello rendimenti: BOOTSTRAP storico (98 anni, blocchi da 5, media ricentrata sul profilo)",
            "Modello: BOOTSTRAP a blocchi dalla serie storica USA (S&P 500 e T-Bond, nominali in",
            "dollari): code grasse e correlazioni azionario/obbligazionario della storia. Media"))
        assert [o["probabilita_successo"] for o in j["obiettivi"]] == [0.3736, 0.3935, 0.4392], j
        assert j["totale_versamento_confidenza"] == 1593.38, j
        lancia(DEC_OB, righe=(
            "Dati: S&P 500 + US T-Bond (Damodaran), nominali in dollari, bootstrap a blocchi. "
            "USA = caso storicamente favorevole → successi ottimistici.",
            "Termini reali: inflazione USA storica anno per anno (CPI dicembre su dicembre).",
            "   probabilità che il capitale duri 30 anni: 89,6%",
            "   • migliori rendimenti PRIMA:  capitale finale €1.031.258",
            "     rende ~0 e il mercato USA recupera in fretta, quindi il costo-rendimento supera la",
            "4) LENTE USA vs GLOBALE — de-rating dell'azionario (€20.000/anno, buffer 2)",
            "   scenario globale (derating −1,5%):       successo 81,6%   ← prudente"))
        chiavi_pe = ("montante_fp rendita_fp pensione_inps_lorda ral_finale anni tasso_sostituzione_lordo prob_target "
                     "target")
        j = lancia(MC_PE, chiavi=chiavi_pe)
        assert j["montante_fp"] == {"p10": 105552, "mediana": 169205, "p90": 277326}, j
        j = lancia(MC_PE, "--set", "RICENTRA_MEDIA=False", chiavi=chiavi_pe, righe=(
            "Comparto fondo pensione: 50% azionario, rendimenti reali storici USA (serie deflazionata, media non "
            "ricentrata)",))
        assert j["montante_fp"] == {"p10": 176162, "mediana": 292210, "p90": 503135}, j
        j = lancia(PONTE, righe=("  serie storica USA nominale in dollari, deflazionata con inflazione USA storica anno "
                                 "per anno (CPI dicembre su dicembre)",),
                   chiavi="anni_ponte eta_uscita eta_pensione_vecchiaia montante_fp_all_uscita probabilita_successo "
                          "inflazione capitale_ponte capitale_necessario rita costo_permanente_lordo_annuo")
        assert (j["probabilita_successo"], j["capitale_necessario"]) == (0.2107, {"85%": 53167.0, "95%": 58619.0}), j
        assert j["inflazione"] == "inflazione USA storica anno per anno (CPI dicembre su dicembre)", j
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 serie: Monte Carlo degli obiettivi in modello normale avvisa e non dichiara la serie")
def t_o3_serie_normale():
    with _serie_importata() as (tmp, serie):
        for path in (serie, os.path.join(tmp, "manca.csv")):   # la serie non si legge: un percorso errato non è un errore
            rc, so, se = run_script_split(MC_OB, "--set", f"FILE_STORICO={path}", "--set", "N_SIM=500",
                                          "--json", "r.json", cwd=tmp)
            assert rc == 0, se[-300:]
            assert any("⚠️" in r and "FILE_STORICO" in r and "MODELLO=bootstrap" in r for r in so.splitlines()), so[:900]
            assert "serie propria" not in so and "Modello rendimenti: Normale i.i.d." in so, so[:900]
            j = json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
            assert "serie_storica" not in j and j["modello"] == "normale", list(j)


@test("O3 serie: percorso inesistente")
def t_o3_serie_inesistente():
    tmp = tempfile.mkdtemp()
    try:
        manca = os.path.join(tmp, "manca.csv")
        for script in (DEC_OB, MC_PE, PONTE):
            rc, so, se = run_script_split(script, "--set", f"FILE_STORICO={manca}", cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "manca.csv" in se and "Traceback" not in se, (script, rc, se[-400:])
            assert len(so.strip().splitlines()) == 1, (script, so)   # solo la riga degli override: nessun report a metà
        rc, so, se = run_script_split(MC_OB, "--set", "MODELLO=bootstrap", "--set", f"FILE_STORICO={manca}",
                                      "--set", "N_SIM=500", "--json", "r.json", cwd=tmp)
        assert rc == 0 and "serie storica non trovata" in so and "Reimposto MODELLO='normale'" in so, (rc, so[:600], se[-300:])
        assert "serie propria" not in so and "si usa solo con" not in so, so[:900]
        assert "serie_storica" not in json.load(open(os.path.join(tmp, "r.json"), encoding="utf-8"))
        # un file che c'è ma non è una serie: errore anche nel Monte Carlo degli obiettivi
        testo = _scrivi_serie(os.path.join(tmp, "testo.csv"), ["1991,n.d.,2.0,3.0"])
        for script, args in ((MC_OB, ("--set", "MODELLO=bootstrap")), (DEC_OB, ()), (MC_PE, ()), (PONTE, ())):
            rc, so, se = run_script_split(script, *args, "--set", f"FILE_STORICO={testo}", cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "1991" in se and "Traceback" not in se, (script, rc, se[-400:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 serie: orizzonte più lungo della serie")
def t_o3_serie_orizzonte():
    with _serie_importata() as (tmp, serie):
        serie = f"FILE_STORICO={serie}"
        rc, so, se = run_script_split(DEC_OB, "--set", serie, "--set", "ORIZZONTE_ANNI=40", "--set", "N_SIM=300", cwd=tmp)
        assert rc == 0 and "Traceback" not in se, se[-400:]
        assert "capitale duri 40 anni" in so and "la serie ha 25 anni per un orizzonte di 40" in so, so
        # orizzonte coperto dalla serie: il campione della sezione 2 non ripete anni e nessuna riga lo dice
        rc, so, se = run_script_split(DEC_OB, "--set", serie, "--set", "ORIZZONTE_ANNI=25", "--set", "N_SIM=300", cwd=tmp)
        assert rc == 0 and "per un orizzonte di" not in so, (se[-400:], so)
        rc, so, se = run_script_split(PONTE, "--set", serie, "--set", "ETA_USCITA=29", "--set", "N_SIM=300", cwd=tmp)
        assert rc == 0 and "(40 anni da finanziare)" in so, (rc, se[-400:])
        rc, so, se = run_script_split(MC_PE, "--set", serie, "--set", "ANNI=40", "--set", "N_SIM=300", cwd=tmp)
        assert rc == 0, se[-400:]


@test("O3 serie: una serie propria salvata con il BOM si legge come senza")
def t_o3_serie_bom():
    with _serie_importata() as (tmp, serie):
        testo = open(serie, encoding="utf-8").read()
        senza_commenti = "".join(r for r in testo.splitlines(keepends=True) if not r.startswith("#"))
        for contenuto in (testo, senza_commenti):   # il BOM davanti a un commento o davanti a «anno»
            report = []
            for codifica in ("utf-8", "utf-8-sig"):
                with open(serie, "w", encoding=codifica) as f:
                    f.write(contenuto)
                rc, so, se = run_script_split(MC_PE, "--set", f"FILE_STORICO={serie}", "--set", "N_SIM=300", cwd=tmp)
                assert rc == 0, (codifica, se[-300:])
                report.append(so)
            assert open(serie, "rb").read(3) == b"\xef\xbb\xbf"
            assert RIGA_IMPORTATA in report[1] and report[0] == report[1], report[1][:900]


@test("O3 serie: anni ripetuti, fuori ordine o con buchi in una serie propria sono un errore che nomina l'anno")
def t_o3_serie_anni():
    m = carica_modulo(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"))
    tmp = tempfile.mkdtemp()
    try:
        serie = os.path.join(tmp, "mia.csv")
        for anni, dopo, viene, atteso in (([1991, 1992, 1992, 1993, 1995], 1992, 1992, 1993),   # ripetuto
                                          ([1991, 1992, 1994, 1995, 1995], 1992, 1994, 1993),   # buco: conta il primo
                                          ([1993, 1992, 1991], 1993, 1992, 1994)):              # al contrario
            _scrivi_serie(serie, [f"{a},1.0,2.0,3.0" for a in anni])
            try:
                m.serie_propria(serie)
            except SystemExit as e:
                assert str(e).startswith("ERRORE:") and "mia.csv" in str(e), e
                assert f"dopo il {dopo} viene il {viene}, atteso il {atteso}" in str(e), e
            else:
                raise AssertionError(f"{anni}: atteso un errore")
        for script, args in ((MC_OB, ("--set", "MODELLO=bootstrap")), (DEC_OB, ()), (MC_PE, ()), (PONTE, ())):
            rc, so, se = run_script_split(script, *args, "--set", f"FILE_STORICO={serie}", cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "1992" in se and "Traceback" not in se, (script, rc, se[-400:])
        _scrivi_serie(serie, [f"{a},1.0,2.0,3.0" for a in range(1991, 1996)])
        assert m.serie_propria(serie) == {"file": "mia.csv", "anni": 5, "primo": 1991, "ultimo": 1995}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 serie: Monte Carlo pensione senza ricentratura, l'inflazione costante di ripiego è dichiarata")
def t_o3_serie_ripiego():
    with _serie_importata() as (tmp, serie):
        righe = [f"{a},{v[0]},{v[1]}" for a, v in _righe_serie(serie).items()]
        due = _scrivi_serie(os.path.join(tmp, "due.csv"), righe)
        ripiego = "Termini reali: inflazione costante 2,0% (la serie non ha la colonna inflazione)."

        def lancia(file, *args):
            rc, so, se = run_script_split(MC_PE, "--set", f"FILE_STORICO={file}", "--set", "N_SIM=300", *args, cwd=tmp)
            assert rc == 0, se[-300:]
            return so.splitlines()
        assert ripiego in lancia(due, "--set", "RICENTRA_MEDIA=False")
        # non serve dove l'inflazione c'è, né con la media ricentrata, che non deflaziona
        assert not [r for r in lancia(serie, "--set", "RICENTRA_MEDIA=False") if "inflazione costante" in r]
        assert not [r for r in lancia(due) if "inflazione costante" in r]


@test("O3 reference: la sezione «Una serie non USA» e i rimandi dalle altre reference e dalle due skill")
def t_o3_reference_serie():
    def leggi(*p):
        return open(os.path.join(SKILLS, *p), encoding="utf-8").read()
    sez = leggi("it-pianificazione-obiettivi", "references", "mercati-e-correlazione.md")
    assert sez.count("\n## Una serie non USA\n") == 1
    sez = sez.split("\n## Una serie non USA\n")[1].split("\n## ")[0]
    for pezzo in ("Developed_ex_US_3_Factors", "Europe_3_Factors", "Developed_3_Factors", "importa-rendimenti.py",
                  "--set FILE_STORICO=", "--set MODELLO=bootstrap --set FILE_STORICO=", "percorso assoluto",
                  # i limiti: valuta, colonne USA, lunghezza, ruolo; e gli usi che danno un risultato falso o un errore
                  "in dollari", "Obbligazioni e inflazione restano USA", "35 anni contro 98", "affianca", "consecutivi", "BOM",
                  "DERATING_AZIONARIO", "valore di default", "cruscotto", "accetta anche"):
        assert pezzo in sez, pezzo
    rimando = "«Una serie non USA»"
    for p in (("it-pianificazione-obiettivi", "references", "monte-carlo.md"),
              ("it-pianificazione-obiettivi", "references", "decumulo.md"),
              ("it-pianificazione", "references", "montecarlo-pensione.md"),
              ("it-pianificazione-obiettivi", "SKILL.md"), ("it-pianificazione", "SKILL.md")):
        testo = leggi(*p)
        righe = [r for r in testo.replace("\n\n", "\0").split("\0") if rimando in r]
        assert righe and any("mercati-e-correlazione.md" in r for r in righe), p


# ── O3 seguiti: punti rimasti aperti dopo la prima parte dell'ondata 3 (issue #81) ──
MOTORI = tuple(asset(s, "motore_bootstrap.py") for s in ("it-pianificazione-obiettivi", "it-pianificazione"))
SCRIPT_CON_SERIE = ((MC_OB, ("--set", "MODELLO=bootstrap")), (DEC_OB, ()), (MC_PE, ()), (PONTE, ()))


def _italiano(origine, destinazione, codifica="utf-8-sig", decimali=","):
    """`origine` come la risalva un Excel italiano: «;», virgola decimale, commenti con «;» tra virgolette, righe vuote
    riempite di separatori. Con decimali="." resta il punto."""
    righe = []
    for r in open(origine, encoding="utf-8").read().splitlines():
        if r.startswith("#"):
            righe.append(f'"{r}";;;' if ";" in r else f"{r};;;")
        else:
            righe.append(r.replace(",", ";").replace(".", decimali))
    with open(destinazione, "w", encoding=codifica, newline="") as f:
        f.write("\r\n".join(righe + [";;;", ""]))
    return destinazione


def _uscita(funzione, *args):
    """Il messaggio con cui `funzione` esce; un'eccezione diversa da SystemExit fa fallire il test."""
    try:
        funzione(*args)
    except SystemExit as e:
        return str(e)
    raise AssertionError(f"{args!r}: atteso un errore")


@test("O3 seguiti: il cruscotto rifiuta i JSON ottenuti con una serie storica propria")
def t_o3_seguiti_cruscotto():
    G = asset("it-revisione", "genera-cruscotto.py")
    info = {"file": "serie.csv", "anni": 25, "primo": 1991, "ultimo": 2015}
    attesi = ("serie storica propria", "prove di robustezza", "non vanno nel cruscotto", "serie di default", "--from")
    for nome in ("mco.json", "mc.json", "ponte.json"):
        proprio = _json_variante(nome, lambda d: d.update(serie_storica=info), prefisso="propria-")
        for extra in ((), ("--anonimo",)):
            rc, so, se, _, _ = _cruscotto(_json_esempio()["inps.json"], proprio, extra=extra)
            assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (nome, rc, se[-300:])
            assert f"«propria-{nome}»" in se and all(a in se for a in attesi), (nome, se)
        # lo stesso JSON senza la chiave passa come prima
        rc, _, se, b, _ = _cruscotto(_json_esempio()[nome])
        assert rc == 0 and "serie_storica" not in json.dumps(b), (nome, se[-300:])
    # dal vero Monte Carlo, e senza scrivere nulla: né pagina, né bundle, né archivio
    with _serie_importata() as (tmp, serie):
        rc, so, se = run_script_split(MC_PE, "--set", f"FILE_STORICO={serie}", "--set", "N_SIM=300", "--json", "mc.json", cwd=tmp)
        assert rc == 0, se[-300:]
        prima = sorted(os.listdir(tmp))
        rc, so, se = run_script_split(G, "--from", "mc.json", "-o", "p.html", "--json", "b.json", "--archivia", cwd=tmp)
        assert rc == 1 and "«mc.json»" in se and "prove di robustezza" in se, (rc, se)
        assert sorted(os.listdir(tmp)) == prima, os.listdir(tmp)
        # --precedente legge solo un bundle o una pagina: il JSON di uno script passato lì per errore è respinto. Il test
        # copre solo questo: una foto archiviata prima della issue #81 da un JSON così non ha alcun segno e si accetta
        rc, so, se = run_script_split(G, "--from", _json_esempio()["inps.json"], "--precedente", "mc.json", "-o", "p.html", cwd=tmp)
        assert rc == 1 and "non è una revisione del cruscotto" in se and sorted(os.listdir(tmp)) == prima, (rc, se)


@test("O3 seguiti: una copia della serie del plugin si riconosce dal contenuto e vale come il default")
def t_o3_seguiti_copia():
    m = carica_modulo(MOTORI[0])
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        copia = os.path.join(tmp, "copia.csv")
        shutil.copy(SERIE_PLUGIN[0], copia)
        italiana = _italiano(SERIE_PLUGIN[0], os.path.join(tmp, "italiana.csv"))
        for path in (*SERIE_PLUGIN, copia, italiana):
            assert m.e_serie_default(path) and m.serie_propria(path) is None, path
        # un solo valore diverso, un anno in meno o la colonna inflazione tolta: è una serie propria
        testo = open(copia, encoding="utf-8").read()
        dati = _righe_serie(copia)
        for nome, righe in (("valore", [f"{a},{'43.82' if a == 1928 else v[0]},{v[1]},{v[2]}" for a, v in dati.items()]),
                            ("anno", [f"{a},{','.join(v)}" for a, v in dati.items() if a != 2025]),
                            ("due", [f"{a},{v[0]},{v[1]}" for a, v in dati.items()])):
            path = _scrivi_serie(os.path.join(tmp, nome + ".csv"), righe)
            assert not m.e_serie_default(path) and m.serie_propria(path)["file"] == nome + ".csv", nome
        # niente serie leggibile: non è il default, senza errori (li dà serie_propria)
        for path in (3, None, os.path.join(tmp, "manca.csv"), tmp):
            assert m.e_serie_default(path) is False, path
        assert "43.81" in testo

        def lancia(script, *args, con_json):
            rc, so, se = run_script_split(script, *args, *(("--json", "r.json") if con_json else ()), cwd=tmp)
            assert rc == 0 and not se, (script, args, se[-400:])
            j = open(os.path.join(tmp, "r.json"), encoding="utf-8").read() if con_json else None
            return [r for r in so.splitlines() if not r.startswith("[override]")], j
        for script, args in (*SCRIPT_CON_SERIE, (MC_OB, ()), (MC_PE, ("--set", "RICENTRA_MEDIA=False"))):
            con_json = script != DEC_OB
            args = ("--set", "N_SIM=300", *args)
            default = lancia(script, *args, con_json=con_json)
            for path in (copia, italiana):
                assert lancia(script, *args, "--set", f"FILE_STORICO={path}", con_json=con_json) == default, (script, args, path)
            if script == DEC_OB:
                assert any("LENTE USA vs GLOBALE" in r for r in default[0]), default[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 seguiti: una serie risalvata da un Excel italiano («;» e virgola decimale) si legge")
def t_o3_seguiti_punto_e_virgola():
    m = carica_modulo(MOTORI[0])
    with _serie_importata() as (tmp, serie):
        attese = [list(map(float, r)) for r in m._righe_storico(serie)]
        assert attese[0][:2] == [1991.0, 15.5] and len(attese) == 25, attese[0]
        # con e senza BOM, in cp1252 (il «CSV» semplice di Excel: gli accenti sono nei commenti), col punto decimale
        cartella = os.path.join(tmp, "it")
        os.mkdir(cartella)
        italiana = os.path.join(cartella, "serie.csv")
        for codifica, decimali in (("utf-8-sig", ","), ("utf-8", ","), ("cp1252", ","), ("utf-8", ".")):
            _italiano(serie, italiana, codifica, decimali)
            assert [list(map(float, r)) for r in m._righe_storico(italiana)] == attese, (codifica, decimali)
            assert m.serie_propria(italiana) == SERIE_IMPORTATA, (codifica, decimali)
        _italiano(serie, italiana)
        for script, args in SCRIPT_CON_SERIE:
            report = []
            for path in (serie, italiana):
                rc, so, se = run_script_split(script, *args, "--set", "N_SIM=300", "--set", f"FILE_STORICO={path}", cwd=tmp)
                assert rc == 0, (script, path, se[-300:])
                report.append([r for r in so.splitlines() if not r.startswith("[override]")])
            assert report[0] == report[1] and any(RIGA_IMPORTATA in r for r in report[1]), script
        # senza intestazione e senza la colonna inflazione
        with open(italiana, "w", encoding="utf-8") as f:
            f.write("1991;1,5;-2,25;\n1992;3;4;\n")
        assert m.serie_propria(italiana)["anni"] == 2 and m.carica_inflazione(italiana) is None
        assert [list(a) for a in m.carica_storico(italiana)] == [[0.015, 0.03], [-0.0225, 0.04]]


@test("O3 seguiti: separatori o decimali mescolati in una serie propria sono un errore")
def t_o3_seguiti_convenzioni():
    m = carica_modulo(MOTORI[0])
    with _serie_importata() as (tmp, _):
        path = os.path.join(tmp, "mista.csv")
        virgola, punto = "anno,azionario,obbligazionario,inflazione", "anno;azionario;obbligazionario;inflazione"
        for righe, attesi in (
                ((virgola, "1991,1.5,2.5,3.5", "1992;1,5;2,5;3,5"), ("separatore", "1992;1,5;2,5;3,5")),
                ((punto, "1991;1,5;2,5;3,5", "1992,1.5,2.5,3.5"), ("separatore", "1992,1.5,2.5,3.5")),
                ((punto, "1991;1,5;2,5;3,5", "1992;1.5;2,5;3,5"), ("decimali", "virgola", "punto")),
                ((punto, "1991;1.234,5;2,5;3,5"), ("decimali", "virgola", "punto")),
                # la virgola come separatore e come decimale: 1991, 9,45, 3,20, 1,50 (un punto fuori dai numeri non conta)
                ((virgola, "1991,9,45,3,20,1,50"), ("più colonne", "riga 2", "1991,9,45,3,20,1,50")),
                ((virgola, "1991,9,45,3,20,n.d."), ("più colonne", "riga 2")),
                (("1991,9,45,3,20,1,50",), ("più colonne", "1991,9,45,3,20,1,50"))):
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(righe) + "\n")
            messaggio = _uscita(m.serie_propria, path)
            assert messaggio.startswith("ERRORE:") and "mista.csv" in messaggio, messaggio
            assert all(a in messaggio for a in attesi), (attesi, messaggio)
            for script, args in SCRIPT_CON_SERIE:
                rc, so, se = run_script_split(script, *args, "--set", f"FILE_STORICO={path}", cwd=tmp)
                assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (script, righe, rc, se[-300:])
        # se un numero ha il punto la virgola non è un decimale: le colonne in più non contano, come le virgole in coda
        for righe, dati in (
                (("anno,azionario,obbligazionario", "1991,1.5,2,3"), [1.5, 2, 3]),            # intestazione più corta
                ((virgola, "1991,1.5,2,3,crisi"), [1.5, 2, 3]),                                # nota senza intestazione
                (("1991,1.5,2,3,4",), [1.5, 2, 3]),                                             # cinque colonne, senza intestazione
                ((virgola, "1991,1.5,2,3,,"), [1.5, 2, 3]),
                ((virgola, "1991,1,2,3,,"), [1, 2, 3])):
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(righe) + "\n")
            assert m.serie_propria(path) == {"file": "mista.csv", "anni": 1, "primo": 1991, "ultimo": 1991}, righe
            assert m._numeri_serie(path) == [[1991, *dati]], righe
        # la riga non valida si mostra com'è nel file, con il suo numero
        for righe, attesi in (((punto, "1990;1;2;3", "1991;1,5%;2;3"), ("riga 3", "'1991;1,5%;2;3'")),
                              (("# commento", virgola, "1991,x,2,3"), ("riga 3", "'1991,x,2,3'"))):
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(righe) + "\n")
            messaggio = _uscita(m.serie_propria, path)
            assert "riga non valida" in messaggio and all(a in messaggio for a in attesi), messaggio
        # una cella vuota non è uno zero, nemmeno nel confronto con la serie del plugin (e_serie_default)
        with open(path, "w", encoding="utf-8") as f:
            f.write("1991,0.0,2.0,\n")
        assert m._numeri_serie(path) == [[1991, 0, 2, None]]
        # un foglio Excel passato al posto del CSV
        shutil.copy(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"), path)
        assert "non è un file di testo" in _uscita(m.serie_propria, path)


@test("O3 seguiti: FILE_STORICO che non è un testo dà un ERRORE in italiano nei quattro script")
def t_o3_seguiti_non_testo():
    m = carica_modulo(MOTORI[0])
    tmp = tempfile.mkdtemp()
    try:
        for valore in (3, None, 2.5, ["a.csv"]):
            atteso = (f"ERRORE: FILE_STORICO={valore!r} non è un percorso: serve il percorso assoluto di un file CSV con le "
                      f"colonne anno,azionario,obbligazionario[,inflazione]")
            assert _uscita(m.serie_propria, valore) == atteso, valore
        for valore in ("3", "None"):
            for script, args in SCRIPT_CON_SERIE:
                rc, so, se = run_script_split(script, *args, "--set", f"FILE_STORICO={valore}", cwd=tmp)
                assert rc == 1 and se.startswith(f"ERRORE: FILE_STORICO={valore} non è un percorso"), (script, rc, se[-400:])
                assert "Traceback" not in se and "expected" not in se, se[-400:]
            # il modello normale non legge la serie: avviso e basta, come per un percorso sbagliato
            rc, so, se = run_script_split(MC_OB, "--set", "N_SIM=300", "--set", f"FILE_STORICO={valore}", cwd=tmp)
            assert rc == 0 and "FILE_STORICO non è usato" in so, (rc, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 seguiti: l'inflazione per deflazionare ha una sola definizione, nel motore")
def t_o3_seguiti_inflazione():
    m = carica_modulo(MOTORI[0])
    with _serie_importata() as (tmp, serie):
        due = _scrivi_serie(os.path.join(tmp, "due.csv"), ["1991,1.0,2.0", "1992,3.0,4.0"])
        assert m.inflazione_serie(serie, 0.02, 0.03) == (0.02, "inflazione costante 2,0%")
        assert m.inflazione_serie(due, None, 0.03) == (
            0.03, "inflazione costante 3,0% (la serie non ha la colonna inflazione)")
        valori, testo = m.inflazione_serie(serie, None, 0.03)
        assert len(valori) == 25 and testo == "inflazione anno per anno della serie (colonna inflazione)"
        for path in (m.SERIE_DEFAULT, SERIE_PLUGIN[1]):
            valori, testo = m.inflazione_serie(path, None, 0.03)
            assert len(valori) == 98 and testo == "inflazione USA storica anno per anno (CPI dicembre su dicembre)"
    for script in (DEC_OB, PONTE):
        sorgente = open(script, encoding="utf-8").read()
        assert "return inflazione_serie(FILE_STORICO, INFLAZIONE, INFLAZIONE_RIPIEGO)" in sorgente, script
    for script in (DEC_OB, PONTE, MC_PE, MC_OB):     # nessuno script decide da sé che cos'è una serie propria
        assert "SERIE_DEFAULT" not in open(script, encoding="utf-8").read(), script


@test("O3 seguiti: importatore, --json e --out si controllano prima di scrivere e «--json -» va su stdout")
def t_o3_seguiti_importa_json():
    tmp = os.path.realpath(tempfile.mkdtemp())
    try:
        def errore(*args, attesi):
            rc, so, se = run_script_split(IR, FRENCH, *args, cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "Traceback" not in se, (args, rc, se[-300:])
            assert all(a in se for a in attesi) and "Serie scritta" not in so, (attesi, se)
            assert os.listdir(tmp) == [], (args, os.listdir(tmp))
        errore("--out", "s.csv", "--json", os.path.join("manca", "r.json"), attesi=("impossibile scrivere", "non esiste"))
        errore("--out", "s.csv", "--json", tmp, attesi=("--json", "è una cartella"))
        errore("--out", tmp, attesi=("--out", "è una cartella"))
        errore("--out", "-", attesi=("--out", "«-»"))
        # come gli altri script: su stdout solo il JSON, la serie si scrive lo stesso, gli override vanno su stderr
        rc, so, se = run_script_split(IR, FRENCH, "--out", "s.csv", "--json", "-", "--set", "ANNI_MINIMI=10", cwd=tmp)
        assert rc == 0 and "[override]" in se, (rc, se[-300:])
        assert json.loads(so) == {"file_origine": os.path.basename(FRENCH), "out": os.path.join(tmp, "s.csv"), "anni": 25,
                                  "primo": 1991, "ultimo": 2015, "anni_esclusi": []}, so
        assert os.listdir(tmp) == ["s.csv"] and len(_righe_serie(os.path.join(tmp, "s.csv"))) == 25, os.listdir(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 seguiti: la serie propria di un Monte Carlo segue i JSON che ne derivano con --from, fino al cruscotto")
def t_o3_seguiti_catena():
    G, NETTO = asset("it-revisione", "genera-cruscotto.py"), asset("it-pianificazione", "netto-pensione.py")
    riga = "serie storica propria (serie.csv, 25 anni, 1991-2015)"
    with _serie_importata() as (tmp, serie):
        def lancia(script, out, *args):
            rc, so, se = run_script_split(script, *args, "--json", out, cwd=tmp)
            assert rc == 0, (script, args, se[-400:])
            return so, json.load(open(os.path.join(tmp, out), encoding="utf-8"))

        def cruscotto(nome):
            return run_script_split(G, "--from", nome, "-o", "p.html", cwd=tmp)
        mc = ("--set", "N_SIM=300")
        lancia(MC_PE, "propria.json", *mc, "--set", f"FILE_STORICO={serie}")
        lancia(MC_PE, "default.json", *mc)
        for script, costante, valore in ((NETTO, "RENDITE_FP", "[('mia',9000.0)]"), (PONTE, "MONTANTE_FP_ALL_USCITA", "200000")):
            so, j = lancia(script, "derivato.json", "--from", "propria.json")
            assert j["serie_storica"] == SERIE_IMPORTATA and so.count(riga) == 1, (script, so[:900])
            rc, _, se = cruscotto("derivato.json")
            assert rc == 1 and "«derivato.json»" in se and "prove di robustezza" in se, (script, rc, se)
            # la chiave segue il numero: niente chiave se il montante o la rendita vengono da un'altra parte
            for args in (("--from", "default.json"), ("--from", "propria.json", "--from", "default.json"),
                         ("--from", "propria.json", "--set", f"{costante}={valore}")):
                so, j = lancia(script, "pulito.json", *args)
                assert "serie_storica" not in j and "serie storica propria" not in so, (script, args)
                rc, _, se = cruscotto("pulito.json")
                assert rc == 0, (script, args, se)
            _, j = lancia(script, "ultimo.json", "--from", "default.json", "--from", "propria.json")
            assert j["serie_storica"] == SERIE_IMPORTATA, script
        # il ponte con una serie sua dichiara quella
        due = _scrivi_serie(os.path.join(tmp, "due.csv"), [f"{a},1.0,2.0,3.0" for a in range(1991, 2001)])
        so, j = lancia(PONTE, "ponte.json", *mc, "--from", "propria.json", "--set", f"FILE_STORICO={due}")
        assert j["serie_storica"]["file"] == "due.csv" and riga in so, j["serie_storica"]
        # il capitale umano legge dal netto la sola pensione INPS, che non dipende dalla serie: il suo JSON resta buono
        lancia(NETTO, "netto.json", "--from", "propria.json")
        _, j = lancia(asset(*CU), "cu.json", "--from", "netto.json")
        assert "serie_storica" not in j
        rc, _, se = cruscotto("cu.json")
        assert rc == 0, se


@test("O3 seguiti: --json - è rifiutato dove il JSON su stdout non è previsto, e nessuno crea un file «-»")
def t_o3_seguiti_json_trattino():
    tmp = tempfile.mkdtemp()
    try:
        supportano, rifiutano = set(), set()
        for script in sorted(glob.glob(os.path.join(SKILLS, "*", "assets", "*.py"))):
            sorgente = open(script, encoding="utf-8").read()
            if os.path.basename(script) == "motore_bootstrap.py" or "json=" not in sorgente or "= cli(" not in sorgente:
                continue
            nome = os.path.basename(script)
            if 'json="stdout"' in sorgente:
                supportano.add(nome)
                assert 'args.json == "-"' in sorgente, nome
                continue
            rifiutano.add(nome)
            argomenti = ("x.txt",) if nome == "importa-previdenza.py" else ()
            rc, so, se = run_script_split(script, *argomenti, "--json", "-", cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE: --json -") and "nome di un file" in se and not so, (nome, rc, so[:200], se[-300:])
            assert os.listdir(tmp) == [], (nome, os.listdir(tmp))
        assert supportano == {"aggiustamento-target.py", "capitale-umano.py", "fabbisogno-protezione.py", "importa-composizione-etf.py",
                              "importa-rendimenti.py", "look-through-portafoglio.py"}, supportano
        assert rifiutano == {"allocatore-capitale.py", "glidepath-obiettivi.py", "importa-previdenza.py", "montecarlo-obiettivi.py",
                             "montecarlo-pensione.py", "netto-pensione.py", "ponte-pensione.py", "proiezione-inps.py",
                             "riscatto-laurea.py"}, rifiutano
        rc, so, se = run_script_split(asset(*CU), "--json", "-", cwd=tmp)
        assert rc == 0 and "bilancio" in json.loads(so) and os.listdir(tmp) == [], (rc, se[-300:])
        # il motore non lo scrive nemmeno se uno script che lo accetta si dimentica di stamparlo
        with contextlib.redirect_stderr(io.StringIO()) as err:
            assert _uscita(carica_modulo(MOTORI[0]).scrivi_json, "-", {}) == "1"
        assert "nome di un file" in err.getvalue() and not os.path.exists("-"), err.getvalue()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O3 seguiti: anche fuori dal motore «-» non è il nome di un file da scrivere, e chi lo rifiuta non scrive altro")
def t_o3_seguiti_trattino_fuori_dal_motore():
    G, IPS = asset("it-revisione", "genera-cruscotto.py"), asset("it-revisione", "genera-ips.py")
    RIB, COMP = asset("it-rebalance", "ribilanciamento-multibroker.py"), asset("it-pianificazione-obiettivi", "importa-composizione-etf.py")
    alloc = _json_esempio()["alloc.json"]
    casi = (("--json -", G, ("--from", alloc, "--json", "-")),
            ("--json -", G, ("--from", alloc, "--json=-", "-o", "p.html", "--archivia")),
            ("--json -", G, ("--from", alloc, "--json", "-", "--solo-dati")),
            ("-o -", G, ("--from", alloc, "-o", "-", "--json", "b.json", "--archivia")),
            ("--json -", RIB, ("--json", "-")),
            ("--json -", RIB, ("--json", "-", "--out", "ordini")),
            ("--out -", COMP, ("--file", os.path.join(FIXTURES, "composizione-ishares-it.csv"), "--strumento", "SWDA",
                               "--out", "-", "--json", "c.json")),
            ("output -", IPS, ("-",)))
    tmp = tempfile.mkdtemp()
    try:
        for opzione, script, args in casi:
            rc, so, se = run_script_split(script, *args, cwd=tmp)
            assert rc == 1 and se.startswith(f"ERRORE: {opzione}: ") and "nome di un file" in se and not so, (script, args, rc, so[:200], se[-300:])
            assert os.listdir(tmp) == [], (script, args, os.listdir(tmp))
        # l'importatore del broker, senza motore, il JSON su stdout lo prevede
        rc, so, se = run_script_split(asset("it-tax-optimization", "importa-estratto-broker.py"),
                                      os.path.join(FIXTURES, "estratto-broker-test.csv"), "--json", "-", cwd=tmp)
        assert rc == 0 and json.loads(so)["posizioni"] and os.listdir(tmp) == [], (rc, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ── O4 protezione ──────────────────────────────────────────────────────────
FP = asset("it-pianificazione-obiettivi", "fabbisogno-protezione.py")


def _cu_sintetico(due=True):
    """JSON del capitale umano a tassi zero: persona 1 di 40 anni, pensione a 45, fine a 50, reddito 30.000 (netto 28.000),
    pensione 10.000; persona 2 uguale con reddito 20.000 (netto 19.000) e pensione 8.000. Portafoglio 20.000 oggi, +10.000 l'anno."""
    def persona(reddito, netto, pensione):
        return {"eta": 40, "eta_pensione": 45, "eta_fine": 50, "pensione_netta": pensione, "netto_annuo": netto,
                "crescita_reale": 0.0, "nu": 0.0, "frazione_lavorata": 1.0, "_reddito": reddito}
    pp = [persona(30_000, 28_000, 10_000)] + ([persona(20_000, 19_000, 8_000)] if due else [])
    righe = []
    for k in range(11):
        righe.append({"eta": 40 + k, "portafoglio": 20_000 + 10_000 * k, "persone": [
            {"HC": p["_reddito"] * max(5 - k, 0), "PP": p["pensione_netta"] * min(5, 10 - k),
             "reddito": p["_reddito"] if 1 <= k <= 5 else 0, "fondo": 5_000, "tfr": 5_000} for p in pp]})
    return {"dati_esempio": False, "costanti": {"R_F": 0.0, "NU_PENSIONE": 0.0}, "n_persone": len(pp),
            "persone": [{k: v for k, v in p.items() if k != "_reddito"} for p in pp],
            "bilancio": {}, "esposizione_totale": 0.0, "proiezione": righe}


def _protezione_ricca():
    """Dati di protezione sul nucleo sintetico che percorrono ogni campo in euro: bisogni, una copertura con premio, reddito."""
    return {"legame": "coniugi", "persone": [{"reddito_complessivo": 40_000}],
            "bisogni": {"spese_annue": 36_000, "debiti": [{"residuo": 120_000, "anni_residui": 20}], "spese_una_tantum": 10_000},
            "coperture": [{"evento": "morte", "capitale": 150_000, "anni_residui": 3, "premio_annuo": 420,
                           "contraente": 1, "assicurato": 1, "stipulata_dal_2025": True}]}


def _n(mod, a_carico=(), legame=None, due=False, persone=None):
    dati = {"a_carico": list(a_carico)} | ({"legame": legame} if legame else {}) | ({"persone": persone} if persone else {})
    return mod.nucleo(mod.leggi_capitale_umano(_cu_sintetico(due)), dati)


@test("O4 protezione: orizzonte di dipendenza per partner, figli, inabile, altro; nessuno a carico")
def t_o4_orizzonte():
    mod = carica_modulo(FP)
    assert mod.orizzonte_morte(0, _n(mod)) is None                                              # sola, nessuno a carico
    assert mod.orizzonte_morte(0, _n(mod, due=True, legame="coniugi")) == 10                    # partner della lente: 50 − 40
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "partner", "eta": 38}], "conviventi")) == 52  # 90 − 38
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "partner", "eta": 38, "eta_fine": 60}], "coniugi")) == 22
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 20}, {"tipo": "figlio", "eta": 10}])) == 16
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 30}])) == 0                # già autonomo
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 30, "inabile": True}])) == 60
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "altro", "eta": 70, "fino_a_eta": 85}])) == 15
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "altro", "eta": 70}])) == 20


@test("O4 protezione: ingresso validato, JSON della lente di prima rifiutato con il rimedio, nessuna data di oggi")
def t_o4_ingresso():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    vecchio = _cu_sintetico(); del vecchio["costanti"]
    for r in vecchio["proiezione"]:
        del r["persone"]
    rc, out = run_script(FP, "--from", _scrivi_json(os.path.join(tmp, "v.json"), vecchio), cwd=tmp)
    assert rc == 1 and "ERRORE:" in out and "capitale-umano.py --json" in out and "Traceback" not in out, out[-300:]
    for cattivo, atteso in (({"a_carico": []}, "legame"),                                       # due persone senza legame
                            ({"legame": "sposati"}, "legame"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "partner", "eta": 40}]}, "partner"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "nonno", "eta": 80}]}, "tipo"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "figlio", "eta": 5, "studi": "liceo"}]}, "studi"),
                            ({"legame": "coniugi", "persone": [{}, {}, {}]}, "persone")):
        rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), cattivo), cwd=tmp)
        assert rc == 1 and "ERRORE:" in out and atteso in out and "Traceback" not in out, (cattivo, out[-300:])
    rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi", "polizze": []}), cwd=tmp)
    assert rc == 0 and "polizze" in out and "non riconosciut" in out, out[-400:]
    assert run_script(FP, "--help")[0] == 0 and run_script(FP, "--boh")[0] == 2
    # quote fuori da [0, 1]: errore, da --set come da --dati
    fuori = _scrivi_json(os.path.join(tmp, "q.json"), {"legame": "coniugi", "persone": [{"consumo_proprio": 1.5}]})
    for extra in (["--dati", fuori], ["--set", "QUOTA_CONSUMO_PROPRIO=1.5"], ["--set", "QUOTA_PATRIMONIO_DISPONIBILE=2"]):
        rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi"}),
                             *extra, cwd=tmp)
        assert rc == 1 and "ERRORE:" in out and "tra 0 e 1" in out and "Traceback" not in out, (extra, out[-300:])
    # orizzonte 0: «nessuno dipende», non «0 anni»; una riga di fabbisogno per persona ed evento
    autonomo = _scrivi_json(os.path.join(tmp, "a.json"), {"a_carico": [{"tipo": "figlio", "eta": 30}]})
    solo = _scrivi_json(os.path.join(tmp, "s.json"), _cu_sintetico(due=False))
    rc, out = run_script(FP, "--from", solo, "--dati", autonomo, cwd=tmp)
    assert rc == 0 and "nessuna persona dipende" in out and "per 0 anni" not in out, out[-600:]
    assert "invalidità: fabbisogno oggi" in out and "morte: fabbisogno" not in out, out[-600:]
    sorgente = open(FP, encoding="utf-8").read()
    assert "datetime" not in sorgente


@test("O4 protezione: reddito perso e patrimonio a tassi zero, valori chiusi; taglio all'orizzonte; pensionati; tassi veri uguali alla lente")
def t_o4_reddito_perso():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    m = mod.serie_reddito_perso(0, "morte", n, cu, c)
    assert [r["fabbisogno_segno"] for r in m] == [120_000, 87_500, 55_000, 22_500, -10_000]
    assert [r["fabbisogno"] for r in m][-1] == 0 and [r["eta"] for r in m] == [40, 41, 42, 43, 44]
    assert m[0]["perso"] == 150_000 and m[0]["patrimonio"] == 30_000 and m[0]["prestazioni"] == 0
    v = mod.serie_reddito_perso(0, "invalidita", n, cu, c)
    assert [r["fabbisogno_segno"] for r in v] == [170_000, 130_000, 90_000, 50_000, 10_000]
    assert mod.serie_reddito_perso(0, "morte", n, cu, dict(c, QUOTA_PATRIMONIO_DISPONIBILE=0.5))[0]["patrimonio"] == 20_000
    assert mod.serie_reddito_perso(0, "morte", n, cu, dict(c, QUOTA_CONSUMO_PROPRIO=1.0))[0]["perso"] == 0
    # soli figli: un figlio di 23 anni tiene l'orizzonte a 3 anni, quindi si perdono 3 anni di reddito e nessuna pensione
    solo = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    nf = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}]})
    assert mod.serie_reddito_perso(0, "morte", nf, solo, c)[0]["perso"] == 0.75 * 90_000
    assert mod.serie_reddito_perso(0, "morte", nf, solo, c)[3]["perso"] == 0          # dal terzo anno nessuno dipende più
    # invariante: un figlio in più non riduce il reddito perso al lordo delle prestazioni
    n2 = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}, {"tipo": "figlio", "eta": 12}]})
    assert mod.serie_reddito_perso(0, "morte", n2, solo, c)[0]["perso"] >= mod.serie_reddito_perso(0, "morte", nf, solo, c)[0]["perso"]
    # nessuno a carico: niente morte, invalidità sull'intera vita
    n0 = mod.nucleo(solo, {})
    assert mod.serie_reddito_perso(0, "morte", n0, solo, c) == []
    assert mod.serie_reddito_perso(0, "invalidita", n0, solo, c)[0]["perso"] == 200_000
    # costi di assistenza: 2.000 l'anno per 10 anni, a tasso zero
    na = mod.nucleo(solo, {"persone": [{"costi_assistenza_annui": 2_000}]})
    assert mod.serie_reddito_perso(0, "invalidita", na, solo, c)[0]["perso"] == 220_000
    # già in pensione, e a un anno dalla pensione
    vecchia = _cu_sintetico(due=False); vecchia["persone"][0]["eta_pensione"] = 40
    assert mod.serie_reddito_perso(0, "invalidita", mod.nucleo(vecchia, {}), vecchia, c) == []
    quasi = _cu_sintetico(due=False); quasi["persone"][0]["eta_pensione"] = 41
    assert len(mod.serie_reddito_perso(0, "invalidita", mod.nucleo(quasi, {}), quasi, c)) == 1
    # solo figli già autonomi (orizzonte 0): come se nessuno dipendesse
    ng = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 30}]})
    assert mod.serie_reddito_perso(0, "morte", ng, solo, c) == []
    # le prestazioni (Task 4) si sottraggono al fabbisogno
    r = mod.serie_reddito_perso(0, "morte", n, cu, c, prestazioni=lambda i, evento, t: 1_000)[0]
    assert r["prestazioni"] == 1_000 and r["fabbisogno_segno"] == 119_000
    # con i dati previdenziali le prestazioni INPS riducono il fabbisogno; ai conviventi non spettano
    prev = {"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000}

    def con_inps(legame):
        np = mod.nucleo(cu, {"legame": legame, "persone": [prev]})
        return mod.serie_reddito_perso(0, "morte", np, cu, c, lambda i, evento, t: mod.prestazioni(i, evento, t, np, cu, c))
    m = con_inps("coniugi")
    assert m[0]["prestazioni"] > 0 and m[0]["fabbisogno_segno"] == 120_000 - m[0]["prestazioni"]
    assert con_inps("conviventi")[0]["fabbisogno"] > m[0]["fabbisogno"]
    # proiezione più corta della vita attesa: le righe che mancano valgono zero reddito
    corta = _cu_sintetico(due=False); del corta["proiezione"][3:]
    assert mod.serie_reddito_perso(0, "invalidita", mod.nucleo(corta, {}), corta, c)[0]["perso"] == 110_000
    # oltre l'ultima riga il patrimonio resta quello dell'ultima: 40.000 di portafoglio, 5.000 di fondo e 5.000 di TFR
    assert [r["patrimonio"] for r in mod.serie_reddito_perso(0, "invalidita", mod.nucleo(corta, {}), corta, c)] == [
        30_000, 40_000, 50_000, 50_000, 50_000]
    # l'orizzonte taglia a metà della pensione: figlio di 18 anni, 8 anni = 5 di redditi e 3 di pensione
    n8 = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 18}]})
    assert mod.orizzonte_morte(0, n8) == 8
    assert mod.serie_reddito_perso(0, "morte", n8, solo, c)[0]["perso"] == 0.75 * (5 * 30_000 + 3 * 10_000)


@test("O4 protezione: sul JSON vero della lente, senza taglio, capitale umano e pensione all'anno 0 sono quelli del bilancio")
def t_o4_coerenza_lente():
    mod = carica_modulo(FP)
    tmp = tempfile.mkdtemp()
    rc, out = run_script(asset("it-pianificazione-obiettivi", "capitale-umano.py"), "--dati",
                         asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), "--json", "cu.json", cwd=tmp)
    assert rc == 0, out[-300:]
    cu = mod.leggi_capitale_umano(json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8")))
    for i, p in enumerate(cu["persone"]):
        lav, pens = mod.flussi_persona(p, cu["proiezione"])
        b = cu["bilancio"]["persone"][i]
        assert abs(mod.valore_da(lav, 0, cu["costanti"]["R_F"] + p["nu"]) - b["HC"]) < 0.01
        assert abs(mod.valore_da(pens, 0, cu["costanti"]["R_F"] + cu["costanti"]["NU_PENSIONE"]) - b["PP"]) < 0.01


@test("O4 superstiti: aliquote, figli aventi diritto, cumulo con salvaguardia e tetto della Corte, conviventi, requisito")
def t_o4_superstiti():
    mod = carica_modulo(FP)
    al = mod.aliquota_superstiti
    assert [al(True, 0), al(True, 1), al(True, 2), al(True, 5)] == [0.60, 0.80, 1.00, 1.00]
    assert [al(False, 0), al(False, 1), al(False, 2), al(False, 3)] == [0.0, 0.70, 0.80, 1.00]
    f = mod.figlio_avente_diritto
    assert f(17, "nessuno", False) and not f(18, "nessuno", False)
    assert f(20, "scuola", False) and not f(21, "scuola", False)
    assert f(25, "universita", False) and not f(26, "universita", False) and f(40, "nessuno", True)
    rc = mod.riduzione_cumulo
    P = 2_491.80
    assert rc(P, 20_000) == 0
    # a 5 volte il minimo esatte (39.770,25) vale ancora la fascia del 40%: la salvaguardia garantisce
    # 31.816,20 + 0,75 × 100.000 − 39.770,25 = 67.045,95, cioè una riduzione di 32.954,05 (con il 50% sarebbe 39.770,25)
    assert abs(rc(100_000, 5 * mod.TRATTAMENTO_MINIMO_ANNUO) - 32_954.05) < 0.01
    assert abs(rc(P, 25_000) - 622.95) < 0.01                                # 25% oltre 23.862,15
    assert abs(rc(P, 23_900) - 37.85) < 0.01                                 # salvaguardia: 23.862,15 + P − 23.900 = 2.453,95
    assert abs(rc(100_000, 40_000) - 40_000) < 0.01                          # 50% sarebbe 50.000: non oltre il reddito
    assert abs(rc(P, 33_000) - 0.40 * P) < 0.01 and abs(rc(P, 45_000) - 0.50 * P) < 0.01
    # coefficiente dei 57 anni sotto quell'età, senza riduzione all'anno 0
    assert mod.coefficiente_a(40, 0) == mod.COEFF_VIGENTI[57] == 0.04153
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    prev = {"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000, "gestione": "fpld", "reddito_imponibile": 0}
    def flussi(legame, a_carico=(), reddito2=0, **altro):
        d = {"legame": legame, "a_carico": list(a_carico), "persone": [dict(prev, **altro), {"reddito_imponibile": reddito2}]}
        return mod.flussi_superstiti(0, 0, mod.nucleo(cu, d))
    lorda = 100_000 * 0.04153
    assert abs(flussi("coniugi")[0] - mod.netto_pensione(0.60 * lorda)) < 0.01
    assert abs(flussi("coniugi", reddito2=25_000)[0]
               - mod.netto_pensione(0.60 * lorda - mod.riduzione_cumulo(0.60 * lorda, 25_000), 25_000)) < 0.01
    # imposta sulla pensione con un altro reddito, conto a mano (23% e 33%, addizionali 2,23%, detrazione da lavoro):
    #  13.000: su 13.000 = 2.990 − 1.955 + 289,90 = 1.324,90; su 16.000 = 3.680 − 1.955 + 356,80 = 2.081,80; in più 756,90
    #  14.900: su 14.900 = 3.427 − 1.955 + 332,27 = 1.804,27; su 17.900 = 4.117 − 1.955 + 399,17 = 2.561,17; in più 756,90
    #          (la detrazione sul totale sarebbe 3.008,46 e 2.834,54: resta quella dell'altro reddito, 1.955)
    #  15.100: su 15.100 = 3.473 − 3.090,85 + 336,73 = 718,88; su 18.100 = 4.163 − 2.816,23 + 403,63 = 1.750,40; in più 1.031,52
    #  25.000: su 25.000 = 5.750 − 2.184,62 + 557,50 = 4.122,88; su 28.000 = 6.440 − 1.910 + 624,40 = 5.154,40; in più 1.031,52
    #  30.000: su 30.000 = 7.100 − 1.736,36 + 669 = 6.032,64; su 33.000 = 8.090 − 1.475,91 + 735,90 = 7.349,99; in più 1.317,35
    for altro, netto in ((13_000, 2_243.10), (14_900, 2_243.10), (15_100, 1_968.48), (25_000, 1_968.48), (30_000, 1_682.65)):
        assert abs(mod.netto_pensione(3_000, altro) - netto) < 0.01, (altro, mod.netto_pensione(3_000, altro))
    # superstite con 25.000: 2.491,80 − 622,95 = 1.868,85 lordi, meno 23% + 2,23% + 1.190/13.000 (detrazione persa) = 34,384%
    assert abs(flussi("coniugi", reddito2=25_000)[0] - 1_226.27) < 0.01
    con_figlio = flussi("coniugi", [{"tipo": "figlio", "eta": 15}], reddito2=25_000)
    assert abs(con_figlio[0] - (mod.netto_pensione(0.60 * lorda, 25_000) + 0.20 * lorda)) < 0.01   # nessun cumulo, quota del figlio al lordo
    assert con_figlio[1] > con_figlio[2]                                     # il terzo anno il figlio ha 18 anni ed esce: da 80% a 60%, torna il cumulo
    # due figli: il 60% al coniuge e il resto, fino al 100%, ai figli; 4.153 in tutto (coniuge sotto la soglia d'imposta)
    due_figli = [{"tipo": "figlio", "eta": 5}, {"tipo": "figlio", "eta": 8}]
    q = mod.quote_superstiti(0, 0, mod.nucleo(cu, {"legame": "coniugi", "a_carico": due_figli, "persone": [prev]}))[0]
    assert abs(q[0] - 2_491.80) < 0.01 and abs(q[1] - 1_661.20) < 0.01 and q[2] == 2, q
    assert abs(flussi("coniugi", due_figli)[0] - 4_153.00) < 0.01
    # soli due figli minorenni di 15 e 10 anni: 80% finché lo sono entrambi (anni 1-2, 3.322,40), poi 70% al più piccolo fino
    # ai 17 anni (anni 3-7, 2.907,10), poi zero fino all'orizzonte (26 − 10 = 16)
    sola = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    f = mod.flussi_superstiti(0, 0, mod.nucleo(sola, {"persone": [prev], "a_carico": [{"tipo": "figlio", "eta": 15},
                                                                                      {"tipo": "figlio", "eta": 10}]}))
    assert len(f) == 16 and all(abs(x - a) < 0.01 for x, a in zip(f, [3_322.40] * 2 + [2_907.10] * 5 + [0] * 9)), f
    # mai un netto negativo: vicino alla soglia d'imposta le addizionali sull'intero reddito supererebbero la quota
    assert mod.netto_pensione(150, 8_400) == 0
    assert all(0 <= mod.netto_pensione(x, a) <= x for x in (1, 150, 3_000) for a in (0, 8_000, 8_400, 8_499, 20_000))
    assert flussi("conviventi") == [0.0] * 10
    assert abs(flussi("conviventi", [{"tipo": "figlio", "eta": 15}])[0] - 0.70 * lorda) < 0.01
    assert flussi("coniugi", anzianita_contributiva=3)[0] == 0               # sotto i 5 anni
    assert mod.flussi_superstiti(0, 0, mod.nucleo(cu, {"legame": "coniugi"})) == [0.0] * 10        # senza dati previdenziali
    # evento tra 2 anni: montante e coefficiente di allora; al primo flusso il figlio di 15 anni ne ha già 18. L'orizzonte è
    # 11 (figlio a 26 anni), quindi 9 flussi: 8 al coniuge, che finisce a 50 anni, e zero nell'ultimo
    n = mod.nucleo(cu, {"legame": "coniugi", "a_carico": [{"tipo": "figlio", "eta": 15}], "persone": [prev]})
    fra2 = mod.flussi_superstiti(0, 2, n)
    lorda2 = (100_000 * 1.005 ** 2 + 0.33 * 30_000 * (1.005 + 1)) * 0.04153 * 0.993 ** 2
    assert len(fra2) == 9 and all(abs(x - mod.netto_pensione(0.60 * lorda2)) < 0.01 for x in fra2[:8]) and fra2[8] == 0
    # il requisito si raggiunge col tempo: 3 anni oggi, 5 tra due anni
    n = mod.nucleo(cu, {"legame": "coniugi", "persone": [dict(prev, anzianita_contributiva=3)]})
    assert mod.flussi_superstiti(0, 1, n) == [0.0] * 9 and mod.flussi_superstiti(0, 2, n)[0] > 0
    # il coniuge conta fino alla sua età finale: dopo resta il solo figlio inabile, dal 60% + 20% al 70% al lordo
    solo = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    n = mod.nucleo(solo, {"legame": "coniugi", "persone": [prev], "a_carico": [
        {"tipo": "partner", "eta": 40, "eta_fine": 43}, {"tipo": "figlio", "eta": 30, "inabile": True, "eta_fine": 35}]})
    f = mod.flussi_superstiti(0, 0, n)
    assert len(f) == 5 and abs(f[2] - (mod.netto_pensione(0.60 * lorda) + 0.20 * lorda)) < 0.01
    assert abs(f[3] - 0.70 * lorda) < 0.01 and abs(f[4] - 0.70 * lorda) < 0.01
    # soli «altro» a carico: niente, e l'avviso lo dice
    n = mod.nucleo(solo, {"persone": [prev], "a_carico": [{"tipo": "altro", "eta": 70, "fino_a_eta": 75}]})
    assert mod.flussi_superstiti(0, 0, n) == [0.0] * 5
    assert any("nessuna pensione ai superstiti" in a for a in mod.avvisi_prestazioni(n))

    def avvisi(legame="coniugi", a_carico=(), **altro):
        persone = [dict(prev, **altro), dict(prev)]
        return " | ".join(mod.avvisi_prestazioni(mod.nucleo(cu, {"legame": legame, "a_carico": list(a_carico), "persone": persone})))
    assert "è una stima" in avvisi() and "convivent" not in avvisi() and "8.500" not in avvisi() and "una tantum" not in avvisi()
    assert "convivent" in avvisi("conviventi") and "una tantum" in avvisi(anzianita_contributiva=3)

    def integrativo(legame, reddito):
        n = mod.nucleo(cu, {"legame": legame, "persone": [prev, {"reddito_imponibile": reddito}]})
        return any("trattamento integrativo" in a for a in mod.avvisi_prestazioni(n))
    assert integrativo("coniugi", 14_900) and not integrativo("coniugi", 15_100)
    assert not integrativo("coniugi", 0) and not integrativo("conviventi", 14_900)
    assert "8.500" in avvisi(a_carico=[{"tipo": "figlio", "eta": 5}], montante_contributivo=1_200_000)   # 20% di 49.836
    # la soglia è per figlio: con due figli le quote sono il 20% ciascuna di circa 29.000 euro (5.800), in tutto oltre 8.500
    # (figli di 10 e 12 anni: escono entrambi prima che il coniuge arrivi all'età finale, quindi nessuna quota al 70%)
    due_figli = [{"tipo": "figlio", "eta": 10}, {"tipo": "figlio", "eta": 12}]
    assert "8.500" not in avvisi(a_carico=due_figli, montante_contributivo=700_000)
    assert "8.500" in avvisi(a_carico=due_figli, montante_contributivo=1_200_000)
    assert "prima del 1996" in avvisi(contributi_solo_dal_1996=True) and "prima del 1996" not in avvisi()
    # la maggiorazione resta una stima solo per la RAL al posto della media; l'aliquota di computo è verificata
    assert "RAL dichiarata al posto della media" in avvisi() and "non verificata" not in avvisi()
    # Gestione Separata: il 25% è quello dei professionisti con partita IVA, l'avviso dice gli altri due casi
    assert all(x in avvisi(gestione="separata") for x in ("25%", "33%", "24%", "partita IVA"))
    assert "partita IVA" not in avvisi() and "partita IVA" not in avvisi(gestione="fpld")
    # il reddito di un partner a carico riduce la pensione ai superstiti ma non entra nei redditi di chi resta: lo dice
    def partner_a_carico(legame, reddito):
        n = mod.nucleo(solo, {"legame": legame, "persone": [prev], "a_carico": [
            {"tipo": "partner", "eta": 40, "eta_fine": 50, "reddito_imponibile": reddito}]})
        return mod.flussi_superstiti(0, 0, n)[0], sum("non entra nei redditi di chi resta" in a for a in mod.avvisi_prestazioni(n))
    assert partner_a_carico("coniugi", 25_000)[1] == 1 and abs(partner_a_carico("coniugi", 25_000)[0] - 1_226.27) < 0.01
    assert partner_a_carico("coniugi", 0)[1] == 0 and partner_a_carico("conviventi", 0)[1] == 0
    # l'avviso non dipende dal legame né dalle prestazioni INPS; la riduzione della pensione riguarda solo il coniuge
    assert partner_a_carico("conviventi", 25_000)[1] == 1
    assert "non entra nei redditi" not in avvisi(reddito_imponibile=25_000)      # la persona 2 della lente porta i suoi redditi

    def testo_partner(legame, persona):
        n = mod.nucleo(solo, {"legame": legame, "persone": [persona], "a_carico": [
            {"tipo": "partner", "eta": 40, "eta_fine": 50, "reddito_imponibile": 25_000}]})
        return " | ".join(mod.avvisi_prestazioni(n))
    senza_montante = testo_partner("coniugi", {})
    assert "non entra nei redditi di chi resta" in senza_montante and "cumulo" not in senza_montante, senza_montante
    assert "cumulo" in testo_partner("coniugi", prev) and "cumulo" not in testo_partner("conviventi", prev)
    vuoti = " | ".join(mod.avvisi_prestazioni(mod.nucleo(cu, {"legame": "coniugi"})))
    assert "montante_contributivo" in vuoti and "al lordo delle prestazioni INPS" in vuoti and "è una stima" not in vuoti


@test("O4 inabilità: maggiorazione fino ai 60 anni entro 40 di anzianità, coefficiente dei 57, netto come netto-pensione.py")
def t_o4_inabilita():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    def inab(**altro):
        p = dict({"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000, "gestione": "fpld"}, **altro)
        return mod.pensione_inabilita(0, 0, mod.nucleo(cu, {"persone": [p]}))
    lorda, netta = inab()
    assert abs(lorda - (100_000 + 20 * 0.33 * 30_000) * 0.04153) < 0.01      # 20 anni ai 60: 12.375,94
    assert abs(inab(anzianita_contributiva=30)[0] - (100_000 + 10 * 0.33 * 30_000) * 0.04153) < 0.01   # tetto dei 40 anni
    assert inab(anzianita_contributiva=4) == (0.0, 0.0)
    assert mod.pensione_inabilita(0, 0, mod.nucleo(cu, {})) == (0.0, 0.0)   # senza dati previdenziali
    assert abs(inab(anzianita_contributiva=42)[0] - 100_000 * 0.04153) < 0.01   # oltre i 40 anni: nessuna maggiorazione, mai negativa
    assert abs(inab(gestione="separata")[0] - (100_000 + 20 * 0.25 * 30_000) * 0.04153) < 0.01   # computo al 25%
    # RAL oltre il massimale: (100.000 + 20 × 0,33 × 122.295) × 4,153% = 907.147 × 4,153%
    assert abs(inab(ral=200_000)[0] - 37_673.81) < 0.01

    def fra(t, eta=40, **altro):
        lente = _cu_sintetico(due=False)
        lente["persone"][0].update(eta=eta, eta_pensione=eta + 5, eta_fine=eta + 10)
        p = dict({"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000}, **altro)
        n = mod.nucleo(mod.leggi_capitale_umano(lente), {"legame": "coniugi", "persone": [p], "a_carico": [
            {"tipo": "partner", "eta": 40}]})
        return mod.pensione_inabilita(0, t, n)[0], mod.flussi_superstiti(0, t, n)[0]
    # evento tra 5 anni, a 45: montante 100.000 × 1,005⁵ + 9.900 × (1 + 1,005 + … + 1,005⁴) = 102.525,13 + 49.997,48 =
    # 152.522,61; coefficiente 4,153% × 0,993⁵ = 4,0096658%
    #   15 anni ai 60 (20 ai 40 di anzianità): (152.522,61 + 15 × 9.900) × 4,0096658% = 12.070,00
    #   anzianità 30, che allora è 35: 5 anni ai 40: (152.522,61 + 5 × 9.900) × 4,0096658% = 8.100,43
    assert abs(fra(5)[0] - 12_070.00) < 0.01 and abs(fra(5, anzianita_contributiva=30)[0] - 8_100.43) < 0.01
    # 58 anni, evento tra 2: coefficiente dei 60 anni, 4,475% × 0,993² = 4,4125693%; nessuna maggiorazione; montante
    # 100.000 × 1,005² + 9.900 × 2,005 = 120.852: inabilità 5.332,68; al coniuge il 60%, 3.199,61, sotto la soglia d'imposta
    assert abs(fra(2, eta=58)[0] - 5_332.68) < 0.01 and abs(fra(2, eta=58)[1] - 3_199.61) < 0.01
    N = carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    assert abs(netta - N.netto_pensionato(lorda, N.ADDIZIONALE_REGIONALE, N.ADDIZIONALE_COMUNALE)[0]) < 0.01


@test("O4 coerenza: coefficienti, massimale, PIL, scaglioni e detrazioni dello script uguali a proiezione-inps.py e netto-pensione.py")
def t_o4_coerenza_costanti():
    mod = carica_modulo(FP)
    I, N = carica_modulo(asset("it-pianificazione", "proiezione-inps.py")), carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    for nome in ("COEFF_VIGENTI", "PIL_REALE", "RIDUZIONE_COEFF_ANNUA", "MASSIMALE_CONTRIBUTIVO", "ALIQUOTA_COMPUTO"):
        assert getattr(mod, nome) == getattr(I, nome), nome
    for nome in ("SCAGLIONI", "ADDIZIONALE_REGIONALE", "ADDIZIONALE_COMUNALE"):
        assert getattr(mod, nome) == getattr(N, nome), nome
    for r in (0, 8_000, 20_000, 40_000, 80_000):
        assert mod.irpef_lorda(r) == N.irpef_lorda(r) and mod.detrazione_pensione(r) == N.detrazione_pensione(r)
        assert mod.detrazione_lavoro(r) == N.detrazione_lavoro(r)
    for eta in (50, 57, 63.5, 67, 75):
        assert mod.coefficiente_a(eta, 0) == I.coeff_vigente(eta)
        assert abs(mod.coefficiente_a(eta, 10) - I.coeff_vigente(eta) * (1 - I.RIDUZIONE_COEFF_ANNUA) ** 10) < 1e-12
    assert abs(mod.montante_a({"montante_contributivo": 50_000, "ral": 30_000, "crescita_reale": I.CRESCITA_REALE_RAL, "gestione": "fpld"}, 10)
               - I.proietta(50_000, 30_000, I.CRESCITA_REALE_RAL, I.PIL_REALE, 10, 1)[0]) < 0.01
    # il computo della Gestione Separata non è una costante altrove: è legato alla reference che lo documenta
    gs = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "references", "previdenza-gestione-separata.md"), encoding="utf-8").read()
    assert f"va l'aliquota di computo, il {mod.ALIQUOTA_COMPUTO_SEPARATA:.0%} di IVS" in gs


@test("O4 protezione: dati previdenziali da --from e da --dati, precedenza, chiavi della lente protette, ETA_AUTONOMIA da --set")
def t_o4_dati_previdenziali():
    mod = carica_modulo(FP)
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico(due=False))
    prev = _scrivi_json(os.path.join(tmp, "prev.json"), {
        "montante_attuale": 100_000, "ral_attuale": 30_000, "anzianita_contributiva": 3, "contributi_solo_dal_1996": True})
    letto = mod.leggi_da([cu, prev])[1]
    assert letto == {"montante_contributivo": 100_000, "ral": 30_000, "anzianita_contributiva": 3, "contributi_solo_dal_1996": True}
    # --dati prevale chiave per chiave, le altre restano da --from
    uniti = mod.unisci_previdenza({"persone": [{"anzianita_contributiva": 15, "contributi_solo_dal_1996": False}]}, letto)
    assert uniti["persone"] == [dict(letto, anzianita_contributiva=15, contributi_solo_dal_1996=False)]
    assert mod.unisci_previdenza({}, letto) == {"persone": [letto]}

    def esegui(dati, *altro):
        rc, out = run_script(FP, "--from", cu, *altro, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), cwd=tmp)
        assert rc == 0, out[-400:]
        return out
    out = esegui({})
    assert "al lordo delle prestazioni INPS" in out and "montante_contributivo" in out, out
    assert "invalidità: fabbisogno oggi €170.000" in out, out
    out = esegui({}, "--from", prev)
    assert "prima del 1996" in out and "meno di 5 anni" in out and "al lordo delle prestazioni" not in out, out
    out = esegui({"persone": [{"anzianita_contributiva": 15, "contributi_solo_dal_1996": False}]}, "--from", prev)
    assert "prima del 1996" not in out and "meno di 5 anni" not in out and "al netto delle prestazioni INPS" in out, out
    assert "fabbisogno oggi €170.000" not in out, out
    rotto = _scrivi_json(os.path.join(tmp, "r.json"), {"montante_attuale": 1, "contributi_solo_dal_1996": "forse"})
    rc, out = run_script(FP, "--from", cu, "--from", rotto, cwd=tmp)
    assert rc == 1 and "ERRORE:" in out and "contributi_solo_dal_1996" in out and "Traceback" not in out, out[-300:]
    # di persone[i] passano solo le chiavi note: i valori della lente non si toccano da --dati
    p = _n(mod, persone=[{"nu": 9, "eta_fine": 99, "pensione_netta": 1, "indice": 7, "ral": 30_000}])["persone"][0]
    assert (p["nu"], p["eta_fine"], p["pensione_netta"], p["indice"], p["ral"]) == (0.0, 50, 10_000, 0, 30_000)
    # ETA_AUTONOMIA viene dalle costanti risolte: da chi chiama e da --set
    n = _n(mod, [{"tipo": "figlio", "eta": 23}])
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 24}
    assert mod.orizzonte_morte(0, n) == 3 and mod.orizzonte_morte(0, n, c) == 1
    assert mod.serie_reddito_perso(0, "morte", n, _cu_sintetico(due=False), c)[0]["perso"] == 0.75 * 30_000
    figlio = {"a_carico": [{"tipo": "figlio", "eta": 23}]}
    assert "per 3 anni" in esegui(figlio) and "per 5 anni" in esegui(figlio, "--set", "ETA_AUTONOMIA=28")


@test("O4 protezione: tassi di sconto diversi per redditi, pensioni, assistenza e prestazioni INPS, valori chiusi")
def t_o4_tassi():
    # R_F 25%, premio della pensione 75%, premio del profilo 35%: fattori 1,25 (assistenza), 2 (pensioni e INPS), 1,6 (redditi).
    # Persona di 40 anni, pensione a 42, fine a 44: redditi 32.000 negli anni 1-2, pensione 16.000 negli anni 3-4.
    #   t = 0: redditi 32.000/1,6 + 32.000/2,56 = 20.000 + 12.500 = 32.500; pensione 16.000/8 + 16.000/16 = 3.000;
    #          assistenza 3.125 × (1/1,25 + 1/1,25² + 1/1,25³ + 1/1,25⁴) = 2.500 + 2.000 + 1.600 + 1.280 = 7.380
    #   t = 1: redditi 20.000; pensione 16.000/4 + 16.000/8 = 6.000; assistenza 2.500 + 2.000 + 1.600 = 6.100
    #   morte (75%): 26.625 e 19.500; invalidità: 42.880 e 32.100
    mod = carica_modulo(FP)
    cu = _cu_sintetico(due=False)
    cu["costanti"] = {"R_F": 0.25, "NU_PENSIONE": 0.75}
    cu["persone"][0].update(eta_pensione=42, eta_fine=44, pensione_netta=16_000, nu=0.35)
    for k, riga in enumerate(cu["proiezione"]):
        riga["persone"][0]["reddito"] = 32_000 if 1 <= k <= 2 else 0
    cu = mod.leggi_capitale_umano(cu)
    n = mod.nucleo(cu, {"legame": "coniugi", "a_carico": [{"tipo": "partner", "eta": 40, "eta_fine": 44}], "persone": [
        {"costi_assistenza_annui": 3_125, "montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000}]})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    for evento, attesi in (("morte", (26_625, 19_500)), ("invalidita", (42_880, 32_100))):
        serie = mod.serie_reddito_perso(0, evento, n, cu, c)
        assert len(serie) == 2 and all(abs(r["perso"] - a) < 0.01 for r, a in zip(serie, attesi)), (evento, serie)
    # prestazioni costanti per 4 e per 3 anni al fattore 2: 1/2 + 1/4 + 1/8 + 1/16 = 0,9375 e 1/2 + 1/4 + 1/8 = 0,875
    for t, fattore in ((0, 0.9375), (1, 0.875)):
        assert abs(mod.prestazioni(0, "morte", t, n, cu) - fattore * mod.flussi_superstiti(0, t, n)[0]) < 0.01
        assert abs(mod.prestazioni(0, "invalidita", t, n, cu) - fattore * mod.pensione_inabilita(0, t, n)[1]) < 0.01
        assert mod.prestazioni(0, "morte", t, n, cu) > 0
    # il partner vive 10 anni oltre l'età finale della persona (50): 20 flussi, ma a tasso zero ne valgono 10 (9 tra un anno)
    cu = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    n = mod.nucleo(cu, {"legame": "coniugi", "a_carico": [{"tipo": "partner", "eta": 40, "eta_fine": 60}], "persone": [
        {"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000}]})
    assert len(mod.flussi_superstiti(0, 0, n)) == 20
    assert abs(mod.prestazioni(0, "morte", 0, n, cu) - 10 * 2_491.80) < 0.01      # 60% di 4.153, sotto la soglia d'imposta
    assert abs(mod.prestazioni(0, "morte", 1, n, cu) - 9 * mod.flussi_superstiti(0, 1, n)[0]) < 0.01


@test("O4 protezione: bisogni di chi resta a tassi zero, debiti in linea retta, figli che escono, confronto tra le misure")
def t_o4_bisogni():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    b = {"spese_annue": 24_000, "debiti": [{"residuo": 50_000, "anni_residui": 10}], "spese_una_tantum": 5_000}
    serie = mod.serie_bisogni(0, "morte", n, cu, c, b)
    assert [r["t"] for r in serie] == [0, 1, 2, 3, 4] and [r["eta"] for r in serie] == [40, 41, 42, 43, 44]
    r = serie[0]
    # spese 24.000 × 2/3 × 10 anni; redditi di chi resta 5 × 20.000 + 5 × 8.000; patrimonio 30.000
    assert (r["spese"], r["debiti"], r["una_tantum"], r["redditi_di_chi_resta"], r["patrimonio"]) == (160_000, 50_000, 5_000, 140_000, 30_000)
    assert r["fabbisogno_segno"] == 45_000 and r["prestazioni"] == 0
    assert mod.debiti_residui(b["debiti"], 4) == 30_000 and mod.debiti_residui(b["debiti"], 12) == 0
    v = mod.serie_bisogni(0, "invalidita", n, cu, c, b)[0]
    assert v["spese"] == 240_000                                           # spese intere fino all'età finale della persona
    assert v["redditi_di_chi_resta"] == 140_000 and v["fabbisogno_segno"] == 125_000   # il proprio reddito perso non conta
    assert mod.serie_bisogni(0, "morte", n, cu, c, dict(b, quota_spese_persona=0.5))[0]["spese"] == 120_000
    assert "30%" in mod.confronto_misure(120_000, 45_000) and mod.confronto_misure(100_000, 90_000) is None
    assert "fabbisogno di oggi" in mod.confronto_misure(120_000, 45_000)
    assert mod.confronto_misure(0, 0) is None
    r = mod.serie_bisogni(0, "morte", n, cu, c, b, prestazioni=lambda i, evento, t: 1_000)[0]
    assert r["prestazioni"] == 1_000 and r["fabbisogno_segno"] == 44_000
    # assistenza dell'invalidità: 2.000 l'anno per 10 anni dentro le spese
    na = mod.nucleo(cu, {"legame": "coniugi", "persone": [{"costi_assistenza_annui": 2_000}]})
    assert mod.serie_bisogni(0, "invalidita", na, cu, c, b)[0]["spese"] == 260_000
    assert mod.serie_bisogni(0, "morte", na, cu, c, b)[0]["spese"] == 160_000
    # una persona sola con un figlio di 23 anni: 2 componenti, quota 1/3, orizzonte 3 anni, nessun reddito di chi resta:
    # spese 24.000 × 2/3 × 3 = 48.000; fabbisogno 48.000 + 50.000 + 5.000 − 30.000 = 73.000
    solo = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    r = mod.serie_bisogni(0, "morte", mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}]}), solo, c, b)[0]
    assert (r["spese"], r["redditi_di_chi_resta"], r["fabbisogno_segno"]) == (48_000, 0, 73_000)
    assert mod.serie_bisogni(0, "morte", mod.nucleo(solo, {}), solo, c, b) == []
    assert mod.serie_bisogni(0, "morte", mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 30}]}), solo, c, b) == []
    # la quota del figlio esce a ETA_AUTONOMIA: 3 componenti, quota 1/4, orizzonte 10 anni (partner)
    #   morte: 3 anni al 75% e 7 al 50% → 24.000 × (2,25 + 3,5) = 138.000
    #   invalidità: 3 anni interi e 7 al 75% → 24.000 × (3 + 5,25) = 198.000
    # un figlio già autonomo (25 anni con ETA_AUTONOMIA a 25) non conta tra i componenti né tra le quote che escono:
    # 2 componenti, quota 1/3, orizzonte 10 anni del figlio di 15 → 24.000 × 2/3 × 10 = 160.000; intere 240.000
    c25 = dict(c, ETA_AUTONOMIA=25)
    grande = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 25}, {"tipo": "figlio", "eta": 15}]})
    assert mod.serie_bisogni(0, "morte", grande, solo, c25, b)[0]["spese"] == 160_000
    assert mod.serie_bisogni(0, "invalidita", grande, solo, c25, b)[0]["spese"] == 240_000
    # l'inabile di 30 anni resta invece un componente fino alla sua età finale
    inab = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 30, "inabile": True, "eta_fine": 40}]})
    assert mod.serie_bisogni(0, "morte", inab, solo, c25, b)[0]["spese"] == 160_000
    # due figli di 23 e 21 anni che escono in anni diversi: 3 componenti, quota 1/4, uscite dopo 3 e 5 anni
    #   morte, orizzonte 5: 3 anni al 75% e 2 al 50% → 24.000 × (2,25 + 1) = 78.000
    #   invalidità, 10 anni: 3 interi, 2 al 75%, 5 al 50% → 24.000 × (3 + 1,5 + 2,5) = 168.000
    n2 = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}, {"tipo": "figlio", "eta": 21}]})
    assert [mod.serie_bisogni(0, e, n2, solo, c, b)[0]["spese"] for e in ("morte", "invalidita")] == [78_000, 168_000]
    nf = mod.nucleo(cu, {"legame": "coniugi", "a_carico": [{"tipo": "figlio", "eta": 23}]})
    assert mod.serie_bisogni(0, "morte", nf, cu, c, b)[0]["spese"] == 138_000
    assert mod.serie_bisogni(0, "invalidita", nf, cu, c, b)[0]["spese"] == 198_000
    # tassi: R_F 25%, premio della pensione 75%, premio del profilo di chi resta 35%; persona 2 in pensione dopo un anno,
    # fine a 42: spese 16.000 × (1/1,25 + 1/1,25²) = 23.040; redditi 32.000/1,6 + 16.000/2² = 24.000; debito non scontato
    t = _cu_sintetico()
    t["costanti"] = {"R_F": 0.25, "NU_PENSIONE": 0.75}
    t["persone"][1].update(eta_pensione=41, eta_fine=42, pensione_netta=16_000, nu=0.35)
    for k, riga in enumerate(t["proiezione"]):
        riga["persone"][1]["reddito"] = 32_000 if k == 1 else 0
    t = mod.leggi_capitale_umano(t)
    r = mod.serie_bisogni(0, "morte", mod.nucleo(t, {"legame": "coniugi"}), t, c, dict(b, quota_spese_persona=1 / 3))[0]
    assert abs(r["spese"] - 23_040) < 0.01 and abs(r["redditi_di_chi_resta"] - 24_000) < 0.01 and r["debiti"] == 50_000


    # i redditi di chi resta si fermano all'orizzonte della misura. Dopo l'invalidità è l'età finale di chi è colpito (50):
    # l'altra persona, che arriva a 55, porta 5 × 20.000 + 5 × 8.000 = 140.000; dopo la morte l'orizzonte è il suo (15 anni)
    lungo = _cu_sintetico(); lungo["persone"][1]["eta_fine"] = 55
    lungo = mod.leggi_capitale_umano(lungo)
    nl = mod.nucleo(lungo, {"legame": "coniugi"})
    assert [mod.serie_bisogni(0, e, nl, lungo, c, {"spese_annue": 36_000})[0]["redditi_di_chi_resta"]
            for e in ("invalidita", "morte")] == [140_000, 180_000]


@test("O4 protezione: blocco bisogni validato; la misura si stampa solo se c'è, con il confronto tra le due")
def t_o4_bisogni_ingresso():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())

    def esegui(bisogni):
        dati = {"legame": "coniugi"} | ({} if bisogni is None else {"bisogni": bisogni})
        return run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), cwd=tmp)
    ok = {"spese_annue": 24_000}
    for cattivo, atteso in (([], "bisogni"), ({}, "spese_annue"), ({"spese_annue": -1}, "spese_annue"),
                            ({"spese_annue": "tante"}, "spese_annue"),
                            (dict(ok, quota_spese_persona=1.5), "quota_spese_persona"),
                            (dict(ok, spese_una_tantum=-5), "spese_una_tantum"),
                            (dict(ok, debiti={}), "debiti"), (dict(ok, debiti=[5]), "debiti"),
                            (dict(ok, debiti=[{"anni_residui": 5}]), "residuo"),
                            (dict(ok, debiti=[{"residuo": -1, "anni_residui": 5}]), "residuo"),
                            (dict(ok, debiti=[{"residuo": 1}]), "anni_residui"),
                            (dict(ok, debiti=[{"residuo": 1, "anni_residui": 0}]), "anni_residui")):
        rc, out = esegui(cattivo)
        assert rc == 1 and "ERRORE:" in out and atteso in out and "Traceback" not in out, (cattivo, out[-300:])
    rc, out = esegui(None)
    assert rc == 0 and "misura dei bisogni non calcolata: servono le spese annue del nucleo (blocco `bisogni`)" in out, out
    rc, out = esegui(ok)
    assert rc == 0 and "BISOGNI DI CHI RESTA" in out and "non calcolata" not in out and "oltre il 30%" in out, out
    # quota × (1 + figli a carico) al 100%: le spese dopo la morte si azzerano quando i figli escono
    # (figlio di 20 anni: esce dopo 6, il partner resta per 10; uno di 10 anni esce per ultimo, a orizzonte finito)
    for quota, eta, avviso in ((0.5, 20, True), (0.4, 20, False), (0.5, 10, False)):
        dati = {"legame": "coniugi", "a_carico": [{"tipo": "figlio", "eta": eta}],
                "bisogni": dict(ok, quota_spese_persona=quota)}
        rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), cwd=tmp)
        assert rc == 0 and ("quota_spese_persona × (1 + figli a carico)" in out) is avviso, (quota, out[:900])
    # l'avviso esce solo se le spese arrivano a zero mentre qualcuno dipende ancora da quel reddito
    mod = carica_modulo(FP)
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}

    def avviso_quota(quota, a_carico, due=False):
        n = _n(mod, a_carico, "coniugi" if due or any(a["tipo"] == "partner" for a in a_carico) else None, due)
        return [("da subito" in a, "quando escono i figli" in a) for a in mod.avvisi_bisogni(n, c, {"quota_spese_persona": quota})]
    figlio, inabile = {"tipo": "figlio", "eta": 10}, {"tipo": "figlio", "eta": 30, "inabile": True}
    assert avviso_quota(1, [figlio]) == [(True, False)]                      # senza partner: le spese si azzerano subito
    assert avviso_quota(1, [], due=True) == [(True, False)]
    assert avviso_quota(1, []) == []                                         # nessuno dipende: nessuna spesa da contare
    assert avviso_quota(0.5, [figlio]) == []                                 # esce il figlio e finisce l'orizzonte
    assert avviso_quota(0.5, [figlio, dict(figlio, eta=5)]) == [(False, True)]
    assert avviso_quota(0.5, [figlio, inabile]) == [(False, True)]           # escono i 50% del primo, l'inabile dipende ancora
    # il solo figlio inabile resta fino ai 90 anni, 60 da oggi: il partner di 40 anni con fine a 60 non gli sopravvive
    assert avviso_quota(0.5, [inabile, {"tipo": "partner", "eta": 40, "eta_fine": 60}]) == []
    assert avviso_quota(0.5, [dict(inabile, eta_fine=35), {"tipo": "partner", "eta": 40, "eta_fine": 60}]) == [(False, True)]


@test("O4 protezione: picco, esaurimento, andamento, scoperto con le coperture; gate nei tre stati; sensibilità")
def t_o4_forma_gate():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    serie = mod.serie_reddito_perso(0, "morte", n, cu, c)
    cop = [{"evento": "morte", "capitale": 60_000, "anni_residui": 2, "assicurato": 1},
           {"evento": "invalidita", "capitale": 99_000, "assicurato": 1}, {"evento": "morte", "capitale": 99_000, "assicurato": 2}]
    coperto = [mod.capitale_coperto(0, "morte", t, cop) for t in range(5)]
    assert coperto == [60_000, 60_000, 0, 0, 0]
    entrambi = [{"evento": "morte_e_invalidita", "capitale": 1_000, "assicurato": 1},
                {"evento": "non_autosufficienza", "capitale": 5_000, "assicurato": 1}]
    assert [mod.capitale_coperto(0, e, 30, entrambi) for e in ("morte", "invalidita")] == [1_000, 1_000]
    f = mod.forma(serie, coperto)
    assert (f["picco"], f["anno_picco"], f["esaurimento"], f["eta_esaurimento"], f["andamento"]) == (120_000, 0, 4, 44, "decrescente")
    assert f["eta_picco"] == 40
    assert f["scoperto"] == [60_000, 27_500, 55_000, 22_500, 0] and f["primo_anno_scoperto"] == 0
    assert f["scadenza_prima_dell_esaurimento"] == 2
    inv = mod.forma(mod.serie_reddito_perso(0, "invalidita", n, cu, c), [0] * 5)
    assert inv["esaurimento"] is None and inv["eta_esaurimento"] is None     # ancora positivo alla pensione
    assert inv["scadenza_prima_dell_esaurimento"] is None

    def righe(*valori):
        return [{"t": t, "eta": 40 + t, "fabbisogno": x} for t, x in enumerate(valori)]

    def andamento(*valori):
        return mod.forma(righe(*valori), [0] * len(valori))["andamento"]
    assert andamento(10, 50, 30, 0) == "crescente poi decrescente"
    assert andamento(100, 90, 95, 0) == "decrescente"                       # risale del 5% del picco: entro la tolleranza
    assert andamento(100, 40, 90, 0) == "irregolare" and andamento(10, 20, 30) == "irregolare"
    assert andamento(50, 10, 100, 0) == "irregolare"
    # coperto oltre il fabbisogno: lo scoperto è zero, mai negativo
    oltre = mod.forma(righe(10, 0), [50, 5])
    assert oltre["scoperto"] == [0, 0] and oltre["primo_anno_scoperto"] is None
    zero = righe(0, 0, 0)
    fz = mod.forma(zero, [0] * 3)
    assert fz["picco"] == 0 and fz["andamento"] == "nessuno" and fz["esaurimento"] == 0
    assert fz["primo_anno_scoperto"] is None and fz["scoperto"] == [0, 0, 0]
    vuota = mod.forma([], [])
    assert (vuota["picco"], vuota["andamento"], vuota["esaurimento"], vuota["scoperto"]) == (0, "nessuno", None, [])
    g = mod.gate
    assert g(serie, f, "morte", 10, False, 28_000) == {"aperto": True, "motivi": []}
    assert g(serie, f, "morte", 10, True, 28_000)["motivi"] == ["dati d'esempio"]
    assert "fabbisogno sotto la soglia" in g(zero, fz, "morte", 10, False, 28_000)["motivi"]
    assert g(serie, f, "invalidita", None, False, 28_000)["aperto"] is True  # l'invalidità non chiede persone a carico
    assert g(serie, f, "morte", 0, True, 120_000)["motivi"] == ["dati d'esempio", "nessuna persona a carico",
                                                                "fabbisogno sotto la soglia"]
    assert mod.lettura(f, {"aperto": False, "motivi": ["dati d'esempio"]}) is None
    # tabella: ogni cinque anni, il picco (3), l'esaurimento (7) e l'ultimo (13)
    lunga = righe(10, 20, 30, 50, 30, 20, 10, 0, 0, 0, 0, 0, 0, 0)
    fl = mod.forma(lunga, [0] * 14)
    assert (fl["anno_picco"], fl["esaurimento"]) == (3, 7)

    def stampato(funzione, *argomenti):
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            funzione(*argomenti)
        return uscita.getvalue()
    chiuso = {"aperto": False, "motivi": ["dati d'esempio"]}
    tabella = stampato(mod.stampa_tabella, [(0, "morte", lunga)], [(0, "morte", fl, chiuso, None)], None, [])
    assert [int(m) for m in re.findall(r"^\s+(\d+)\s+\d+\s+€", tabella, re.M)] == [0, 3, 5, 7, 10, 13], tabella
    # serie piatta: la riga dell'andamento dice «all'incirca costante»
    piatta = mod.forma(righe(100, 99, 100), [0] * 3)
    testo = stampato(mod.stampa_forme, [(0, "morte", piatta, chiuso, None)], "FORMA")
    assert "andamento all'incirca costante" in testo and "decrescente" not in testo, testo
    testo = mod.lettura(f, {"aperto": True, "motivi": []})
    assert "44" in testo and "non è consulenza" in testo and "€" not in testo  # rimanda alla tabella, nessun capitale
    assert "scade tra 2 anni" in testo and "cala nel tempo" in testo
    lungo = mod.lettura(inv, {"aperto": True, "motivi": []})
    assert "fino alla pensione" in lungo and "non è consulenza" in lungo and "€" not in lungo and "scade" not in lungo
    s = {(r["parametro"], r["variante"]): r for r in mod.sensibilita(0, n, cu, c)}
    assert s[("QUOTA_CONSUMO_PROPRIO", "+10 punti")]["picco"] == 100_000     # 0,65 × 200.000 − 30.000
    assert s[("QUOTA_CONSUMO_PROPRIO", "+10 punti")]["delta"] == -20_000
    assert s[("QUOTA_CONSUMO_PROPRIO", "−10 punti")]["picco"] == 140_000
    assert s[("QUOTA_PATRIMONIO_DISPONIBILE", "0,5")]["picco"] == 130_000
    assert ("legame", "conviventi") in s and {r["evento"] for r in s.values()} == {"morte"}
    for punti, tasso in (("+1 punto", 0.01), ("−1 punto", -0.01)):           # il patrimonio resta quello del percorso base
        atteso = 0.75 * (sum(30_000 / (1 + tasso) ** k for k in range(1, 6))
                         + sum(10_000 / (1 + tasso) ** k for k in range(6, 11))) - 30_000
        assert abs(s[("R_F", punti)]["picco"] - atteso) < 0.01, punti
    assert cu["costanti"]["R_F"] == 0.0 and n["legame"] == "coniugi" and "consumo_proprio" not in n["persone"][0]
    # quota dichiarata dalla persona: la variante parte da quella e resta tra 0 e 1
    alta = mod.nucleo(cu, {"legame": "coniugi", "persone": [{"consumo_proprio": 0.95}]})
    r = {(x["parametro"], x["variante"]): x for x in mod.sensibilita(0, alta, cu, c)}
    assert r[("QUOTA_CONSUMO_PROPRIO", "+10 punti")]["picco"] == 0
    assert abs(r[("QUOTA_CONSUMO_PROPRIO", "−10 punti")]["picco"] - (0.15 * 200_000 - 30_000)) < 0.01
    # con le prestazioni INPS il convivente perde la pensione ai superstiti: stesso calcolo del nucleo rifatto a mano
    dati = {"persone": [{"montante_contributivo": 100_000, "anzianita_contributiva": 10, "ral": 40_000}]}
    np_ = mod.nucleo(cu, dict(dati, legame="coniugi"))
    r = {(x["parametro"], x["variante"]): x for x in mod.sensibilita(0, np_, cu, c)}[("legame", "conviventi")]
    nc = mod.nucleo(cu, dict(dati, legame="conviventi"))
    atteso = max(x["fabbisogno"] for x in mod.serie_reddito_perso(
        0, "morte", nc, cu, c, lambda i, evento, t: mod.prestazioni(i, evento, t, nc, cu, c)))
    assert r["picco"] == atteso and r["delta"] > 0
    # nessuno dipende dal reddito: la sensibilità è quella dell'invalidità, senza la riga del legame
    solo = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    r = mod.sensibilita(0, mod.nucleo(solo, {}), solo, c)
    # sull'invalidità la quota di consumo proprio non può incidere: nessuna riga, nemmeno nel JSON
    assert {x["evento"] for x in r} == {"invalidita"} and len(r) == 3
    assert {x["parametro"] for x in r} == {"R_F", "QUOTA_PATRIMONIO_DISPONIBILE"}


@test("O4 protezione: coperture validate; forma, lettura e sensibilità a terminale")
def t_o4_coperture_ingresso():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())

    def esegui(coperture, *extra, due=True):
        dati = {"coperture": coperture} | ({"legame": "coniugi"} if due else {})
        base = cu if due else _scrivi_json(os.path.join(tmp, "s.json"), _cu_sintetico(due=False))
        return run_script(FP, "--from", base, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), *extra, cwd=tmp)
    ok = {"evento": "morte", "capitale": 60_000, "anni_residui": 2, "assicurato": 1}
    for cattivo, atteso in ((dict(ok, evento="furto"), "evento"), ({"capitale": 1, "assicurato": 1}, "evento"),
                            (dict(ok, capitale=-1), "capitale"), (dict(ok, capitale="tanto"), "capitale"),
                            ({"evento": "morte", "assicurato": 1}, "capitale"),
                            (dict(ok, anni_residui=0), "anni_residui"), (dict(ok, anni_residui=None), "anni_residui"),
                            (dict(ok, assicurato=3), "assicurato"), (dict(ok, assicurato=True), "assicurato"),
                            ({"evento": "morte", "capitale": 1}, "assicurato")):
        rc, out = esegui([cattivo])
        assert rc == 1 and "ERRORE:" in out and atteso in out and "Traceback" not in out, (cattivo, out[-300:])
    rc, out = esegui([dict(ok, assicurato=2)], due=False)
    assert rc == 1 and "assicurato" in out and "Traceback" not in out, out[-300:]
    rc, out = esegui([dict(ok, assicurato="familiare_a_carico")])
    assert rc == 0, out[-500:]
    rc, out = esegui([ok], "--set", "SOGLIA_FABBISOGNO=1000")
    for atteso in ("FORMA DEL FABBISOGNO", "SENSIBILITÀ", "si esaurisce a 44 anni", "fino alla pensione",
                   "scade tra 2 anni", "non è consulenza", "QUOTA_CONSUMO_PROPRIO +10 punti", "legame conviventi"):
        assert rc == 0 and atteso in out, (atteso, out)
    rc, out = esegui([ok], "--set", "SOGLIA_FABBISOGNO=1000000")
    assert rc == 0 and "lettura non mostrata: fabbisogno sotto la soglia" in out and "non è consulenza" in out, out


@test("O4 fisco: tetti che si assorbono, premi del datore, intestazione, tracciabilità, tetto alle spese, riduzioni per reddito, capienza")
def t_o4_fisco():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    def conto(coperture, reddito=40_000, k=0, **contribuente):
        p = dict({"reddito_complessivo": reddito}, **contribuente)
        n = mod.nucleo(cu, {"legame": "coniugi", "persone": [p, {"reddito_complessivo": 30_000}]})
        return mod.conto_fiscale(k, n, coperture)
    def cop(premio, evento="morte", **altro):
        return dict({"evento": evento, "capitale": 100_000, "premio_annuo": premio, "contraente": 1, "assicurato": 1,
                     "stipulata_dal_2025": False}, **altro)
    r = conto([cop(800)])
    assert (r["premio_nel_tetto"], round(r["detrazione"], 2), round(r["premio_netto"], 2), r["tetto_residuo"]) == (530, 100.70, 699.30, 0)
    assert any("270" in x for x in r["letture"])                             # euro di premio senza detrazione
    assert round(conto([cop(400), cop(700, tutela_disabilita_grave=True)])["detrazione"], 2) == 142.50     # 750 assorbe i 530
    assert round(conto([cop(530), cop(1_000, "non_autosufficienza")])["detrazione"], 2) == 245.32          # 1.291,14 assorbe tutto
    assert round(conto([cop(400, premio_detratto_dal_datore=300)])["detrazione"], 2) == 43.70             # restano 230 di tetto
    assert round(conto([cop(1_000, quota_premio_rischio=0.3)])["detrazione"], 2) == 57.00                  # polizza mista: 300 ammessi
    for non_ammessa, motivo in ((cop(400, pagamento_tracciabile=False), "tracciabile"),
                                (cop(400, "invalidita", invalidita_minima=3), "5%"),
                                (cop(400, assicurato=2), "a carico")):
        r = conto([non_ammessa])
        assert r["detrazione"] == 0 and motivo in r["premi"][0]["motivo"], r["premi"]
    assert round(conto([cop(400, assicurato="familiare_a_carico")])["detrazione"], 2) == 76.00
    assert any("a carico" in x for x in conto([cop(400, assicurato=2)])["letture"])                         # la regola, detta
    assert conto([cop(400, contraente=2, assicurato=2)])["premio_pagato"] == 0                             # detrae l'altro contribuente
    # tetto alle spese oltre 75.000: 14.000 × 0,50 = 7.000 (Tabella 11 delle istruzioni del 730/2026)
    # i premi si contano dopo le altre spese (è quanto il premio aggiunge): di 7.000 non resta nulla per i 530
    r = conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000)
    assert (r["premio_dopo_tetto_spese"], r["detrazione"], r["detrazione_utilizzabile"], r["premio_netto"]) == (0, 0, 0, 530)
    r = conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=6_800)   # restano 200: 200 × 19% = 38
    assert r["premio_dopo_tetto_spese"] == 200 and (round(r["detrazione"], 2), round(r["premio_netto"], 2)) == (38.00, 492.00)
    assert conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=20_000)["premio_dopo_tetto_spese"] == 0   # mai negativo
    assert round(conto([cop(530)], 80_000, altri_oneri_detraibili=7_000)["detrazione"], 2) == 100.70       # contratto del 2024: fuori
    assert round(conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000, figli_a_carico=3)["detrazione"], 2) == 100.70
    # con tre figli il coefficiente è 1: 14.000 − 13.800 di altre spese = 200 di posto (con 0,85 sarebbe zero)
    assert conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=13_800,
                 figli_a_carico=3)["premio_dopo_tetto_spese"] == 200
    assert round(conto([cop(530, stipulata_dal_2025=True)], 110_000, altri_oneri_detraibili=7_000, figli_a_carico=1)["detrazione"], 2) == 0  # 8.000 × 0,70 = 5.600, già superati
    assert round(conto([cop(530)], 180_000)["detrazione"], 2) == 50.35 and conto([cop(530)], 240_000)["detrazione"] == 0
    assert any("440" in a for a in conto([cop(530)], 210_000)["avvisi"])
    assert any("capienza" in a for a in conto([cop(530)], 400)["avvisi"])    # IRPEF lorda 92 euro
    senza = mod.conto_fiscale(0, mod.nucleo(cu, {"legame": "coniugi"}), [cop(530)])
    assert senza["detrazione"] is None and any("reddito_complessivo" in a for a in senza["avvisi"])
    assert round(conto([cop(530, stipulata_dal_2025=True)], 80_000)["detrazione"], 2) == 100.70             # altri oneri a zero: nessuna divisione per zero
    # tetti annidati: 800 ordinari ne usano 530, i 100 per la disabilità grave si aggiungono; il residuo è del tetto più alto
    r = conto([cop(800), cop(100, tutela_disabilita_grave=True)])
    assert (r["premio_nel_tetto"], r["tetto_residuo"]) == (630, 120)
    # con tipi diversi la lettura dice a quali premi vale il residuo
    residuo = [x for x in r["letture"] if x.startswith("tetto residuo della persona 1")][0]
    assert "vale per i premi" in residuo and "disabilità grave" in residuo and "ordinari: €0,00" in residuo, residuo
    assert not any("vale per" in x for x in conto([cop(100)])["letture"])
    # il datore oltre il tetto del suo tipo occupa posto solo fino a quel tetto: al premio di 400 restano 750 − 530 = 220
    r = conto([cop(400, tutela_disabilita_grave=True), cop(0, premio_detratto_dal_datore=1_000)])
    assert (r["premio_nel_tetto"], round(r["detrazione"], 2), r["tetto_residuo"]) == (220, 41.80, 0)
    assert any("premio_detratto_dal_datore" in a and "€530" in a for a in r["avvisi"]), r["avvisi"]
    assert not any("premio_detratto_dal_datore" in a for a in conto([cop(400, premio_detratto_dal_datore=530)])["avvisi"])
    # il datore che riempie il tetto della non autosufficienza lascia agli altri premi solo il resto
    assert abs(conto([cop(400), cop(0, "non_autosufficienza", premio_detratto_dal_datore=1_000)])["premio_nel_tetto"] - 291.14) < 1e-9
    # il tetto di 750 vale per il solo rischio di morte
    r = conto([cop(700, "invalidita", tutela_disabilita_grave=True)])
    assert r["premio_nel_tetto"] == 530 and any("750" in a for a in r["avvisi"])
    # contratti di date diverse sotto lo stesso tetto: quota in proporzione ai premi, e solo quella entra nel tetto alle spese
    r = conto([cop(530), cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000)
    assert r["premio_dopo_tetto_spese"] == 265                               # i 265 del 2024; per quelli del 2025 non resta posto
    r = conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000, figlio_con_disabilita=True)
    assert r["premio_dopo_tetto_spese"] == 530
    # soglie esatte: a 75.000 niente tetto alle spese, a 100.000 la base è ancora 14.000, a 120.000 e 200.000 nessuna riduzione
    nuovo = cop(530, stipulata_dal_2025=True)
    assert any("start-up" in a and "sanitarie" in a and "detrazioni forfetarie" in a
               for a in conto([nuovo], 80_000)["avvisi"])                     # le spese fuori dal tetto
    assert conto([nuovo], 75_000, altri_oneri_detraibili=20_000)["premio_dopo_tetto_spese"] == 530
    assert conto([nuovo], 100_000, altri_oneri_detraibili=6_470)["premio_dopo_tetto_spese"] == 530
    assert round(conto([cop(530)], 120_000)["detrazione"], 2) == 100.70
    assert not any("440" in a for a in conto([cop(530)], 200_000)["avvisi"])
    # senza contraente vale l'assicurato; il tetto residuo dell'altro contribuente è tra le letture; reddito zero non rompe nulla
    altra = cop(100, assicurato=2); del altra["contraente"]
    assert conto([altra])["premio_pagato"] == 0 and conto([altra], k=1)["premio_pagato"] == 100
    assert any("persona 2" in x and "430" in x for x in conto([cop(200), altra])["letture"])
    # capienza: la detrazione teorica resta, quella utilizzabile non supera l'IRPEF lorda e il premio netto usa questa
    def capienza(reddito):
        r = conto([cop(530)], reddito)
        return ([round(r[x], 2) for x in ("detrazione", "detrazione_utilizzabile", "premio_netto")],
                [a for a in r["avvisi"] if "l'IRPEF lorda è" in a])
    valori, avvisi = capienza(0)                                             # IRPEF lorda 0: netto 530 − 0
    assert valori == [100.70, 0, 530] and len(avvisi) == 1 and "non si usa" in avvisi[0], (valori, avvisi)
    valori, avvisi = capienza(400)                                           # 400 × 23% = 92; netto 530 − 92 = 438
    assert valori == [100.70, 92, 438] and len(avvisi) == 1 and "€92,00" in avvisi[0], (valori, avvisi)
    assert capienza(40_000) == ([100.70, 100.70, 429.30], [])                # 530 − 100,70
    assert senza["detrazione_utilizzabile"] is None and senza["premio_netto"] is None

    # le detrazioni per lavoro o pensione vengono prima: l'avviso esce se IRPEF lorda − 1.955 < detrazione (100,70), cioè
    # sotto (1.955 + 100,70) / 23% = 8.937,83 euro; il numero non cambia
    def imposta_netta(reddito):
        r = conto([cop(530)], reddito)
        return round(r["premio_netto"], 2), sum("lavoro o pensione vengono prima" in a for a in r["avvisi"])
    assert imposta_netta(8_000) == (429.30, 1)
    assert imposta_netta(8_930) == (429.30, 1) and imposta_netta(8_940) == (429.30, 0)
    assert imposta_netta(0) == (530, 1)
    assert not any("vengono prima" in a for a in conto([cop(530)], 240_000)["avvisi"])     # nessuna detrazione, nessun avviso
    assert not any("vengono prima" in a for a in conto([], 8_000)["avvisi"])
    # anche gli altri oneri dichiarati prendono posto, contati al 19%: a 20.000 euro IRPEF 4.600 − detrazione da lavoro
    # 2.642,31 (1.910 + 1.190 × 8.000 / 13.000) = 1.957,69; meno i 100,70 dei premi restano 1.856,99, cioè 9.773,63 di spese
    def con_oneri(altri):
        r = conto([cop(530)], 20_000, altri_oneri_detraibili=altri)
        return round(r["premio_netto"], 2), sum("vengono prima" in a and "contati al 19%" in a for a in r["avvisi"])
    assert con_oneri(9_770) == (429.30, 0) and con_oneri(9_780) == (429.30, 1)   # il numero non cambia
    # con persone a carico l'avviso dice che anche quelle detrazioni non sono calcolate; mai un importo
    def avviso_capienza(a_carico):
        n = mod.nucleo(cu, {"legame": "coniugi", "a_carico": a_carico, "persone": [{"reddito_complessivo": 8_000}]})
        return [a for a in mod.conto_fiscale(0, n, [cop(530)])["avvisi"] if "vengono prima" in a]
    con, senza_carico = avviso_capienza([{"tipo": "figlio", "eta": 5}]), avviso_capienza([])
    assert len(con) == len(senza_carico) == 1 and "familiari a carico" in con[0] and "€" not in con[0], con
    assert "familiari a carico" not in senza_carico[0] and "contati al 19%" not in senza_carico[0], senza_carico
    # riparto del tetto di premio tra contratti di prima e dal 2025: l'avviso c'è solo se un altro ordine cambia il conto
    def riparto(coperture, reddito=80_000, altri=20_000):
        r = conto(coperture, reddito, altri_oneri_detraibili=altri)
        return round(r["detrazione"], 2), any("non fissa un ordine" in a for a in r["avvisi"])
    misti = [cop(530), nuovo]
    assert riparto(misti) == (50.35, True)                                   # restano i soli 265 del 2024: 265 × 19%
    assert riparto(misti, altri=6_000) == (100.70, False)                    # 6.000 + 530 < 7.000: nessun ordine cambia nulla
    assert riparto(misti, altri=6_600) == (100.70, True)                     # 6.865 < 7.000, ma con il 2025 per primo 7.130
    assert riparto([cop(200), cop(300, stipulata_dal_2025=True)])[1] is False   # 500 < 530: ci stanno tutti
    assert riparto([nuovo, nuovo])[1] is False                               # una sola epoca
    assert riparto(misti, 70_000) == (100.70, False)                         # sotto 75.000 nessun tetto alle spese
    assert riparto(misti, 240_000) == (0, False)                             # detrazione azzerata comunque
    # epoche diverse sotto tetti annidati: 530 del 2024, poi 761,14 del 2025 che le altre spese lasciano fuori: 530 × 19%
    assert riparto([cop(530), cop(1_291.14, "non_autosufficienza", stipulata_dal_2025=True)]) == (100.70, True)
    # il contrario: i 530 del 2025 restano fuori dal tetto alle spese, contano i 761,14 del 2024: 761,14 × 19% = 144,62
    assert riparto([nuovo, cop(1_291.14, "non_autosufficienza")]) == (144.62, True)
    # oltre il tetto alle spese sceglie il contribuente (circolare AdE 6/E/2025): il conto mette i premi per ultimi,
    # l'avviso dà la detrazione con i premi per primi
    def scelta(coperture, reddito=80_000, altri=7_000):
        r = conto(coperture, reddito, altri_oneri_detraibili=altri)
        return round(r["detrazione"], 2), [a for a in r["avvisi"] if "6/E/2025" in a]
    for coperture, reddito, altri, ultimi, primi in (
            ([nuovo], 80_000, 7_000, 0, "€100,70"),                          # 530 × 19%
            ([nuovo], 80_000, 6_800, 38.00, "€100,70"),                      # restano 200 × 19%
            ([nuovo], 180_000, 4_000, 0, "€50,35"),                          # tetto 8.000 × 0,50 = 4.000; metà detrazione
            (misti, 80_000, 7_000, 50.35, "€100,70"),                        # i 265 del 2024 restano comunque: 265 × 19%
            # prima il tetto alle spese, poi la riduzione per reddito: restano 200 di posto, 200 × 19% × 0,5
            ([nuovo], 180_000, 3_800, 19.00, "€50,35")):
        valore, avvisi = scelta(coperture, reddito, altri)
        assert valore == ultimi and len(avvisi) == 1 and primi in avvisi[0] and "per ultimi" in avvisi[0], (valore, avvisi)
    # il tetto non morde, il contratto è del 2024, il reddito è sotto la soglia o azzera la detrazione: nessun avviso
    assert scelta([nuovo], altri=6_470) == (100.70, [])                      # 6.470 + 530 = 7.000 esatti
    assert not scelta([cop(530)])[1] and not scelta([nuovo], 70_000)[1] and not scelta([nuovo], 240_000)[1]
    assert any("spese sanitarie" in a for a in conto([cop(530)], 210_000)["avvisi"])   # fuori dal taglio di 440 euro
    # stipulata_dal_2025 assente vale «fino al 2024»: fuori dal tetto alle spese (530 × 19%), e oltre 75.000 lo dice
    senza_data = cop(530); del senza_data["stipulata_dal_2025"]
    def data_mancante(coperture, reddito):
        r = conto(coperture, reddito, altri_oneri_detraibili=7_000)
        return round(r["detrazione"], 2), sum("manca stipulata_dal_2025" in a for a in r["avvisi"])
    assert data_mancante([senza_data], 80_000) == (100.70, 1)
    assert data_mancante([senza_data], 75_000) == (100.70, 0)
    assert data_mancante([cop(530)], 80_000) == (100.70, 0)
    assert data_mancante([dict(senza_data, premio_annuo=0)], 80_000) == (0, 0)
    vuoto = conto([])
    assert (vuoto["detrazione"], vuoto["tetto_residuo"], vuoto["letture"]) == (0, 530, [])


@test("O4 fisco: campi fiscali validati, conto a terminale, letture solo con dati veri")
def t_o4_fisco_ingresso():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    solo = _scrivi_json(os.path.join(tmp, "s.json"), _cu_sintetico(due=False))

    def esegui(copertura, persona=None, base=cu):
        dati = {"coperture": [copertura], "persone": [persona or {}]} | ({"legame": "coniugi"} if base == cu else {})
        return run_script(FP, "--from", base, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), cwd=tmp)
    ok = {"evento": "morte", "capitale": 60_000, "premio_annuo": 800, "assicurato": 1}
    for campo, valori in (("premio_annuo", (-1, "tanto", None)), ("quota_premio_rischio", (1.5, -0.1, True)),
                          ("premio_detratto_dal_datore", (-1,)), ("contraente", (3, True, None, "familiare_a_carico")),
                          ("invalidita_minima", (-1, 101)), ("stipulata_dal_2025", (1, "2025-03")),
                          ("pagamento_tracciabile", ("si",)), ("tutela_disabilita_grave", (0,))):
        for valore in valori:
            rc, out = esegui(dict(ok, **{campo: valore}))
            assert rc == 1 and "ERRORE:" in out and campo in out and "Traceback" not in out, (campo, valore, out[-300:])
    for campo, valori in (("reddito_complessivo", (-1, "x")), ("altri_oneri_detraibili", (-1,)),
                          ("figli_a_carico", (-1, 1.5)), ("figlio_con_disabilita", (1,))):
        for valore in valori:
            rc, out = esegui(ok, {campo: valore})
            assert rc == 1 and "ERRORE:" in out and campo in out and "Traceback" not in out, (campo, valore, out[-300:])
    rc, out = esegui(dict(ok, contraente=2), base=solo)
    assert rc == 1 and "contraente" in out and "Traceback" not in out, out[-300:]
    rc, out = esegui(dict(ok, assicurato="familiare_a_carico"))               # chi detrae non si può dedurre
    assert rc == 1 and "contraente" in out and "Traceback" not in out, out[-300:]
    rc, out = esegui(ok, {"reddito_complessivo": 40_000})
    for atteso in ("DETRAZIONE DEI PREMI", "€100,70", "€699,30", "€270,00"):
        assert rc == 0 and atteso in out, (atteso, out)
    assert "utilizzabile" not in out, out[-600:]
    rc, out = esegui(ok, {"reddito_complessivo": 400})                       # 800 − 92 = 708
    assert rc == 0 and "utilizzabile €92,00" in out and "€708,00" in out, out[-600:]
    rc, out = esegui(ok)
    assert rc == 0 and "manca reddito_complessivo" in out and "Traceback" not in out, out[-600:]
    rc, out = run_script(FP, cwd=tmp)                                         # l'esempio: il conto sì, le letture no
    assert rc == 0 and "DETRAZIONE DEI PREMI" in out and "€79,80" in out and "contraente e assicurato diversi" in out, out[-900:]
    assert "tetto residuo della persona" not in out, out[-900:]


@test("O4 protezione: report e JSON sull'esempio e sul nucleo sintetico; la serie all'anno 0 è il fabbisogno di oggi; disclaimer")
def t_o4_report_json():
    tmp = tempfile.mkdtemp()
    rc, out = run_script(FP, "--json", "p.json", cwd=tmp)                    # senza argomenti: l'esempio
    assert rc == 0 and "dati d'esempio" in out and "Traceback" not in out, out[-400:]
    d = json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
    assert d["dati_esempio"] is True and len(d["persone"]) == 2 and d["perimetro"]["bisogni"] is True
    assert d["perimetro"] == {"n_persone": 2, "legame": "coniugi", "a_carico": 1, "prestazioni_inps": True, "bisogni": True}
    for p in d["persone"]:
        for ev in ("morte", "invalidita"):
            e = p[ev]
            assert e["serie"][0]["fabbisogno"] == e["oggi"]["reddito_perso"]["fabbisogno"]
            assert e["serie"][0]["fabbisogno_bisogni"] == e["oggi"]["bisogni"]["fabbisogno"]
            assert set(e["serie"][0]) == {"t", "eta", "fabbisogno", "fabbisogno_segno", "fabbisogno_bisogni", "coperto",
                                          "scoperto"}
            assert e["gate"] == {"aperto": False, "motivi": ["dati d'esempio"]} and e["lettura"] is None
    assert "è la lettura di una stima" not in out                            # gate chiuso: mai la lettura
    assert "non è consulenza" in d["disclaimer"] and d["disclaimer"] in out
    assert [x["persona"] for x in d["fisco"]["contribuenti"]] == [1, 2]
    assert d["fisco"]["contribuenti"][1]["premi"][0]["ammesso"] is False      # la polizza incrociata dell'esempio
    assert all(x["letture"] == [] and "detrazione_utilizzabile" in x for x in d["fisco"]["contribuenti"])
    assert d["avvisi"] and all(a in out for a in d["avvisi"])                  # anche quelli sulle stime INPS
    assert any("maggiorazione" in a for a in d["avvisi"])
    assert {x["persona"] for x in d["sensibilita"]} == {1, 2}
    # ordine delle sezioni (spec §8.2)
    sezioni = ("PERIMETRO", "FABBISOGNO (reddito perso", "BISOGNI DI CHI RESTA", "ANNO PER ANNO", "FORMA DEL FABBISOGNO",
               "SENSIBILITÀ", "DETRAZIONE DEI PREMI", "ALL'INCASSO", d["disclaimer"])
    posizioni = [out.index(x) for x in sezioni]
    assert posizioni == sorted(posizioni), posizioni
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi"})
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "s.json", cwd=tmp)
    s = json.load(open(os.path.join(tmp, "s.json"), encoding="utf-8"))
    assert rc == 0 and [r["fabbisogno"] for r in s["persone"][0]["morte"]["serie"]] == [120_000, 87_500, 55_000, 22_500, 0]
    assert s["persone"][0]["morte"]["gate"]["aperto"] is True and "€120.000" in out
    assert "al lordo delle prestazioni INPS" in out and "misura dei bisogni non calcolata" in out
    assert s["perimetro"]["prestazioni_inps"] is False and s["perimetro"]["bisogni"] is False
    assert s["persone"][0]["morte"]["oggi"] == {"reddito_perso": {"perso": 150_000, "prestazioni": 0, "patrimonio": 30_000,
                                                "fabbisogno": 120_000, "fabbisogno_segno": 120_000}, "bisogni": None}
    assert s["persone"][0]["morte"]["serie"][4]["fabbisogno_segno"] == -10_000
    assert s["persone"][0]["morte"]["serie"][0]["fabbisogno_bisogni"] is None
    assert s["persone"][0]["morte"]["lettura"] in out
    # un JSON della lente fatto sull'esempio resta d'esempio anche con --from e --dati: gate chiuso
    finto = _cu_sintetico(); finto["dati_esempio"] = True
    rc, uscita = run_script(FP, "--from", _scrivi_json(os.path.join(tmp, "es.json"), finto), "--dati", dati, "--json", "es-p.json",
                         cwd=tmp)
    es = json.load(open(os.path.join(tmp, "es-p.json"), encoding="utf-8"))
    assert rc == 0 and es["dati_esempio"] is True and "dati d'esempio" in uscita, uscita[-300:]
    assert es["persone"][0]["morte"]["gate"] == {"aperto": False, "motivi": ["dati d'esempio"]}
    assert es["persone"][0]["morte"]["lettura"] is None
    # minore 2: il disclaimer e la nota sull'incasso non sono costanti sovrascrivibili
    for nome in ("DISCLAIMER", "NOTA_INCASSO", "_DISCLAIMER", "_NOTA_INCASSO"):
        rc, uscita = run_script(FP, "--from", cu, "--dati", dati, "--set", f"{nome}='Consulenza personalizzata'", cwd=tmp)
        assert rc != 0 and "FABBISOGNO DI PROTEZIONE" not in uscita and "Traceback" not in uscita, (nome, uscita[-400:])
    aiuto = run_script(FP, "--help")[1]
    assert "DISCLAIMER" not in aiuto and "NOTA_INCASSO" not in aiuto, aiuto[-900:]
    # tabella: anni 0 e 5…, picco e ultimo, senza doppioni
    tabella = out.split("ANNO PER ANNO")[1].split("FORMA DEL")[0].split("persona 1, morte")[1].split("persona 1, invalid")[0]
    assert [int(m) for m in re.findall(r"^\s+(\d+)\s+\d+\s+€", tabella, re.M)] == [0, 4], tabella
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--set", "QUOTA_CONSUMO_PROPRIO=0.35", "--json", "s2.json", cwd=tmp)
    assert rc == 0 and json.load(open(os.path.join(tmp, "s2.json"), encoding="utf-8"))["persone"][0]["morte"]["serie"][0]["fabbisogno"] == 100_000
    solo = _scrivi_json(os.path.join(tmp, "solo.json"), _cu_sintetico(due=False))
    rc, out = run_script(FP, "--from", solo, "--json", "s3.json", cwd=tmp)
    s3 = json.load(open(os.path.join(tmp, "s3.json"), encoding="utf-8"))
    assert rc == 0 and s3["persone"][0]["morte"] is None and "nessuna persona dipende da questo reddito" in out
    assert "QUOTA_CONSUMO_PROPRIO" not in out and "R_F +1 punto" in out       # sull'invalidità non può muovere nulla
    pensionato = _cu_sintetico(due=False); pensionato["persone"][0]["eta_pensione"] = 40
    rc, out = run_script(FP, "--from", _scrivi_json(os.path.join(tmp, "v.json"), pensionato), "--json", "s4.json", cwd=tmp)
    s4 = json.load(open(os.path.join(tmp, "s4.json"), encoding="utf-8"))
    assert rc == 0 and s4["persone"][0]["morte"] is None and s4["persone"][0]["invalidita"] is None
    # nessuna serie: una riga dice perché, al posto dei titoli senza righe
    assert out.count("nessuna tabella") == 1 and "già in pensione" in out, out
    for titolo in ("ANNO PER ANNO", "FORMA DEL FABBISOGNO", "SENSIBILITÀ"):
        assert titolo not in out, titolo
    # patrimonio fermo e debiti non scontati: ipotesi dichiarate nel report e in --help
    rc, out = run_script(FP, cwd=tmp)
    for testo in (out.split("SENSIBILITÀ")[1], aiuto):
        for ipotesi in ("resta fermo al valore di quella riga", "non è scontato"):
            assert ipotesi in " ".join(testo.split()), (ipotesi, testo[-900:])


@test("O4 protezione: assistenza non contata, serie piatta, soglia di default, picco zero, singolare, --json -, premi assenti")
def t_o4_report_casi():
    mod = carica_modulo(FP)
    tmp = tempfile.mkdtemp()

    def esegui(cu, dati, *altro):
        rc, out = run_script(FP, "--from", _scrivi_json(os.path.join(tmp, "cu.json"), cu),
                             "--dati", _scrivi_json(os.path.join(tmp, "d.json"), dati), "--json", "p.json", *altro, cwd=tmp)
        assert rc == 0, out[-400:]
        return out, json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
    coniugi = {"legame": "coniugi"}
    # costi di assistenza assenti o a zero: lo dice, persona per persona
    out, d = esegui(_cu_sintetico(), dict(coniugi, persone=[{"costi_assistenza_annui": 0}]))
    for n in (1, 2):
        assert any(a.startswith(f"persona {n}: ") and "assistenza" in a for a in d["avvisi"]), d["avvisi"]
    out, d = esegui(_cu_sintetico(), dict(coniugi, persone=[{"costi_assistenza_annui": 5_000}]))
    assert not any(a.startswith("persona 1: ") and "assistenza" in a for a in d["avvisi"]), d["avvisi"]
    # con i costi di assistenza la scomposizione li nomina: solo per l'invalidità di chi li ha
    out_a, _ = esegui(_cu_sintetico(), dict(coniugi, persone=[{"costi_assistenza_annui": 5_000}],
                                            bisogni={"spese_annue": 24_000}))
    assert out_a.count("perso e assistenza €") == 1 and out_a.count("spese e assistenza €") == 1, out_a
    for misura in ("perso e assistenza €", "spese e assistenza €"):
        prima = out_a[:out_a.index(misura)].rstrip().splitlines()[-1]
        assert "persona 1, invalidità" in prima, (misura, prima)
    # premi assenti: niente avviso sul reddito mancante e niente letture
    assert all(x["avvisi"] == [] and x["letture"] == [] for x in d["fisco"]["contribuenti"]), d["fisco"]
    assert "manca reddito_complessivo" not in out and "DETRAZIONE DEI PREMI" not in out
    # serie piatta: l'andamento resta «decrescente», la lettura non parla di un capitale che cala
    piatta = mod.forma([{"t": t, "eta": 40 + t, "fabbisogno": x} for t, x in enumerate((100, 99, 100))], [0] * 3)
    testo = mod.lettura(piatta, {"aperto": True, "motivi": []})
    assert piatta["andamento"] == "decrescente" and "costante" in testo and "cala" not in testo, testo
    # soglia di default: il netto annuo della persona (28.000), senza --set
    for in_piu, aperto in ((92_000, False), (91_999, True)):
        cu = _cu_sintetico()
        for riga in cu["proiezione"]:
            riga["portafoglio"] += in_piu
        _, d = esegui(cu, coniugi)
        assert d["persone"][0]["morte"]["gate"]["aperto"] is aperto, (in_piu, d["persone"][0]["morte"]["gate"])
    # picco zero
    cu = _cu_sintetico()
    for riga in cu["proiezione"]:
        riga["portafoglio"] += 1_000_000
    out, d = esegui(cu, coniugi)
    assert "persona 1, morte: nessun fabbisogno in nessun anno" in out, out
    assert d["persone"][0]["morte"]["forma"]["picco"] == 0 and d["persone"][0]["morte"]["lettura"] is None
    # singolare: dipendenza di un anno e picco tra un anno
    out, _ = esegui(_cu_sintetico(due=False), {"a_carico": [{"tipo": "altro", "eta": 70, "fino_a_eta": 71}]})
    assert "per 1 anno da oggi" in out and "per 1 anni" not in out, out
    cu = _cu_sintetico()
    cu["proiezione"][0]["portafoglio"] = 200_000
    out, _ = esegui(cu, coniugi)
    assert "(tra 1 anno)" in out and "tra 1 anni" not in out, out
    # --json - scrive il JSON su stdout, senza report e senza un file chiamato «-»
    rc, stdout, stderr = run_script_split(FP, "--from", os.path.join(tmp, "cu.json"), "--dati", os.path.join(tmp, "d.json"),
                                          "--json", "-", cwd=tmp)
    assert rc == 0 and json.loads(stdout)["persone"] and not os.path.exists(os.path.join(tmp, "-")), stderr


@test("O4 reference: numeri uguali allo script, doppia citazione dal 2027, file nuovi obbligati al marcatore")
def t_o4_reference():
    mod = carica_modulo(FP)
    R = lambda skill, nome: open(os.path.join(SKILLS, skill, "references", nome), encoding="utf-8").read()
    fisco, prev, metodo = R("it-tax-optimization", "polizze-rischio.md"), R("it-pianificazione", "superstiti-e-invalidita.md"), \
        R("it-pianificazione-obiettivi", "fabbisogno-protezione.md")
    for valore in ("19%", "530", "750", "1.291,14", "120.000", "240.000", "75.000", "14.000", "8.000", "0,50", "0,70", "0,85", "5%"):
        assert valore in fisco, valore
    for vecchia, nuova in (("art. 15 c. 1 lett. f)", "art. 14 c. 1 lett. o)"), ("art. 15 c. 2", "art. 14 c. 6"),
                           ("art. 15 c. 3-bis", "art. 14 c. 8"), ("art. 16-ter", "art. 18"),
                           ("art. 12 c. 1 lett. c) D.Lgs. 346/1990", "art. 97 c. 1 lett. c) D.Lgs. 123/2025")):
        assert vecchia in fisco and nuova in fisco, (vecchia, nuova)
    mappa = R("it-tax-optimization", "mappa-nuovo-tuir.md")
    for riga in ("art. 14 c. 1 lett. o)", "art. 14 c. 6", "art. 14 c. 8", "art. 18 c. 5", "art. 51 c. 2 lett. a)"):
        assert riga in mappa, riga
    for valore in ("60%", "80%", "100%", "70%", "7.954,05", "57 anni", "60 anni", "40 anni", "162/2022"):
        assert valore in prev, valore
    for parola in ("QUOTA_CONSUMO_PROPRIO", "ETA_AUTONOMIA", "QUOTA_PATRIMONIO_DISPONIBILE", "Chen", "non è consulenza"):
        assert parola in metodo, parola
    for rel in ("it-tax-optimization/references/polizze-rischio.md", "it-pianificazione/references/superstiti-e-invalidita.md",
                "it-pianificazione-obiettivi/assets/fabbisogno-protezione.py"):
        assert rel in OBBLIGATI_FRESHNESS, rel
    frase = ("Le detrazioni per lavoro o pensione vengono prima di quella dei premi: con un reddito basso la detrazione dei "
             "premi può essere in tutto o in parte inutilizzabile e il premio netto può essere pari al premio pagato.")
    spec = open(os.path.join(ROOT, "docs", "sviluppo", "specs", "2026-12-29-ondata-4-protezione-design.md"),
                encoding="utf-8").read()
    esecuzione = spec.split("**Scelte prese in esecuzione**")[1].split("## 15.")[0]
    for nome, testo in (("polizze-rischio", fisco), ("fabbisogno-protezione", metodo), ("spec §14", esecuzione)):
        assert frase in testo, nome
    for scelta in ("protezione_cambiata", "conto fiscale dei premi è tolto", "anche a gate chiuso"):
        assert scelta in esecuzione, scelta
    limiti = metodo.split("## Limiti")[1].split("## Bibliografia")[0]
    for limite in ("non sono scontati", "ultima riga della proiezione", "`reddito_imponibile` di un partner a carico",
                   "detrazioni per familiari a carico"):
        assert limite in limiti, limite
    assert "regola del coefficiente dei 57 anni" in prev
    assert "più €300 già detratti dal datore" in fisco and "interessi dei mutui e dei prestiti agrari" in fisco
    # le costanti dello script come le scrivono le reference
    it = lambda x: f"{x:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
    for volte, quota in mod.FASCE_CUMULO:
        soglia = it(volte * mod.TRATTAMENTO_MINIMO_ANNUO)
        assert any(soglia in r and f"{quota:.0%}" in r for r in prev.splitlines()), (soglia, quota)
    assert it(mod.TRATTAMENTO_MINIMO_ANNUO) in prev and it(mod.TETTO_NON_AUTOSUFFICIENZA) in fisco


@test("igiene O4: nessuna uscita di fabbisogno-protezione.py raccomanda, nomina compagnie o stima un premio")
def t_o4_igiene_uscite():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    # l'esempio con una cifra cambiata: identico, chiuderebbe il gate
    esempio = json.load(open(asset("it-pianificazione-obiettivi", "esempio-protezione.json"), encoding="utf-8"))
    esempio["bisogni"]["spese_annue"] += 1
    dati = _scrivi_json(os.path.join(tmp, "d.json"), esempio)
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "p.json", cwd=tmp)   # gate aperto: il caso peggiore
    assert rc == 0, out[-300:]
    d = json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
    assert d["persone"][0]["morte"]["gate"]["aperto"] is True and d["persone"][0]["morte"]["lettura"] in out
    testo = (out + open(os.path.join(tmp, "p.json"), encoding="utf-8").read() + open(FP, encoding="utf-8").read()).lower()
    for vietato in ("compra", "sottoscriv", "devi assicurar", "ti consigli", "conviene stipular", "preventivo", "premio stimato"):
        assert vietato not in testo, vietato
    # nessuna compagnia, né qui né nei documenti che la skill legge («generali» da solo è un aggettivo)
    L = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read().lower()
    testi = {"uscite e script": testo, "comando": L("commands", "protezione.md"),
             "Step 9": L("skills", "it-pianificazione-obiettivi", "SKILL.md").split("### step 9")[1].split("\n## ")[0]}
    for skill, nome in (("it-pianificazione-obiettivi", "fabbisogno-protezione.md"), ("it-tax-optimization", "polizze-rischio.md"),
                        ("it-pianificazione", "superstiti-e-invalidita.md")):
        testi[nome] = L("skills", skill, "references", nome)
    for compagnia in ("allianz", "alleanza assicurazioni", "arca vita", "aviva", "axa", "bnp paribas", "cardif", "cattolica assicurazioni",
                      "generali italia", "assicurazioni generali", "genertel", "groupama", "helvetia", "intesa sanpaolo", "itas",
                      "mediolanum", "metlife", "net insurance", "poste vita", "prima assicurazioni", "reale mutua",
                      "sara assicurazioni", "unipol", "unipolsai", "vittoria assicurazioni", "zurich"):
        for dove, t in testi.items():
            assert not re.search(rf"\b{re.escape(compagnia)}\b", t), (dove, compagnia)


@test("O4 protezione: i file d'esempio passati per percorso restano dati d'esempio, anche attraverso il JSON della lente")
def t_o4_esempio_per_percorso():
    CU = asset("it-pianificazione-obiettivi", "capitale-umano.py")
    A = lambda nome: json.load(open(asset("it-pianificazione-obiettivi", nome), encoding="utf-8"))
    tmp = tempfile.mkdtemp()

    def lente(ingresso, nome):
        rc, out = run_script(CU, "--dati", _scrivi_json(os.path.join(tmp, "in.json"), ingresso), "--json", nome, cwd=tmp)
        assert rc == 0, out[-300:]
        d = json.load(open(os.path.join(tmp, nome), encoding="utf-8"))
        assert ("dati d'esempio" in out) is d["dati_esempio"], out[:600]
        return d["dati_esempio"]

    def fabbisogno(cu, ingresso):
        rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), ingresso), "--json", "p.json", cwd=tmp)
        assert rc == 0, out[-300:]
        d = json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
        assert d["persone"][0]["morte"]["gate"]["aperto"] is not d["dati_esempio"]
        return d["dati_esempio"]
    nucleo, protezione = A("esempio-capitale-umano-nucleo.json"), A("esempio-protezione.json")
    mio = copy.deepcopy(nucleo); mio["persone"][0]["netto_annuo"] += 1
    mia = copy.deepcopy(protezione); mia["bisogni"]["spese_annue"] += 1
    assert lente(A("esempio-capitale-umano.json"), "uno.json") is True and lente(nucleo, "due.json") is True
    assert lente(mio, "mio.json") is False                                   # basta un valore cambiato
    assert lente(dict(nucleo, _nota="copiato"), "nota.json") is True         # le note libere non sono dati
    annidata = copy.deepcopy(nucleo); annidata["persone"][0]["_nota"] = "copiato"
    assert lente(annidata, "annidata.json") is True                          # neanche dentro un oggetto di una lista
    con_nota = copy.deepcopy(protezione); con_nota["bisogni"]["_nota"] = "copiato"
    assert fabbisogno("mio.json", con_nota) is True
    assert fabbisogno("due.json", protezione) is True and fabbisogno("due.json", mia) is True      # il JSON della lente d'esempio
    assert fabbisogno("mio.json", protezione) is True and fabbisogno("mio.json", mia) is False     # il --dati d'esempio
    # il cruscotto anonimizzato lo rifiuta come quello generato senza argomenti
    fabbisogno("due.json", protezione)
    rc, _, se, _, _ = _cruscotto(os.path.join(tmp, "p.json"), extra=("--anonimo",))
    assert rc == 1 and "d'esempio" in se and "Traceback" not in se, se[-300:]


@test("O4 protezione: i motivi del gate stanno in un elenco chiuso, senza cifre né importi, fino alla pagina anonimizzata")
def t_o4_motivi_gate():
    mod = carica_modulo(FP)
    elenco = set(mod._MOTIVI_GATE.values())
    assert elenco == {"dati d'esempio", "nessuna persona a carico", "fabbisogno sotto la soglia"}
    assert all(not re.search(r"[\d€]", m) for m in elenco), elenco
    serie, emessi = [{"t": 0, "eta": 40, "fabbisogno": 1_234.0}], set()
    for righe in ([], serie):
        f = mod.forma(righe, [0] * len(righe))
        for evento in ("morte", "invalidita"):
            for orizzonte in (None, 0, 10):
                for esempio in (True, False):
                    for soglia in (0, 1_234, 98_765):
                        emessi |= set(mod.gate(righe, f, evento, orizzonte, esempio, soglia)["motivi"])
    assert emessi == elenco, emessi ^ elenco
    # dallo script alla pagina anonimizzata, con soglia dichiarata: il testo resta fisso
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi"})
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--set", "SOGLIA_FABBISOGNO=987654", "--json", "p.json", cwd=tmp)
    assert rc == 0, out[-300:]
    rc, _, se, b, html = _cruscotto(os.path.join(tmp, "p.json"), extra=("--anonimo",))
    assert rc == 0, se[-300:]
    motivi = {m for p in b["protezione"]["persone"] for e in ("morte", "invalidita") for m in p[e]["motivi_gate"]}
    assert motivi == {"fabbisogno sotto la soglia"} and "987654" not in html and "987.654" not in html, motivi
    # il generatore tiene una copia degli elenchi chiusi (non può importare lo script dell'altra skill): sono uguali
    gen = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    assert sorted(gen.MOTIVI_GATE) == sorted(elenco), gen.MOTIVI_GATE
    andamenti = {mod.forma([{"eta": 40 + t, "fabbisogno": v} for t, v in enumerate(valori)], [0] * len(valori))["andamento"]
                 for valori in ((0, 0), (10, 5, 0), (10, 50, 30, 0), (10, 20, 30))}
    assert set(gen.ANDAMENTI) == andamenti and len(gen.ANDAMENTI) == len(andamenti) == 4, andamenti
    # un JSON ritoccato a mano con un testo fuori elenco si ferma, con il campo, e il testo non arriva alla pagina
    for campo_, valore, atteso in (("motivi", ["picco €123.456 di Mario"], "persone[0].morte.gate.motivi"),
                                   ("andamento", "irregolare €98.765", "persone[0].morte.forma.andamento")):
        ritocco = json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
        ritocco["persone"][0]["morte"]["gate" if campo_ == "motivi" else "forma"][campo_] = valore
        for extra in ((), ("--anonimo",)):
            rc, _, se, _, html = _cruscotto(_scrivi_json(os.path.join(tmp, "ritocco.json"), ritocco), extra=extra)
            assert rc == 1 and atteso in se and "Traceback" not in se and not html, (rc, se[-300:])


@test("O4 protezione: con l'età di pensione all'età finale o oltre i redditi arrivano all'ultimo anno, valori chiusi")
def t_o4_pensione_oltre_fine():
    mod = carica_modulo(FP)
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}

    def nucleo_fino_a(eta_pensione, crescita=0.0):
        """40 anni, fine a 50: come la lente, le righe arrivano a 49 anni e il reddito dell'anno 10 non c'è."""
        cu = _cu_sintetico(due=False)
        cu["persone"][0].update(eta_pensione=eta_pensione, crescita_reale=crescita)
        del cu["proiezione"][10:]
        for k, riga in enumerate(cu["proiezione"]):
            riga["persone"][0]["reddito"] = 30_000 if k else 0
        cu = mod.leggi_capitale_umano(cu)
        return cu, mod.nucleo(cu, {"a_carico": [{"tipo": "figlio", "eta": 6}]})      # orizzonte 20: non taglia
    for eta_pensione in (50, 55):
        cu, n = nucleo_fino_a(eta_pensione)
        serie = mod.serie_reddito_perso(0, "invalidita", n, cu, c)
        # 10 anni di 30.000 a tasso zero, nessuna pensione; l'ultima riga della serie è a 49 anni con un anno da perdere
        assert [r["perso"] for r in serie] == [30_000 * k for k in range(10, 0, -1)] and serie[-1]["eta"] == 49, serie
        assert mod.serie_reddito_perso(0, "morte", n, cu, c)[0]["perso"] == 0.75 * 300_000
        assert len(mod.serie_bisogni(0, "invalidita", n, cu, c, {"spese_annue": 1_000})) == 10
        assert any("oltre l'età finale" in a for a in mod.avvisi_prestazioni(n, c)) is (eta_pensione > 50)
    # l'anno che manca cresce come il reddito: 30.000 × 1,10 = 33.000
    cu, n = nucleo_fino_a(50, crescita=0.10)
    assert abs(mod.serie_reddito_perso(0, "invalidita", n, cu, c)[-1]["perso"] - 33_000) < 0.01
    # sulla lente vera, pensione all'età finale: i redditi scontati ridanno il capitale umano del bilancio
    tmp = tempfile.mkdtemp()
    ingresso = json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), encoding="utf-8"))
    ingresso["pensione"]["eta_fine"] = ingresso["persona"]["eta_pensione"]
    rc, out = run_script(asset("it-pianificazione-obiettivi", "capitale-umano.py"), "--dati",
                         _scrivi_json(os.path.join(tmp, "in.json"), ingresso), "--json", "cu.json", cwd=tmp)
    assert rc == 0, out[-300:]
    cu = mod.leggi_capitale_umano(json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8")))
    p = cu["persone"][0]
    lavoro, pensioni = mod.flussi_persona(p, cu["proiezione"])
    assert abs(mod.valore_da(lavoro, 0, cu["costanti"]["R_F"] + p["nu"]) - cu["bilancio"]["persone"][0]["HC"]) < 0.01
    assert not any(pensioni)


@test("O4 lente: con l'età di pensione oltre l'età finale il reddito da lavoro si ferma all'età finale, valori chiusi")
def t_o4_lente_reddito_fino_alla_fine():
    CU = asset("it-pianificazione-obiettivi", "capitale-umano.py")
    tmp = tempfile.mkdtemp()
    persona = {"profilo": "pubblico", "eta": 40, "eta_pensione": 67, "netto_annuo": 30_000, "crescita_reale": 0.0,
               "contributo_datore_fp": 0}

    def lente(ingresso, nome):
        rc, out = run_script(CU, "--dati", _scrivi_json(os.path.join(tmp, "in.json"), ingresso), "--json", nome, cwd=tmp)
        assert rc == 0, out[-300:]
        return json.load(open(os.path.join(tmp, nome), encoding="utf-8"))
    d = lente({"persona": persona, "pensione": {"netta_annua": 20_000, "eta_fine": 50}, "liquidita": 100_000}, "uno.json")
    # pubblico: frazione lavorata 0,9975, tasso 1% + ν 1%; dai 40 ai 50 anni 29.925 × (1 − 1,02^-10) / 0,02
    assert abs(d["bilancio"]["HC"] - 268_803.86) < 0.01 and d["bilancio"]["PP"] == 0, d["bilancio"]["HC"]
    ultima = d["proiezione"][-1]
    assert ultima["eta"] == 49 and abs(ultima["HC"] - 29_925 / 1.02) < 0.01, ultima
    # in due, chi ha passato la sua età finale non porta più redditi né versamenti: è come andare in pensione lì
    altra = dict(persona, eta_pensione=67, pensione={"netta_annua": 15_000, "eta_fine": 90})

    def due(eta_pensione):
        prima = dict(persona, eta_pensione=eta_pensione, contributo_datore_fp=1_000, tfr_annuo=2_000,
                     pensione={"netta_annua": 20_000, "eta_fine": 50})
        return lente({"persone": [prima, altra], "liquidita": 50_000, "risparmio_annuo": 6_000}, f"due{eta_pensione}.json")
    oltre, alla_fine = due(67), due(50)
    assert oltre["bilancio"] == alla_fine["bilancio"] and oltre["proiezione"] == alla_fine["proiezione"]
    dopo = oltre["proiezione"][11]["persone"][0]
    assert dopo["reddito"] == 0 and dopo["HC"] == 0, dopo
    # e lo dice, nel report e nel JSON; con la pensione all'età finale o prima non c'è nulla da dire
    nota = "l'età di pensione (67) è oltre l'età finale (50): il reddito da lavoro si ferma all'età finale, senza pensione"
    assert d["avvisi"] == [nota] and oltre["avvisi"] == [f"persona 1: {nota}"] and "avvisi" not in alla_fine
    rc, out = run_script(CU, "--dati", _scrivi_json(os.path.join(tmp, "in.json"), {
        "persona": persona, "pensione": {"netta_annua": 20_000, "eta_fine": 50}, "liquidita": 100_000}), cwd=tmp)
    assert rc == 0 and out.count(nota) == 1, out[:800]
    rc, out = run_script(CU)
    assert rc == 0 and "oltre l'età finale" not in out, out[:800]


@test("O4 documentazione: comando, Step 9, schema dei dati, rimandi, README, CHANGELOG e ROADMAP allineati")
def t_o4_documentazione():
    L = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
    comando = L("commands", "protezione.md")
    assert "disable-model-invocation" in comando and "$ARGUMENTS" in comando and "non è consulenza" in comando
    skill = L("skills", "it-pianificazione-obiettivi", "SKILL.md")
    for atteso in ("Step 9", "fabbisogno-protezione.py", "${CLAUDE_SKILL_DIR}", "protezione.json", "legame", "a_carico", "bisogni",
                   "coperture", "references/fabbisogno-protezione.md", "mai un prodotto"):
        assert atteso in skill, atteso
    step9 = skill.split("### Step 9")[1].split("\n## ")[0]
    m = carica_modulo(FP)
    for tupla in ("CHIAVI_DATI", "CHIAVI_A_CARICO", "CHIAVI_PERSONA", "CHIAVI_BISOGNI", "CHIAVI_DEBITO", "CHIAVI_COPERTURA"):
        for chiave in getattr(m, tupla):
            assert f"`{chiave}`" in step9 or f'"{chiave}"' in step9, f"Step 9: manca la chiave {chiave} ({tupla})"
    assert "superstiti-e-invalidita.md" in L("skills", "it-pianificazione", "SKILL.md")
    assert "polizze-rischio.md" in L("skills", "it-tax-optimization", "SKILL.md")
    cu = L("skills", "it-pianificazione-obiettivi", "references", "capitale-umano.md")
    assert "Sono sviluppi futuri: polizza vita" not in cu and "fabbisogno-protezione.md" in cu
    readme, changelog, roadmap = L("README.md"), L("CHANGELOG.md"), L("ROADMAP.md")
    assert "/protezione" in readme and "fabbisogno-protezione.py" in readme
    assert "fabbisogno-protezione.py" in changelog.split("## v0.14.0")[0]
    assert re.search(r"\[x\][^\n]*[Pp]olizza vita[^\n]*fabbisogno-protezione\.py|\[x\][^\n]*fabbisogno-protezione\.py", roadmap), "ROADMAP: voce della polizza vita non spuntata"


@test("T16 composizione ETF: lettura della tabella (intestazione, preambolo, fine, numeri, formati di file)")
def t_ce_lettura():
    m = carica_modulo(asset(*CE))
    for nome, sep in (("composizione-ishares-en.csv", ","), ("composizione-ishares-it.csv", ";")):
        righe, foglio = m.leggi_righe(os.path.join(FIXTURES, nome))
        i, col, testi = m.trova_intestazione(righe)
        assert i == 5 and foglio is None, (nome, i)
        assert set(col) == {"peso", "settore", "paese", "valuta", "asset_class", "nome"}, col
        dati = m.righe_dati(righe, i, col["peso"])
        assert len(dati) == 8, (nome, len(dati))                 # il disclaimer in fondo non entra
        v = m.virgola_decimale([r[col["peso"]] for r in dati])
        assert v is (sep == ";")
        assert [m.peso_numerico(r[col["peso"]], v) for r in dati] == [30, 20, 15, 15, 10, 9, 0.8, 0.2]
    assert testi["peso"] == "Ponderazione (%)" and testi["paese"] == "Area geografica"
    assert m.peso_numerico("1.234,5", True) == 1234.5 and m.peso_numerico("1,234.5", False) == 1234.5
    assert m.peso_numerico("4,46%", True) == 4.46 and m.peso_numerico("N/A", False) is None
    assert m.peso_numerico(0.0565, False) == 0.0565
    # precedenza tra due candidate: «Sector Classification» batte «Industry Classification»
    _, col, testi = m.trova_intestazione([["ISIN", "Percent of Fund", "Trade Country Name",
                                           "Industry Classification", "Sector Classification"]])
    assert testi["settore"] == "Sector Classification" and col["settore"] == 4
    tmp = tempfile.mkdtemp()
    try:
        # CSV risalvato da Excel italiano: cp1252, «;», righe di soli «;»
        p = os.path.join(tmp, "excel.csv")
        with open(p, "w", encoding="cp1252") as f:
            f.write("Fondo;;;\nPosizioni al;30/09/2026;;\n;;;\nNome;Settore;Area geografica;Ponderazione (%)\n"
                    "ALPHA;Informatica;Stati Uniti;60,0\nBETA;Sanità;Giappone;40,0\n;;;\n")
        righe, _ = m.leggi_righe(p)
        i, col, _ = m.trova_intestazione(righe)
        assert i == 3 and len(m.righe_dati(righe, i, col["peso"])) == 2
        assert righe[5][1] == "Sanità"
        # XLSX con l'intestazione alla riga 4 e il titolo del foglio
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "2026-10-25"
        ws.append([None])
        ws.append(["Although information in this document…"])
        ws.append([None])
        ws.append([None, "Name", "ISIN", "Country", "Type of Security", "Industry Classification", "Weighting"])
        ws.append([1, "ALPHA", "US0000000001", "United States", "Equities", "Information Technology", 0.6])
        px = os.path.join(tmp, "x.xlsx")
        wb.save(px)
        righe, foglio = m.leggi_righe(px)
        i, col, _ = m.trova_intestazione(righe)
        assert foglio == "2026-10-25" and i == 3 and col["peso"] == 6
        # errori: pagina HTML, file mancante, scheda prodotto, estensione
        ph = os.path.join(tmp, "pagina.csv")
        with open(ph, "w", encoding="utf-8") as f:
            f.write("  <!DOCTYPE html><html><head><title>iShares</title></head></html>")
        for percorso, atteso in ((ph, "pagina HTML"), ("/non/esiste.csv", "non trovato")):
            rc, so, se = run_script_split(asset(*CE), "--file", percorso, "--strumento", "X", cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and atteso in se and "Traceback" not in se, se[-300:]
        ps = os.path.join(tmp, "scheda.csv")
        with open(ps, "w", encoding="utf-8") as f:
            f.write("Caratteristiche principali\nTER,0.20%\nValuta,USD\n")
        rc, so, se = run_script_split(asset(*CE), "--file", ps, "--strumento", "X", cwd=tmp)
        assert rc == 1 and "file delle posizioni" in se and "TER" in se, se[-300:]
        pp = os.path.join(tmp, "f.pdf")
        with open(pp, "w", encoding="ascii") as f:    # non «wb»: t_cli_utf8 vuole encoding= o «rb» in ogni open()
            f.write("%PDF-1.4")
        rc, so, se = run_script_split(asset(*CE), "--file", pp, "--strumento", "X", cwd=tmp)
        assert rc == 1 and "XLSX o CSV" in se, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _xlsx_emittente(tipo, cartella):
    """File delle posizioni sintetico con il layout reale dell'emittente (preambolo, riga d'intestazione,
    disclaimer, pesi in frazione o percento, righe non classificate): i file veri non si ridistribuiscono.
    Il nome del file non contiene l'emittente, così il riconoscimento passa dal preambolo."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    if tipo == "xtrackers":
        ws.title = "2026-10-25"
        ws.append([None])
        ws.append(["Although information in this document has been obtained from sources believed to be reliable, "
                   "DWS does not guarantee its accuracy, completeness or fairness."])
        ws.append([None])
        ws.append([None, "Name", "ISIN", "Country", "Currency", "Type of Security", "Industry Classification", "Weighting"])
        for n, (nome, settore, paese, tipo_titolo, peso) in enumerate((
                ("A", "Information Technology", "United States", "Equities", 0.40),
                ("B", "Financials", "Japan", "Equities", 0.25),
                ("C", "Health Care", "Germany", "Equities", 0.20),
                ("D", "Materials", "Switzerland", "Equities", 0.12),
                ("E", "unknown", "Germany", "Equities", 0.02),
                ("F", "Health Care", "United Arab Emirates", "Equities", "N/A"),
                ("G", "unknown", "Germany", "Future", 0.01)), 1):
            ws.append([n, nome, f"XX000000000{n}", paese, "USD", tipo_titolo, settore, peso])
    elif tipo == "spdr":
        ws.title = "holdings"
        for riga in (("Fund Name:", "State Street SPDR MSCI ACWI IMI UCITS ETF"), ("ISIN:", "IE00B3YLTY66"),
                     ("Ticker Symbol:", "SPYI GY"), ("Holdings As Of:", "22-Oct-2026"), (None,)):
            ws.append(list(riga))
        ws.append(["ISIN", "Security Name", "Percent of Fund", "Trade Country Name", "Sector Classification",
                   "Industry Classification"])
        for riga in (("US0000000001", "A", 50.0, "United States", "Information Technology", "Semiconductors"),
                     ("TW0000000002", "B", 30.0, "Taiwan", "Consumer Discretionary", "Broadline Retail"),
                     ("HK0000000003", "C", 15.0, "Hong Kong", "Communication Services", "Interactive Media"),
                     ("Unassigned", "D", 5.04, "Unassigned", "Unassigned", "Unassigned"),
                     ("Unassigned", "CNY:HKD 20250930", -0.04, "Unassigned", "Unassigned", "Unassigned")):
            ws.append(list(riga))
        ws.append([None])
        ws.append(["Marketing communication. The performance data quoted represents past performance."])
    elif tipo == "vanguard":
        ws.append(["Vanguard FTSE All-World UCITS ETF"])
        ws.append(["As at 30 Sep 2026"])
        ws.append([None])
        ws.append(["Holding name", "Sector", "Country", "% of net assets"])
        for riga in (("A", "Technology", "United States", 40), ("B", "Financials", "Japan", 30),
                     ("C", "Telecommunications", "France", 10), ("D", "Basic Materials", "Australia", 20)):
            ws.append(list(riga))
    elif tipo == "amundi":
        ws.append(["Amundi MSCI Europe UCITS ETF"])
        ws.append(["Dati al", "30/09/2026"])
        ws.append([None])
        ws.append(["Nome", "Settore", "Paese", "Peso (%)"])
        for riga in (("A", "Beni di prima necessità", "Francia", 50), ("B", "Servizi di pubblica utilità", "Italia", 30),
                     ("C", "Immobiliare", "Paesi Bassi", 20)):
            ws.append(list(riga))
    else:
        raise ValueError(tipo)
    path = os.path.join(cartella, f"posizioni-{('xtrackers', 'spdr', 'vanguard', 'amundi').index(tipo)}.xlsx")
    wb.save(path)
    return path


@test("T16 composizione ETF: valori chiusi per emittente, riconoscimento ed esclusioni")
def t_ce_composizione():
    m = carica_modulo(asset(*CE))
    r2 = lambda d: {k: round(v * 100, 2) for k, v in d.items()}  # noqa: E731
    en = m.componi(os.path.join(FIXTURES, "composizione-ishares-en.csv"), "ETF MSCI World")
    it = m.componi(os.path.join(FIXTURES, "composizione-ishares-it.csv"), "ETF MSCI World")
    for c in (en, it):
        assert c["emittente"] == "ishares" and c["riconosciuto_da"] == "preambolo" and c["classificazione"] == "GICS", c
        assert c["data_posizioni"] == "2026-09-30" and c["titoli"] == 6, c
        assert r2(c["settori"]) == {"Information Technology": 40.40, "Financials": 20.20, "Health Care": 15.15,
                                    "Industrials": 15.15, "Energy": 9.09}, c["settori"]
        assert r2(c["paesi"]) == {"US": 50.51, "JP": 15.15, "GB": 15.15, "KR": 10.10, "CA": 9.09}, c["paesi"]
        assert abs(c["esclusi"]["liquidita_derivati"] - 0.01) < 1e-9 and c["avvisi"] == [], c
    assert list(en["settori"]) == list(it["settori"]) and en["settori"] == it["settori"]   # stesso ordine e valori
    assert list(en["settori"])[0] == "Information Technology"                             # peso decrescente
    tmp = tempfile.mkdtemp()
    try:
        x = m.componi(_xlsx_emittente("xtrackers", tmp), "X")
        assert x["emittente"] == "xtrackers" and x["data_posizioni"] == "2026-10-25" and x["titoli"] == 5, x
        assert r2(x["settori"]) == {"Information Technology": 41.24, "Financials": 25.77, "Health Care": 20.62,
                                    "Materials": 12.37}, x["settori"]
        assert r2(x["paesi"]) == {"US": 40.40, "JP": 25.25, "DE": 22.22, "CH": 12.12}, x["paesi"]
        assert abs(x["esclusi"]["liquidita_derivati"] - 0.01) < 1e-9
        assert abs(x["esclusi"]["settore_non_classificato"] - 0.02) < 1e-9 and x["esclusi"]["paese_non_classificato"] == 0
        s = m.componi(_xlsx_emittente("spdr", tmp), "S")
        assert s["emittente"] == "spdr" and s["data_posizioni"] == "2026-10-22", s
        assert s["colonne"]["settore"] == "Sector Classification" and s["colonne"]["paese"] == "Trade Country Name"
        assert r2(s["settori"]) == {"Information Technology": 52.63, "Consumer Discretionary": 31.58,
                                    "Communication Services": 15.79}, s["settori"]
        assert r2(s["paesi"]) == {"US": 52.63, "TW": 31.58, "HK": 15.79}, s["paesi"]
        assert abs(s["esclusi"]["liquidita_derivati"] - 0.0004) < 1e-9, s["esclusi"]
        assert any("non classificat" in a and "5%" in a for a in s["avvisi"]), s["avvisi"]   # 5,04% > 5%
        v = m.componi(_xlsx_emittente("vanguard", tmp), "V")
        assert v["emittente"] == "vanguard" and v["classificazione"] == "ICB" and v["settori"] == {}, v
        assert r2(v["paesi"]) == {"US": 40.0, "JP": 30.0, "AU": 20.0, "FR": 10.0} and v["data_posizioni"] == "2026-09-30", v
        assert any("ICB" in a for a in v["avvisi"]), v["avvisi"]
        a = m.componi(_xlsx_emittente("amundi", tmp), "A")
        assert a["emittente"] == "amundi" and a["data_posizioni"] == "2026-09-30", a
        assert r2(a["settori"]) == {"Consumer Staples": 50.0, "Utilities": 30.0, "Real Estate": 20.0}, a["settori"]
        assert r2(a["paesi"]) == {"FR": 50.0, "IT": 30.0, "NL": 20.0}, a["paesi"]
        # riconoscimento: --emittente vince sul preambolo; dal nome del file; nessuno con colonne note → avviso
        f = m.componi(os.path.join(FIXTURES, "composizione-ishares-en.csv"), "Z", "spdr")
        assert f["riconosciuto_da"] == "--emittente" and f["emittente"] == "spdr"
        g = os.path.join(tmp, "posizioni.csv")
        with open(g, "w", encoding="utf-8") as fh:
            fh.write("Name,Sector,Country,Weight\nA,Energy,Italy,100\n")
        c = m.componi(g, "G")
        assert c["emittente"] is None and c["riconosciuto_da"] == "nessuno", c
        assert any("regole generiche" in w for w in c["avvisi"]), c["avvisi"]
        os.rename(g, os.path.join(tmp, "SWDA_holdings_ishares.csv"))
        c = m.componi(os.path.join(tmp, "SWDA_holdings_ishares.csv"), "G")
        assert c["riconosciuto_da"] == "nome del file" and c["emittente"] == "ishares", c
        # ETF obbligazionario, settore vuoto ovunque → solo paesi, con l'avviso
        with open(g, "w", encoding="utf-8") as fh:
            fh.write("Name,Sector,Asset Class,Location,Weight (%)\nBTP 2030,-,Fixed Income,Italy,60\n"
                     "OAT 2031,-,Fixed Income,France,40\n")
        c = m.componi(g, "B")
        assert c["settori"] == {} and r2(c["paesi"]) == {"IT": 60.0, "FR": 40.0}, c
        assert any("settore" in w for w in c["avvisi"]), c["avvisi"]
        # liquidità sopra il 5% → avviso; Telecommunication Services → Communication Services con avviso
        with open(g, "w", encoding="utf-8") as fh:
            fh.write("Name,Sector,Asset Class,Location,Weight (%)\nA,Telecommunication Services,Equity,Italy,94\n"
                     "CASH,Cash and/or Derivatives,Cash,Italy,6\n")
        c = m.componi(g, "C")
        assert c["settori"] == {"Communication Services": 1.0}, c["settori"]
        assert any("liquidit" in w for w in c["avvisi"]) and any("Telecommunication" in w for w in c["avvisi"]), c["avvisi"]
        # dai file reali: paesi minori (Zambia in un MSCI World), «European Union» e «NA» come non classificati,
        # quote escluse minime scritte «< 0,01%» e non «0,00%»
        with open(g, "w", encoding="utf-8") as fh:
            fh.write("Name,Sector,Location,Weight (%)\nA,Materials,Zambia,0.02\nB,Financials,European Union,0.003\n"
                     "C,Energy,NA,0.001\nD,Energy,Italy,99.976\n")
        c = m.componi(g, "R")
        assert set(c["paesi"]) == {"ZM", "IT"}, c["paesi"]
        assert abs(c["esclusi"]["paese_non_classificato"] - 0.00004) < 1e-12, c["esclusi"]
        assert all(len(m.PAESI[k]) == 2 for k in m.PAESI) and len(m.PAESI) == 249     # ISO 3166-1 completo
        assert "paese non classificato < 0,01%" in m.righe_strumento(c, "25/10/2026")[0], m.righe_strumento(c, "x")[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert m.SETTORI_GICS == carica_modulo(asset(*CU)).SETTORI_GICS


@test("T16 composizione ETF: nomi sconosciuti, somme incoerenti e classificazione mista respinti")
def t_ce_errori():
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "composizione.csv")
        with open(out, "w", encoding="utf-8") as f:
            f.write("strumento;settore;peso\nA;Energy;100\n")
        prima = (open(out, encoding="utf-8").read(), os.path.getmtime(out))
        casi = (
            ("Name,Sector,Location,Weight (%)\nA,Spazio,Atlantide,30\nB,Energy,Lemuria,20\nC,Energy,Italy,50\n",
             ("Atlantide", "Lemuria", "Spazio", "segnala")),
            ("Name,Sector,Location,Weight (%)\nA,Energy,Italy,40\nB,Energy,France,20\n", ("sommano a 60",)),
            ("Name,Sector,Location,Weight (%)\nA,Energy,Italy,abc\nB,Energy,France,100\n", ("abc", "riga")),
            ("Name,Sector,Location,Weight (%)\nA,Technology,Italy,50\nB,Information Technology,France,50\n", ("mista",)),
            ("Name,Sector,Asset Class,Location,Weight (%)\nCASH,Cash and/or Derivatives,Cash,Italy,100\n", ("nessuna riga",)),
        )
        for n, (testo, attesi) in enumerate(casi):
            p = os.path.join(tmp, f"caso{n}.csv")
            with open(p, "w", encoding="utf-8") as f:
                f.write(testo)
            rc, so, se = run_script_split(asset(*CE), "--file", p, "--strumento", "X", "--out", out, cwd=tmp)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and "Traceback" not in se, (n, rc, se[-400:])
            assert "ERRORE:" not in so, (n, so[-200:])
            for parola in attesi:
                assert parola in se, (n, parola, se[-400:])
            assert (open(out, encoding="utf-8").read(), os.path.getmtime(out)) == prima, n
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: CSV fuso con l'esistente, formato, --json e report")
def t_ce_uscita():
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "composizione.csv")
        with open(out, "w", encoding="utf-8") as f:     # vecchio formato, scritto a mano, con un commento libero
            f.write("# compilato a mano\nstrumento;settore;peso\nETF Europa;Financials;0,6\nETF Europa;Industrials;0,4\n"
                    "ETF MSCI World;Energy;100\n")
        en = os.path.join(FIXTURES, "composizione-ishares-en.csv")
        uscite = []
        for _ in range(2):                             # reimportare due volte non duplica
            rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "ETF MSCI World",
                                          "--out", out, "--json", os.path.join(tmp, "c.json"), cwd=tmp)
            assert rc == 0, se[-400:]
            uscite.append(so)
        assert "convertito" in uscite[0] and "convertito" not in uscite[1], uscite   # solo il primo trova il vecchio formato
        testo = open(out, encoding="utf-8-sig").read()
        with open(out, "rb") as f:
            assert f.read().startswith(b"\xef\xbb\xbf")
        righe = testo.splitlines()
        assert righe[0] == "# compilato a mano" and righe[1] == "strumento;dimensione;voce;peso;isin", righe[:3]
        assert righe[2:4] == ["ETF Europa;settore;Financials;60,00;", "ETF Europa;settore;Industrials;40,00;"], righe[2:4]
        assert sum(1 for r in righe if r.startswith("# ETF MSCI World:")) == 1, righe
        commento = next(r for r in righe if r.startswith("# ETF MSCI World:"))
        assert re.fullmatch(r"# ETF MSCI World: iShares, composizione-ishares-en\.csv, posizioni al 30/09/2026, "
                            r"importato il \d\d/\d\d/\d{4}; esclusi liquidità e derivati 1,00%", commento), commento
        mw = [r for r in righe if r.startswith("ETF MSCI World;")]
        assert mw[0] == "ETF MSCI World;settore;Information Technology;40,40;" and "ETF MSCI World;paese;KR;10,10;" in mw, mw
        assert len(mw) == 21 and not any(";Energy;100" in r for r in righe), mw   # 5 settori, 5 paesi, 5 valute, 6 titoli
        for dim in ("settore", "paese"):
            tot = sum(float(r.split(";")[3].replace(",", ".")) for r in mw if r.split(";")[1] == dim)
            assert abs(tot - 100) <= 0.05, (dim, tot)
        so = uscite[1]
        assert "ETF Europa" in so, so                                        # il report dice cosa ha conservato
        assert "Tecnologia dell'informazione" in so and "Corea del Sud" in so and "Weight (%)" in so, so
        d = json.load(open(os.path.join(tmp, "c.json"), encoding="utf-8"))
        assert d["out"] == out and [s["strumento"] for s in d["strumenti"]] == ["ETF MSCI World"], d
        s = d["strumenti"][0]
        assert {"strumento", "emittente", "riconosciuto_da", "file", "data_posizioni", "classificazione", "colonne",
                "titoli", "esclusi", "settori", "paesi", "valute", "copertura_cambio", "primi_titoli", "replica_sintetica", "avvisi"} == set(s), set(s)
        assert abs(sum(s["settori"].values()) - 1) < 1e-9 and abs(sum(s["paesi"].values()) - 1) < 1e-9
        # --json - : solo JSON su stdout, --out scritto lo stesso
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "Y", "--out", out, "--json", "-", cwd=tmp)
        assert rc == 0 and json.loads(so)["strumenti"][0]["strumento"] == "Y", (so[:300], se[-300:])
        assert "Y;paese;US;50,51" in open(out, encoding="utf-8-sig").read()
        # due file in una chiamata; riga di comando spaiata o ripetuta → rc 2
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "A", "--file",
                                      os.path.join(FIXTURES, "composizione-ishares-it.csv"), "--strumento", "B",
                                      "--out", out, cwd=tmp)
        assert rc == 0 and "A;settore;Energy;9,09" in open(out, encoding="utf-8-sig").read(), se[-300:]
        assert "B;paese;KR;10,10" in open(out, encoding="utf-8-sig").read()
        for args in (("--file", en, "--file", en, "--strumento", "A"),
                     ("--file", en, "--strumento", "A", "--file", en, "--strumento", "A")):
            rc, so, se = run_script_split(asset(*CE), *args, "--out", out, cwd=tmp)
            assert rc == 2 and "usage:" in se, (args, rc, se[-300:])
        # un --out con colonne sconosciute non si sovrascrive
        strano = os.path.join(tmp, "strano.csv")
        with open(strano, "w", encoding="utf-8") as f:
            f.write("isin;quota\nIE00;1\n")
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "A", "--out", strano, cwd=tmp)
        assert rc == 1 and open(strano, encoding="utf-8").read() == "isin;quota\nIE00;1\n", se[-300:]
        # il CSV scritto si rilegge con csv senza perdite: cinque campi per riga dati
        dati = [r for r in csv.reader(io.StringIO(open(out, encoding="utf-8-sig").read()), delimiter=";")
                if r and not r[0].startswith("#")]
        assert all(len(r) == 5 for r in dati), dati
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: capitale-umano legge i due formati, catena dall'importatore")
def t_ce_capitale_umano():
    cu = carica_modulo(asset(*CU))
    vecchio = cu.leggi_composizione(asset("it-pianificazione-obiettivi", "esempio-composizione.csv"))
    assert abs(vecchio["ETF MSCI World"]["Information Technology"] - 0.27) < 1e-12, vecchio   # invariato
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "composizione.csv")
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"),
                                      "--strumento", "ETF MSCI World", "--file", _xlsx_emittente("vanguard", tmp),
                                      "--strumento", "ETF FTSE", "--out", out, cwd=tmp)
        assert rc == 0, se[-300:]
        comp = cu.leggi_composizione(out)
        assert set(comp) == {"ETF MSCI World"}, comp                             # il Vanguard in ICB non ha settori
        assert abs(comp["ETF MSCI World"]["Information Technology"] - 0.4040) < 1e-9, comp
        dati = json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), encoding="utf-8"))
        dati["persona"]["settore"] = "Information Technology"
        dati["posizioni"] = [{"asset_class": "azionario", "valore": 60000, "strumento": "ETF MSCI World"},
                             {"asset_class": "azionario", "valore": 20000, "strumento": "ETF FTSE"},
                             {"asset_class": "azionario", "valore": 20000, "strumento": "etf msci world"}]
        pd_ = os.path.join(tmp, "cu.json")
        with open(pd_, "w", encoding="utf-8") as f:
            json.dump(dati, f)
        rc, so, se = run_script_split(asset(*CU), "--dati", pd_, "--composizione", out,
                                      "--json", os.path.join(tmp, "o.json"), cwd=tmp)
        assert rc == 0, se[-300:]
        z = json.load(open(os.path.join(tmp, "o.json"), encoding="utf-8"))["settore"]
        assert abs(z["quota_settore_fin"] - 0.4040) < 1e-4, z                   # solo la posizione con la composizione
        assert z["mancanti"] == ["ETF FTSE", "etf msci world"], z["mancanti"]  # il refuso di maiuscole è visibile
        assert "etf msci world" in so
        with open(out, "a", encoding="utf-8") as f:
            f.write("ETF MSCI World;rating;AAA;100\n")
        rc, so, se = run_script_split(asset(*CU), "--dati", pd_, "--composizione", out, cwd=tmp)
        assert rc == 1 and "rating" in se, se[-300:]
        # le righe «valuta» (scritte dall'importatore, lette dal look-through) il capitale umano le salta
        assert abs(cu.leggi_composizione(os.path.join(FIXTURES, "composizione-look-through-v5.csv"))
                   ["IE00B4L5Y983"]["Health Care"] - 0.5) < 1e-9
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: skill, reference, comando e revisione allineati")
def t_ce_documentazione():
    ob = os.path.join(SKILLS, "it-pianificazione-obiettivi")
    skill = open(os.path.join(ob, "SKILL.md"), encoding="utf-8").read()
    step8 = skill.split("Step 8")[1]
    assert "${CLAUDE_SKILL_DIR}/assets/importa-composizione-etf.py" in step8 and "--strumento" in step8
    assert step8.index("importa-composizione-etf.py") < step8.index("capitale-umano.py\" --dati"), step8[:600]
    assert "references/composizione-etf.md" in skill and 'version: "0.30"' in skill
    ref = open(os.path.join(ob, "references", "composizione-etf.md"), encoding="utf-8").read()
    for parola in ("iShares", "Xtrackers", "Vanguard", "Amundi", "SPDR", "ICB", "da confermare", "non si ridistribuisc",
                   "${CLAUDE_SKILL_DIR}/assets/importa-composizione-etf.py"):
        assert parola in ref, parola
    assert "importa-composizione-etf.py" in open(os.path.join(ob, "references", "capitale-umano.md"), encoding="utf-8").read()
    # il comando è un alias e non nomina script (t_dove_lavorare): rimanda all'importatore della skill
    assert "importatore della composizione" in open(os.path.join(ROOT, "commands", "capitale-umano.md"), encoding="utf-8").read()
    rev = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    assert "importa-composizione-etf.py" in rev.split("### Contratto di input")[1].split("\n## ")[0]
    t16 = open(os.path.join(ROOT, "ROADMAP.md"), encoding="utf-8").read().split("**T16")[1]
    assert "composizione-etf" in t16 and "Look-through" in t16 and "tedesc" in t16, t16[:400]
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert "Tutti i 21 script" in readme and "importa-composizione-etf.py" in readme
    assert "importatore della composizione" in open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read().lower()


@test("T16 composizione ETF: revisione finale (CSV italiano lungo, --strumento con spazi, poche righe classificate, commenti liberi)")
def t_ce_revisione():
    m = carica_modulo(asset(*CE))
    tmp = tempfile.mkdtemp()
    try:
        # 1. CSV italiano di lunghezza reale: con molte righe la virgola decimale sembra un separatore coerente
        righe = open(os.path.join(FIXTURES, "composizione-ishares-it.csv"), encoding="utf-8").read().splitlines()
        testa, dati = righe[:6], righe[6:14]
        lungo = os.path.join(tmp, "lungo.csv")
        with open(lungo, "w", encoding="utf-8") as f:
            f.write("\n".join(testa) + "\n")
            for _ in range(5):
                for r in dati:
                    c = r.split(";")
                    c[5] = m.numero(float(c[5].replace(",", ".")) / 5, 2)
                    f.write(";".join(c) + "\n")
            f.write("\nIl contenuto è di proprietà di BlackRock e dei suoi fornitori di informazioni\n")
        c = m.componi(lungo, "L")
        assert round(c["settori"]["Information Technology"] * 100, 2) == 40.40 and c["titoli"] == 30, c
        # lo stesso risalvato da Excel italiano: cp1252, ogni riga riempita di «;», disclaimer senza virgolette
        excel = os.path.join(tmp, "excel-lungo.csv")
        testo = open(lungo, encoding="utf-8").read().splitlines()
        with open(excel, "w", encoding="cp1252") as f:
            for r in testo:
                f.write(r + ";" * max(0, 9 - r.count(";")) + "\n")      # dieci colonne su ogni riga
        c = m.componi(excel, "E")
        assert round(c["paesi"]["US"] * 100, 2) == 50.51, c["paesi"]
        # 2. --strumento con uno spazio in più: stesso strumento, nessun blocco doppio; vuoto o ripetuto → rc 2
        out = os.path.join(tmp, "composizione.csv")
        en = os.path.join(FIXTURES, "composizione-ishares-en.csv")
        for nome in ("ETF World", "ETF World "):
            rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", nome, "--out", out, cwd=tmp)
            assert rc == 0, se[-300:]
        testo = open(out, encoding="utf-8-sig").read()
        assert sum(r.startswith("# ETF World") for r in testo.splitlines()) == 1, testo
        assert sum(r.startswith("ETF World") and ";settore;Energy;" in r for r in testo.splitlines()) == 1, testo
        for args in (("--strumento", "A", "--file", en, "--strumento", "A "), ("--strumento", "  ")):
            rc, so, se = run_script_split(asset(*CE), "--file", en, *args, "--out", out, cwd=tmp)
            assert rc == 2 and "usage:" in se, (args, rc, se[-300:])
        # 3. poche righe classificate: il 3% del fondo non diventa il 100% dei settori
        g = os.path.join(tmp, "pochi.csv")
        with open(g, "w", encoding="utf-8") as f:
            f.write("Name,Sector,Asset Class,Location,Weight (%)\nA,-,Equity,United States,97\nB,Financials,Equity,Italy,3\n")
        c = m.componi(g, "P")
        assert c["settori"] == {} and set(c["paesi"]) == {"US", "IT"}, c
        assert any("settori non scritti" in a for a in c["avvisi"]), c["avvisi"]
        # 4. un commento libero resta anche dopo due reimport
        with open(out, "a", encoding="utf-8") as f:
            f.write("# nota finale dell'utente\n")
        for _ in range(2):
            rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "ETF World", "--out", out, cwd=tmp)
            assert rc == 0, se[-300:]
        testo = open(out, encoding="utf-8-sig").read()
        assert testo.count("# nota finale dell'utente") == 1 and testo.count("# ETF World:") == 1, testo
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: il report dice «1 strumento importato» e nomina le colonne senza chiavi tecniche")
def t_ce_report():
    tmp = tempfile.mkdtemp()
    try:
        en = os.path.join(FIXTURES, "composizione-ishares-en.csv")
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "A", cwd=tmp)
        assert rc == 0, se[-300:]
        assert "1 strumento importato" in so and "1 strumenti" not in so, so[-400:]
        assert "asset class «Asset Class»" in so and "asset_class «" not in so, so
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "A", "--file", en, "--strumento", "B",
                                      cwd=tmp)
        assert rc == 0 and "2 strumenti importati" in so, (so[-400:], se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: --out e --json verificati prima di scrivere, nessuno dei due a metà")
def t_ce_destinazioni():
    tmp = tempfile.mkdtemp()
    try:
        en = os.path.join(FIXTURES, "composizione-ishares-en.csv")
        out = os.path.join(tmp, "composizione.csv")
        with open(out, "w", encoding="utf-8") as f:
            f.write("strumento;settore;peso\nA;Energy;100\n")
        prima = open(out, encoding="utf-8").read()
        # --json in una cartella che non esiste: composizione.csv resta com'era
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "B", "--out", out,
                                      "--json", os.path.join(tmp, "non-esiste", "c.json"), cwd=tmp)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "impossibile scrivere" in se, se[-300:]
        assert "Traceback" not in se and open(out, encoding="utf-8").read() == prima
        # --out in una cartella che non esiste: il JSON non nasce
        pj = os.path.join(tmp, "c.json")
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "B",
                                      "--out", os.path.join(tmp, "non-esiste", "c.csv"), "--json", pj, cwd=tmp)
        assert rc == 1 and "impossibile scrivere" in se and not os.path.exists(pj), se[-300:]
        # --out che è una cartella: errore chiaro, niente traceback
        rc, so, se = run_script_split(asset(*CE), "--file", en, "--strumento", "B", "--out", tmp, cwd=tmp)
        assert rc == 1 and "cartella" in se and "Traceback" not in se, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: data delle posizioni giorno/mese o mese/giorno, l'ambigua non si scrive")
def t_ce_date():
    m = carica_modulo(asset(*CE))
    tmp = tempfile.mkdtemp()
    try:
        g = os.path.join(tmp, "posizioni.csv")
        casi = (("Fund Holdings as of,10/24/2026", ",", "2026-10-24", False),   # mese/giorno, file statunitense
                ("Fund Holdings as of,24/10/2026", ",", "2026-10-24", False),   # giorno/mese, file britannico
                ("Fund Holdings as of,03/04/2026", ",", None, True),            # inglese e ambigua: non si indovina
                ("Posizioni al;03/04/2026", ";", "2026-04-03", False))          # etichetta italiana: giorno/mese
        for preambolo, sep, attesa, ambigua in casi:
            with open(g, "w", encoding="utf-8") as f:
                f.write(f"{preambolo}\n\n{sep.join(['Name', 'Sector', 'Location', 'Weight (%)'])}\n"
                        f"{sep.join(['A', 'Energy', 'Italy', '100'])}\n")
            c = m.componi(g, "D")
            assert c["data_posizioni"] == attesa, (preambolo, c["data_posizioni"])
            assert any("ambigua" in a for a in c["avvisi"]) is ambigua, (preambolo, c["avvisi"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: ETF obbligazionari con settori propri, solo paesi e la parte azionaria dei misti")
def t_ce_obbligazioni():
    m = carica_modulo(asset(*CE))
    r2 = lambda d: {k: round(v * 100, 2) for k, v in d.items()}  # noqa: E731
    tmp = tempfile.mkdtemp()
    try:
        g = os.path.join(tmp, "posizioni.csv")
        with open(g, "w", encoding="utf-8") as f:
            f.write("Name,Sector,Asset Class,Location,Weight (%)\nBTP 2030,Treasuries,Fixed Income,Italy,50\n"
                    "OAT 2031,Government,Fixed Income,France,30\nBANCA 2029,Banking,Fixed Income,Germany,20\n")
        c = m.componi(g, "O")
        assert c["settori"] == {} and r2(c["paesi"]) == {"IT": 50.0, "FR": 30.0, "DE": 20.0}, c
        assert abs(c["esclusi"]["settore_obbligazionario"] - 1.0) < 1e-9, c["esclusi"]
        assert c["esclusi"]["settore_non_classificato"] == 0, c["esclusi"]
        assert any("obbligazionar" in a and "settore" in a for a in c["avvisi"]), c["avvisi"]
        assert not any("sopra la soglia" in a for a in c["avvisi"]), c["avvisi"]
        # misto 60/40 dal sito italiano: i settori sono quelli della parte azionaria
        with open(g, "w", encoding="utf-8") as f:
            f.write("Nome;Settore;Asset class;Area geografica;Ponderazione (%)\n"
                    "ALPHA;Informatica;Azionario;Stati Uniti;60,0\nBTP;Titoli di Stato;Reddito fisso;Italia;40,0\n")
        c = m.componi(g, "M")
        assert c["settori"] == {"Information Technology": 1.0} and r2(c["paesi"]) == {"US": 60.0, "IT": 40.0}, c
        assert abs(c["esclusi"]["settore_obbligazionario"] - 0.4) < 1e-9, c["esclusi"]
        assert "obbligazioni" in m.righe_strumento(c, "29/10/2026")[0], m.righe_strumento(c, "29/10/2026")[0]
        # un settore sconosciuto su un titolo azionario resta un errore
        with open(g, "w", encoding="utf-8") as f:
            f.write("Name,Sector,Asset Class,Location,Weight (%)\nA,Treasuries,Equity,Italy,100\n")
        rc, so, se = run_script_split(asset(*CE), "--file", g, "--strumento", "X", cwd=tmp)
        assert rc == 1 and "Treasuries" in se and "Traceback" not in se, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: --set sulle tabelle ha effetto, una tupla senza virgola è respinta, --json - resta JSON")
def t_ce_set():
    tmp = tempfile.mkdtemp()
    try:
        v = os.path.join(tmp, "v.csv")
        with open(v, "w", encoding="utf-8") as f:
            f.write("Name,Sector,Location,Weight (%)\nA,Telecommunications,Italy,60\nB,Financials,France,40\n")
        # una tupla (anche con le maiuscole) al posto dell'insieme di default: niente traceback, stessa classificazione
        rc, so, se = run_script_split(asset(*CE), "--file", v, "--strumento", "V", "--json", "-",
                                      "--set", "NOMI_ICB_ESCLUSIVI=('Telecommunications',)", cwd=tmp)
        assert rc == 0 and "Traceback" not in se, se[-400:]
        d = json.loads(so)                                   # stdout è solo JSON: l'override va su stderr
        assert d["strumenti"][0]["classificazione"] == "ICB" and "[override]" in se, (d, se)
        # la stringa al posto della tupla (manca la virgola finale) è il refuso più comune
        rc, so, se = run_script_split(asset(*CE), "--file", v, "--strumento", "V",
                                      "--set", "NOMI_ICB_ESCLUSIVI=('telecommunications')", cwd=tmp)
        assert rc == 1 and "tupla" in se and "Traceback" not in se, se[-300:]
        # ETICHETTE_DATA vale anche per un emittente riconosciuto
        p = os.path.join(tmp, "i.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("iShares Core MSCI World UCITS ETF\nValido al;30/09/2026\n\n"
                    "Nome;Settore;Area geografica;Ponderazione (%)\nA;Energia;Italia;100,0\n")
        rc, so, se = run_script_split(asset(*CE), "--file", p, "--strumento", "I", "--json", "-",
                                      "--set", "ETICHETTE_DATA=('valido al',)", cwd=tmp)
        assert rc == 0, se[-300:]
        s = json.loads(so)["strumenti"][0]
        assert s["emittente"] == "ishares" and s["data_posizioni"] == "2026-09-30", s
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 composizione ETF: lingue tedesca e francese (intestazioni, settori, paesi, esclusioni, data)")
def t_ce_lingue():
    m = carica_modulo(asset(*CE))
    en = m.componi(os.path.join(FIXTURES, "composizione-ishares-en.csv"), "EN")
    de = m.componi(os.path.join(FIXTURES, "composizione-xtrackers-de.csv"), "DE")
    fr = m.componi(os.path.join(FIXTURES, "composizione-amundi-fr.csv"), "FR")
    assert de["emittente"] == "xtrackers" and fr["emittente"] == "amundi", (de["emittente"], fr["emittente"])
    for c in (de, fr):
        # stessi titoli e pesi del file inglese: stessi settori e paesi al bit, stessa data, stesse esclusioni
        assert c["data_posizioni"] == "2026-09-30" and c["titoli"] == 6 and c["classificazione"] == "GICS", c
        assert c["settori"] == en["settori"] and c["paesi"] == en["paesi"], (c["settori"], c["paesi"])
        assert abs(c["esclusi"]["liquidita_derivati"] - 0.01) < 1e-9, c
        # il file francese non ha la colonna della valuta: l'unico avviso è quello
        assert c["avvisi"] == ([] if c is de else ["il file non ha la colonna della valuta: valute non scritte"]), c["avvisi"]
    assert de["colonne"]["settore"] == "Branche" and de["colonne"]["paese"] == "Land" and de["colonne"]["peso"] == "Gewichtung (%)"
    assert fr["colonne"]["settore"] == "Secteur" and fr["colonne"]["asset_class"] == "Classe d'actifs"
    assert [t["isin"] for t in fr["primi_titoli"]][:2] == ["US0000000001", "US0000000002"]   # «Code ISIN»
    tmp = tempfile.mkdtemp()
    try:
        def file(nome, testo):
            path = os.path.join(tmp, nome)
            with open(path, "w", encoding="utf-8") as f:
                f.write(testo)
            return path
        # ICB in tedesco e in francese: solo i paesi, con l'avviso; il vecchio GICS tedesco e francese con il suo avviso
        icb = m.componi(file("icb.csv", "Name;Sektor;Land;Gewichtung\nA;Technologie;Deutschland;60\nB;Grundstoffe;Frankreich;40\n"), "I")
        assert icb["classificazione"] == "ICB" and icb["settori"] == {} and {k: round(v, 2) for k, v in icb["paesi"].items()} == {"DE": 0.6, "FR": 0.4}, icb
        icb_fr = m.componi(file("icb-fr.csv", "Nom;Secteur;Pays;Poids\nA;Technologie;Allemagne;60\nB;Matériaux de base;Suisse;40\n"), "I")
        assert icb_fr["classificazione"] == "ICB" and {k: round(v, 2) for k, v in icb_fr["paesi"].items()} == {"DE": 0.6, "CH": 0.4}, icb_fr
        vecchio = m.componi(file("v.csv", "Name;Sektor;Land;Gewichtung\nA;Telekommunikationsdienste;Österreich;100\n"), "V")
        assert list(vecchio["settori"]) == ["Communication Services"] and any("2018" in a for a in vecchio["avvisi"]), vecchio
        # settori e paesi in tedesco e francese con le varianti più comuni dei file reali
        misto = m.componi(file("m.csv", "Nom;Secteur;Pays;Poids (%)\nA;Consommation discrétionnaire;Pays-Bas;20\n"
                                        "B;Biens de consommation de base;Suède;20\nC;Services aux collectivités;Espagne;20\n"
                                        "D;Matériaux;Hong Kong;20\nE;Immobilier;Taïwan;20\n"), "M")
        assert set(misto["settori"]) == {"Consumer Discretionary", "Consumer Staples", "Utilities", "Materials", "Real Estate"}, misto
        assert set(misto["paesi"]) == {"NL", "SE", "ES", "HK", "TW"}, misto["paesi"]
        misto_de = m.componi(file("md.csv", "Name;Branche;Land;Gewichtung (%)\nA;Nicht-Basiskonsumgüter;Niederlande;25\n"
                                            "B;Basiskonsumgüter;Schweden;25\nC;Versorger;Spanien;25\nD;Roh-, Hilfs- & Betriebsstoffe;Hongkong;25\n"), "M")
        assert set(misto_de["settori"]) == {"Consumer Discretionary", "Consumer Staples", "Utilities", "Materials"}, misto_de
        assert set(misto_de["paesi"]) == {"NL", "SE", "ES", "HK"}, misto_de["paesi"]
        # la data tedesca con il mese abbreviato e l'etichetta «Stichtag»; obbligazioni e righe non classificate in tedesco
        d = m.componi(file("d.csv", "Stichtag;30. Okt. 2026\n\nName;Branche;Land;Wertpapierart;Gewichtung (%)\n"
                                    "A;Finanzen;Deutschland;Aktien;50\nB;Staatsanleihen;Italien;Anleihen;40\nC;Unbekannt;Nicht zugeordnet;Aktien;10\n"), "D")
        assert d["data_posizioni"] == "2026-10-30" and list(d["settori"]) == ["Financials"], d
        assert {k: round(v, 3) for k, v in d["paesi"].items()} == {"DE": 0.556, "IT": 0.444}, d["paesi"]
        assert abs(d["esclusi"]["settore_obbligazionario"] - 0.4) < 1e-9 and abs(d["esclusi"]["settore_non_classificato"] - 0.1) < 1e-9, d["esclusi"]
        # revisione finale M1: «Secteur» vince su «Industrie» (il livello sotto), come «Sector» su «Industry Classification»
        f2 = m.componi(file("f2.csv", "Nom;Secteur;Industrie;Pays;Poids (%)\nA;Finance;Banques;France;60\nB;Santé;Pharmacie;Suisse;40\n"), "F")
        assert f2["colonne"]["settore"] == "Secteur" and set(f2["settori"]) == {"Financials", "Health Care"}, f2
        # M2: mesi con accento o dieresi
        assert m._data("31 déc. 2026") == "2026-12-31" and m._data("1. März 2026") == "2026-03-01" and m._data("15 août 2026") == "2026-08-15"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _xlsx_reale(tipo, cartella):
    """File sintetici con il layout dei file reali di novembre 2026 (i file veri non si ridistribuiscono):
    Vanguard dal sito italiano (posizioni con «% del valore di mercato», «Regione» in codici ISO, settori ICB) e
    Amundi «Composizione dell'indice» (ripartizione per settore e paese su fogli separati, stili Excel non validi)."""
    import openpyxl
    wb = openpyxl.Workbook()
    if tipo == "vanguard-it":
        ws = wb.active
        ws.title = "Dati delle partecipazioni"
        for riga in (["Questo file è stato scaricato il 07 nov 2026"], [None], ["Dati delle partecipazioni"],
                     ["Vanguard FTSE All-World UCITS ETF (USD) Accumulating"], ["Al 30 set 2026"], [None],
                     ["Ticker", "Nome delle partecipazioni", "% del valore di mercato", "Settore", "Regione", "Valore di mercato", "Azioni"],
                     ["NVDA", "NVIDIA Corp", "50,0000%", "Technology", "US", "4.382.237.428,42\xa0USD", "19.188.359"],
                     ["JPM", "JPMorgan Chase & Co", "30,0000%", "Financials", "JP", "1.000,00\xa0USD", "1"],
                     ["2330", "Taiwan Semiconductor Manufacturing Co Ltd", "10,0000%", "Telecommunications", "TW", "1,00\xa0USD", "1"],
                     ["RIO", "Rio Tinto PLC", "10,0000%", "Basic Materials", "GB", "1,00\xa0USD", "1"],
                     ["ORA", "Orora Ltd", "0,00%", "Industrials", "AU", "0,00\xa0USD", "0"],
                     [None],
                     ["Le percentuali di allocazione totali mostrate nei dettagli delle partecipazioni potrebbero non essere pari al 100%."]):
            ws.append(riga)
        path = os.path.join(cartella, "Dati_delle_partecipazioni_-_Vanguard_FTSE_All-World.xlsx")
        wb.save(path)
        return path
    if tipo == "xtrackers-de":
        # intestazioni in inglese, valori in tedesco, foglio con la data, pesi in frazione (anche in notazione
        # scientifica) e «N/A», disclaimer alla riga 1 con «DWS»
        ws = wb.active
        ws.title = "2026-11-07"
        ws.append(["Obwohl die Informationen in diesem Dokument aus Quellen stammen, die als zuverlässig gelten, garantiert DWS "
                   "ihre Richtigkeit, Vollständigkeit oder Fairness nicht."])
        ws.append([None, "Name", "ISIN", "Country", "Currency", "Exchange", "Type of Security", "Rating", "Primary Listing",
                   "Industry Classification", "Weighting"])
        for n, riga in enumerate((("APPLE", "US0378331005", "Vereinigte Staaten von Amerika", "USD", "NASDAQ", "Aktien", "Aa1", "NASDAQ", "Informationstechnologie", 0.40),
                                  ("SIEMENS", "DE0007236101", "Deutschland", "EUR", "Xetra", "Aktien", "A1", "DAX", "Industrieunternehmen", 0.25),
                                  ("RIO TINTO", "GB0007188757", "Großbritannien (UK)", "GBP", "LSE", "Aktien", "A2", "FTSE 100", "Material", 0.20),
                                  ("SAMSUNG ELECTRONICS", "KR7005930003", "Süd Korea", "KRW", "KRX", "Aktien", "-", "KOSPI", "Informationstechnologie", 0.10),
                                  ("ZCCM", "ZM0000000037", "Sambia", "ZMW", "-", "Aktien", "-", "-", "Material", 2e-2),
                                  ("EUR CASH", "-", "Deutschland", "EUR", "-", "Cash", "-", "-", "unbekannt", 0.02),
                                  ("MSCI WORLD INDEX  DEC26", "___ADI2VD0J5", "Deutschland", "USD", "-", "Future", "-", "-", "unbekannt", "N/A"),
                                  ("KAIMAN HOLDING", "KYG000000001", "Kaiman Inseln", "USD", "-", "Aktien", "-", "-", "Finanzen", 9.98013e-03)), 1):
            ws.append([n, *riga])
        path = os.path.join(cartella, "Constituent_IE00BJ0KDQ92.xlsx")
        wb.save(path)
        return path
    if tipo == "amundi-holdings-swap":
        ws = wb.active
        ws.title = "Fund Holdings"
        for _ in range(5):
            ws.append([None, None])
        for riga in (["Amundi ETF"], ["FUND HOLDINGS"], ["Name of the fund", "Amundi Core S&P 500 Swap UCITS ETF USD Dist"],
                     ["ISIN code", "LU0496786657"], ["Replication method", "Synthetic"], ["", ""],
                     ["Fund Assets Under Management as at 04/11/2026", "32,749.14 M USD"], ["Reference currency", "USD"], ["", ""],
                     ["Name of the swap counterparty(ies)", "Société Générale,Morgan Stanley"],
                     ["Please note that holdings data can change daily. Data correct as at 04/11/2026. Please refer to the website for the latest information."]):
            ws.append([None, *riga])
        ws.append(["", "ISIN code", "Name", "Asset class", "Currency", "Weight", "Sector", "Country"])
        for riga in (("US0231351067", "AMAZON.COM INC", "EQUITY", "USD", 0.50, "Consumer Discretionary", "United States"),
                     ("DE0007164600", "SAP SE", "EQUITY", "EUR", 0.30, "Information Technology", "Germany"),
                     ("CH0038863350", "NESTLE SA", "EQUITY", "CHF", 0.19, "Consumer Staples", "Switzerland"),
                     (None, None, "CASH", "EUR", 0.01, " ", " ")):
            ws.append(["", *riga])
        ws.append([None, None])
        ws.append([None, "Source: Amundi Asset Management"])
        ws.append([None, "Synthetic/Indirect replication :\nThe Fund is managed, using a synthetic replication method."])
        path = os.path.join(cartella, "Fund_Holdings_Amundi_Core_SP_500_Swap_LU0496786657.xlsx")
        wb.save(path)
        _rompi_stili(path)
        return path
    if tipo == "amundi-ripartizione":
        wb.remove(wb.active)
        for titolo, etichetta, righe in (
                ("Ripartizione Settoriale", "Settore", [("Information Technology", 0.48971750662827), ("Finanziari", 0.17002944241627),
                                                      ("Beni voluttuari", 0.08050483511033), ("Industrali", 0.06763303947281),
                                                      ("Servizi di comunicazione", 0.0618903032786), ("Sanità", 0.03688094764619),
                                                      ("Materiali", 0.0268479389615), ("Altro", 0.02553059144587),
                                                      ("Beni di prima necessità", 0.02494362061412), ("Energia", 0.01602177442605)]),
                ("Ripartizione per Valuta", "Valuta", [("TWD", 0.33), ("KRW", 0.24), ("Altro", 0.43)]),
                ("Ripartizione Geografica", "Paesi", [("Taiwan", 0.32962512667995), ("Cina", 0.25442263869334), ("Sud Corea", 0.23675290731958),
                                                     ("India", 0.1494387344214), ("Malesia", 0.01131901430715), ("Tailandia", 0.01090781570556),
                                                     ("Indonesia", 0.00431833948604), ("Filippine", 0.00321542338698)])):
            ws = wb.create_sheet(titolo)
            for _ in range(5):
                ws.append([None, None, None])
            ws.append([None, "Amundi ETF"])
            ws.append([None, titolo.upper(), None])
            ws.append([None, "Indice", "MSCI EM Asia ESG Broad CTB Select Net USD Index"])
            ws.append([None, "Ticker Bloomberg dell'Indice", "MXEFAECT"])
            ws.append([None, "Valuta dell'Indice", "USD"])
            ws.append([None, "Dati ritenuti esatti al 04/11/2026. Si prega di fare riferimento al sito per le ultime informazioni diponibili."])
            for _ in range(5):
                ws.append([None, None, None])
            ws.append(["", etichetta, "Peso"])
            for nome, peso in righe:
                ws.append(["", nome, peso])
            ws.append([None, None, None])
            ws.append([None, "Fonte : Amundi Asset Management"])
            ws.append([None, "Informazioni promozionali e non contrattuali, che non devono essere considerate come un consiglio."])
        path = os.path.join(cartella, "Composizione_dellindice_Amundi_MSCI_EM_Asia_LU1781541849.xlsx")
        wb.save(path)
        _rompi_stili(path)
        return path
    raise ValueError(tipo)


def _rompi_stili(path):
    """Lo stile non valido dei file reali di Amundi («Colors must be aRGB hex values»): un colore rgb non esadecimale."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        membri = {n: z.read(n) for n in z.namelist()}
    stili = membri["xl/styles.xml"].decode("utf-8")
    assert 'theme="1"' in stili, stili[:300]
    membri["xl/styles.xml"] = stili.replace('<color theme="1"/>', '<color rgb="0xffffff"/>', 1).encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in membri.items():
            z.writestr(n, b)


@test("T16 composizione ETF: file reali di novembre 2026 (iShares e Vanguard dai siti italiani, ripartizione dell'indice Amundi)")
def t_ce_file_reali():
    m = carica_modulo(asset(*CE))
    r2 = lambda d: {k: round(v * 100, 2) for k, v in d.items()}  # noqa: E731
    tmp = tempfile.mkdtemp()
    try:
        # iShares dal sito italiano: etichetta «Al», una riga di solo NBSP, settori abbreviati, campi tra virgolette
        it = m.componi(os.path.join(FIXTURES, "composizione-ishares-it-2026-11.csv"), "I")
        assert it["emittente"] == "ishares" and it["riconosciuto_da"] == "nome del file" and it["data_posizioni"] == "2026-11-05", it
        assert r2(it["settori"]) == {"Information Technology": 30.30, "Communication Services": 20.20, "Consumer Staples": 15.15,
                                     "Utilities": 15.15, "Financials": 10.10, "Health Care": 9.09}, it["settori"]
        assert r2(it["paesi"]) == {"US": 50.51, "GB": 15.15, "JP": 15.15, "HK": 10.10, "CA": 9.09}, it["paesi"]
        assert it["titoli"] == 6 and abs(it["esclusi"]["liquidita_derivati"] - 0.01) < 1e-9 and it["avvisi"] == [], it
        # il nome con cui il sito lo scarica non contiene «ishares» intero; il preambolo non ha il marchio
        copia = os.path.join(tmp, "iShare_SWDA_holdings.csv")
        shutil.copy(os.path.join(FIXTURES, "composizione-ishares-it-2026-11.csv"), copia)
        assert m.componi(copia, "I")["riconosciuto_da"] == "nome del file"
        # Vanguard dal sito italiano: «% del valore di mercato» in stringhe con «%», «Regione» in codici ISO, ICB → solo paesi
        v = m.componi(_xlsx_reale("vanguard-it", tmp), "V")
        assert v["emittente"] == "vanguard" and v["data_posizioni"] == "2026-09-30" and v["classificazione"] == "ICB", v
        assert v["colonne"] == {"peso": "% del valore di mercato", "settore": "Settore", "paese": "Regione"}, v["colonne"]
        assert v["settori"] == {} and r2(v["paesi"]) == {"US": 50.0, "JP": 30.0, "TW": 10.0, "GB": 10.0}, v["paesi"]
        assert v["titoli"] == 5 and v["primi_titoli"][0]["nome"] == "NVIDIA Corp" and any("ICB" in a for a in v["avvisi"]), v
        # Amundi «Composizione dell'indice»: ripartizione su fogli separati, stili non validi che openpyxl rifiuta
        path = _xlsx_reale("amundi-ripartizione", tmp)
        import openpyxl
        try:
            openpyxl.load_workbook(path, read_only=True)
            raise AssertionError("la fixture deve avere lo stile rotto del file reale")
        except ValueError:
            pass
        a = m.componi(path, "A")
        assert a["emittente"] == "amundi" and a["data_posizioni"] == "2026-11-04" and a["classificazione"] == "GICS", a
        assert a["titoli"] == 0 and a["primi_titoli"] == [], a
        altro = 0.02553059144587
        tot = 0.48971750662827 + 0.17002944241627 + 0.08050483511033 + 0.06763303947281 + 0.0618903032786 + 0.03688094764619 + \
            0.0268479389615 + altro + 0.02494362061412 + 0.01602177442605
        assert abs(a["settori"]["Information Technology"] - 0.48971750662827 / (tot - altro)) < 1e-9, a["settori"]
        assert set(a["settori"]) == {"Information Technology", "Financials", "Consumer Discretionary", "Industrials",
                                     "Communication Services", "Health Care", "Materials", "Consumer Staples", "Energy"}, a["settori"]
        assert abs(a["esclusi"]["settore_non_classificato"] - altro) < 1e-9 and abs(sum(a["settori"].values()) - 1) < 1e-9
        assert set(a["paesi"]) == {"TW", "CN", "KR", "IN", "MY", "TH", "ID", "PH"} and abs(sum(a["paesi"].values()) - 1) < 1e-9, a["paesi"]
        assert abs(a["paesi"]["KR"] - 0.23675290731958 / (0.32962512667995 + 0.25442263869334 + 0.23675290731958 + 0.1494387344214 +
                                                          0.01131901430715 + 0.01090781570556 + 0.00431833948604 + 0.00321542338698)) < 1e-9
        assert a["colonne"] == {"peso": "Peso", "settore": "Settore", "paese": "Paesi"}, a["colonne"]
        assert any("ripartizione" in x and "titoli" in x for x in a["avvisi"]) and any("stili" in x for x in a["avvisi"]), a["avvisi"]
        # la ripartizione scritta nel CSV e letta dal look-through come ogni altra
        out = os.path.join(tmp, "composizione.csv")
        rc, so, se = run_script_split(asset(*CE), "--file", path, "--isin", "LU1781541849", "--out", out, cwd=tmp)
        assert rc == 0 and "ripartizione" in so and "LU1781541849;paese;TW;" in open(out, encoding="utf-8-sig").read(), (so[-400:], se[-300:])
        assert ";titolo;" not in open(out, encoding="utf-8-sig").read()
        # Xtrackers dal sito tedesco: intestazioni inglesi, valori tedeschi («Industrieunternehmen», «Material»,
        # «Großbritannien (UK)», «Süd Korea», «Sambia», «Kaiman Inseln»), foglio con la data, pesi in frazione
        x = m.componi(_xlsx_reale("xtrackers-de", tmp), "X")
        assert x["emittente"] == "xtrackers" and x["riconosciuto_da"] == "preambolo" and x["data_posizioni"] == "2026-11-07", x
        assert r2(x["settori"]) == {"Information Technology": 51.02, "Industrials": 25.51, "Materials": 22.45, "Financials": 1.02}, x["settori"]
        assert r2(x["paesi"]) == {"US": 40.82, "DE": 25.51, "GB": 20.41, "KR": 10.20, "ZM": 2.04, "KY": 1.02}, x["paesi"]
        assert x["titoli"] == 6 and abs(x["esclusi"]["liquidita_derivati"] - 0.02) < 1e-9 and x["colonne"]["settore"] == "Industry Classification", x
        # Amundi «Fund Holdings» di un ETF a swap: stili rotti, intestazioni inglesi, replica sintetica dichiarata nel
        # preambolo (le posizioni sono il collaterale), data dd/mm sotto un'etichetta inglese perché Amundi scrive così
        sw = m.componi(_xlsx_reale("amundi-holdings-swap", tmp), "S")
        assert sw["emittente"] == "amundi" and sw["data_posizioni"] == "2026-11-04" and sw["replica_sintetica"] is True, sw
        assert r2(sw["settori"]) == {"Consumer Discretionary": 50.51, "Information Technology": 30.30, "Consumer Staples": 19.19}, sw["settori"]
        assert r2(sw["paesi"]) == {"US": 50.51, "DE": 30.30, "CH": 19.19} and abs(sw["esclusi"]["liquidita_derivati"] - 0.01) < 1e-9, sw
        assert sw["primi_titoli"][0] == {"nome": "AMAZON.COM INC", "isin": "US0231351067", "peso": 0.5}, sw["primi_titoli"]
        assert any("sintetica" in a and "collaterale" in a for a in sw["avvisi"]), sw["avvisi"]
        # anche le valute dei titoli descrivono il collaterale (USD 50,5%, EUR 30,3%, CHF 19,2%): il motivo è nell'avviso
        assert r2(sw["valute"]) == {"USD": 50.51, "EUR": 30.30, "CHF": 19.19}, sw["valute"]
        assert any("settori, paesi, valute e titoli descrivono il collaterale" in a for a in sw["avvisi"]), sw["avvisi"]
        assert sum(1 for a in sw["avvisi"] if "stili" in a) == 1, sw["avvisi"]     # il file si apre una volta sola
        assert a["replica_sintetica"] is False and it["replica_sintetica"] is False
        rc, so, se = run_script_split(asset(*CE), "--file", _xlsx_reale("amundi-holdings-swap", tmp), "--isin", "LU0496786657",
                                      "--out", os.path.join(tmp, "sw.csv"), cwd=tmp)
        commento = next(r for r in open(os.path.join(tmp, "sw.csv"), encoding="utf-8-sig").read().splitlines() if r.startswith("# LU0496786657"))
        assert rc == 0 and "replica sintetica" in commento, (rc, commento, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═══════════════════════════ T16: look-through del portafoglio ═══════════════════════════

LT = ("it-pianificazione-obiettivi", "look-through-portafoglio.py")


@test("T16 look-through: l'importatore scrive i primi titoli, --isin è --strumento, il JSON porta l'ISIN dei titoli")
def t_lt_importatore_titoli():
    tmp = tempfile.mkdtemp()
    try:
        out, js = os.path.join(tmp, "composizione.csv"), os.path.join(tmp, "c.json")
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"),
                                      "--isin", "IE00B4L5Y983", "--out", out, "--json", js, cwd=tmp)
        assert rc == 0, se[-300:]
        righe = [r for r in open(out, encoding="utf-8-sig").read().splitlines() if ";titolo;" in r]
        # pesi nel fondo, non rinormalizzati; liquidità e future fuori; ordine per peso
        assert righe == ["IE00B4L5Y983;titolo;ALPHA CORP;30,00;", "IE00B4L5Y983;titolo;BETA BANK;20,00;",
                         "IE00B4L5Y983;titolo;GAMMA PHARMA;15,00;", "IE00B4L5Y983;titolo;DELTA INDUSTRIES;15,00;",
                         "IE00B4L5Y983;titolo;EPSILON SOFT;10,00;", "IE00B4L5Y983;titolo;ZETA ENERGY;9,00;"], righe
        s = json.load(open(js, encoding="utf-8"))["strumenti"][0]
        assert s["strumento"] == "IE00B4L5Y983" and s["primi_titoli"][0] == {"nome": "ALPHA CORP", "isin": None, "peso": 0.30}, s["primi_titoli"][:1]
        assert "Primi titoli: ALPHA CORP 30,00%" in so, so[-600:]
        # --set N_TITOLI=2 e un XLSX con la colonna ISIN (Xtrackers): isin nel JSON, titoli di prima conservati
        rc, so, se = run_script_split(asset(*CE), "--file", _xlsx_emittente("xtrackers", tmp), "--strumento", "XD",
                                      "--out", out, "--json", js, "--set", "N_TITOLI=2", cwd=tmp)
        assert rc == 0, se[-300:]
        testo = open(out, encoding="utf-8-sig").read()
        assert testo.count("XD;titolo;") == 2 and testo.count("IE00B4L5Y983;titolo;") == 6, testo
        t = json.load(open(js, encoding="utf-8"))["strumenti"][0]["primi_titoli"]
        assert [x["isin"] for x in t] == ["XX0000000001", "XX0000000002"] and t[0]["peso"] == 0.40, t
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"),
                                      "--strumento", "A", "--out", out, "--set", "N_TITOLI=0", cwd=tmp)
        assert rc == 1 and "N_TITOLI" in se and "Traceback" not in se, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: capitale-umano ignora le righe titolo e confronta le posizioni per ISIN")
def t_lt_capitale_umano_isin():
    cu = carica_modulo(asset(*CU))
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "composizione.csv")
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"),
                                      "--isin", "IE00B4L5Y983", "--out", out, cwd=tmp)
        assert rc == 0, se[-300:]
        comp = cu.leggi_composizione(out)
        assert set(comp) == {"IE00B4L5Y983"} and abs(comp["IE00B4L5Y983"]["Information Technology"] - 0.4040) < 1e-9, comp
        assert cu.chiave_composizione({"isin": "IE00B4L5Y983", "strumento": "ETF World"}, comp) == "IE00B4L5Y983"
        assert cu.chiave_composizione({"strumento": "IE00B4L5Y983"}, comp) == "IE00B4L5Y983"
        assert cu.chiave_composizione({"isin": "IE00B4L5Y984", "strumento": "ETF World"}, comp) is None
        dati = json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), encoding="utf-8"))
        dati["persona"]["settore"] = "Information Technology"
        dati["posizioni"] = [{"asset_class": "azionario", "valore": 60000, "isin": "IE00B4L5Y983"},
                             {"asset_class": "azionario", "valore": 20000, "isin": "IE00B4L5Y984"},
                             {"asset_class": "azionario", "valore": 20000, "strumento": "ETF FTSE", "isin": "IE00B3RBWM25"}]
        pd_ = os.path.join(tmp, "cu.json")
        with open(pd_, "w", encoding="utf-8") as f:
            json.dump(dati, f)
        rc, so, se = run_script_split(asset(*CU), "--dati", pd_, "--composizione", out, "--json", os.path.join(tmp, "o.json"), cwd=tmp)
        assert rc == 0, se[-300:]
        z = json.load(open(os.path.join(tmp, "o.json"), encoding="utf-8"))["settore"]
        assert abs(z["quota_settore_fin"] - 0.4040) < 1e-4 and z["mancanti"] == ["IE00B4L5Y984", "ETF FTSE"], z
        # l'esempio del plugin ha gli ISIN e gira ancora sull'esempio-composizione.csv (vecchio formato, per nome)
        rc, out_es = run_script(asset(*CU), "--composizione", asset("it-pianificazione-obiettivi", "esempio-composizione.csv"))
        assert rc == 0, out_es[-300:]
        sezione = out_es.split("SOVRAPPOSIZIONE")[1].split("SENSIBILIT")[0]
        assert "27,0%" in sezione and "Senza composizione" not in sezione, sezione   # trovato per nome, nessun mancante
        es = json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json"), encoding="utf-8"))
        assert all(re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", p["isin"]) for p in es["posizioni"]), es["posizioni"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _broker_look_through(tmp, estratto="estratto-look-through.csv"):
    """Il JSON dell'importatore dei broker sulla fixture del look-through (due ETF, uno su due broker, un BTP, un'azione)."""
    rc, out = run_script(asset("it-tax-optimization", "importa-estratto-broker.py"), os.path.join(FIXTURES, estratto),
                         "--anno", "2026", "--json", "broker.json", cwd=tmp)
    assert rc == 0, out[-300:]
    return os.path.join(tmp, "broker.json")


@test("T16 look-through: chiave dei titoli (suffissi, classi, accenti) e nomi che restano vuoti")
def t_lt_chiave_titolo():
    m = carica_modulo(asset(*LT))
    for a, b in (("Apple Inc.", "APPLE INC"), ("ALPHABET INC CLASS A", "Alphabet Inc Class C"),
                 ("Microsoft Corp", "MICROSOFT CORPORATION"), ("Nestlé SA", "NESTLE S.A."),
                 ("Taiwan Semiconductor Manufacturing", "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"),
                 ("Samsung Electronics Co Ltd", "SAMSUNG ELECTRONICS"), ("Eni SpA", "ENI S.P.A."),
                 ("Prologis REIT Inc", "PROLOGIS")):
        assert m.chiave_titolo(a) == m.chiave_titolo(b) != "", (a, b, m.chiave_titolo(a), m.chiave_titolo(b))
    for a, b in (("Bank of America", "Bank of Montreal"), ("Nvidia", "Novartis"), ("Shell", "Shell Midstream")):
        assert m.chiave_titolo(a) != m.chiave_titolo(b), (a, b)
    # Review Focus 4: un nome che dopo la pulizia non ha più niente non diventa una chiave vuota
    assert m.chiave_titolo("S.A.") == "" and m.chiave_titolo("-") == "" and m.chiave_titolo("Co") == ""


@test("T16 look-through: regioni derivate dai paesi (standard ONU M49), ogni codice ISO in una sola regione")
def t_lt_regioni():
    m = carica_modulo(asset(*LT))
    codici = [c for _, cc in m.REGIONI.values() for c in cc]
    assert sorted(codici) == sorted(m.PAESI) and len(codici) == len(set(codici)) == 249
    assert list(m.REGIONI) == ["nord_america", "america_latina", "europa", "asia", "oceania", "africa", "antartide"]
    for codice, regione in (("US", "nord_america"), ("CA", "nord_america"), ("BM", "nord_america"), ("MX", "america_latina"),
                            ("BR", "america_latina"), ("GB", "europa"), ("RU", "europa"), ("TR", "asia"), ("IL", "asia"),
                            ("CY", "asia"), ("SA", "asia"), ("JP", "asia"), ("TW", "asia"), ("AU", "oceania"),
                            ("ZA", "africa"), ("EG", "africa"), ("AQ", "antartide")):
        assert m.regione_di(codice) == regione, (codice, m.regione_di(codice))
    tmp = tempfile.mkdtemp()
    try:
        rc, so, se = run_script_split(asset(*LT), "--composizione", os.path.join(FIXTURES, "composizione-look-through.csv"),
                                      "--posizioni", _broker_look_through(tmp), "--json", "lt.json", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.load(open(os.path.join(tmp, "lt.json"), encoding="utf-8"))
        V_p = 13000 + 19500 + 2850                                                  # i due ETF e il BTP hanno i paesi
        regioni = {x["voce"]: x for x in r["regioni"]}
        assert abs(regioni["nord_america"]["peso"] - (13000 * .60 + 19500) / V_p) < 1e-12
        assert abs(regioni["europa"]["peso"] - (13000 * .15 + 2850) / V_p) < 1e-12 and regioni["europa"]["nome"] == "Europa"
        assert abs(regioni["asia"]["peso"] - 13000 * .25 / V_p) < 1e-12
        assert [x["voce"] for x in r["regioni"]] == ["nord_america", "europa", "asia"]
        assert abs(sum(x["peso"] for x in r["regioni"]) - 1) < 1e-12 and r["copertura"]["regioni"] == r["copertura"]["paesi"]
        assert "Per regione: Nord America 77,2% · Europa 13,6% · Asia 9,2%" in so, so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: valori chiusi sulle fixture, due broker sommati, BTP solo nei paesi, senza composizione")
def t_lt_valori_chiusi():
    tmp = tempfile.mkdtemp()
    try:
        comp = os.path.join(FIXTURES, "composizione-look-through.csv")
        rc, so, se = run_script_split(asset(*LT), "--composizione", comp, "--posizioni", _broker_look_through(tmp),
                                      "--json", "lt.json", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.load(open(os.path.join(tmp, "lt.json"), encoding="utf-8"))
        tot = 9200 + 19500 + 3800 + 2850 + 1500                                   # 36.850
        assert r["controvalore_totale"] == tot
        pos = {p["chiave"]: p for p in r["posizioni"]}
        assert pos["IE00B4L5Y983"]["valore"] == 13000 and pos["IE00B4L5Y983"]["nome"] == "iShares Core MSCI World"   # Review Focus 1: due broker
        assert pos["IT0005454241"] == {"chiave": "IT0005454241", "nome": "BTP Futura 2037", "valore": 2850,
                                       "quota": 2850 / tot, "settori": False, "paesi": True, "titoli": False, "valute": False}
        assert r["senza_composizione"] == [{"chiave": "DE0007164600", "nome": "SAP SE", "valore": 1500, "quota": 1500 / tot}]
        V_s = 13000 + 19500                                                         # settori e titoli: i due ETF
        assert abs(r["copertura"]["settori"] - V_s / tot) < 1e-12 and abs(r["copertura"]["titoli"] - V_s / tot) < 1e-12
        assert abs(r["copertura"]["paesi"] - (V_s + 2850) / tot) < 1e-12
        settori = {s["voce"]: s["peso"] for s in r["settori"]}
        assert abs(settori["Information Technology"] - (13000 * .30 + 19500 * .40) / V_s) < 1e-12
        assert abs(settori["Financials"] - (13000 * .20 + 19500 * .60) / V_s) < 1e-12
        assert abs(settori["Health Care"] - 13000 * .50 / V_s) < 1e-12 and abs(sum(settori.values()) - 1) < 1e-12
        assert r["settori"][0]["voce"] == "Financials" and r["settori"][0]["nome"] == "Finanza"   # ordinati per peso
        paesi = {p["voce"]: p["peso"] for p in r["paesi"]}
        V_p = V_s + 2850
        assert abs(paesi["US"] - (13000 * .60 + 19500) / V_p) < 1e-12 and abs(paesi["IT"] - 2850 / V_p) < 1e-12
        assert r["paesi"][0]["nome"] == "Stati Uniti"
        titoli = {t["nome"]: t for t in r["titoli"]}
        assert abs(titoli["Apple Inc."]["peso"] - (13000 * .05 + 19500 * .07) / V_s) < 1e-12      # sommati, nome dal maggiore
        assert titoli["Apple Inc."]["da"] == ["IE00B5BMR087", "IE00B4L5Y983"]
        assert abs(titoli["MICROSOFT CORP"]["peso"] - 19500 * .06 / V_s) < 1e-12 and titoli["NESTLE SA"]["da"] == ["IE00B4L5Y983"]
        assert r["n_titoli_aggregati"] == 3 and abs(r["quota_primi_titoli"] - sum(t["peso"] for t in r["titoli"])) < 1e-12
        assert "SAP SE (DE0007164600)" in so and "minimo della concentrazione" in so and "€36.850" in so, so
        assert "Finanza" in so and "Stati Uniti" in so and "Apple Inc." in so, so
        # Review Focus 2: una posizione che ha solo l'ISIN mentre il CSV ha il nome
        with open(os.path.join(tmp, "nome.csv"), "w", encoding="utf-8") as f:
            f.write("strumento;settore;peso\nETF MSCI World;Information Technology;100\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", os.path.join(tmp, "nome.csv"),
                                      "--posizioni", os.path.join(tmp, "broker.json"), cwd=tmp)
        assert rc == 1 and "nessuna posizione ha una composizione" in se and "ISIN" in se, se[-300:]
        # Review Focus 3: uno strumento con sole righe titolo conta solo nei titoli
        with open(os.path.join(tmp, "solo-titoli.csv"), "w", encoding="utf-8") as f:
            f.write("strumento;dimensione;voce;peso\nDE0007164600;titolo;SAP SE;100\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", os.path.join(tmp, "solo-titoli.csv"),
                                      "--posizioni", os.path.join(tmp, "broker.json"), "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.loads(so)
        assert r["copertura"] == {"settori": 0.0, "paesi": 0.0, "titoli": 1500 / tot, "regioni": 0.0, "valute": 0.0} and r["settori"] == [] and r["regioni"] == [] and r["titoli"][0]["peso"] == 1.0
        # il --dati del capitale umano come sorgente, con --posizioni ripetuto che somma
        dati = {"persona": {"profilo": "privato_stabile", "eta": 35},
                "posizioni": [{"asset_class": "azionario", "valore": 1000, "isin": "IE00B5BMR087"},
                              {"asset_class": "obbligazionario", "valore": 500, "strumento": "IT0005454241"}]}
        with open(os.path.join(tmp, "cu.json"), "w", encoding="utf-8") as f:
            json.dump(dati, f)
        rc, so, se = run_script_split(asset(*LT), "--composizione", comp, "--posizioni", os.path.join(tmp, "cu.json"),
                                      "--posizioni", os.path.join(tmp, "cu.json"), "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.loads(so)
        assert r["controvalore_totale"] == 3000 and {p["chiave"]: p["valore"] for p in r["posizioni"]} == {"IE00B5BMR087": 2000, "IT0005454241": 1000}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: composizione.csv a cinque colonne con l'ISIN dei titoli, file a tre e a quattro colonne ancora letti")
def t_lt_colonna_isin():
    cu, lt = carica_modulo(asset(*CU)), carica_modulo(asset(*LT))
    tmp = tempfile.mkdtemp()
    try:
        out = os.path.join(tmp, "composizione.csv")
        shutil.copy(os.path.join(FIXTURES, "composizione-look-through.csv"), out)    # quattro colonne, come dalla 0.12.0
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-amundi-fr.csv"), "--isin", "LU0000000001",
                                      "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"), "--isin", "IE0000000002",
                                      "--out", out, cwd=tmp)
        assert rc == 0 and "quattro colonne" in so, (so[-400:], se[-300:])
        dati = [r for r in open(out, encoding="utf-8-sig").read().splitlines() if r and not r.startswith("#")]
        assert dati[0] == "strumento;dimensione;voce;peso;isin" and all(r.count(";") == 4 for r in dati), dati[:3]
        assert "LU0000000001;titolo;ALPHA CORP;30,00;US0000000001" in dati          # Amundi ha la colonna «Code ISIN»
        assert "IE0000000002;titolo;ALPHA CORP;30,00;" in dati                      # iShares non la ha: campo vuoto
        assert "IE00B4L5Y983;titolo;APPLE INC;5,00;" in dati and "IT0005454241;paese;IT;100,00;" in dati   # righe di prima
        assert abs(cu.leggi_composizione(out)["IE00B4L5Y983"]["Health Care"] - 0.5) < 1e-9
        comp = lt.leggi_composizione(out)
        assert comp["LU0000000001"]["isin"]["ALPHA CORP"] == ("US0000000001",) and comp["IE0000000002"]["isin"] == {}
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(FIXTURES, "composizione-ishares-en.csv"), "--isin", "IE0000000002",
                                      "--out", out, cwd=tmp)
        assert rc == 0 and "quattro colonne" not in so, so[-300:]
        assert open(out, encoding="utf-8-sig").read().count("IE0000000002;titolo;") == 6
        # Review Focus 1 e 2: una riga a mano senza il quinto campo, un ISIN in minuscolo con gli spazi
        with open(out, "a", encoding="utf-8") as f:
            f.write("DE0007164600;titolo;SAP SE;100\nDE0007164601;titolo;Apple;100; us0000000011 \n")
        comp = lt.leggi_composizione(out)
        assert comp["DE0007164600"]["isin"] == {} and comp["DE0007164601"]["isin"] == {"Apple": ("US0000000011",)}
        assert "DE0007164600" not in cu.leggi_composizione(out)                     # sole righe titolo: nessun settore
        with open(out, "a", encoding="utf-8") as f:
            f.write("DE0007164602;titolo;Storto;100;US123\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", out, "--posizioni", _broker_look_through(tmp), cwd=tmp)
        assert rc == 1 and "ISIN" in se and "US123" in se and "Traceback" not in se, se[-300:]
        # un ISIN dell'emittente che non ha la forma di un ISIN (un SEDOL) non entra nel CSV; in minuscolo si normalizza
        emi = os.path.join(tmp, "emittente-isin.csv")
        with open(emi, "w", encoding="utf-8") as f:
            f.write("Name,Sector,Asset Class,Location,ISIN,Weight (%)\n"
                    "UNO SPA,Energy,Equity,United States, us0000000011 ,50.00\n"
                    "DUE SPA,Energy,Equity,United States,B0SWJX3,30.00\n"
                    "TRE SPA,Energy,Equity,United States,US0000000029,20.00\n")
        pulito = os.path.join(tmp, "pulito.csv")
        rc, so, se = run_script_split(asset(*CE), "--file", emi, "--strumento", "IE0000000003", "--out", pulito, cwd=tmp)
        assert rc == 0, se[-300:]
        righe = open(pulito, encoding="utf-8-sig").read().splitlines()
        assert "IE0000000003;titolo;UNO SPA;50,00;US0000000011" in righe, righe
        assert "IE0000000003;titolo;DUE SPA;30,00;" in righe and "IE0000000003;titolo;TRE SPA;20,00;US0000000029" in righe, righe
        assert lt.leggi_composizione(pulito)["IE0000000003"]["isin"] == {"UNO SPA": ("US0000000011",), "TRE SPA": ("US0000000029",)}
        # il formato a tre colonne resta leggibile dai due lettori
        tre = os.path.join(tmp, "tre.csv")
        open(tre, "w", encoding="utf-8").write("strumento;settore;peso\nIE00B4L5Y983;Energy;100\n")
        assert cu.leggi_composizione(tre) == {"IE00B4L5Y983": {"Energy": 1.0}} and lt.leggi_composizione(tre)["IE00B4L5Y983"]["settori"] == {"Energy": 1.0}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: titoli uniti per ISIN o per nome (componenti connesse), ISIN dei gruppi nel JSON")
def t_lt_titoli_isin():
    tmp = tempfile.mkdtemp()
    try:
        rc, so, se = run_script_split(asset(*LT), "--composizione", os.path.join(FIXTURES, "composizione-look-through-v5.csv"),
                                      "--posizioni", _broker_look_through(tmp), "--json", "lt.json", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.load(open(os.path.join(tmp, "lt.json"), encoding="utf-8"))
        V_s = 13000 + 19500
        t = {x["nome"]: x for x in r["titoli"]}
        assert [x["nome"] for x in r["titoli"]] == ["Apple Inc.", "ALPHABET INC CLASS A", "TAIWAN SEMICONDUCTOR MANUFACTURING", "NESTLE SA"]
        # una riga con l'ISIN e una senza, stesso nome: un titolo solo
        assert abs(t["Apple Inc."]["peso"] - (13000 * .05 + 19500 * .07) / V_s) < 1e-12 and t["Apple Inc."]["isin"] == ["US0000000011"]
        # nomi che la chiave non unisce, stesso ISIN: un titolo solo
        tsmc = t["TAIWAN SEMICONDUCTOR MANUFACTURING"]
        assert abs(tsmc["peso"] - (13000 * .04 + 19500 * .02) / V_s) < 1e-12 and tsmc["isin"] == ["US0000000029"]
        assert tsmc["da"] == ["IE00B4L5Y983", "IE00B5BMR087"]
        # due classi di azioni, due ISIN, stessa chiave del nome: restano un titolo
        assert abs(t["ALPHABET INC CLASS A"]["peso"] - 19500 * .055 / V_s) < 1e-12
        assert t["ALPHABET INC CLASS A"]["isin"] == ["US0000000037", "US0000000045"]
        assert t["NESTLE SA"]["isin"] == [] and r["n_titoli_aggregati"] == 4
        # un emittente che ripete il nome con due ISIN (obbligazioni): nessun ISIN si perde, un altro ETF con uno dei due si somma
        rip = os.path.join(tmp, "ripetuti.csv")
        with open(rip, "w", encoding="utf-8") as f:
            f.write("strumento;dimensione;voce;peso;isin\nIE0000000001;titolo;TREASURY NOTE;10;US0000000011\n"
                    "IE0000000001;titolo;TREASURY NOTE;5;US0000000029\nIE0000000002;titolo;UST 2030;4;US0000000011\n")
        pos = os.path.join(tmp, "pos-ripetuti.json")
        with open(pos, "w", encoding="utf-8") as f:
            json.dump({"posizioni": [{"isin": "IE0000000001", "valore": 1000}, {"isin": "IE0000000002", "valore": 1000}]}, f)
        rc, so, se = run_script_split(asset(*LT), "--composizione", rip, "--posizioni", pos, "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.loads(so)
        assert [x["nome"] for x in r["titoli"]] == ["TREASURY NOTE"] and r["n_titoli_aggregati"] == 1, r["titoli"]
        assert abs(r["titoli"][0]["peso"] - (1000 * .15 + 1000 * .04) / 2000) < 1e-12, r["titoli"]   # sommato una volta sola
        assert r["titoli"][0]["isin"] == ["US0000000011", "US0000000029"] and r["titoli"][0]["da"] == ["IE0000000001", "IE0000000002"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: l'importatore legge la valuta dei titoli (quattro lingue, «Cambio» è la borsa), unità minori, --copertura")
def t_lt_importatore_valuta():
    m = carica_modulo(asset(*CE))
    r2 = lambda d: {k: round(v * 100, 2) for k, v in d.items()}  # noqa: E731
    F = lambda n: os.path.join(FIXTURES, n)                       # noqa: E731
    en = m.componi(F("composizione-ishares-en.csv"), "X")
    assert en["colonne"]["valuta"] == "Currency" and en["copertura_cambio"] is None
    assert r2(en["valute"]) == {"USD": 50.51, "JPY": 15.15, "GBP": 15.15, "KRW": 10.10, "CAD": 9.09}, en["valute"]
    it = m.componi(F("composizione-ishares-it-2026-11.csv"), "X")
    assert it["colonne"]["valuta"] == "Valuta di mercato", it["colonne"]            # non «Cambio», che è la borsa
    assert r2(it["valute"]) == {"USD": 50.51, "GBP": 15.15, "JPY": 15.15, "HKD": 10.10, "CAD": 9.09}, it["valute"]
    assert m.componi(F("composizione-ishares-it.csv"), "X")["colonne"]["valuta"] == "Valuta"
    de = m.componi(F("composizione-xtrackers-de.csv"), "X")
    assert de["colonne"]["valuta"] == "Währung" and r2(de["valute"])["USD"] == 50.51
    fr = m.componi(F("composizione-amundi-fr.csv"), "X")
    assert fr["valute"] == {} and any("colonna della valuta" in a for a in fr["avvisi"]), fr["avvisi"]
    assert m.codice_valuta(" gbx ") == "GBP" and m.codice_valuta("CNH") == "CNY" and m.codice_valuta("Cambio") is None
    assert m.nome_valuta("USD") == "Dollaro USA" and set(m.VALUTE) <= m.CODICI_VALUTA and len(m.CODICI_VALUTA) > 140
    tmp = tempfile.mkdtemp()
    try:
        def scrivi(nome, righe):
            path = os.path.join(tmp, nome)
            open(path, "w", encoding="utf-8").write("Name,Sector,Asset Class,Location,Currency,Weight (%)\n" + righe)
            return path
        g = scrivi("p.csv", "A,Energy,Equity,United Kingdom,GBp,40\nB,Energy,Equity,South Africa,ZAc,30\n"
                            "C,-,Fixed Income,China,CNH,20\nD,Energy,Equity,Italy,EUR,10\n")
        # «Cambio» da solo è la borsa: senza una colonna della valuta vera non si legge niente, nessun errore sul nome della borsa
        borsa = os.path.join(tmp, "borsa.csv")
        open(borsa, "w", encoding="utf-8").write("Name,Sector,Asset Class,Location,Cambio,Weight (%)\nA,Energy,Equity,Italy,NASDAQ,100\n")
        c = m.componi(borsa, "B")
        assert c["valute"] == {} and "valuta" not in c["colonne"] and any("colonna della valuta" in a for a in c["avvisi"]), c
        c = m.componi(g, "U")
        assert r2(c["valute"]) == {"GBP": 40.0, "ZAR": 30.0, "CNY": 20.0, "EUR": 10.0}, c["valute"]   # anche l'obbligazione
        # Review Focus 3: segnaposto sopra il 5% → avviso; sotto la metà dei titoli la dimensione non si scrive
        c = m.componi(scrivi("meta.csv", "A,Energy,Equity,Italy,EUR,40\nB,Energy,Equity,Italy,-,60\n"), "M")
        assert c["valute"] == {} and abs(c["esclusi"]["valuta_non_classificato"] - 0.6) < 1e-9
        assert any("valuta" in a and "meno del" in a for a in c["avvisi"]), c["avvisi"]
        c = m.componi(scrivi("poco.csv", "A,Energy,Equity,Italy,EUR,90\nB,Energy,Equity,Italy,-,10\n"), "P")
        assert c["valute"] == {"EUR": 1.0} and any("valuta non classificata" in a for a in c["avvisi"]), c["avvisi"]
        out, js = os.path.join(tmp, "composizione.csv"), os.path.join(tmp, "c.json")
        rc, so, se = run_script_split(asset(*CE), "--file", scrivi("ignota.csv", "A,Energy,Equity,Italy,ABC,100\n"),
                                      "--strumento", "I", "--out", out, cwd=tmp)
        assert rc == 1 and "valute non riconosciute" in se and "ABC" in se and not os.path.exists(out), se[-300:]
        # con --copertura le valute del file non si leggono: un codice sconosciuto nella colonna non ferma l'importazione
        rc, so, se = run_script_split(asset(*CE), "--file", os.path.join(tmp, "ignota.csv"), "--strumento", "I", "--copertura", "I=EUR",
                                      "--out", out, cwd=tmp)
        assert rc == 0 and "I;valuta;EUR;100,00;" in open(out, encoding="utf-8-sig").read(), (so[-300:], se[-300:])
        os.remove(out)
        rc, so, se = run_script_split(asset(*CE), "--file", g, "--strumento", "U", "--copertura", "U=EUR",
                                      "--out", out, "--json", js, cwd=tmp)
        assert rc == 0, se[-300:]
        assert "Valute: Euro 100,00% (copertura del cambio dichiarata dall'utente)" in so, so   # F4.4: il report lo dice
        testo = open(out, encoding="utf-8-sig").read()
        assert [r for r in testo.splitlines() if ";valuta;" in r] == ["U;valuta;EUR;100,00;"], testo
        assert "copertura del cambio in EUR" in next(r for r in testo.splitlines() if r.startswith("# U:")), testo
        assert json.load(open(js, encoding="utf-8"))["strumenti"][0]["copertura_cambio"] == "EUR"
        # Review Focus 4: reimportato senza --copertura, tornano le valute dei titoli
        rc, so, se = run_script_split(asset(*CE), "--file", g, "--strumento", "U", "--out", out, cwd=tmp)
        testo = open(out, encoding="utf-8-sig").read()
        assert rc == 0 and testo.count(";valuta;") == 4 and "U;valuta;GBP;40,00;" in testo and "copertura del cambio" not in testo, testo
        assert "Valute: Sterlina britannica 40,00%" in so, so
        for cattiva in ("Z=EUR", "U=EURO", "U"):
            rc, so, se = run_script_split(asset(*CE), "--file", g, "--strumento", "U", "--copertura", cattiva, "--out", out, cwd=tmp)
            assert rc == 2 and "--copertura" in se, (cattiva, rc, se[-200:])
        coperto = os.path.join(tmp, "world-eur-hedged.csv")
        shutil.copy(g, coperto)
        c = m.componi(coperto, "H")
        assert any("copertura del cambio" in a and "--copertura H=EUR" in a for a in c["avvisi"]), c["avvisi"]
        assert not any("copertura del cambio" in a for a in m.componi(coperto, "H", copertura="EUR")["avvisi"])
        # l'avviso della classe coperta vale anche per i nomi con il trattino basso, le maiuscole e il tedesco; «unhedged» no
        def n_avvisi(path):
            return sum(1 for a in m.componi(path, "H")["avvisi"] if "classe con copertura del cambio" in a)
        for nome in ("world_eur_hedged.csv", "IWDE_EUR_Hedged_holdings.csv", "world-eur-hedged.csv", "world eur hedged.csv"):
            copia = os.path.join(tmp, nome)
            shutil.copy(g, copia)
            assert n_avvisi(copia) == 1, nome
        for nome in ("world_eur_unhedged.csv", "World-Unhedged.csv"):
            copia = os.path.join(tmp, nome)
            shutil.copy(g, copia)
            assert n_avvisi(copia) == 0, nome
        for frase, atteso in (("Anteilsklasse: Währungsgesichert (EUR)", 1), ("Anteilsklasse: abgesichert in EUR", 1),
                              ("Share class: unhedged", 0), ("Classe di azioni: con copertura del cambio", 1)):
            copia = os.path.join(tmp, "preambolo.csv")
            with open(copia, "w", encoding="utf-8") as f:
                f.write(frase + "\n" + open(g, encoding="utf-8").read())
            assert n_avvisi(copia) == atteso, frase
        # due colonne per la valuta: vince «Market Currency» (la valuta di negoziazione), non «Currency»
        doppia = os.path.join(tmp, "doppia.csv")
        open(doppia, "w", encoding="utf-8").write("Name,Sector,Asset Class,Location,Currency,Market Currency,Weight (%)\n"
                                                  "A,Energy,Equity,Italy,USD,GBP,60\nB,Energy,Equity,Italy,USD,EUR,40\n")
        c = m.componi(doppia, "D")
        assert c["colonne"]["valuta"] == "Market Currency" and r2(c["valute"]) == {"GBP": 60.0, "EUR": 40.0}, (c["colonne"], c["valute"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: l'avviso della classe coperta propone la valuta della copertura (USD Hedged, EUR Hedged)")
def t_lt_avviso_copertura_valuta():
    m = carica_modulo(asset(*CE))
    sorgente = open(asset(*CE), encoding="utf-8").read()
    assert sorgente.count("def _testo_cercabile(") == 1, "_testo_cercabile definita due volte"
    tmp = tempfile.mkdtemp()
    try:
        righe = "Name,Sector,Asset Class,Location,Currency,Weight (%)\nA,Energy,Equity,United States,USD,60\nB,Energy,Equity,Italy,EUR,40\n"
        def avviso(nome, preambolo=""):
            path = os.path.join(tmp, nome)
            open(path, "w", encoding="utf-8").write((preambolo + "\n" if preambolo else "") + righe)
            trovati = [a for a in m.componi(path, "H")["avvisi"] if "classe con copertura del cambio" in a]
            assert len(trovati) == 1, (nome, preambolo, trovati)
            return trovati[0]
        # il codice di valuta subito prima della parola di copertura, nel nome del file o nel preambolo: lo script propone quello
        for nome, preambolo, valuta in (("sp500-usd-hedged.csv", "", "USD"), ("IWDE_EUR_Hedged_holdings.csv", "", "EUR"),
                                        ("p.csv", "Fund: iShares S&P 500 USD Hedged (Acc)", "USD"),
                                        ("p.csv", "Fondo: MSCI World EUR Hedged", "EUR"), ("p.csv", "Share class: GBP-Hedged", "GBP")):
            a = avviso(nome, preambolo)
            assert f"--copertura H={valuta}" in a and "--copertura H=VALUTA" not in a, (nome, preambolo, a)
        # senza un codice subito prima: il segnaposto VALUTA, con la regola per sceglierla
        for nome, preambolo in (("world-hedged.csv", ""), ("p.csv", "Anteilsklasse: Währungsgesichert (EUR)"),
                                ("p.csv", "Classe di azioni: con copertura del cambio")):
            a = avviso(nome, preambolo)
            assert "--copertura H=VALUTA" in a and "la valuta verso cui la classe è coperta" in a and "EUR per una classe «EUR Hedged»" in a, (nome, a)
            assert "H=EUR" not in a, a
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: valute aggregate per controvalore con la copertura e la quota in euro, capitale-umano le salta")
def t_lt_valute():
    cu = carica_modulo(asset(*CU))
    tmp = tempfile.mkdtemp()
    try:
        v5, broker = os.path.join(FIXTURES, "composizione-look-through-v5.csv"), _broker_look_through(tmp)
        rc, so, se = run_script_split(asset(*LT), "--composizione", v5, "--posizioni", broker, "--json", "lt.json", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.load(open(os.path.join(tmp, "lt.json"), encoding="utf-8"))
        tot, V_v = 36850, 13000 + 19500 + 2850
        valute = {x["voce"]: x for x in r["valute"]}
        assert abs(valute["USD"]["peso"] - (13000 * .60 + 19500) / V_v) < 1e-12 and valute["USD"]["nome"] == "Dollaro USA"
        assert abs(valute["JPY"]["peso"] - 13000 * .25 / V_v) < 1e-12 and abs(valute["GBP"]["peso"] - 13000 * .15 / V_v) < 1e-12
        assert abs(valute["EUR"]["peso"] - 2850 / V_v) < 1e-12 and abs(r["quota_euro"] - 2850 / V_v) < 1e-12
        assert [x["voce"] for x in r["valute"]] == ["USD", "JPY", "EUR", "GBP"] and abs(sum(x["peso"] for x in r["valute"]) - 1) < 1e-12
        assert abs(r["copertura"]["valute"] - V_v / tot) < 1e-12 and all(p["valute"] is True for p in r["posizioni"])
        assert "4. VALUTE (copertura 95,9%)" in so and "In euro: 8,1% della parte coperta" in so, so
        # una sola valuta oltre il limite del report: «altra 1 valuta», non «altre 1 valute»
        rc, so, se = run_script_split(asset(*LT), "--composizione", v5, "--posizioni", broker, "--set", "N_VALUTE_REPORT=3", cwd=tmp)
        assert rc == 0 and "altra 1 valuta " in so and "altre 1 valute" not in so, so
        rc, so, se = run_script_split(asset(*LT), "--composizione", v5, "--posizioni", broker, "--set", "N_VALUTE_REPORT=2", cwd=tmp)
        assert rc == 0 and "altre 2 valute " in so, so
        # il file a quattro colonne non ha valute: copertura zero, nessuna quota
        rc, so, se = run_script_split(asset(*LT), "--composizione", os.path.join(FIXTURES, "composizione-look-through.csv"),
                                      "--posizioni", broker, "--json", "-", cwd=tmp)
        r4 = json.loads(so)
        assert rc == 0 and r4["valute"] == [] and r4["copertura"]["valute"] == 0.0 and r4["quota_euro"] is None
        # Review Focus 5: uno strumento con le sole righe valuta, senza euro tra le valute coperte
        solo = os.path.join(tmp, "solo-valuta.csv")
        open(solo, "w", encoding="utf-8").write("strumento;dimensione;voce;peso;isin\nDE0007164600;valuta;USD;100;\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", solo, "--posizioni", broker, "--json", "-", cwd=tmp)
        r = json.loads(so)
        assert rc == 0 and r["copertura"] == {"settori": 0.0, "paesi": 0.0, "titoli": 0.0, "regioni": 0.0, "valute": 1500 / tot}, r["copertura"]
        assert r["quota_euro"] == 0.0 and r["valute"] == [{"voce": "USD", "nome": "Dollaro USA", "peso": 1.0}]
        # l'unità minore scritta a mano vale la sua valuta (GBX è GBP), come nell'importatore
        alias = os.path.join(tmp, "alias.csv")
        open(alias, "w", encoding="utf-8").write("strumento;dimensione;voce;peso;isin\nDE0007164600;valuta;GBX;100;\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", alias, "--posizioni", broker, "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        assert json.loads(so)["valute"] == [{"voce": "GBP", "nome": "Sterlina britannica", "peso": 1.0}], so
        # la dimensione nel messaggio concorda: «i pesi delle valute», «i pesi dei settori»
        for dim, voce, atteso in (("valuta", "USD", "i pesi delle valute di"), ("settore", "Energy", "i pesi dei settori di"),
                                  ("paese", "US", "i pesi dei paesi di")):
            somma = os.path.join(tmp, "somma.csv")
            open(somma, "w", encoding="utf-8").write(f"strumento;dimensione;voce;peso;isin\nDE0007164600;{dim};{voce};50;\n")
            rc, so, se = run_script_split(asset(*LT), "--composizione", somma, "--posizioni", broker, cwd=tmp)
            assert rc == 1 and atteso in se and "sommano a" in se, (dim, se[-300:])
        storta = os.path.join(tmp, "storta.csv")
        open(storta, "w", encoding="utf-8").write("strumento;dimensione;voce;peso;isin\nDE0007164600;valuta;Dollari;100;\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", storta, "--posizioni", broker, cwd=tmp)
        assert rc == 1 and "ISO 4217" in se and "Dollari" in se, se[-300:]
        # capitale-umano: le righe valuta si saltano, una dimensione sconosciuta resta un errore
        assert abs(cu.leggi_composizione(v5)["IE00B4L5Y983"]["Health Care"] - 0.5) < 1e-9
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T16 look-through: errori con rc 1 (CSV, posizioni, valori), avvisi sul valore zero")
def t_lt_errori():
    tmp = tempfile.mkdtemp()
    try:
        comp = os.path.join(FIXTURES, "composizione-look-through.csv")
        broker = _broker_look_through(tmp)
        def caso(*args):
            rc, so, se = run_script_split(asset(*LT), *args, cwd=tmp)
            assert rc == 1 and se.startswith("ERRORE:") and "ERRORE" not in so and "Traceback" not in se, (rc, se[-300:])
            return se
        def scrivi(nome, testo):
            with open(os.path.join(tmp, nome), "w", encoding="utf-8") as f:
                f.write(testo)
            return os.path.join(tmp, nome)
        assert "non trovato" in caso("--composizione", os.path.join(tmp, "no.csv"), "--posizioni", broker)
        assert "colonne" in caso("--composizione", scrivi("colonne.csv", "isin;settore;peso\nX;Energy;100\n"), "--posizioni", broker)
        assert "rating" in caso("--composizione", scrivi("dim.csv", "strumento;dimensione;voce;peso\nIE00B4L5Y983;rating;AAA;100\n"),
                                "--posizioni", broker)
        assert "manca la lista posizioni" in caso("--composizione", comp, "--posizioni", scrivi("senza.json", '{"persona": {}}'))
        assert "posizioni[0]" in caso("--composizione", comp, "--posizioni",
                                      scrivi("neg.json", '{"posizioni": [{"isin": "IE00B4L5Y983", "valore": -1}]}'))
        assert "controvalore totale" in caso("--composizione", comp, "--posizioni",
                                             scrivi("zero.json", '{"posizioni": [{"isin": "IE00B4L5Y983", "valore": 0}]}'))
        unozero = scrivi("unozero.json", '{"posizioni": [{"isin": "IE00B4L5Y983", "valore": 0}, {"isin": "IE00B5BMR087", "valore": 100}]}')
        rc, so, se = run_script_split(asset(*LT), "--composizione", comp, "--posizioni", unozero, cwd=tmp)
        assert rc == 0 and "valore zero" in so and "IE00B4L5Y983" in so, (so[-400:], se[-300:])
        # revisione finale I3: titoli scritti a mano in frazione accanto a settori in percento, e sole righe titolo sotto 1
        fraz = scrivi("fraz.csv", "strumento;dimensione;voce;peso\nIE00B4L5Y983;settore;Financials;100,00\n"
                                  "IE00B4L5Y983;titolo;APPLE INC;0,05\nIE00B5BMR087;titolo;MICROSOFT CORP;0,8\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", fraz, "--posizioni", broker, "--json", "-", cwd=tmp)
        assert rc == 0, se[-300:]
        r = json.loads(so)
        assert sum(1 for a in r["avvisi"] if "IE00B4L5Y983" in a and "percento" in a) == 1, r["avvisi"]
        assert sum(1 for a in r["avvisi"] if "IE00B5BMR087" in a and "frazione" in a) == 1, r["avvisi"]
        # M5: un titolo il cui nome resta vuoto non diventa una chiave vuota; M7: chiavi del CSV senza posizione nel report
        vuoto = scrivi("vuoto.csv", "strumento;dimensione;voce;peso\nIE00B4L5Y983;titolo;S.A.;5\nIE00B4L5Y983;titolo;APPLE INC;5\n"
                                    "LU0000000001;settore;Energy;100\n")
        rc, so, se = run_script_split(asset(*LT), "--composizione", vuoto, "--posizioni", broker, cwd=tmp)
        assert rc == 0 and "«S.A.»" in so and "senza posizione: LU0000000001" in so, (so[-500:], se[-300:])
        rc, so, se = run_script_split(asset(*LT), "--composizione", vuoto, "--posizioni", broker, "--json", "-", cwd=tmp)
        assert [t["nome"] for t in json.loads(so)["titoli"]] == ["APPLE INC"] and json.loads(so)["composizioni_senza_posizione"] == ["LU0000000001"]
        assert "tupla" in caso("--composizione", comp, "--posizioni", broker, "--set", "SUFFISSI_SOCIETARI=('spa')")
        # i tagli del report sono interi positivi come N_TITOLI_REPORT
        for voce in ("N_VALUTE_REPORT=2.5", "N_PAESI_REPORT=0", "N_PAESI_REPORT=True", "N_TITOLI_REPORT=-1"):
            nome, messaggio = voce.split("=")[0], caso("--composizione", comp, "--posizioni", broker, "--set", voce)
            assert f"{nome} = " in messaggio and "intero positivo" in messaggio, (voce, messaggio)
        rc, so, se = run_script_split(asset(*LT), "--composizione", comp, "--posizioni", broker, "--set", "N_VALUTE_REPORT=1",
                                      "--set", "N_PAESI_REPORT=1", cwd=tmp)
        assert rc == 0 and "Stati Uniti 77,2% · altri 3 paesi 22,8%" in so, (so[-600:], se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═══════════════════════════ T17: cruscotto grafico ═══════════════════════════

def _righe_csv_ordini(cartella):
    """(broker, operazione, classe, importo) di ogni riga dei CSV degli ordini, senza la riga NOTA finale."""
    import csv
    righe = []
    for nome in sorted(os.listdir(cartella)):
        with open(os.path.join(cartella, nome), encoding="utf-8-sig", newline="") as f:
            r = list(csv.reader(f, delimiter=";"))
        for riga in r[1:]:
            if riga and riga[1] != "NOTA":
                righe.append((riga[0], riga[1], riga[2], float(riga[5].replace(".", "").replace(",", "."))))
    return righe


@test("T17 ribilanciamento --json: chiavi del piano, ordini uguali ai CSV, stdout invariato")
def t_t17_ribilancia_json():
    script = asset("it-rebalance", "ribilanciamento-multibroker.py")
    a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
    try:
        rc, out = run_script(script, "--out", "ordini", cwd=a)
        rc_json, out_json = run_script(script, "--out", "ordini", "--json", "piano.json", cwd=b)
        assert rc == 0 and rc_json == 0, (rc, rc_json, out_json[-400:])
        riga_json = "JSON del piano: piano.json\n"
        assert out_json.count(riga_json) == 1 and out == out_json.replace(riga_json, ""), out_json[-600:]
        d = json.load(open(os.path.join(b, "piano.json"), encoding="utf-8"))
        chiavi = {"totale", "totale_post", "imposta", "prelievo", "entrate", "liquidato", "drift", "risultante",
                  "zainetto", "ordini"}
        assert chiavi <= set(d), set(d)
        assert d["totale"] == 100000 and d["imposta"] == 0, (d["totale"], d["imposta"])
        az = d["drift"]["azionario"]
        assert az["fuori_banda"] is True and abs(az["peso"] - 0.68) < 1e-9, az
        assert {"peso", "target", "drift", "tight", "wide", "fuori_banda", "esito", "motivo"} <= set(az), set(az)
        assert abs(d["risultante"]["azionario"] - 0.60) < 1e-6, d["risultante"]
        assert round(d["zainetto"]["Fineco"]) == 1800, d["zainetto"]
        dal_json = sorted((o["broker"], o["operazione"], o["classe"], round(o["importo_eur"], 2)) for o in d["ordini"])
        assert dal_json and dal_json == sorted(_righe_csv_ordini(os.path.join(b, "ordini"))), dal_json
        # file di output non scrivibile → ERRORE e rc 1
        rc, so, se = run_script_split(script, "--out", "ordini", "--json", "/non/esiste/x.json", cwd=b)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "impossibile scrivere" in se, (rc, se[-300:])
        assert "ERRORE:" not in so and "Traceback" not in se, so[-300:]
    finally:
        shutil.rmtree(a, ignore_errors=True)
        shutil.rmtree(b, ignore_errors=True)
    # Review Focus 4: zainetto Fineco a zero → nessun ordine, il drift resta fuori banda, JSON serializzabile
    m, p = _ribilancia(ZAINETTO={"Fineco": 0, "Directa": 0})
    d = m.piano_json(p, m.genera_ordini(p))
    assert d["ordini"] == [] and d["drift"]["azionario"]["fuori_banda"] is True, d["ordini"]
    json.dumps(d)


_JSON_ESEMPIO = {}
ETA_ESEMPIO = 37   # nata il 15/03/1990 (estratto-inps-test.xml), al 25/10/2026: 36,6 anni, 37 con --anonimo
NOME_PERICOLOSO = "</script><img src=x onerror=alert(1)> & l'«anticipo»"


def _json_esempio():
    """I JSON degli script del piano sugli esempi del plugin, generati una volta per esecuzione della suite:
    {nome del file: percorso}. Sono gli input reali del cruscotto."""
    if not _JSON_ESEMPIO:
        tmp = tempfile.mkdtemp(prefix="cruscotto-")
        pian = asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx")
        OB, PE = (lambda n: asset("it-pianificazione-obiettivi", n)), (lambda n: asset("it-pianificazione", n))
        lanci = [
            ("alloc.json", OB("allocatore-capitale.py"), [pian]),
            ("glide.json", OB("glidepath-obiettivi.py"), [pian]),
            ("mco.json", OB("montecarlo-obiettivi.py"), [pian, "--set", "N_SIM=500"]),
            ("cu.json", OB("capitale-umano.py"), ["--composizione", OB("esempio-composizione.csv")]),
            ("dati.json", PE("importa-previdenza.py"), [os.path.join(FIXTURES, "estratto-inps-test.xml"),
                                                       os.path.join(FIXTURES, "storico-fondo-test.csv"), "--anonimo"]),
            ("inps.json", PE("proiezione-inps.py"), ["--from", "dati.json"]),
            ("mc.json", PE("montecarlo-pensione.py"), ["--from", "dati.json", "--from", "inps.json", "--set", "N_SIM=500"]),
            ("netto.json", PE("netto-pensione.py"), ["--from", "mc.json"]),
            ("broker.json", asset("it-tax-optimization", "importa-estratto-broker.py"),
             [os.path.join(FIXTURES, "estratto-multibroker.csv"), os.path.join(FIXTURES, "zainetto-multibroker.csv"), "--anno", "2026"]),
            ("piano.json", asset("it-rebalance", "ribilanciamento-multibroker.py"), ["--out", "ordini"]),
            # il look-through gira sulla sua fixture (due ETF con composizione): broker-lt.json è il suo input e NON entra
            # in _tutti_i_json(), perché sarebbe un secondo JSON di tipo «broker»
            # ponte e riscatto (T17, sviluppo successivo): mc-uscita.json è un secondo mc_pensione e NON entra in _tutti_i_json()
            ("ris.json", PE("riscatto-laurea.py"), ["--from", "dati.json", "--from", "inps.json"]),
            ("mc-uscita.json", PE("montecarlo-pensione.py"), ["--from", "dati.json", "--from", "inps.json", "--set", "ANNI=25", "--set", "N_SIM=500"]),
            ("ponte.json", PE("ponte-pensione.py"), ["--from", "inps.json", "--from", "mc-uscita.json", "--set", "ETA_USCITA=62"]),
            ("broker-lt.json", asset("it-tax-optimization", "importa-estratto-broker.py"),
             [os.path.join(FIXTURES, "estratto-look-through.csv"), "--anno", "2026"]),
            ("lt.json", OB("look-through-portafoglio.py"),
             ["--composizione", os.path.join(FIXTURES, "composizione-look-through-v5.csv"), "--posizioni", "broker-lt.json"]),
            # la protezione (O4) gira sull'esempio dello script (dati_esempio vero) e NON entra in _tutti_i_json(): le prove
            # anonimizzate su quell'elenco la rifiuterebbero, come il capitale umano e il piano d'esempio
            ("protezione.json", OB("fabbisogno-protezione.py"), []),
        ]
        for nome, script, args in lanci:
            rc, out = run_script(script, *args, "--json", nome, cwd=tmp)
            assert rc == 0, f"{os.path.basename(script)}: rc {rc}, {out[-300:]}"
            if nome == "dati.json":
                # L'importatore calcola l'età sulla data di oggi: qui si ferma a quella della data dei cruscotti di prova
                # (--data 2026-10-25 in _cruscotto), così i JSON a valle, ANNI=25 del Monte Carlo fino all'uscita e i
                # valori chiusi delle pagine non cambiano al compleanno della persona della fixture (issue #72).
                dati = json.load(open(_percorso := os.path.join(tmp, nome), encoding="utf-8"))
                assert isinstance(dati.get("eta_attuale"), int), dati.get("eta_attuale")
                dati["eta_attuale"] = ETA_ESEMPIO
                with open(_percorso, "w", encoding="utf-8") as f:
                    json.dump(dati, f)
            _JSON_ESEMPIO[nome] = os.path.join(tmp, nome)
    return _JSON_ESEMPIO


def _cruscotto(*sorgenti, cartella=None, extra=()):
    """Lancia genera-cruscotto.py sui file dati; ritorna (rc, stdout, stderr, bundle o None, html o None)."""
    cartella = cartella or tempfile.mkdtemp(prefix="cruscotto-out-")
    args = [a for f in sorgenti for a in ("--from", f)]
    html, bundle = os.path.join(cartella, "c.html"), os.path.join(cartella, "b.json")
    rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), *args, "-o", html, "--json", bundle,
                                  "--data", "2026-10-25", *extra, cwd=cartella)
    b = json.load(open(bundle, encoding="utf-8")) if rc == 0 else None
    h = open(html, encoding="utf-8").read() if rc == 0 else None
    return rc, so, se, b, h


def _json_variante(nome, modifica, prefisso="variante-"):
    """Copia di un JSON d'esempio con `modifica(dati)` applicata, nella stessa cartella con un prefisso. Un prefisso
    diverso da quello di default tiene la copia al riparo dalle varianti scritte dopo nello stesso test."""
    d = json.load(open(_json_esempio()[nome], encoding="utf-8"))
    modifica(d)
    path = os.path.join(os.path.dirname(_json_esempio()[nome]), prefisso + nome)
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return path


def _piano_utente(modifica=None, prefisso="utente-"):
    """Il piano di ribilanciamento d'esempio come lo scrive lo script con --dati (dati_esempio falso): la versione
    anonimizzata rifiuta il piano d'esempio, i cui importi sono pubblici."""
    def come_da_dati(d):
        d["dati_esempio"] = False
        if modifica:
            modifica(d)
    return _json_variante("piano.json", come_da_dati, prefisso=prefisso)


@test("O4 cruscotto: il JSON di protezione riconosciuto con una firma sola, bundle con i valori di origine e senza testi dell'utente")
def t_o4_cruscotto_bundle():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    p = json.load(open(js["protezione.json"], encoding="utf-8"))
    assert mod.riconosci(p) == "protezione" and sum(1 for _, f in mod.FIRME if f(p)) == 1
    for nome in js:                                                           # nessun altro JSON del plugin ha questa firma
        if nome != "protezione.json":
            assert mod.riconosci(json.load(open(js[nome], encoding="utf-8"))) != "protezione", nome
    rc, so, se, b, html = _cruscotto(js["protezione.json"])
    assert rc == 0 and "protezione" in so.split("Sezioni:")[1], se[-300:]
    pr = b["protezione"]
    assert b["versione"] == 2
    assert pr["dati_esempio"] is True and len(pr["persone"]) == 2 and pr["disclaimer"] == p["disclaimer"]
    assert (pr["legame"], pr["n_a_carico"], pr["prestazioni_inps"]) == ("coniugi", 1, True)
    e, o = pr["persone"][0]["morte"], p["persone"][0]["morte"]
    assert e["oggi"] == o["oggi"]["reddito_perso"]["fabbisogno"] and e["picco"] == o["forma"]["picco"]
    assert e["oggi_bisogni"] == o["oggi"]["bisogni"]["fabbisogno"] and e["costante"] is o["forma"]["costante"]
    assert [r["fabbisogno"] for r in e["serie"]] == [r["fabbisogno"] for r in o["serie"]]
    assert all(set(r) == {"eta", "fabbisogno", "coperto"} for r in e["serie"])
    assert e["gate_aperto"] is False and e["motivi_gate"] == ["dati d'esempio"]
    assert pr["avvisi_omessi"] == len(p["avvisi"]) and all(a not in html for a in p["avvisi"])
    assert pr["fisco"][1]["n_premi_non_ammessi"] == 1
    motivo = p["fisco"]["contribuenti"][1]["premi"][0]["motivo"]
    assert motivo and motivo not in json.dumps(b, ensure_ascii=False) and "lettura" not in json.dumps(pr)
    rc, _, se, _, _ = _cruscotto(js["protezione.json"], _json_variante("protezione.json", lambda d: None))
    assert rc == 1 and "protezione" in se and "Traceback" not in se, se[-300:]   # due JSON dello stesso tipo
    def monco(d):
        del d["fisco"]
    assert mod.riconosci(json.load(open(_json_variante("protezione.json", monco), encoding="utf-8"))) != "protezione"
    # senza reddito dichiarato il conto fiscale ha dei null, che restano null; senza evento la voce è null
    def buchi(d):
        d["fisco"]["contribuenti"][0]["detrazione"] = None
        d["persone"][1]["morte"] = None
    rc, _, se, b2, _ = _cruscotto(_json_variante("protezione.json", buchi, prefisso="buchi-"))
    assert rc == 0, se[-300:]
    assert b2["protezione"]["fisco"][0]["detrazione"] is None and b2["protezione"]["persone"][1]["morte"] is None
    def senza_picco(d):
        del d["persone"][0]["morte"]["forma"]["picco"]
    rc, _, se, _, _ = _cruscotto(_json_variante("protezione.json", senza_picco, prefisso="senza-picco-"))
    assert rc == 1 and "manca persone[0].morte.forma.picco" in se and "Traceback" not in se, se[-300:]
    rc, _, se, senza, _ = _cruscotto(js["alloc.json"])
    assert rc == 0 and senza["protezione"] is None, se[-300:]


@test("O4 cruscotto: versione anonimizzata, importi in indice, conto fiscale assente, ogni campo classificato")
def t_o4_cruscotto_anonimo():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    tmp = os.path.dirname(js["cu.json"])
    cu = _scrivi_json(os.path.join(tmp, "cu-sint.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "prot-dati.json"), _protezione_ricca())
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "prot-sint.json", cwd=tmp)
    assert rc == 0, out[-300:]
    sorgente = os.path.join(tmp, "prot-sint.json")
    rc, so, se, pieno, _ = _cruscotto(sorgente)
    assert rc == 0, se[-300:]
    assert not [p for p, _ in mod.foglie_numeriche(pieno) if mod.classifica(p) is None]
    assert not [p for p, v in mod.foglie_testo(pieno) if v != "" and mod.classifica_testo(p) is None]
    rc, so, se, b, html = _cruscotto(sorgente, extra=("--anonimo",))
    assert rc == 0, se[-300:]
    pr = b["protezione"]
    assert pr["fisco"] is None and pr["persone"][0]["morte"]["gate_aperto"] is True
    assert pr["persone"][0]["morte"]["oggi"] != 120_000 and pr["persone"][0]["morte"]["eta_esaurimento"] == 44
    assert pr["persone"][0]["morte"]["andamento"] == pieno["protezione"]["persone"][0]["morte"]["andamento"]
    assert pr["legame"] == "coniugi" and pr["disclaimer"] == pieno["protezione"]["disclaimer"]
    blocco = re.search(r'<script id="dati" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert "€" not in blocco and "premio" not in blocco and json.loads(blocco) == b
    veri = {round(v) for p, v in mod.foglie_numeriche(pieno) if mod.classifica(p) == "euro" and abs(v) >= 1000}
    rimasti = {round(v) for p, v in mod.foglie_numeriche(b) if mod.classifica(p) == "euro"}
    assert veri and not (veri & rimasti), sorted(veri & rimasti)
    vero, anon = pieno["protezione"]["persone"][0]["morte"], pr["persone"][0]["morte"]
    assert vero["oggi_bisogni"] > 0 and anon["oggi_bisogni"] != vero["oggi_bisogni"]
    assert any(r["coperto"] > 0 for r in vero["serie"]) and pieno["protezione"]["fisco"][0]["premio_pagato"] == 420
    assert all(a["coperto"] < v["coperto"] for a, v in zip(anon["serie"], vero["serie"]) if v["coperto"] > 0)
    for percorso in ("protezione.persone[].morte.oggi", "protezione.persone[].invalidita.serie[].coperto"):
        assert percorso in mod.CAMPI_EURO, percorso
    assert "protezione.persone[].morte.eta_picco" in mod.CAMPI_NON_EURO
    # la protezione d'esempio ha importi pubblici: accanto all'indice rivelerebbero il fattore
    rc, _, se, _, _ = _cruscotto(js["protezione.json"], extra=("--anonimo",))
    assert rc == 1 and "fabbisogno-protezione.py" in se and "Traceback" not in se, se[-300:]
    # nemmeno una revisione precedente fatta su dati d'esempio: la colonna «prima» porterebbe in indice importi pubblici
    foto = copy.deepcopy(pieno) | {"generato_il": "2025-11-20"}
    for sezione in ("ribilanciamento", "capitale_umano", "protezione"):
        prima = copy.deepcopy(foto)
        prima[sezione] = dict(prima[sezione] or {}, dati_esempio=True)
        percorso = _scrivi_json(os.path.join(tmp, f"foto-{sezione}.json"), prima)
        rc, _, se, _, _ = _cruscotto(sorgente, extra=("--anonimo", "--precedente", percorso))
        assert rc == 1 and "revisione precedente" in se and sezione.split("_")[0] in se and "--precedente" in se \
            and "Traceback" not in se, (sezione, rc, se[-400:])
        rc, _, se, b, _ = _cruscotto(sorgente, extra=("--precedente", percorso))        # senza --anonimo si confronta
        assert rc == 0 and b["confronto"], (sezione, se[-300:])
    percorso = _scrivi_json(os.path.join(tmp, "foto-vera.json"), foto)
    rc, _, se, b, _ = _cruscotto(sorgente, extra=("--anonimo", "--precedente", percorso))
    assert rc == 0 and b["confronto"]["voci"], se[-300:]
    for rel in (("skills", "it-revisione", "SKILL.md"), ("commands", "cruscotto.md"), ("README.md",)):
        assert "revisione precedente fatta sui dati d'esempio" in open(os.path.join(ROOT, *rel), encoding="utf-8").read(), rel


@test("O4 cruscotto nel browser: sezione Protezione con le curve, numeri in italiano, casi senza curva, anonimizzata senza euro")
def t_o4_cruscotto_pagina():
    js = _json_esempio()
    tmp = os.path.dirname(js["cu.json"])
    def pagina(cu, dati, *extra):
        c = _scrivi_json(os.path.join(tmp, "cu-p.json"), cu)
        d = _scrivi_json(os.path.join(tmp, "prot-p.json"), dati)
        rc, out = run_script(FP, "--from", c, "--dati", d, "--json", "prot-out.json", cwd=tmp)
        assert rc == 0, out[-300:]
        rc, _, se, b, html = _cruscotto(os.path.join(tmp, "prot-out.json"), extra=extra)
        assert rc == 0, se[-300:]
        return b, html
    quasi = _cu_sintetico(due=False); quasi["persone"][0]["eta_pensione"] = 41
    pensionato = _cu_sintetico(due=False); pensionato["persone"][0]["eta_pensione"] = 40
    sync_playwright, lancia = browser()
    with sync_playwright() as pw:
        br = lancia(pw)
        def apri(html):
            page, errori, eccezioni, _ = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            testo = page.inner_text("#sez-protezione")
            for brutto in ("NaN", "undefined", "null"):
                assert brutto not in testo and brutto not in page.inner_html("#sez-protezione"), brutto
            return page, testo
        try:
            page, testo = apri(pagina(_cu_sintetico(), {"legame": "coniugi"})[1])
            assert page.locator("#sez-protezione svg").count() == 4          # due persone, due eventi
            assert "€120.000" in testo and "44 anni" in testo and "fino alla pensione" in testo, testo[:900]
            assert "al lordo delle prestazioni INPS" in testo and "non è consulenza" in testo
            assert "Lettura: il fabbisogno" in testo and "Lettura non mostrata" not in testo
            assert "Detrazione dei premi" not in testo and page.locator("#sez-protezione table").count() == 0
            b, html = pagina(_cu_sintetico(), _protezione_ricca())
            page, testo = apri(html)
            assert "bisogni di chi resta" in testo and "Detrazione dei premi" in testo and "€420" in testo, testo[-900:]
            assert page.locator("#sez-protezione tbody tr").count() == 1     # solo chi paga premi
            page.set_viewport_size({"width": 375, "height": 800})           # la tabella fiscale a sette colonne
            page.wait_for_timeout(300)
            assert page.evaluate("document.documentElement.scrollWidth <= 375")
            ricco = _cu_sintetico(due=False)                                 # reddito perso coperto dal patrimonio, bisogni no
            for r in ricco["proiezione"]:
                r["portafoglio"] += 400_000
            b0, html = pagina(ricco, {"a_carico": [{"tipo": "figlio", "eta": 5}], "bisogni": {"spese_annue": 150_000}})
            morte = b0["protezione"]["persone"][0]["morte"]
            assert morte["picco"] == 0 and morte["oggi_bisogni"] > 0, morte
            _, testo = apri(html)
            bisogni = f"€{round(morte['oggi_bisogni']):,}".replace(",", ".")
            assert "Con la misura del reddito perso non c'è fabbisogno in nessun anno." in testo, testo[:900]
            assert "bisogni di chi resta" in testo and bisogni in testo, (bisogni, testo[:900])
            assert "Nessun fabbisogno in nessun anno" not in testo
            b0, html = pagina(ricco, {"a_carico": [{"tipo": "figlio", "eta": 5}]})   # senza bisogni non si nomina la misura
            assert b0["protezione"]["persone"][0]["morte"]["picco"] == 0
            _, testo = apri(html)
            assert "Non c'è fabbisogno in nessun anno." in testo and "misura del reddito perso" not in testo, testo[:900]
            _, testo = apri(_cruscotto(js["protezione.json"])[4])            # dati d'esempio: gate chiuso, avvisi contati
            assert "Lettura non mostrata: dati d'esempio" in testo and "Lettura: il" not in testo
            assert "resoconto a terminale" in testo
            def conto(d):                                                    # detrazione che non si usa tutta; reddito mancante
                uno, due = d["fisco"]["contribuenti"][:2]
                uno.update(detrazione=80, detrazione_utilizzabile=38)
                due.update(premio_pagato=300, detrazione=None, detrazione_utilizzabile=None, premio_netto=None)
            _, testo = apri(_cruscotto(_json_variante("protezione.json", conto, prefisso="conto-"))[4])
            assert "€80 (utilizzabile €38)" in testo and "—" in testo and "manca il reddito complessivo" in testo, testo[-900:]
            page, testo = apri(pagina(_cu_sintetico(due=False), {})[1])
            assert "nessuna persona dipende da questo reddito" in testo and page.locator("#sez-protezione svg").count() == 1
            page, testo = apri(pagina(quasi, {})[1])                         # serie di un anno
            assert page.locator("#sez-protezione svg circle").count() == 2
            page, testo = apri(pagina(pensionato, {})[1])
            assert testo.count("già in pensione") == 2 and page.locator("#sez-protezione svg").count() == 0
            html = pagina(_cu_sintetico(), _protezione_ricca(), "--anonimo")[1]
            page, testo = apri(html)
            assert "€" not in testo and "44 anni" in testo and "detrazione" not in testo.lower()
            assert page.locator("#sez-protezione table").count() == 0 and page.locator("#sez-protezione svg").count() == 4
            veri = {round(e[k]) for x in b["protezione"]["persone"] for e in (x["morte"], x["invalidita"])
                    for k in ("oggi", "oggi_bisogni", "picco") if e[k] >= 1000} | {150_000}
            for v in veri:
                assert str(v) not in html and f"{v:,}".replace(",", ".") not in html, v
            page.set_viewport_size({"width": 375, "height": 800})
            page.wait_for_timeout(300)                                       # il ridisegno al cambio di larghezza
            assert page.evaluate("document.documentElement.scrollWidth <= 375")
        finally:
            br.close()
    # il confronto tra revisioni nella pagina: le voci del picco, o la riga del perimetro cambiato
    rc, _, se, base, _ = _cruscotto(js["protezione.json"])
    assert rc == 0, se[-300:]
    cambiata = copy.deepcopy(base); cambiata["protezione"]["n_a_carico"] += 1
    confronti = []
    for bundle in (base, cambiata):
        foto = _scrivi_json(os.path.join(tmp, "foto-prot.json"), dict(bundle, generato_il="2025-11-20"))
        confronti.append(_cruscotto(js["protezione.json"], extra=("--precedente", foto))[4])
    with sync_playwright() as pw:
        br = lancia(pw)
        try:
            testi = [_apri_cruscotto(br, h)[0].inner_text("#sez-confronto") for h in confronti]
        finally:
            br.close()
    riga = "Protezione: non confrontata, perché tra le due revisioni è cambiato il perimetro"
    assert "Fabbisogno in caso di morte, persona 1 (picco)" in testi[0] and riga not in testi[0], testi[0]
    assert "Fabbisogno in caso di" not in testi[1] and riga in testi[1], testi[1]
    rc, _, _, b, html = _cruscotto(js["alloc.json"])
    assert b["protezione"] is None
    with sync_playwright() as pw:
        br = lancia(pw)
        try:
            assert _apri_cruscotto(br, html)[0].locator("#sez-protezione").count() == 0
        finally:
            br.close()


@test("O4 cruscotto: confronto del picco tra due revisioni, fuori se cambia il perimetro, archivio di prima senza la sezione; contratto di it-revisione")
def t_o4_cruscotto_confronto():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    rc, _, se, ora, _ = _cruscotto(js["protezione.json"])
    assert rc == 0, se[-300:]
    prima = copy.deepcopy(ora)
    prima["protezione"]["persone"][0]["morte"]["picco"] = ora["protezione"]["persone"][0]["morte"]["picco"] + 10_000
    c = mod.confronta(prima, ora)
    voci = {v["id"]: v for v in c["voci"]}
    assert voci["protezione_picco_morte_1"]["delta"] == -10_000 and c["protezione_cambiata"] is False
    assert {i for i in voci if i.startswith("protezione_")} == {f"protezione_picco_{e}_{n}" for e in ("morte", "invalidita")
                                                                for n in (1, 2)}
    v = voci["protezione_picco_invalidita_2"]
    assert v["sezione"] == "protezione" and v["formato"] == "euro" and \
        v["etichetta"] == "Fabbisogno in caso di invalidità, persona 2 (picco)" and \
        v["ora"] == ora["protezione"]["persone"][1]["invalidita"]["picco"], v
    # un evento senza fabbisogno in una delle due revisioni non ha la voce
    monco = copy.deepcopy(prima); monco["protezione"]["persone"][1]["morte"] = None
    ids = {v["id"] for v in mod.confronta(monco, ora)["voci"]}
    assert "protezione_picco_morte_2" not in ids and "protezione_picco_invalidita_2" in ids, ids
    def cambia(chiave, valore):
        b = copy.deepcopy(prima); b["protezione"][chiave] = valore
        return b
    for cambiato in (cambia("n_a_carico", 2), cambia("legame", "conviventi"), cambia("prestazioni_inps", False),
                     cambia("persone", prima["protezione"]["persone"][:1])):
        for c in (mod.confronta(cambiato, ora), mod.confronta(ora, cambiato)):
            assert c["protezione_cambiata"] is True and not any(v["id"].startswith("protezione_") for v in c["voci"])
    senza = copy.deepcopy(ora); senza["protezione"] = None                    # archivio di prima dell'ondata 4
    vecchio = {k: v for k, v in ora.items() if k != "protezione"}
    for a, b in ((senza, ora), (vecchio, ora), (ora, senza)):
        c = mod.confronta(a, b)
        assert not any(v["id"].startswith("protezione_") for v in c["voci"]) and c["protezione_cambiata"] is False
        assert not c["obiettivi"], c["obiettivi"]
    # anonimizzata: i picchi diventano indice come gli altri importi, il campo del perimetro passa
    utente = copy.deepcopy(ora); utente["protezione"]["dati_esempio"] = False
    anon = mod.anonimizza(dict(utente, confronto=mod.confronta(prima, utente)))["confronto"]
    a = {v["id"]: v for v in anon["voci"]}["protezione_picco_morte_1"]
    assert anon["protezione_cambiata"] is False and a["ora"] != voci["protezione_picco_morte_1"]["ora"] and a["delta"] < 0, a
    # anche «prima» è in indice, con lo stesso fattore di «ora»: il rapporto resta quello degli importi (a meno dell'arrotondamento)
    crudo = voci["protezione_picco_morte_1"]
    assert a["prima"] != crudo["prima"] and math.isclose(a["prima"] / a["ora"], crudo["prima"] / crudo["ora"], rel_tol=0.01), (a, crudo)
    # dalla riga di comando: lo stdout dice quando il perimetro è cambiato, e solo allora
    tmp = tempfile.mkdtemp()
    try:
        riga = "Protezione: non confrontata, perché tra le due revisioni è cambiato il perimetro"
        for nome, bundle, attesa in (("uguale", prima, False), ("cambiato", cambia("n_a_carico", 2), True)):
            foto = _scrivi_json(os.path.join(tmp, nome + ".json"), dict(bundle, generato_il="2025-11-20"))
            rc, so, se, b, _ = _cruscotto(js["protezione.json"], extra=("--precedente", foto))
            assert rc == 0 and b["confronto"]["protezione_cambiata"] is attesa and (riga in so) is attesa, (so, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    skill = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    for atteso in ("fabbisogno-protezione.py", "protezione-esito.json", "eta_esaurimento", "primo_anno_scoperto",
                   "detrazione_utilizzabile", "confronto.protezione_cambiata"):
        assert atteso in skill, atteso
    assert "### Protezione" in open(asset("it-revisione", "template-revisione.md"), encoding="utf-8").read()
    assert "protezione" in open(os.path.join(ROOT, "commands", "cruscotto.md"), encoding="utf-8").read()


@test("T17 cruscotto: ogni output reale riconosciuto con il suo tipo, nessuno con due firme")
def t_t17_riconosci():
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    js = _json_esempio()
    attesi = {"alloc.json": "allocatore", "glide.json": "glide_path", "mco.json": "mc_obiettivi", "inps.json": "inps",
              "mc.json": "mc_pensione", "netto.json": "netto_pensione", "cu.json": "capitale_umano",
              "broker.json": "broker", "piano.json": "ribilanciamento", "dati.json": "ignorato:importa-previdenza",
              "lt.json": "look_through", "broker-lt.json": "broker", "ris.json": "riscatto", "ponte.json": "ponte",
              "mc-uscita.json": "mc_pensione", "protezione.json": "protezione"}
    for nome, tipo in attesi.items():
        d = json.load(open(js[nome], encoding="utf-8"))
        assert mod.riconosci(d) == tipo, (nome, mod.riconosci(d))
        assert sum(1 for _, firma in mod.FIRME if firma(d)) <= 1, nome
    assert {t for t, _ in mod.FIRME} == {t for t in attesi.values() if not t.startswith("ignorato")}
    assert mod.riconosci({"a": 1}) is None
    # gli ignorati: l'importatore della previdenza (la catena previdenziale si passa intera) e il bundle del cruscotto stesso
    # (bundle.json e le foto in revisioni/ stanno nella cartella di lavoro: si confrontano con --precedente, non si disegnano)
    assert [n for n, _ in mod.IGNORATI] == ["importa-previdenza", "cruscotto"]
    bundle = mod.componi_bundle({"allocatore": ("alloc.json", json.load(open(js["alloc.json"], encoding="utf-8")))}, "2026-10-25", "x")
    assert mod.riconosci(json.loads(json.dumps(bundle))) == "ignorato:cruscotto"


@test("T17 cruscotto: il bundle porta i valori dei JSON di origine e nessuna posizione dell'estratto")
def t_t17_bundle():
    js = _json_esempio()
    L = lambda n: json.load(open(js[n], encoding="utf-8"))
    tutti = [js[n] for n in ("alloc.json", "glide.json", "mco.json", "inps.json", "mc.json", "netto.json", "cu.json",
                             "broker.json", "piano.json", "lt.json", "ponte.json", "ris.json")]
    rc, so, se, b, html = _cruscotto(*tutti)
    assert rc == 0, (so[-300:], se[-300:])
    mco, mc, netto, cu, broker, piano = (L(n) for n in ("mco.json", "mc.json", "netto.json", "cu.json", "broker.json", "piano.json"))
    assert b["generato_il"] == "2026-10-25" and b["versione"] == 2 and b["confronto"] is None and b["anonimo"] is None
    assert b["plugin"] == json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))["version"]
    assert [f["tipo"] for f in b["fonti"]] == ["allocatore", "look_through", "glide_path", "mc_obiettivi", "inps", "mc_pensione",
                                              "netto_pensione", "ponte", "riscatto", "capitale_umano", "broker", "ribilanciamento"], b["fonti"]
    assert b["obiettivi"]["obiettivi"][0]["probabilita_successo"] == mco["obiettivi"][0]["probabilita_successo"]
    assert b["obiettivi"]["obiettivi"][1]["capitale_finale"] == mco["obiettivi"][1]["capitale_finale"]
    assert b["pensione"]["tasso_lordo"]["mediana"] == mc["tasso_sostituzione_lordo"]["mediana"]
    assert b["pensione"]["target"] == mc["target"]
    assert b["glide_path"]["portafoglio"] == L("glide.json")["portafoglio"]
    assert b["allocazione"]["target_aggregato"] == L("alloc.json")["aggregato"]
    ind = {i["id"]: i for i in b["indicatori"]}
    assert list(ind) == ["capitale_allocato", "valore_portafoglio", "probabilita_essenziali", "sostituzione_netta",
                         "zainetto_in_scadenza"], list(ind)
    assert ind["capitale_allocato"]["valore"] == L("alloc.json")["capitale"]
    assert ind["sostituzione_netta"]["valore"] == next(s for s in netto["scenari"] if s["nome"] == "mediana")["tasso_sostituzione_netto"]
    assert ind["probabilita_essenziali"]["nota"] == "Fondo di emergenza"
    assert ind["probabilita_essenziali"]["valore"] == mco["obiettivi"][0]["probabilita_successo"]
    assert b["capitale_umano"]["eta_sorpasso"] == cu["eta_sorpasso"] and b["capitale_umano"]["stato_sorpasso"] == cu["stato_sorpasso"]
    assert ind["zainetto_in_scadenza"]["valore"] == broker["analisi"]["zainetto_in_scadenza"]
    assert ind["valore_portafoglio"]["valore"] == broker["analisi"]["totale_valore"]
    assert b["ribilanciamento"]["drift"]["azionario"]["drift"] == piano["drift"]["azionario"]["drift"]
    assert len(b["ribilanciamento"]["ordini"]) == len(piano["ordini"]) > 0
    # anche le posizioni dell'estratto da cui viene il look-through (T16): nel bundle passano solo gli aggregati
    for p in broker["posizioni"] + L("broker-lt.json")["posizioni"]:
        assert p["isin"] not in html and p["descrizione"] not in html and p["isin"] not in json.dumps(b), p["isin"]
    # stdout: percorso, tipi riconosciuti, sezioni e indicatori in formato italiano
    assert "Cruscotto:" in so and "mc.json → mc_pensione" in so and "Sezioni:" in so and "€130.000" in so, so[-800:]


@test("T17 cruscotto: sezioni assenti, indicatori senza fonte, errori con rc 1 e rc 2")
def t_t17_errori():
    js = _json_esempio()
    rc, so, se, b, _ = _cruscotto(js["alloc.json"])
    assert rc == 0, se[-300:]
    assert b["allocazione"] and all(b[k] is None for k in ("obiettivi", "glide_path", "pensione", "capitale_umano",
                                                            "fiscalita", "ribilanciamento")), b
    assert [i["id"] for i in b["indicatori"]] == ["capitale_allocato"], b["indicatori"]
    # Review Focus 3: nessun obiettivo essenziale → niente indicatore della probabilità minima
    def senza_essenziali(d):
        for o in d["obiettivi"]:
            o["priorita"] = "importante"
    rc, so, se, b, _ = _cruscotto(_json_variante("mco.json", senza_essenziali))
    assert rc == 0 and [i["id"] for i in b["indicatori"]] == [] and b["obiettivi"], (se[-300:], b and b["indicatori"])
    # dati.json di importa-previdenza: riconosciuto e ignorato, con un avviso
    rc, so, se, b, _ = _cruscotto(js["alloc.json"], js["dati.json"])
    assert rc == 0 and "ℹ" in so and "ignorato" in so and "dati.json" in so, so[-400:]

    def errore(*args, atteso, extra=()):
        rc, so, se, _, _ = _cruscotto(*args, extra=extra)
        assert rc == 1, (args, rc, so[-200:], se[-300:])
        assert se.lstrip().startswith("ERRORE:") and "ERRORE:" not in so and "Traceback" not in se, (so[-200:], se[-300:])
        for a in (atteso if isinstance(atteso, tuple) else (atteso,)):
            assert a in se, (a, se[-300:])
    tmp = tempfile.mkdtemp()
    try:
        non_json = os.path.join(tmp, "rotto.json")
        open(non_json, "w", encoding="utf-8").write("{non è json")
        lista = os.path.join(tmp, "lista.json")
        open(lista, "w", encoding="utf-8").write("[1, 2]")
        ignoto = os.path.join(tmp, "ignoto.json")
        open(ignoto, "w", encoding="utf-8").write('{"a": 1}')
        copia = os.path.join(tmp, "mc-uscita.json")
        shutil.copy(js["mc.json"], copia)
        errore("/non/esiste.json", atteso="non trovato")
        errore(non_json, atteso=("rotto.json", "JSON"))
        errore(lista, atteso="lista.json")
        errore(ignoto, atteso=("ignoto.json", "non è un output riconosciuto", "mc_pensione"))
        errore(js["mc.json"], copia, atteso=("mc.json", "mc-uscita.json", "stesso tipo"))
        # Review Focus 1: un JSON di una versione precedente senza un campo usato
        errore(_json_variante("mc.json", lambda d: d["tasso_sostituzione_lordo"].pop("p90")),
               atteso=("variante-mc.json", "tasso_sostituzione_lordo.p90"))
        errore(js["alloc.json"], extra=("--data", "2026-13-01"), atteso="data")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), "--from", js["alloc.json"],
                                  "-o", "/non/esiste/c.html")
    assert rc == 1 and se.lstrip().startswith("ERRORE:") and "impossibile scrivere" in se, (rc, se[-300:])
    rc, out = run_script(asset("it-revisione", "genera-cruscotto.py"))
    assert rc == 2 and "usage:" in out, (rc, out[-300:])
    rc, out = run_script(asset("it-revisione", "genera-cruscotto.py"), "--from")
    assert rc == 2 and "usage:" in out, (rc, out[-300:])


@test("T17 cruscotto: HTML autosufficiente, segnaposto unico, nomi pericolosi innocui")
def t_t17_html():
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    js = _json_esempio()
    tpl = open(asset("it-revisione", "cruscotto.html"), encoding="utf-8").read()
    assert tpl.count("__DATI_CRUSCOTTO__") == 1
    def pericoloso(d):
        d["obiettivi"][0]["nome"] = NOME_PERICOLOSO
    rc, so, se, b, html = _cruscotto(js["alloc.json"], _json_variante("mco.json", pericoloso))
    assert rc == 0, se[-300:]
    for testo in (tpl, html):
        assert not re.search(r"https?://|(src|href)\s*=\s*[\"']//|@import|fetch\(", testo)
    assert "__DATI_CRUSCOTTO__" not in html
    # Review Focus 5: il nome non chiude il tag e il JSON incorporato si rilegge identico
    assert "</script><img" not in html and html.count("</script>") == tpl.count("</script>")
    dati = json.loads(re.search(r'<script id="dati" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert dati["obiettivi"]["obiettivi"][0]["nome"] == NOME_PERICOLOSO
    assert dati == b
    for tpl_rotto in ("<p>senza</p>", "__DATI_CRUSCOTTO__ __DATI_CRUSCOTTO__"):
        try:
            mod.incorpora(tpl_rotto, {})
            raise AssertionError("incorpora deve respingere il template")
        except mod.ErroreDati:
            pass


def _bundle_di(cartella, nome, *sorgenti, data, extra=()):
    """Scrive in cartella/nome il bundle generato dai sorgenti alla data indicata, senza pagina; ritorna il percorso."""
    os.makedirs(cartella, exist_ok=True)
    path = os.path.join(cartella, nome)
    rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), *[a for f in sorgenti for a in ("--from", f)],
                                  "--solo-dati", "--json", path, "--data", data, *extra, cwd=cartella)
    assert rc == 0, se[-300:]
    return path


def _come_v1(path, plugin="0.11.0"):
    """Riscrive un bundle come lo scriveva la 0.12.0 (versione 1, senza confronto e anonimo, look-through senza
    regioni e valute), con il plugin di una versione precedente."""
    b = json.load(open(path, encoding="utf-8"))
    b["versione"], b["plugin"] = 1, plugin
    for k in ("confronto", "anonimo"):
        b.pop(k, None)
    for k in ("regioni", "valute", "quota_euro"):
        (b.get("look_through") or {}).pop(k, None)
    json.dump(b, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return path


@test("T17 cruscotto: archivio della revisione, --solo-dati, revisione precedente da bundle, pagina e cartella")
def t_t17_archivio():
    G = asset("it-revisione", "genera-cruscotto.py")
    mod, js = carica_modulo(G), _json_esempio()
    tmp = tempfile.mkdtemp()
    try:
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--solo-dati", "--archivia", "--data", "2025-11-20", cwd=tmp)
        assert rc == 0 and os.listdir(tmp) == ["revisioni"], (so, se, os.listdir(tmp))       # nessuna pagina
        foto = json.load(open(os.path.join(tmp, "revisioni", "cruscotto-2025-11-20.json"), encoding="utf-8"))
        assert foto["versione"] == 2 and foto["generato_il"] == "2025-11-20" and foto["confronto"] is None and foto["anonimo"] is None
        assert "Archiviato:" in so and "cruscotto-2025-11-20.json" in so and "Cruscotto:" not in so and "sovrascritta" not in so, so
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--solo-dati", "--archivia", "--data", "2025-11-20", cwd=tmp)
        assert rc == 0 and "sovrascritta la foto dello stesso giorno" in so, so
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--solo-dati", "--archivia", "altrove", "--data", "2026-01-10", cwd=tmp)
        assert rc == 0 and os.path.isfile(os.path.join(tmp, "altrove", "cruscotto-2026-01-10.json")), se
        for args in (("--solo-dati",), ("--solo-dati", "--json", "b.json", "-o", "c.html")):
            rc, so, se = run_script_split(G, "--from", js["alloc.json"], *args, cwd=tmp)
            assert rc == 2 and "--solo-dati" in se, (args, rc, se[-200:])
        # Review Focus 5: l'archivio su un percorso che è un file
        open(os.path.join(tmp, "occupato"), "w", encoding="utf-8").write("x")
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--archivia", "occupato", "-o", "p.html", cwd=tmp)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "impossibile scrivere" in se and not os.path.exists(os.path.join(tmp, "p.html")), se
        # la cartella di -o e di --json non si crea: errore prima di scrivere l'archivio
        for sub, extra in (("arch", ("-o", "manca/p.html")), ("arch2", ("--json", "manca/b.json", "-o", "p2.html"))):
            rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--archivia", sub, *extra, "--data", "2026-01-01", cwd=tmp)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and "impossibile scrivere" in se, (extra, rc, se)
            assert not os.path.exists(os.path.join(tmp, sub)) and not os.path.exists(os.path.join(tmp, "manca")) \
                and not os.path.exists(os.path.join(tmp, "p2.html")), (extra, os.listdir(tmp))
        # la revisione precedente: bundle di versione 2 e 1, pagina, cartella
        v2 = _bundle_di(tmp, "prima.json", js["alloc.json"], data="2025-11-20")
        nome, b = mod.leggi_precedente(v2, "2026-10-25")
        assert nome == "prima.json" and b["generato_il"] == "2025-11-20"
        v1 = _come_v1(_bundle_di(tmp, "v1.json", js["alloc.json"], data="2025-11-20"))
        assert mod.leggi_precedente(v1, "2026-10-25")[1]["versione"] == 1
        rc, _, se, b_pagina, html = _cruscotto(js["alloc.json"], extra=("--data", "2025-11-20"))
        pagina = os.path.join(tmp, "vecchio.html")
        open(pagina, "w", encoding="utf-8").write(html)
        assert mod.leggi_precedente(pagina, "2026-10-25")[1] == b_pagina and mod.estrai_bundle_da_pagina(html) == b_pagina
        cartella = os.path.join(tmp, "revisioni")                                   # ha già la foto del 20/11/2025
        _bundle_di(cartella, "cruscotto-2026-10-25.json", js["alloc.json"], data="2026-10-25")   # quella di oggi: si salta
        _bundle_di(cartella, "cruscotto-vecchia.json", js["alloc.json"], data="2026-03-01")      # vale generato_il, non il nome
        open(os.path.join(cartella, "appunti.json"), "w", encoding="utf-8").write("{}")          # Review Focus 3: ignorato
        assert mod.leggi_precedente(cartella, "2026-10-25")[1]["generato_il"] == "2026-03-01"

        def respinto(percorso, data, *attesi):
            try:
                mod.leggi_precedente(percorso, data)
            except mod.ErroreDati as e:
                assert all(a in str(e) for a in attesi), (attesi, str(e))
                return
            raise AssertionError(f"{percorso}: doveva essere respinto")
        respinto(os.path.join(tmp, "non-esiste.json"), "2026-10-25", "non trovat")
        respinto(cartella, "2025-01-01", "nessuna revisione precedente")
        respinto(v2, "2025-11-20", "data", "precedente")                            # stessa data: non è una revisione precedente
        open(os.path.join(tmp, "altro.json"), "w", encoding="utf-8").write('{"a": 1}')
        respinto(os.path.join(tmp, "altro.json"), "2026-10-25", "altro.json", "non è una revisione")
        respinto(asset("it-revisione", "cruscotto.html"), "2026-10-25", "template")
        tre = json.load(open(v2, encoding="utf-8"))
        tre["versione"] = 3
        json.dump(tre, open(os.path.join(tmp, "v3.json"), "w", encoding="utf-8"))
        respinto(os.path.join(tmp, "v3.json"), "2026-10-25", "versione")
        tre["versione"], tre["anonimo"] = 2, {"base": "capitale allocato", "obiettivi": 1, "broker": 0}
        json.dump(tre, open(os.path.join(tmp, "anon.json"), "w", encoding="utf-8"))
        respinto(os.path.join(tmp, "anon.json"), "2026-10-25", "anonimizzata")
        # un bundle o una pagina risalvati con il BOM restano una revisione precedente
        con_bom = os.path.join(tmp, "bom.json")
        open(con_bom, "w", encoding="utf-8-sig").write(open(v2, encoding="utf-8").read())
        assert open(con_bom, "rb").read(3) == b"\xef\xbb\xbf"
        assert mod.leggi_precedente(con_bom, "2026-10-25")[1] == json.load(open(v2, encoding="utf-8"))
        pagina_bom = os.path.join(tmp, "bom.html")
        open(pagina_bom, "w", encoding="utf-8-sig").write(html)
        assert mod.leggi_precedente(pagina_bom, "2026-10-25")[1] == b_pagina
        # generato_il nella forma AAAA-MM-GG esatta: un'altra forma che date.fromisoformat accetta («20251120») si respinge
        for forma in ("20251120", "2025-11-20T00:00", "2025-W47-4"):
            tre["anonimo"], tre["generato_il"] = None, forma
            json.dump(tre, open(os.path.join(tmp, "data.json"), "w", encoding="utf-8"))
            respinto(os.path.join(tmp, "data.json"), "2026-10-25", "AAAA-MM-GG")
        # dalla riga di comando: un errore su --precedente ferma tutto prima di scrivere (né pagina, né bundle, né archivio)
        m4 = os.path.join(tmp, "m4")
        os.makedirs(m4)
        for precedente in (os.path.join(tmp, "anon.json"), os.path.join(tmp, "non-esiste.json"), os.path.join(tmp, "data.json")):
            rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--precedente", precedente, "-o", "p.html", "--json", "b.json",
                                          "--archivia", "--data", "2026-10-25", cwd=m4)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and "Traceback" not in se and "ERRORE:" not in so, (precedente, rc, se)
            assert os.listdir(m4) == [], (precedente, os.listdir(m4))
        open(os.path.join(cartella, "cruscotto-rotta.json"), "w", encoding="utf-8").write("{rotta")
        respinto(cartella, "2026-10-25", "cruscotto-rotta.json")                    # Review Focus 3: non si salta in silenzio
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _revisioni_di_prova(tmp):
    """(bundle della revisione precedente, sorgenti di oggi) per i test del confronto e della versione anonimizzata. Il
    piano di ribilanciamento e il capitale umano sono quelli scritti con --dati: la versione anonimizzata non accetta quelli
    d'esempio."""
    tutti = [f for f in _tutti_i_json() if not f.endswith(("piano.json", "cu.json"))] + [_piano_utente(), _cu_utente()]
    prima = _come_v1(_bundle_di(tmp, "prima.json", *[f for f in tutti if not f.endswith("cu.json")], data="2025-11-20"))
    def piu_capitale(d):
        d["capitale"] += 10000
    def obiettivi(d):
        d["obiettivi"][0]["probabilita_successo"] -= 0.10
        d["obiettivi"][1]["nome"] = "Obiettivo rinominato"
    ora = [f for f in tutti if not f.endswith(("alloc.json", "mco.json"))]
    return prima, ora + [_json_variante("alloc.json", piu_capitale), _json_variante("mco.json", obiettivi)]


@test("T17 cruscotto: confronto tra due revisioni, variazioni chiuse, obiettivi nuovi e non più presenti, versioni diverse")
def t_t17_confronto():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    L = lambda n: json.load(open(js[n], encoding="utf-8"))       # noqa: E731
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, b, html = _cruscotto(*ora, extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        c = b["confronto"]
        assert c["data_precedente"] == "2025-11-20" and c["plugin_precedente"] == "0.11.0" and c["versioni_diverse"] is True
        v = {x["id"]: x for x in c["voci"]}
        cap, p0 = L("alloc.json")["capitale"], L("mco.json")["obiettivi"][0]["probabilita_successo"]
        assert p0 > 0.10, "l'esempio deve lasciare spazio per togliere dieci punti"
        assert v["capitale_allocato"] == {"sezione": "indicatori", "id": "capitale_allocato", "etichetta": "Capitale allocato",
                                          "formato": "euro", "prima": cap, "ora": cap + 10000, "delta": 10000, "delta_rel": 10000 / cap}
        assert abs(v["probabilita_essenziali"]["delta"] + 0.10) < 1e-12 and v["probabilita_essenziali"]["delta_rel"] is None
        assert v["tasso_lordo_mediana"]["formato"] == "percento" and v["tasso_lordo_mediana"]["delta"] == 0
        assert v["zainetto"]["prima"] == L("broker.json")["analisi"]["zainetto_26_equivalente"] and v["zainetto"]["delta"] == 0
        assert {"peso_azionario", "target_azioni", "quota_azionaria_anno_0", "pensione_inps_lorda", "prob_target", "montante_fp_mediana",
                "pensione_netta_mediana", "plus_compensabili", "quota_primi_titoli"} <= set(v), sorted(v)
        assert sum(1 for x in c["voci"] if x["id"].startswith("settore_")) == 3
        # Review Focus 1: la revisione precedente non aveva il capitale umano
        assert not [x for x in c["voci"] if x["sezione"] == "capitale_umano"] and b["capitale_umano"] is not None
        # il capitale umano in tutte e due le revisioni, con valori diversi: le quattro voci con valori chiusi dai due JSON
        def cu_di_prima(d):
            d["esposizione_finanziaria"] -= 0.05
            d["esposizione_totale"] -= 0.02
            d["proiezione"][0]["F"] -= 20000.0
            d["proiezione"][0]["HC"] -= 50000.0
        cu_prima = _json_variante("cu.json", cu_di_prima)
        vecchio, nuovo = json.load(open(cu_prima, encoding="utf-8")), L("cu.json")
        foto = _bundle_di(tmp, "prima-cu.json", *[f for f in _tutti_i_json() if not f.endswith("cu.json")], cu_prima, data="2025-11-20")
        rc_cu, _, se_cu, b_cu, _ = _cruscotto(*_tutti_i_json(), extra=("--precedente", foto))
        assert rc_cu == 0, se_cu[-300:]
        def voce_cu(id_, etichetta, formato, p, o):
            return {"sezione": "capitale_umano", "id": id_, "etichetta": etichetta, "formato": formato, "prima": p, "ora": o,
                    "delta": o - p, "delta_rel": (o - p) / p if formato == "euro" else None}
        atteso = [voce_cu("esposizione_finanziaria", "Esposizione azionaria finanziaria", "percento",
                          vecchio["esposizione_finanziaria"], nuovo["esposizione_finanziaria"]),
                  voce_cu("esposizione_totale", "Esposizione azionaria totale", "percento",
                          vecchio["esposizione_totale"], nuovo["esposizione_totale"]),
                  voce_cu("patrimonio_finanziario", "Patrimonio finanziario di oggi", "euro",
                          vecchio["proiezione"][0]["F"], nuovo["proiezione"][0]["F"]),
                  voce_cu("capitale_umano", "Capitale umano di oggi", "euro", vecchio["proiezione"][0]["HC"], nuovo["proiezione"][0]["HC"])]
        assert all(x["delta"] > 0 for x in atteso), atteso          # i due JSON differiscono davvero: la prova non è vuota
        assert [x for x in b_cu["confronto"]["voci"] if x["sezione"] == "capitale_umano"] == atteso, \
            [x for x in b_cu["confronto"]["voci"] if x["sezione"] == "capitale_umano"]
        ob, nomi = {o["nome"]: o for o in c["obiettivi"]}, [o["nome"] for o in L("mco.json")["obiettivi"]]
        assert ob[nomi[0]]["stato"] == "presente" and abs(ob[nomi[0]]["probabilita"]["delta"] + 0.10) < 1e-12 and ob[nomi[0]]["gia"]["delta"] == 0
        assert ob[nomi[1]] == {"nome": nomi[1], "stato": "non_piu_presente", "probabilita": None, "gia": None, "versamento": None}
        assert ob["Obiettivo rinominato"]["stato"] == "nuovo"
        assert "Confronto con la revisione del 20/11/2025 (prima.json)" in so, so
        # Review Focus 2: la revisione precedente è la pagina che si sta per riscrivere
        stessa = os.path.join(tmp, "cruscotto.html")
        rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), "--from", js["alloc.json"], "-o", stessa, "--data", "2025-11-20", cwd=tmp)
        rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), "--from", js["alloc.json"], "-o", stessa,
                                      "--precedente", stessa, "--data", "2026-10-25", cwd=tmp)
        assert rc == 0 and mod.estrai_bundle_da_pagina(open(stessa, encoding="utf-8").read())["confronto"]["data_precedente"] == "2025-11-20", se
        # casi di bordo, sulla funzione: importo di partenza a zero, nome ripetuto
        def minimo(capitale, nomi, prob=0.5, gia=0):
            return {"versione": 2, "generato_il": "2025-01-01", "plugin": "x", "indicatori": [
                        {"id": "capitale_allocato", "etichetta": "Capitale allocato", "valore": capitale, "formato": "euro", "fonte": "", "nota": ""}],
                    "obiettivi": {"obiettivi": [{"nome": n, "probabilita_successo": prob, "gia": gia, "versamento_confidenza": 100} for n in nomi]}}
        k = mod.confronta(minimo(0, ["Casa", "Casa"]), dict(minimo(500, ["Casa"]), generato_il="2026-01-01"))
        assert k["voci"][0]["delta"] == 500 and k["voci"][0]["delta_rel"] is None and k["versioni_diverse"] is False
        assert [o["stato"] for o in k["obiettivi"]] == ["ripetuto"], k["obiettivi"]
        # casi limite sulla funzione. Il confronto di partenza ha una voce e un obiettivo presente, con tutto confrontato
        oggi = lambda x: dict(x, generato_il="2026-01-01")                                       # noqa: E731
        base = mod.confronta(minimo(100, ["Casa"]), oggi(minimo(200, ["Casa"], prob=0.7)))
        assert [v["id"] for v in base["voci"]] == ["capitale_allocato"] and base["obiettivi"][0]["stato"] == "presente"
        assert abs(base["obiettivi"][0]["probabilita"]["delta"] - 0.2) < 1e-12 and base["obiettivi"][0]["gia"]["delta"] == 0
        # un booleano non è un numero: nessuna voce per quell'indicatore, nessuna probabilità per quell'obiettivo, nessun errore
        for prima_x, ora_x in ((minimo(True, ["Casa"]), oggi(minimo(200, ["Casa"]))), (minimo(100, ["Casa"]), oggi(minimo(True, ["Casa"])))):
            assert mod.confronta(prima_x, ora_x)["voci"] == [], (prima_x["indicatori"], ora_x["indicatori"])
        for prima_x, ora_x in ((minimo(100, ["Casa"], prob=True), oggi(minimo(200, ["Casa"], prob=0.7))),
                               (minimo(100, ["Casa"], prob=0.5), oggi(minimo(200, ["Casa"], prob=True)))):
            o = mod.confronta(prima_x, ora_x)["obiettivi"]
            assert o == [{"nome": "Casa", "stato": "presente", "probabilita": None,
                          "gia": {"prima": 0, "ora": 0, "delta": 0}, "versamento": {"prima": 100, "ora": 100, "delta": 0}}], o
        # una sezione a None in una sola delle due revisioni, nei due versi: nessuna voce di quella sezione, le altre voci e gli
        # obiettivi come nel confronto senza la modifica, nessun errore (il bundle di oggi è completo)
        intero = mod.confronta(b, b)
        sezioni_con_voci = {v["sezione"] for v in intero["voci"]}
        assert sezioni_con_voci == set(mod.ORDINE_SEZIONI_CONFRONTO) - {"protezione"}, sorted(sezioni_con_voci)   # non c'è il JSON
        for sezione in (*mod.ORDINE_SEZIONI_CONFRONTO, "obiettivi"):
            vuoto = dict(b, **{sezione: None})
            for verso, k in (("prima", mod.confronta(vuoto, b)), ("ora", mod.confronta(b, vuoto))):
                assert k["voci"] == [v for v in intero["voci"] if v["sezione"] != sezione], (sezione, verso)
                if sezione == "obiettivi":
                    assert {o["stato"] for o in k["obiettivi"]} == {"nuovo" if verso == "prima" else "non_piu_presente"}, (verso, k["obiettivi"])
                else:
                    assert k["obiettivi"] == intero["obiettivi"], (sezione, verso)
        # un nome ripetuto solo nella revisione di oggi: una riga, «ripetuto», nessuna grandezza
        k = mod.confronta(minimo(100, ["Casa"]), oggi(minimo(100, ["Casa", "Casa"])))
        assert k["obiettivi"] == [{"nome": "Casa", "stato": "ripetuto", "probabilita": None, "gia": None, "versamento": None}], k["obiettivi"]
        # una grandezza non numerica di un obiettivo presente in entrambe: «presente», quella a None, le altre confrontate
        for non_numero in ("n/d", None):
            for prima_x, ora_x in ((minimo(100, ["Casa"], gia=non_numero), oggi(minimo(200, ["Casa"], prob=0.7))),
                                   (minimo(100, ["Casa"]), oggi(minimo(200, ["Casa"], prob=0.7, gia=non_numero)))):
                o = mod.confronta(prima_x, ora_x)["obiettivi"][0]
                assert o["stato"] == "presente" and o["gia"] is None and abs(o["probabilita"]["delta"] - 0.2) < 1e-12, (non_numero, o)
                assert o["versamento"] == {"prima": 100, "ora": 100, "delta": 0}, o
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# Le foglie numeriche del bundle che non sono importi e possono superare 1.000, per percorso e con il motivo: tutte le altre
# foglie da 1.000 in su sono importi veri, comunque le classifichi lo script.
NUMERI_NON_IMPORTI = {
    "fiscalita.zainetto[].anno": "l'anno di formazione della minusvalenza (2023, 2024): una data, non un importo",
}


def _importi_veri(mod, bundle):
    """Gli importi del bundle completo, arrotondati all'intero: ogni foglia numerica da 1.000 in su (in valore assoluto) tolte
    quelle di NUMERI_NON_IMPORTI. Non guarda classifica(): è la prova che non dipende da come lo script classifica i campi."""
    return {round(abs(v)) for p, v in mod.foglie_numeriche(bundle) if abs(v) >= 1000 and p not in NUMERI_NON_IMPORTI}


@test("T17 cruscotto: versione anonimizzata, importi come indice, nomi sostituiti, nessun campo numerico non classificato")
def t_t17_anonimo():
    import copy
    G = asset("it-revisione", "genera-cruscotto.py")
    mod, js = carica_modulo(G), _json_esempio()
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, pieno, _ = _cruscotto(*ora, extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        rc, so, se, anon, html = _cruscotto(*ora, extra=("--precedente", prima, "--anonimo"))
        assert rc == 0, se[-300:]
        # la guardia: ogni numero del bundle completo è dichiarato importo oppure no
        non_classificati = sorted({p for p, _ in mod.foglie_numeriche(pieno) if mod.classifica(p) is None})
        assert not non_classificati, f"campi numerici non classificati: {non_classificati}"
        assert mod.classifica("allocazione.capitale") == "euro" and mod.classifica("obiettivi.obiettivi[].probabilita_successo") == "altro"
        assert mod.classifica("indicatori[].valore") == "dipende" and not (mod.CAMPI_EURO & mod.CAMPI_NON_EURO)
        # indice: un solo fattore, la base vale 100, i rapporti si conservano, il resto non cambia
        cap = pieno["allocazione"]["capitale"]
        assert anon["anonimo"]["base"] == "capitale allocato" and anon["allocazione"]["capitale"] == 100
        # gli indici sono arrotondati come la pagina li mostra (un decimale da 10 in su), le quote a quattro decimali
        assert abs(anon["fiscalita"]["totali"]["totale_valore"] - 100 * pieno["fiscalita"]["totali"]["totale_valore"] / cap) <= 0.05 + 1e-9
        o_p, o_a = pieno["obiettivi"]["obiettivi"][0], anon["obiettivi"]["obiettivi"][0]
        assert all(abs(o_a[k] - 100 * o_p[k] / cap) <= 0.05 + 1e-9 for k in ("gia", "target_nominale")), o_a
        assert abs(o_a["probabilita_successo"] - o_p["probabilita_successo"]) <= 0.00005 and o_a["anni"] == o_p["anni"] and o_a["nome"] == "Obiettivo 1"
        assert anon["pensione"]["netto"]["scenari"] and all(abs(a["tasso_sostituzione_netto"] - p["tasso_sostituzione_netto"]) <= 0.00005
                                                            for a, p in zip(anon["pensione"]["netto"]["scenari"], pieno["pensione"]["netto"]["scenari"]))
        assert _quasi_uguali(anon["capitale_umano"]["settore"], pieno["capitale_umano"]["settore"], 0.00005)
        assert _quasi_uguali(anon["look_through"], pieno["look_through"], 0.00005)
        # nomi, file, testi
        testo = json.dumps(anon, ensure_ascii=False)
        nomi = [o["nome"] for o in pieno["obiettivi"]["obiettivi"]] + list(pieno["fiscalita"]["per_broker"]) + [f["file"] for f in pieno["fonti"]]
        assert nomi and all(n not in testo for n in nomi), [n for n in nomi if n in testo]
        assert anon["anonimo"]["obiettivi"] >= len(pieno["obiettivi"]["obiettivi"]) and anon["anonimo"]["broker"] >= len(pieno["fiscalita"]["per_broker"])
        assert all(set(f) == {"tipo"} for f in anon["fonti"]) and anon["fiscalita"]["avvisi"] == []
        assert anon["fiscalita"]["avvisi_omessi"] == pieno["fiscalita"]["avvisi_omessi"] + len(pieno["fiscalita"]["avvisi"])
        assert all(o["nota"] is None for o in anon["ribilanciamento"]["ordini"]) and all(d["motivo"] is None for d in anon["ribilanciamento"]["drift"].values())
        assert [d["esito"] for d in anon["ribilanciamento"]["drift"].values()] == [d["esito"] for d in pieno["ribilanciamento"]["drift"].values()]
        etichette = {o["nome"] for o in anon["obiettivi"]["obiettivi"]} | {o["nome"] for o in anon["allocazione"]["obiettivi"]}
        assert etichette <= {f"Obiettivo {i}" for i in range(1, 20)} and {o["nome"] for o in anon["confronto"]["obiettivi"]} <= {f"Obiettivo {i}" for i in range(1, 20)}
        # nessun importo vero resta tra gli importi, né il simbolo dell'euro nel blocco dei dati
        veri = {round(v) for p, v in mod.foglie_numeriche(pieno) if mod.classifica(p) == "euro" and abs(v) >= 1000}
        rimasti = {round(v) for p, v in mod.foglie_numeriche(anon) if mod.classifica(p) == "euro"}
        assert veri and not (veri & rimasti), sorted(veri & rimasti)
        # lo stesso controllo senza fidarsi della classificazione: nessuna foglia numerica del bundle anonimo, a qualunque
        # percorso, arrotondata all'intero è uno degli importi veri (un importo dichiarato per errore «non euro» resterebbe vero)
        veri_tutti = _importi_veri(mod, pieno)
        rimasti_tutti = {(p, round(abs(v))) for p, v in mod.foglie_numeriche(anon) if p not in NUMERI_NON_IMPORTI and round(abs(v)) in veri_tutti}
        assert veri and veri <= veri_tutti and not rimasti_tutti, sorted(rimasti_tutti)
        blocco = re.search(r'<script id="dati" type="application/json">(.*?)</script>', html, re.S).group(1)
        assert "€" not in blocco and json.loads(blocco) == anon
        # mai il lordo e il netto della stessa grandezza; niente importi di legge del riscatto
        inps = anon["pensione"]["inps"]
        assert inps["pensione_inps_lorda_annua"] is None and inps["montante_finale"] is None and inps["ral_finale"] is None
        assert inps["eta_pensionamento"] == pieno["pensione"]["inps"]["eta_pensionamento"]
        ris = anon["pensione"]["riscatto"]
        assert ris["onere_agevolato"] is None and ris["costo_netto"] is None and ris["rata_mensile"] is None and ris["delta_pensione_lorda_annua"] is None
        assert ris["anni_riscatto"] == pieno["pensione"]["riscatto"]["anni_riscatto"] and ris["modalita"] == pieno["pensione"]["riscatto"]["modalita"]
        assert "pensione_inps_lorda" not in {v["id"] for v in anon["confronto"]["voci"]} and "pensione_inps_lorda" in {v["id"] for v in pieno["confronto"]["voci"]}
        # fallisce chiuso: un campo che lo script non conosce non arriva nella pagina anonima
        x = copy.deepcopy(pieno)
        x["pensione"]["ponte"]["nuovo_importo"] = 98765.0
        x["obiettivi"]["obiettivi"][0]["descrizione"] = "Casa al mare di Mario"
        x["indicatori"].append({"id": "nuovo", "etichetta": "Nuovo", "valore": 54321.0, "fonte": "prova", "nota": ""})   # senza «formato»
        copia_x = copy.deepcopy(x)
        r = mod.anonimizza(x)
        assert x == copia_x, "anonimizza() ha modificato il suo argomento"
        testo_r = json.dumps(r, ensure_ascii=False)
        assert "98765" not in testo_r and "Casa al mare" not in testo_r and "54321" not in testo_r, "un campo ignoto è arrivato nella pagina"
        assert r["pensione"]["ponte"]["nuovo_importo"] is None and r["obiettivi"]["obiettivi"][0]["descrizione"] is None
        assert abs(r["indicatori"][-1]["valore"] - 100 * 54321.0 / cap) <= 0.05 + 1e-9      # senza formato vale importo: indice
        # la guardia dei testi: ogni stringa del bundle completo resta, è un nome o è un testo libero dichiarato tolto
        non_classificati = sorted({p for p, v in mod.foglie_testo(pieno) if v != "" and mod.classifica_testo(p) is None})
        assert not non_classificati, f"campi di testo non classificati: {non_classificati}"
        assert mod.classifica_testo("fiscalita.avvisi[]") == "tolto" and mod.classifica_testo("obiettivi.obiettivi[].nome") == "nome"
        assert mod.classifica_testo("obiettivi.obiettivi[].priorita") == "vocabolario" and not (mod.CAMPI_TESTO & mod.CAMPI_TESTO_TOLTI)
        # Review Focus 4: una base a zero si salta; senza importi non c'è indice
        b0 = copy.deepcopy(pieno)
        b0["allocazione"]["capitale"] = 0
        assert mod.base_indice(b0)[0] == "valore in portafoglio"
        assert mod.base_indice({"versione": 2, "indicatori": [], "obiettivi": None}) is None
        # i testi liberi tolti, con un caso in cui ci sono davvero. Nell'esempio gli avvisi sono vuoti e il motivo del drift anche:
        # senza marcatori le asserzioni su di loro passerebbero anche se anonimizza() non li toccasse
        BANCA, CIFRA = "Banca Fittizia Orsetto", "7.654,32"
        def avvisi_con_marcatori(d):
            d["avvisi"] = [f"Directa: saldo parziale presso {BANCA}, € {CIFRA}", f"zainetto 2023: {BANCA}, € {CIFRA} da verificare"]
        def piano_con_marcatori(d):
            d["drift"]["azionario"]["motivo"] = f"rinvio chiesto da {BANCA} per € {CIFRA}"
            d["drift"]["azionario"]["esito"] = "rinviata"
            d["ordini"][0]["nota"] = f"{BANCA}: € {CIFRA} in attesa"
        sorgenti_c1 = [f for f in ora if not f.endswith(("broker.json", "piano.json"))] + [
            _json_variante("broker.json", avvisi_con_marcatori), _piano_utente(piano_con_marcatori, prefisso="marcatori-")]
        rc, so, se, pieno_c1, _ = _cruscotto(*sorgenti_c1)
        assert rc == 0, se[-300:]
        rc, so, se, anon_c1, html_c1 = _cruscotto(*sorgenti_c1, extra=("--anonimo",))
        assert rc == 0, se[-300:]
        fis_p, fis_a = pieno_c1["fiscalita"], anon_c1["fiscalita"]
        drift_p, drift_a = pieno_c1["ribilanciamento"]["drift"], anon_c1["ribilanciamento"]["drift"]
        # prima: i marcatori arrivano nel bundle completo, altrimenti la prova è vuota
        assert len(fis_p["avvisi"]) == 2 and all(BANCA in a and CIFRA in a for a in fis_p["avvisi"]), fis_p["avvisi"]
        assert BANCA in drift_p["azionario"]["motivo"] and CIFRA in drift_p["azionario"]["motivo"] and drift_p["azionario"]["esito"] == "rinviata"
        assert BANCA in pieno_c1["ribilanciamento"]["ordini"][0]["nota"] and CIFRA in pieno_c1["ribilanciamento"]["ordini"][0]["nota"]
        assert BANCA in json.dumps(pieno_c1, ensure_ascii=False) and CIFRA in json.dumps(pieno_c1, ensure_ascii=False)
        # poi: non compaiono da nessuna parte, né nel bundle né nel file della pagina
        for dove, testo_c1 in (("bundle", json.dumps(anon_c1, ensure_ascii=False)), ("pagina", html_c1)):
            for marcatore in (BANCA, CIFRA):
                assert marcatore not in testo_c1, (dove, marcatore)
        assert fis_a["avvisi"] == [] and fis_a["avvisi_omessi"] == fis_p["avvisi_omessi"] + 2, fis_a
        assert all(o["nota"] is None for o in anon_c1["ribilanciamento"]["ordini"]) and drift_a["azionario"]["motivo"] is None
        assert all(d["motivo"] is None for d in drift_a.values())
        assert {c: d["esito"] for c, d in drift_a.items()} == {c: d["esito"] for c, d in drift_p.items()} and drift_a["azionario"]["esito"] == "rinviata"
        # riga di comando: nome di default, niente archivio, stdout senza euro
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--anonimo", "--data", "2026-10-25", cwd=tmp)
        assert rc == 0 and os.path.isfile(os.path.join(tmp, "cruscotto-anonimo.html")) and not os.path.exists(os.path.join(tmp, "cruscotto.html")), se
        assert "Versione anonimizzata" in so and "base 100 = capitale allocato" in so and "€" not in so, so
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--anonimo", "--archivia", cwd=tmp)
        assert rc == 2 and "--archivia" in se, (rc, se[-200:])
        # il piano di ribilanciamento d'esempio ha importi pubblici (totale €100.000): accanto all'indice rivelerebbe il
        # fattore, quindi la versione anonimizzata si rifiuta, con codice 1 e senza scrivere nulla (né pagina né bundle)
        assert json.load(open(js["piano.json"], encoding="utf-8"))["dati_esempio"] is True
        vuota = os.path.join(tmp, "esempio")
        os.makedirs(vuota)
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--from", js["piano.json"], "--anonimo", "-o", "a.html",
                                      "--json", "a.json", "--data", "2026-10-25", cwd=vuota)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "esempio" in se and "--dati" in se, (rc, se[-400:])
        assert "Traceback" not in se and os.listdir(vuota) == [], os.listdir(vuota)
        try:
            mod.anonimizza(mod.componi_bundle({"ribilanciamento": ("piano.json", json.load(open(js["piano.json"], encoding="utf-8")))},
                                              "2026-10-25", "x"))
            raise AssertionError("anonimizza() deve rifiutare il piano d'esempio")
        except mod.ErroreDati as e:
            assert "esempio" in str(e), str(e)
        # lo stesso piano scritto con --dati (dati_esempio falso) passa
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--from", _piano_utente(), "--anonimo", "-o", "a.html",
                                      "--data", "2026-10-25", cwd=vuota)
        assert rc == 0 and os.listdir(vuota) == ["a.html"], (rc, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _quasi_uguali(a, b, tol):
    """Stessa forma e stessi valori, i numeri non interi a meno di `tol` (la versione anonimizzata li arrotonda)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_quasi_uguali(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_quasi_uguali(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tol + 1e-12
    return a == b


def _base_votata(valori):
    """La base dell'indice in centesimi ricavata dai soli indici: ogni indice/100 è importo/base, una frazione di centesimi,
    e il suo denominatore ridotto divide la base; vince il più piccolo multiplo comune al maggior numero di denominatori."""
    from fractions import Fraction
    den = [Fraction(v / 100).limit_denominator(5 * 10**8).denominator for v in valori if abs(v) > 1e-9]
    cand = {d * k for d in set(den) for k in range(1, 41)}
    voti = {c: sum(1 for d in den if c % d == 0) for c in cand}
    m = max(voti.values())
    return min(c for c, n in voti.items() if n == m)


@test("T17 cruscotto: versione anonimizzata con i numeri alla precisione della pagina, da cui la base dell'indice non si ricava")
def t_t17_anonimo_precisione():
    import copy
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        # tre basi: quella dell'esempio, una non tonda e una grande (sotto il limite dei denominatori dell'attacco)
        for i, base in enumerate((None, 187654.32, 3456789.17)):
            sorgenti = ora
            if base is not None:
                def capitale(d, b=base):
                    d["capitale"] = b
                sorgenti = [f for f in ora if not f.endswith("alloc.json")] + [_json_variante("alloc.json", capitale, prefisso=f"base{i}-")]
            rc, so, se, pieno, _ = _cruscotto(*sorgenti, extra=("--precedente", prima))
            assert rc == 0, se[-300:]
            rc, so, se, anon, html = _cruscotto(*sorgenti, extra=("--precedente", prima, "--anonimo"))
            assert rc == 0, se[-300:]
            cap = pieno["allocazione"]["capitale"]
            centesimi = round(cap * 100)
            # l'attacco funziona: dagli indici a piena precisione (calcolati qui) torna la base esatta, quindi ogni importo
            piene = [v * 100 / cap for p, v, c, _ in mod._percorre(pieno) if mod._e_importo(p, c)]
            assert _base_votata(piene) == centesimi, (cap, _base_votata(piene))
            # e non funziona sulla pagina anonima: né dagli indici, né da tutti i numeri del bundle
            indici = [v for p, v, c, _ in mod._percorre(anon) if mod._e_importo(p, c)]
            tutti = [v for _, v in mod.foglie_numeriche(anon) if isinstance(v, float)]
            assert len(indici) > 20 and _base_votata(indici) != centesimi and _base_votata(tutti) != centesimi, (cap, _base_votata(indici))
            # nessun numero ha più cifre di quelle che la pagina mostra: indici a 1 decimale da 10 in su, 2 sotto; il resto a 4.
            # Le variazioni sono differenze di due valori mostrati: un «prima» sotto 10 ne porta i due decimali
            for p, v, c, _ in mod._percorre(anon):
                assert round(v, 4) == v, (p, v)
                if mod._e_importo(p, c):
                    assert round(v, 2) == v and (abs(v) < 10 or round(v, 1) == v or p.endswith(".delta")), (p, v)
            # le variazioni sono la differenza dei valori arrotondati, quelle relative rapportate al «prima» arrotondato
            for v in anon["confronto"]["voci"]:
                euro = v["formato"] != "percento"
                assert v["delta"] == round(v["ora"] - v["prima"], 2 if euro else 4), v
                assert v["delta_rel"] == (round(v["delta"] / v["prima"], 4) if euro and v["prima"] else None), v
            confrontati = [o for o in anon["confronto"]["obiettivi"] if o["stato"] == "presente"]
            assert confrontati, anon["confronto"]["obiettivi"]
            for o in confrontati:
                for k, dec in (("gia", 2), ("versamento", 2), ("probabilita", 4)):
                    assert o[k]["delta"] == round(o[k]["ora"] - o[k]["prima"], dec), (k, o[k])
            # il bundle di --json e quello incorporato sono lo stesso oggetto
            assert mod.estrai_bundle_da_pagina(html) == anon
            # le quote del target le calcola lo script dagli importi veri: dagli indici arrotondati verrebbero diverse
            # dalla quota azionaria del confronto (57,9% contro 58,0% sull'esempio)
            t = pieno["allocazione"]["target_aggregato"]
            assert pieno["allocazione"]["quote_target"] == {k: t[k] / t["totale"] for k in ("azioni", "obbligazioni", "liquidita")}
            assert anon["allocazione"]["quote_target"] == {k: round(t[k] / t["totale"], 4) for k in ("azioni", "obbligazioni", "liquidita")}
        # una quota a quattro decimali che cade a metà tra due valori mostrati si sposta verso il valore vero: la pagina
        # (0, 1 o 2 decimali di percentuale, un decimale degli anni) la mostra come mostrerebbe il valore pieno
        assert [mod._cifre_quota(x) for x in (0.52496, 0.12346, 0.12354, 0.67049, 0.4, 62.44996, -0.12346, 0.1235)] == \
            [0.5249, 0.1234, 0.1236, 0.6704, 0.4, 62.4499, -0.1234, 0.1235]
        # i rapporti tra importi tenuti intatti rivelano il totale: pesi delle classi fatti da tre importi in centesimi
        importi = (4187327, 1231094, 341780)
        totale = sum(importi)
        x = copy.deepcopy(pieno)
        x["confronto"] = None
        x["allocazione"]["classi"] = [{"classe": f"classe {k}", "peso": a / totale, "target": 0.3, "tight": 0.02, "wide": 0.05,
                                       "fuori_banda": False, "risultante": a / totale} for k, a in enumerate(importi)]
        assert _base_votata([c["peso"] * 100 for c in x["allocazione"]["classi"]]) == totale
        pesi = [c["peso"] for c in mod.anonimizza(x)["allocazione"]["classi"]]
        assert _base_votata([w * 100 for w in pesi]) != totale and all(round(w, 4) == w for w in pesi), pesi
        assert all(abs(w - a / totale) <= 0.00005 for w, a in zip(pesi, importi)), pesi
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _cu_utente(modifica=None, prefisso="utente-"):
    """Il capitale umano d'esempio come se girasse con --dati (dati_esempio falso): la versione anonimizzata rifiuta
    quello d'esempio, i cui importi sono pubblici."""
    def come_da_dati(d):
        d["dati_esempio"] = False
        if modifica:
            modifica(d)
    return _json_variante("cu.json", come_da_dati, prefisso=prefisso)


@test("T17 cruscotto: «essenziale» con la regola degli script a monte, due broker che differiscono per gli spazi, capitale umano d'esempio rifiutato")
def t_t17_essenziale_broker_cu():
    G = asset("it-revisione", "genera-cruscotto.py")
    js = _json_esempio()
    # una priorità scritta per esteso, con la probabilità più bassa: l'indicatore la conta, nella pagina normale e in quella anonima
    def per_esteso(d):
        d["obiettivi"][-1]["priorita"] = "Essenziale (libertà)"
        d["obiettivi"][-1]["probabilita_successo"] = 0.0123
    mco = _json_variante("mco.json", per_esteso, prefisso="esteso-")
    nome = json.load(open(mco, encoding="utf-8"))["obiettivi"][-1]["nome"]
    for extra in ((), ("--anonimo",)):
        rc, so, se, b, _ = _cruscotto(js["alloc.json"], mco, extra=extra)
        assert rc == 0, se[-300:]
        ind = {i["id"]: i for i in b["indicatori"]}
        atteso = b["obiettivi"]["obiettivi"][-1]["nome"]
        assert atteso.startswith("Obiettivo ") if extra else atteso == nome, (extra, atteso)
        assert ind["probabilita_essenziali"]["valore"] == 0.0123 and ind["probabilita_essenziali"]["nota"] == atteso, (extra, ind)
    # due broker che differiscono solo per gli spazi ai bordi restano due etichette, con i loro importi
    def doppio(d):
        primo = next(iter(d["analisi"]["per_broker"]))
        copia = {k: (v * 2 + 1 if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                 for k, v in d["analisi"]["per_broker"][primo].items()}
        d["analisi"]["per_broker"][f" {primo} "] = copia
    br = _json_variante("broker.json", doppio, prefisso="spazi-")
    rc, so, se, pieno, _ = _cruscotto(js["alloc.json"], br)
    assert rc == 0, se[-300:]
    rc, so, se, anon, _ = _cruscotto(js["alloc.json"], br, extra=("--anonimo",))
    assert rc == 0, se[-300:]
    cap = pieno["allocazione"]["capitale"]
    assert len(anon["fiscalita"]["per_broker"]) == len(pieno["fiscalita"]["per_broker"]) >= 2, anon["fiscalita"]["per_broker"]
    assert sorted(v["plus_latenti_compensabili"] for v in anon["fiscalita"]["per_broker"].values()) == \
        sorted(round(100 * v["plus_latenti_compensabili"] / cap, 1 if abs(100 * v["plus_latenti_compensabili"] / cap) >= 10 else 2)
               for v in pieno["fiscalita"]["per_broker"].values())
    # il capitale umano d'esempio: lo script lo scrive nel JSON, il cruscotto lo porta e la versione anonimizzata lo rifiuta
    assert json.load(open(js["cu.json"], encoding="utf-8"))["dati_esempio"] is True
    tmp = tempfile.mkdtemp()
    try:
        OB = lambda n: asset("it-pianificazione-obiettivi", n)     # noqa: E731
        # il file d'esempio passato con --dati resta d'esempio; con un valore cambiato no
        mio = _cu_esempio(); mio["risparmio_annuo"] += 1
        for ingresso, esempio in ((OB("esempio-capitale-umano.json"), True), (_scrivi_json(os.path.join(tmp, "mio.json"), mio), False)):
            rc, out = run_script(OB("capitale-umano.py"), "--dati", ingresso, "--composizione",
                                 OB("esempio-composizione.csv"), "--json", "cu-dati.json", cwd=tmp)
            assert rc == 0 and json.load(open(os.path.join(tmp, "cu-dati.json"), encoding="utf-8"))["dati_esempio"] is esempio, out[-300:]
        rc, so, se, b, _ = _cruscotto(js["alloc.json"], js["cu.json"])
        assert rc == 0 and b["capitale_umano"]["dati_esempio"] is True, se[-300:]
        vuota = os.path.join(tmp, "vuota")
        os.makedirs(vuota)
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--from", js["cu.json"], "--anonimo", "-o", "a.html",
                                      "--json", "a.json", "--data", "2026-10-25", cwd=vuota)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "capitale umano" in se and "--dati" in se, (rc, se[-400:])
        assert "Traceback" not in se and os.listdir(vuota) == [], os.listdir(vuota)
        # con --dati passa; un JSON senza la chiave (di una versione precedente) vale come dati dell'utente
        def senza_chiave(d):
            d.pop("dati_esempio")
        for cu in (_cu_utente(), _json_variante("cu.json", senza_chiave, prefisso="senza-chiave-")):
            rc, so, se, b, _ = _cruscotto(js["alloc.json"], cu, extra=("--anonimo",))
            assert rc == 0 and b["capitale_umano"]["dati_esempio"] is False, se[-300:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: controllo prima della scrittura, cartella che non si trova mai e destinazioni esistenti scrivibili")
def t_t17_scrivibile():
    import signal
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    tmp = tempfile.mkdtemp()
    esiste, accesso = os.path.exists, os.access
    def allarme(*_):
        raise AssertionError("_controlla_scrivibile non termina")
    con_allarme = hasattr(signal, "SIGALRM")        # su Windows non c'è: lì il test si fida del codice
    vecchio = signal.signal(signal.SIGALRM, allarme) if con_allarme else None
    try:
        # un'unità o una condivisione che non esiste (su Windows dirname('Z:\\') è ancora 'Z:\\'): errore, non un ciclo
        os.path.exists = lambda p: False
        if con_allarme:
            signal.alarm(3)
        try:
            mod._controlla_scrivibile(os.path.join(tmp, "revisioni", "cruscotto-2026-10-25.json"), crea_cartelle=True)
            raise AssertionError("doveva fermarsi con ErroreDati")
        except mod.ErroreDati as e:
            assert "impossibile scrivere" in str(e) and "non esiste" in str(e), str(e)
        finally:
            if con_allarme:
                signal.alarm(0)
            os.path.exists = esiste
        # un file che esiste ed è scrivibile basta, anche in una cartella di sola lettura (-o /dev/null, --json /dev/stdout)
        file = os.path.join(tmp, "c.html")
        open(file, "w", encoding="utf-8").close()
        os.access = lambda p, m: os.path.abspath(p) != os.path.abspath(tmp)
        mod._controlla_scrivibile(file)
        os.access = lambda p, m: os.path.abspath(p) != os.path.abspath(file)
        try:
            mod._controlla_scrivibile(file)
            raise AssertionError("un file non scrivibile doveva fermarsi")
        except mod.ErroreDati as e:
            assert "file non scrivibile" in str(e), str(e)
        # se il file non esiste conta la cartella
        os.access = lambda p, m: os.path.abspath(p) != os.path.abspath(tmp)
        try:
            mod._controlla_scrivibile(os.path.join(tmp, "nuovo.html"))
            raise AssertionError("una cartella non scrivibile doveva fermarsi")
        except mod.ErroreDati as e:
            assert "non è scrivibile" in str(e), str(e)
        os.access = accesso
        if os.path.exists("/dev/null"):
            mod._controlla_scrivibile("/dev/null")
    finally:
        os.path.exists, os.access = esiste, accesso
        if con_allarme:
            signal.signal(signal.SIGALRM, vecchio)
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: --precedente CARTELLA salta le revisioni non precedenti, sezioni di tipo sbagliato, opzioni vuote")
def t_t17_precedente_robusto():
    import copy
    G = asset("it-revisione", "genera-cruscotto.py")
    mod, js = carica_modulo(G), _json_esempio()
    tmp = tempfile.mkdtemp()
    try:
        cartella = os.path.join(tmp, "revisioni")
        _bundle_di(cartella, "cruscotto-2026-03-01.json", js["alloc.json"], data="2026-03-01")
        # un bundle anonimo salvato oggi e uno con una data futura e una versione sconosciuta: non sarebbero mai scelti, si saltano
        _bundle_di(cartella, "cruscotto-2026-10-25.json", js["alloc.json"], data="2026-10-25", extra=("--anonimo",))
        futuro = json.load(open(os.path.join(cartella, "cruscotto-2026-03-01.json"), encoding="utf-8"))
        futuro["generato_il"], futuro["versione"] = "2027-01-01", 9
        json.dump(futuro, open(os.path.join(cartella, "cruscotto-futuro.json"), "w", encoding="utf-8"))
        assert mod.leggi_precedente(cartella, "2026-10-25")[1]["generato_il"] == "2026-03-01"
        # tutto il resto ferma come prima: un file illeggibile, o precedente e anonimizzato
        def respinto(percorso, *attesi):
            try:
                mod.leggi_precedente(percorso, "2026-10-25")
            except mod.ErroreDati as e:
                assert all(a in str(e) for a in attesi), (attesi, str(e))
                return
            raise AssertionError(f"{percorso}: doveva essere respinto")
        rotto = os.path.join(cartella, "cruscotto-rotto.json")
        open(rotto, "w", encoding="utf-8").write("{non è json")
        respinto(cartella, "cruscotto-rotto.json")
        os.remove(rotto)
        _bundle_di(cartella, "cruscotto-2026-04-01.json", js["alloc.json"], data="2026-04-01", extra=("--anonimo",))
        respinto(cartella, "cruscotto-2026-04-01.json", "anonimizzata")
        # una cartella che non si può elencare: ErroreDati, non un traceback
        elenca = os.listdir
        def negato(p="."):
            raise PermissionError(13, "Permission denied", p)
        os.listdir = negato
        try:
            respinto(cartella, "impossibile leggere la cartella", "revisioni")
        finally:
            os.listdir = elenca
        # una sezione precedente di tipo sbagliato lascia fuori le sue righe
        rc, so, se, b, _ = _cruscotto(*_tutti_i_json())
        assert rc == 0, se[-300:]
        prima = copy.deepcopy(b)
        prima["generato_il"] = "2025-11-20"
        prima["obiettivi"]["obiettivi"], prima["allocazione"]["classi"] = 5, 7
        prima["look_through"]["settori"] = {"Finanza": 0.4}
        c = mod.confronta(prima, b)
        assert c["voci"] and not [v for v in c["voci"] if v["id"].startswith(("peso_", "settore_"))], [v["id"] for v in c["voci"]]
        assert {o["stato"] for o in c["obiettivi"]} == {"nuovo"}, c["obiettivi"]
        assert mod.confronta(b, prima)["obiettivi"] and {o["stato"] for o in mod.confronta(b, prima)["obiettivi"]} == {"non_piu_presente"}
        # --archivia "" e --precedente "" sono errori di riga di comando, non opzioni ignorate
        for opzione in ("--archivia", "--precedente"):
            rc, so, se = run_script_split(G, "--from", js["alloc.json"], opzione, "", "-o", "c.html", cwd=tmp)
            assert rc == 2 and opzione in se and not os.path.exists(os.path.join(tmp, "c.html")), (opzione, rc, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: numeri non finiti degli script a monte letti come n/d, con un avviso, e nessun NaN nel bundle")
def t_t17_non_finiti():
    js = _json_esempio()
    def scoperto(d):
        d["capitale_necessario"]["95%"] = float("nan")
        d["capitale_necessario"]["85%"] = float("inf")
    ponte = _json_variante("ponte.json", scoperto, prefisso="scoperto-")
    assert "NaN" in open(ponte, encoding="utf-8").read()
    def rifiuta(x):
        raise AssertionError(f"numero non finito nel JSON scritto: {x}")
    tmp = tempfile.mkdtemp()
    try:
        rc, so, se, b, html = _cruscotto(js["alloc.json"], ponte, extra=("--archivia", "rev"), cartella=tmp)
        assert rc == 0 and "Traceback" not in se, se[-300:]
        assert b["pensione"]["ponte"]["capitale_necessario"] == {"85%": None, "95%": None}, b["pensione"]["ponte"]
        avviso = [r for r in so.splitlines() if "non finit" in r]
        assert avviso == ["  ⚠️  scoperto-ponte.json: 2 numeri non finiti (NaN o infiniti), letti come n/d"], so
        for testo in (open(os.path.join(tmp, "b.json"), encoding="utf-8").read(), BLOCCO_DATI.search(html).group(2),
                      open(os.path.join(tmp, "rev", "cruscotto-2026-10-25.json"), encoding="utf-8").read()):
            json.loads(testo, parse_constant=rifiuta)
        rc, so, se, b, html = _cruscotto(js["alloc.json"], ponte, extra=("--anonimo",))
        assert rc == 0, se[-300:]
        avviso = [r for r in so.splitlines() if "non finit" in r]
        assert avviso == ["  ⚠️  ponte: 2 numeri non finiti (NaN o infiniti), letti come n/d"] and "scoperto" not in so, so
        json.loads(BLOCCO_DATI.search(html).group(2), parse_constant=rifiuta)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _ral_dai_tassi_lordi(bundle, ritenuta):
    """La RAL finale ricostruita dai soli scenari della pagina: (pensione netta P90 − P10) / ((1 − ritenuta sulla rendita del
    fondo) × (tasso di sostituzione lordo P90 − P10)). Sul bundle completo dà euro; su quello anonimo darebbe la RAL in punti
    d'indice, e con il netto dello stipendio e le funzioni pubbliche di netto-pensione.py il livello del reddito. None se
    manca un ingresso."""
    scenari = {s.get("nome"): s for s in ((bundle.get("pensione") or {}).get("netto") or {}).get("scenari") or []}
    if "P10" not in scenari or "P90" not in scenari:
        return None
    netti = [scenari[n].get("pensione_netta_totale") for n in ("P90", "P10")]
    lordi = [scenari[n].get("tasso_sostituzione_lordo") for n in ("P90", "P10")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in netti + lordi) or lordi[0] == lordi[1]:
        return None
    return (netti[0] - netti[1]) / ((1 - ritenuta) * (lordi[0] - lordi[1]))


@test("T17 cruscotto: versione anonimizzata senza grandezze lorde della pensione, che non si possono ricalcolare")
def t_t17_anonimo_lordi():
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, pieno, _ = _cruscotto(*ora, extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        rc, so, se, anon, _ = _cruscotto(*ora, extra=("--precedente", prima, "--anonimo"))
        assert rc == 0, se[-300:]
        p_pieno, p_anon = pieno["pensione"], anon["pensione"]
        # i tassi lordi, il target con la sua probabilità e il costo permanente lordo del ponte: numeri nel bundle completo,
        # assenti in quello anonimo (il contenitore dei tassi lordi diventa None, non un oggetto di tre null)
        lordi = ("pensione.tasso_lordo.p10", "pensione.tasso_lordo.mediana", "pensione.tasso_lordo.p90",
                 "pensione.netto.scenari[].tasso_sostituzione_lordo", "pensione.target", "pensione.prob_target",
                 "pensione.ponte.costo_permanente_lordo_annuo")
        numeri_pieno = {p for p, _ in mod.foglie_numeriche(pieno)}
        assert set(lordi) <= numeri_pieno, sorted(set(lordi) - numeri_pieno)
        assert p_anon["tasso_lordo"] is None and p_anon["target"] is None and p_anon["prob_target"] is None, p_anon
        assert p_anon["ponte"]["costo_permanente_lordo_annuo"] is None, p_anon["ponte"]
        assert p_anon["netto"]["scenari"] and all(s["tasso_sostituzione_lordo"] is None for s in p_anon["netto"]["scenari"])
        # restano il tasso di sostituzione netto, le pensioni nette in indice, età e anni
        assert _quasi_uguali([s["tasso_sostituzione_netto"] for s in p_anon["netto"]["scenari"]],
                             [s["tasso_sostituzione_netto"] for s in p_pieno["netto"]["scenari"]], 0.00005)
        cap = pieno["allocazione"]["capitale"]
        assert all(abs(a["pensione_netta_totale"] - 100 * p["pensione_netta_totale"] / cap) <= 0.05 + 1e-9
                   for a, p in zip(p_anon["netto"]["scenari"], p_pieno["netto"]["scenari"]))
        assert p_anon["ponte"]["eta_uscita"] == p_pieno["ponte"]["eta_uscita"] and p_anon["ponte"]["anni_ponte"] == p_pieno["ponte"]["anni_ponte"]
        assert p_anon["inps"]["anni_al_pensionamento"] == p_pieno["inps"]["anni_al_pensionamento"]
        assert p_anon["montante_fp"]["mediana"] is not None
        # le stesse grandezze escono dal confronto
        tolte = {"pensione_inps_lorda", "tasso_lordo_mediana", "prob_target"}
        ids_pieno, ids_anon = ({v["id"] for v in b["confronto"]["voci"]} for b in (pieno, anon))
        assert tolte <= ids_pieno and not (tolte & ids_anon), sorted(tolte & ids_anon)
        assert ids_anon == ids_pieno - tolte, sorted(ids_pieno ^ ids_anon)
        assert mod.VOCI_CONFRONTO_TOLTE == tolte
        # la guardia: nessun numero del bundle anonimo sta a un percorso lordo, e ogni percorso numerico del bundle completo
        # che contiene «lord» è dichiarato (un campo lordo aggiunto domani non arriva alla pagina per dimenticanza)
        assert set(lordi) <= mod.CAMPI_LORDI, sorted(set(lordi) - mod.CAMPI_LORDI)
        rimasti = sorted({p for p, _ in mod.foglie_numeriche(anon) if "lord" in p or p in mod.CAMPI_LORDI})
        assert not rimasti, rimasti
        non_dichiarati = sorted({p for p in numeri_pieno if "lord" in p} - mod.CAMPI_LORDI)
        assert not non_dichiarati, non_dichiarati
        # la prova d'attacco: dai tassi lordi P10 e P90 e dalle pensioni nette degli scenari si ricava la RAL. Sul bundle
        # completo il calcolo riesce entro l'1% (il test sa attaccare); su quello anonimo i suoi ingressi non ci sono più
        N = carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
        ritenuta = N.aliquota_rendita_fp(N.ANNI_ISCRIZIONE_FP) * N.QUOTA_IMPONIBILE_FP
        vera = p_pieno["inps"]["ral_finale"]
        stimata = _ral_dai_tassi_lordi(pieno, ritenuta)
        assert stimata is not None and abs(stimata - vera) / vera < 0.01, (stimata, vera)
        assert _ral_dai_tassi_lordi(anon, ritenuta) is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: versione anonimizzata, i testi scritti dall'utente tornano al vocabolario del plugin o escono")
def t_t17_anonimo_testi():
    import copy
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    # marcatori inventati, nei campi di testo che vengono da celle libere del pianificatore e da etichette libere degli scenari
    def alloc(d):
        d["obiettivi"][0]["profilo"] = "Profilo di Mario"
        d["obiettivi"][0]["tipo"] = "permanente (fondo di Mario Rossi)"
    def mco(d):
        d["obiettivi"][0]["profilo"] = "Profilo di Mario"
        d["obiettivi"][0]["priorita"] = "essenziale per Mario"
        d["obiettivi"][1]["profilo"] = "Profilo della zia"
    def netto(d):
        d["scenari"][0]["nome"] = "Scenario di Mario"
    sostituiti = {"alloc.json": alloc, "mco.json": mco, "netto.json": netto}
    sorgenti = [f for f in _tutti_i_json() if os.path.basename(f) not in sostituiti and not f.endswith(("piano.json", "cu.json"))]
    sorgenti += [_json_variante(n, m, prefisso="mario-") for n, m in sostituiti.items()] + [_piano_utente(), _cu_utente()]
    rc, so, se, pieno, _ = _cruscotto(*sorgenti)
    assert rc == 0, se[-300:]
    rc, so, se, anon, html = _cruscotto(*sorgenti, extra=("--anonimo",))
    assert rc == 0, se[-300:]
    # prima: i marcatori arrivano nel bundle completo, altrimenti la prova è vuota
    a_p, o_p = pieno["allocazione"]["obiettivi"], pieno["obiettivi"]["obiettivi"]
    assert a_p[0]["profilo"] == "Profilo di Mario" and a_p[0]["tipo"] == "permanente (fondo di Mario Rossi)"
    assert o_p[0]["priorita"] == "essenziale per Mario" and o_p[1]["profilo"] == "Profilo della zia"
    assert pieno["pensione"]["netto"]["scenari"][0]["nome"] == "Scenario di Mario"
    # poi: «Mario» non compare né nel bundle anonimo né nel file della pagina
    assert "Mario" not in json.dumps(anon, ensure_ascii=False) and "Mario" not in html and "della zia" not in html
    a_a, o_a = anon["allocazione"]["obiettivi"], anon["obiettivi"]["obiettivi"]
    assert all(o["tipo"] is None for o in a_a), [o["tipo"] for o in a_a]
    assert o_a[0]["priorita"] == "essenziale" and [o["priorita"] for o in o_a[1:]] == [o["priorita"] for o in o_p[1:]]
    # i profili fuori dal modello: «Profilo A», «Profilo B»… per prima comparsa, la stessa etichetta nelle due sezioni;
    # quelli del modello restano col loro nome
    assert [o["profilo"] for o in a_a] == ["Profilo A"] + [o["profilo"] for o in a_p[1:]], [o["profilo"] for o in a_a]
    assert [o["profilo"] for o in o_a] == ["Profilo A", "Profilo B"] + [o["profilo"] for o in o_p[2:]], [o["profilo"] for o in o_a]
    assert set(o["profilo"] for o in a_p[1:] + o_p[2:]) <= set(mod.PROFILI_MODELLO)
    assert [s["nome"] for s in anon["pensione"]["netto"]["scenari"]] == ["Scenario 1", "mediana", "P90"]
    # la regola delle priorità è quella degli script a monte, per sottostringa; un testo senza le radici esce
    x = copy.deepcopy(pieno)
    for o, priorita, profilo in zip(x["obiettivi"]["obiettivi"], ("Discrezionale", " importante ", "da vedere"),
                                    ("  crescita massima ", "Moderato", "MODERATO")):
        o["priorita"], o["profilo"] = priorita, profilo
    r = mod.anonimizza(x)
    assert [o["priorita"] for o in r["obiettivi"]["obiettivi"]] == ["desiderabile", "importante", None]
    assert [o["profilo"] for o in r["obiettivi"]["obiettivi"]] == ["Crescita massima", "Moderato", "Moderato"]
    assert [mod.priorita_del_plugin(t) for t in ("Essenziale", "desiderio", "discrezionale", "Importante", "", None, "urgente")] == \
        ["essenziale", "desiderabile", "desiderabile", "importante", None, None, None]
    # ogni stringa a un percorso di CAMPI_NOME è un'etichetta, vuota o il segnaposto degli ordini da finanziare
    nomi = [(p, v) for p, v in mod.foglie_testo(anon) if mod.classifica_testo(p) == "nome"]
    assert nomi and all(re.fullmatch(r"Obiettivo \d+|Broker [A-Z]+", v) or v in ("", mod.DA_FINANZIARE) for _, v in nomi), nomi
    # le chiavi dei dizionari a chiavi libere: i broker rinominati, le classi restano come scritte
    assert mod.CHIAVI_RINOMINATE | mod.CHIAVI_CLASSI == mod.CHIAVI_LIBERE and not (mod.CHIAVI_RINOMINATE & mod.CHIAVI_CLASSI)
    assert mod.CHIAVI_RINOMINATE == {"fiscalita.per_broker", "ribilanciamento.zainetto"}
    chiavi = list(anon["fiscalita"]["per_broker"]) + list(anon["ribilanciamento"]["zainetto"])
    assert chiavi and all(re.fullmatch(r"Broker [A-Z]+", k) for k in chiavi), chiavi
    assert list(anon["ribilanciamento"]["drift"]) == list(pieno["ribilanciamento"]["drift"])
    assert list(anon["ribilanciamento"]["risultante"]) == list(pieno["ribilanciamento"]["risultante"])
    # il segnaposto degli ordini senza cassa non è un broker: resta com'è e non si conta
    y = copy.deepcopy(pieno)
    y["ribilanciamento"]["ordini"].append({"broker": mod.DA_FINANZIARE, "operazione": "ACQUISTO", "classe": "azionario",
                                           "categoria_fiscale": "", "importo_eur": 500.0, "imposta_eur": None, "nota": "x"})
    veri = {b.strip() for b in [*pieno["fiscalita"]["per_broker"], *pieno["ribilanciamento"]["zainetto"],
                                *(z["broker"] for z in pieno["fiscalita"]["zainetto"]), *(o["broker"] for o in pieno["ribilanciamento"]["ordini"])]}
    assert mod.DA_FINANZIARE not in veri and len(veri) >= 2, veri
    ry = mod.anonimizza(y)
    assert ry["ribilanciamento"]["ordini"][-1]["broker"] == mod.DA_FINANZIARE and ry["anonimo"]["broker"] == len(veri), ry["anonimo"]
    # le costanti che copiano un dato di un altro file sono legate alla fonte
    bootstrap = carica_modulo(asset("it-pianificazione-obiettivi", "motore_bootstrap.py"))
    modello = bootstrap.leggi_pianificatore(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"), avvisa=lambda *a: None)
    assert list(mod.PROFILI_MODELLO) == list(modello["profili"]), (mod.PROFILI_MODELLO, list(modello["profili"]))
    N = carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    assert list(mod.ETICHETTE_SCENARI) == [n for n, _ in N.RENDITE_FP], mod.ETICHETTE_SCENARI
    sorgente_rib = open(asset("it-rebalance", "ribilanciamento-multibroker.py"), encoding="utf-8").read()
    assert sorgente_rib.count(f'"broker": "{mod.DA_FINANZIARE}"') == 2, mod.DA_FINANZIARE


@test("T17 cruscotto: righe dello stdout sul confronto, bundle passato con --from, stdout anonimo senza euro né nomi")
def t_t17_stdout():
    G = asset("it-revisione", "genera-cruscotto.py")
    js = _json_esempio()
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)                          # la precedente è del 20/11/2025, plugin 0.11.0
        rev = os.path.join(tmp, "revisioni")
        os.makedirs(rev)
        shutil.copy(prima, os.path.join(rev, "cruscotto-2025-11-20.json"))
        args = [a for f in ora for a in ("--from", f)]
        rc, so, se = run_script_split(G, *args, "--solo-dati", "--archivia", rev, "--data", "2026-11-14", cwd=tmp)
        assert rc == 0 and os.path.isfile(os.path.join(rev, "cruscotto-2026-11-14.json")), se[-300:]
        # la pagina disegnata il giorno dopo con gli stessi JSON: la precedente è la foto di questa stessa revisione
        rc, so, se = run_script_split(G, *args, "--precedente", rev, "-o", "c.html", "--data", "2026-11-15", cwd=tmp)
        assert rc == 0 and "Confronto con la revisione del 14/11/2026" in so, (so, se[-300:])
        assert "identiche a quelle della revisione del 14/11/2026" in so and "--data" in so and "cruscotto-AAAA-MM-GG.json" in so, so
        assert "versione 0.11.0" not in so, so
        # con --data del giorno della revisione: il confronto è con il 2025 e nessun avviso sulle grandezze identiche;
        # le versioni diverse del plugin si dicono anche sullo stdout
        rc, so, se = run_script_split(G, *args, "--precedente", rev, "-o", "c.html", "--data", "2026-11-14", cwd=tmp)
        assert rc == 0 and "Confronto con la revisione del 20/11/2025" in so and "identiche" not in so, so
        plugin = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))["version"]
        assert f"versione 0.11.0 del plugin, ora {plugin}" in so and "CHANGELOG" in so, so
        # un confronto vuoto non è «tutto identico»
        mod = carica_modulo(G)
        assert mod.confronto_tutto_uguale({"voci": [], "obiettivi": []}) is False
        uguale = {"voci": [{"delta": 0}], "obiettivi": [{"stato": "presente", "probabilita": {"delta": 0}, "gia": None, "versamento": {"delta": 0}}]}
        assert mod.confronto_tutto_uguale(uguale) is True
        for diverso in ({"voci": [{"delta": 0.01}], "obiettivi": []},
                        {"voci": [{"delta": 0}], "obiettivi": [{"stato": "nuovo", "probabilita": None, "gia": None, "versamento": None}]},
                        {"voci": [{"delta": 0}], "obiettivi": [{"stato": "presente", "probabilita": {"delta": -0.1}, "gia": None, "versamento": None}]}):
            assert mod.confronto_tutto_uguale(diverso) is False, diverso
        # la versione anonimizzata: stesso avviso senza nomi di file; lo stdout non ha euro, nomi di obiettivi, broker o file
        rc, so, se = run_script_split(G, *args, "--precedente", rev, "--anonimo", "-o", "a.html", "--data", "2026-11-15", cwd=tmp)
        assert rc == 0 and "identiche a quelle della revisione del 14/11/2026" in so and "--data" in so, (so, se[-300:])
        rc, so_anon, se = run_script_split(G, *args, "--precedente", rev, "--anonimo", "-o", "a.html", "--data", "2026-11-14", cwd=tmp)
        assert rc == 0 and "versione 0.11.0 del plugin" in so_anon, (so_anon, se[-300:])
        pieno = json.load(open(os.path.join(rev, "cruscotto-2026-11-14.json"), encoding="utf-8"))
        vietati = ["€", ".json", "cruscotto-2025", *(o["nome"] for o in pieno["obiettivi"]["obiettivi"]), *pieno["fiscalita"]["per_broker"],
                   *(os.path.basename(f) for f in ora)]
        for testo in (so, so_anon):
            assert not [v for v in vietati if v in testo], ([v for v in vietati if v in testo], testo)
        # un bundle o una foto passati per sbaglio con --from si riconoscono e si saltano, come l'output di importa-previdenza
        foto = os.path.join(rev, "cruscotto-2026-11-14.json")
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--from", foto, "-o", "c.html", cwd=tmp)
        assert rc == 0 and "ℹ cruscotto-2026-11-14.json è un bundle del cruscotto: ignorato" in so and "--precedente" in so, (so, se[-300:])
        rc, so, se = run_script_split(G, "--from", js["alloc.json"], "--from", foto, "--anonimo", "-o", "a.html", cwd=tmp)
        assert rc == 0 and "bundle del cruscotto: ignorato" in so and "cruscotto-2026" not in so, (so, se[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# Il rendering si verifica in Chromium con Playwright per Python. Senza Playwright i test sono saltati,
# salvo RICHIEDI_BROWSER=1 (la CI). PLAYWRIGHT_CHROMIUM_EXECUTABLE indica un Chromium già installato
# fuori dalla cache di Playwright.

def browser():
    """Il modulo sync di Playwright e una funzione che lancia Chromium; Salta se Playwright manca."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        if os.environ.get("RICHIEDI_BROWSER"):
            raise AssertionError("RICHIEDI_BROWSER è impostato ma Playwright non è installato")
        raise Salta("Playwright non installato")
    def lancia(p):
        eseguibile = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        return p.chromium.launch(executable_path=eseguibile) if eseguibile else p.chromium.launch()
    return sync_playwright, lancia


def formato_it_percento(x):
    """Una frazione come la mostra il cruscotto: un decimale, virgola, «%» attaccato (0,4901 → «49,0%»)."""
    return f"{x * 100:.1f}".replace(".", ",") + "%"


def _apri_cruscotto(pagina, html, schema="light", larghezza=1200):
    """Scrive l'HTML in un file e lo apre in una pagina nuova; ritorna (page, errori, eccezioni, richieste)."""
    cartella = tempfile.mkdtemp(prefix="cruscotto-browser-")
    path = os.path.join(cartella, "c.html")
    open(path, "w", encoding="utf-8").write(html)
    contesto = pagina.new_context(color_scheme=schema, viewport={"width": larghezza, "height": 900})
    page = contesto.new_page()
    page.set_default_timeout(5000)
    errori, eccezioni, richieste = [], [], []
    page.on("console", lambda m: errori.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: eccezioni.append(str(e)))
    page.on("request", lambda r: richieste.append(r.url))
    page.goto("file://" + path)
    page.wait_for_load_state("load")
    return page, errori, eccezioni, richieste


SEZIONI_CRUSCOTTO = ("allocazione", "look_through", "obiettivi", "glide_path", "pensione", "capitale_umano", "fiscalita",
                     "ribilanciamento")


def _tutti_i_json():
    js = _json_esempio()
    return [js[n] for n in ("alloc.json", "glide.json", "mco.json", "inps.json", "mc.json", "netto.json", "cu.json",
                            "broker.json", "piano.json", "lt.json", "ponte.json", "ris.json")]


@test("T17 cruscotto nel browser: si apre senza errori, ogni sezione col suo SVG, nessuna richiesta di rete")
def t_t17_browser_rendering():
    sync_playwright, lancia = browser()
    rc, so, se, b, html = _cruscotto(*_tutti_i_json())
    assert rc == 0, se[-300:]
    rc, _, se, _, solo_alloc = _cruscotto(_json_esempio()["alloc.json"])
    assert rc == 0, se[-300:]
    with sync_playwright() as p:
        br = lancia(p)
        try:
            page, errori, eccezioni, richieste = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            assert all(r.startswith(("file://", "data:")) for r in richieste), richieste
            for k in SEZIONI_CRUSCOTTO:
                assert page.locator(f"#sez-{k} svg").count() >= 1, k
            assert page.locator("#sez-indicatori").count() == 1
            page, errori, eccezioni, _ = _apri_cruscotto(br, solo_alloc)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            assert page.locator("section[id^=sez-]").count() == 2, page.locator("section[id^=sez-]").count()
        finally:
            br.close()


FUORI_DAL_GRAFICO = """() => {
  var fuori = [];
  document.querySelectorAll("svg").forEach(function (svg) {
    var r = svg.getBoundingClientRect();
    svg.querySelectorAll("text").forEach(function (t) {
      var q = t.getBoundingClientRect();
      if (q.width && (q.left < r.left - 0.5 || q.right > r.right + 0.5 || q.top < r.top - 0.5 || q.bottom > r.bottom + 0.5))
        fuori.push(t.textContent);
    });
  });
  return fuori;
}"""

# Pezzi comuni ai test del cruscotto nel browser: il blocco dati della pagina, le parole che non devono mai comparire,
# il testo completo (compreso quello dei <details> chiusi, che inner_text non vede, e dei <title> dei grafici).
BLOCCO_DATI = re.compile(r'(<script id="dati" type="application/json">)(.*?)(</script>)', re.S)
BRUTTI = ("NaN", "undefined", "null", "Infinity")
TESTO_COMPLETO = """() => { const c = document.body.cloneNode(true);
    c.querySelectorAll("script, style").forEach(e => e.remove()); return c.textContent; }"""
ID_SEZIONI = "Array.from(document.querySelectorAll('section[id^=sez-]')).map(s => s.id)"
# Tabelle senza righe nel corpo e grafici senza alcun segno (barra, linea, cerchio, tracciato) dentro il confronto.
VUOTI_NEL_CONFRONTO = """() => ({
    tabelle: Array.from(document.querySelectorAll("#sez-confronto table")).filter(t => !t.querySelector("tbody tr")).length,
    grafici: Array.from(document.querySelectorAll("#sez-confronto svg")).filter(s => !s.querySelector("rect, line, circle, path, polygon")).length })"""


def _con_dati(pagina_html, modifica):
    """La stessa pagina con il bundle del blocco dati modificato da `modifica(bundle)`."""
    bundle = json.loads(BLOCCO_DATI.search(pagina_html).group(2))
    modifica(bundle)
    dati = json.dumps(bundle, ensure_ascii=False).replace("<", "\\u003c")
    return BLOCCO_DATI.sub(lambda m: m.group(1) + dati + m.group(3), pagina_html, count=1)


def _nullo(percorso):
    """La modifica del bundle che porta a null il campo lungo il percorso (chiavi e indici)."""
    def modifica(bundle):
        nodo = bundle
        for chiave in percorso[:-1]:
            nodo = nodo[chiave]
        nodo[percorso[-1]] = None
    return modifica


def _senza_brutti(testo, dove):
    for brutto in BRUTTI:
        assert brutto not in testo, (dove, brutto, testo[max(0, testo.index(brutto) - 60):testo.index(brutto) + 40])


@test("T17 cruscotto nel browser: numeri in italiano, nomi intatti, null senza NaN, tema scuro, 375px")
def t_t17_browser_contenuti():
    sync_playwright, lancia = browser()
    def pericoloso(d):
        d["obiettivi"][0]["nome"] = NOME_PERICOLOSO
    def senza_sorpasso(d):
        d["eta_sorpasso"], d["stato_sorpasso"] = None, "non_prima_della_fine"
    def senza_ordini(d):
        d["ordini"] = []
    sorgenti = [f for f in _tutti_i_json() if not f.endswith(("mco.json", "cu.json", "piano.json"))]
    sorgenti += [_json_variante("mco.json", pericoloso), _json_variante("cu.json", senza_sorpasso),
                 _json_variante("piano.json", senza_ordini)]
    rc, so, se, b, html = _cruscotto(*sorgenti)
    assert rc == 0, se[-300:]
    rc, _, se, b_tutti, html_tutti = _cruscotto(*_tutti_i_json())
    assert rc == 0, se[-300:]
    ind = {i["id"]: i for i in b_tutti["indicatori"]}
    with sync_playwright() as p:
        br = lancia(p)
        try:
            page, errori, eccezioni, _ = _apri_cruscotto(br, html_tutti)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            # le etichette lunghe delle barre non escono dal proprio grafico, a scrivania come a 375 px
            for larg in (1200, 375):
                pg, err_larg, ecc_larg, _ = _apri_cruscotto(br, html_tutti, larghezza=larg)
                assert err_larg == [] and ecc_larg == [], (larg, err_larg, ecc_larg)
                fuori = pg.evaluate(FUORI_DAL_GRAFICO)
                assert fuori == [], (larg, fuori)
            # con un font più largo di quello di chi sviluppa (il sans-serif di un altro sistema, o un monospazio) le
            # etichette restano nel grafico: la colonna si dimensiona sul testo misurato, non su una stima per carattere
            pila = 'system-ui, -apple-system, "Segoe UI", sans-serif'
            assert html_tutti.count(pila) == 2, "la pila dei font del template è cambiata: aggiorna il test"
            for font in ('"DejaVu Sans", sans-serif', "monospace"):
                for larg in (1200, 375):
                    pg, err_f, ecc_f, _ = _apri_cruscotto(br, html_tutti.replace(pila, font), larghezza=larg)
                    fuori = pg.evaluate(FUORI_DAL_GRAFICO)
                    assert fuori == [] and err_f == [] and ecc_f == [], (font, larg, fuori, err_f, ecc_f)
                    assert pg.evaluate("document.documentElement.scrollWidth") <= larg, (font, larg)
            assert page.inner_text('[data-valore="prob-0"]') == formato_it_percento(b_tutti["obiettivi"]["obiettivi"][0]["probabilita_successo"])
            assert page.inner_text('[data-valore="sostituzione_netta"]') == formato_it_percento(ind["sostituzione_netta"]["valore"])
            assert page.inner_text('[data-valore="capitale_allocato"]') == "€130.000", page.inner_text('[data-valore="capitale_allocato"]')
            assert page.inner_text('[data-valore="valore_portafoglio"]') == "€8.900"
            page, errori, eccezioni, _ = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            corpo = page.inner_text("body")
            for brutto in ("NaN", "undefined", "null", "Infinity"):
                assert brutto not in corpo, brutto
            # Review Focus 5: il nome pericoloso si legge identico, nessun markup interpretato
            assert NOME_PERICOLOSO in corpo and page.locator("img").count() == 0
            # Review Focus 2 e 4: nessun sorpasso, nessun ordine, detti a parole
            assert "nessun sorpasso" in page.inner_text("#sez-capitale_umano").lower()
            assert "nessun ordine" in page.inner_text("#sez-ribilanciamento").lower()
            sfondo = lambda pg: pg.evaluate("getComputedStyle(document.body).backgroundColor")
            chiaro = sfondo(page)
            scura, errori, eccezioni, _ = _apri_cruscotto(br, html, schema="dark")
            assert sfondo(scura) != chiaro and errori == [] and eccezioni == [], (chiaro, sfondo(scura))
            stretta, errori, eccezioni, _ = _apri_cruscotto(br, html_tutti, larghezza=375)
            larghezza = stretta.evaluate("document.documentElement.scrollWidth")
            assert larghezza <= 375 and errori == [] and eccezioni == [], larghezza
        finally:
            br.close()
    src = open(asset("it-revisione", "cruscotto.html"), encoding="utf-8").read()
    for vietato in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert vietato not in src, vietato


@test("T17 cruscotto nel browser: sezione del confronto con le variazioni all'italiana, assente senza revisione precedente")
def t_t17_browser_confronto():
    sync_playwright, lancia = browser()
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, b, html = _cruscotto(*ora, extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        rc, _, se, _, html_senza = _cruscotto(*ora)
        rc, _, se, _, html_anonima = _cruscotto(*ora, extra=("--precedente", prima, "--anonimo"))
        assert rc == 0, se[-300:]
        with sync_playwright() as p:
            br = lancia(p)
            try:
                page, errori, eccezioni, _ = _apri_cruscotto(br, html)
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                assert page.evaluate(FUORI_DAL_GRAFICO) == [], page.evaluate(FUORI_DAL_GRAFICO)       # a scrivania, come a 375 px
                assert page.locator("section[id^=sez-]").nth(1).get_attribute("id") == "sez-confronto"
                testo = page.inner_text("#sez-confronto")
                assert "Rispetto alla revisione del 20/11/2025" in testo and "+€10.000 (+7,7%)" in testo and "-10,0 punti" in testo, testo[:1500]
                assert "versione 0.11.0" in testo and "CHANGELOG" in testo and "importi nominali" in testo.lower(), testo[:800]
                assert "Obiettivo rinominato" in testo and "nuovo" in testo and "non più presente" in testo, testo[-800:]
                assert page.locator("#sez-confronto svg").count() >= 1 and page.locator("#sez-confronto table").count() >= 1
                assert "+€10.000" in page.inner_text("#sez-indicatori")
                for brutto in ("NaN", "undefined", "null", "Infinity"):
                    assert brutto not in testo, brutto
                stretta, errori, eccezioni, _ = _apri_cruscotto(br, html, larghezza=375)
                assert stretta.evaluate("document.documentElement.scrollWidth") <= 375 and errori == [] and eccezioni == []
                assert stretta.evaluate(FUORI_DAL_GRAFICO) == []
                # su telefono prima, ora e variazione di ogni riga si leggono senza scorrere, nemmeno dentro le tabelle
                scorrono = stretta.evaluate("""() => Array.from(document.querySelectorAll("#sez-confronto, #sez-confronto *"))
                    .filter(e => e instanceof HTMLElement && e.scrollWidth > e.clientWidth + 1).map(e => e.tagName + "." + e.className)""")
                assert scorrono == [], scorrono
                fuori = stretta.evaluate("""() => Array.from(document.querySelectorAll("#sez-confronto td, #sez-confronto li, #sez-confronto p"))
                    .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > 375 || r.left < 0); })
                    .map(e => e.textContent)""")
                assert fuori == [], fuori
                visibile = stretta.inner_text("#sez-confronto")
                for atteso in ("+€10.000 (+7,7%)", "-10,0 punti", "€140.000", "Obiettivo rinominato"):
                    assert atteso in visibile, atteso
                page, errori, eccezioni, _ = _apri_cruscotto(br, html_senza)
                assert page.locator("#sez-confronto").count() == 0 and errori == [] and eccezioni == []
                # valori nulli del confronto, uno alla volta, sulla pagina normale e su quella anonima: nessun errore, nessuna
                # parola da programmatore, nessuna tabella senza righe né grafico senza segni; una grandezza che manca si
                # legge «n/d», come ogni numero che manca nella pagina
                RIGHE = "() => Array.from(document.querySelectorAll('#sez-confronto tbody tr')).map(r => Array.from(r.children).map(c => c.textContent))"
                TITOLI = "() => Array.from(document.querySelectorAll('#sez-confronto svg title')).map(t => t.textContent)"
                TESTO_CONFRONTO = "() => document.getElementById('sez-confronto').textContent"
                ND = ["n/d", "n/d", "n/d"]
                def presenti(bundle):
                    return [o for o in bundle["confronto"]["obiettivi"] if o["stato"] == "presente"]
                def senza_probabilita(bundle):
                    o = presenti(bundle)[0]
                    assert o["probabilita"] and o["gia"] and o["versamento"], o
                    o["probabilita"] = None
                def senza_gia_e_versamento(bundle):
                    o = presenti(bundle)[0]
                    assert o["probabilita"] and o["gia"] and o["versamento"], o
                    o["gia"] = o["versamento"] = None
                def prima_a_zero(bundle):
                    v = next(v for v in bundle["confronto"]["voci"] if v["id"] == "capitale_allocato")
                    assert v["formato"] == "euro" and v["prima"] > 0 and v["delta_rel"] is not None, v
                    v.update(prima=0, delta=v["ora"], delta_rel=None)
                def senza_voci(bundle):
                    bundle["confronto"]["voci"] = []
                def senza_obiettivi(bundle):
                    bundle["confronto"]["obiettivi"] = []
                def senza_niente(bundle):
                    senza_voci(bundle)
                    senza_obiettivi(bundle)
                def tutto_nullo(bundle):
                    for o in presenti(bundle):
                        o["probabilita"] = o["gia"] = o["versamento"] = None
                for pagina, sorgente in (("normale", html), ("anonima", html_anonima)):
                    base = json.loads(BLOCCO_DATI.search(sorgente).group(2))
                    nome = presenti(base)[0]["nome"]
                    altri = [o["nome"] for o in presenti(base)[1:]]
                    assert altri, "serve un secondo obiettivo presente, con le barre al loro posto"
                    # la pagina di partenza non ha «n/d» e ha le barre del primo obiettivo: senza questo le prove sotto sarebbero vuote
                    pg, errori, eccezioni, _ = _apri_cruscotto(br, sorgente)
                    assert "n/d" not in pg.evaluate(TESTO_CONFRONTO) and any(t.startswith(nome + " · ") for t in pg.evaluate(TITOLI))
                    for etichetta, modifica in (("senza probabilità", senza_probabilita), ("senza già e versamento", senza_gia_e_versamento),
                                                ("prima a zero", prima_a_zero), ("senza voci", senza_voci),
                                                ("senza obiettivi", senza_obiettivi), ("senza voci né obiettivi", senza_niente),
                                                ("tutto nullo", tutto_nullo)):
                        dove = (pagina, etichetta)
                        pg, errori, eccezioni, _ = _apri_cruscotto(br, _con_dati(sorgente, modifica))
                        assert errori == [] and eccezioni == [], (dove, errori, eccezioni)
                        assert pg.locator("#sez-confronto").count() == 1, dove
                        testo = pg.evaluate(TESTO_CONFRONTO)
                        _senza_brutti(testo, dove)
                        assert pg.evaluate(VUOTI_NEL_CONFRONTO) == {"tabelle": 0, "grafici": 0}, (dove, pg.evaluate(VUOTI_NEL_CONFRONTO))
                        righe, titoli = pg.evaluate(RIGHE), pg.evaluate(TITOLI)
                        propri = [r for r in righe if r[0] == nome]
                        if etichetta == "senza probabilità":
                            assert [nome, "Probabilità", *ND] in righe, (dove, propri)
                            assert [r[1] for r in propri if "n/d" not in r] == ["Già accumulato", "Versamento mensile con confidenza"], (dove, propri)
                            assert not [t for t in titoli if t.startswith(nome + " · ")], (dove, titoli)     # nessuna barra senza probabilità
                            assert any(t.startswith(altri[0] + " · ") for t in titoli), (dove, titoli)
                        elif etichetta == "senza già e versamento":
                            assert [nome, "Già accumulato", *ND] in righe and [nome, "Versamento mensile con confidenza", *ND] in righe, (dove, propri)
                            assert [r[1] for r in propri if "n/d" not in r] == ["Probabilità"], (dove, propri)
                            assert any(t.startswith(nome + " · prima") for t in titoli), (dove, titoli)
                        elif etichetta == "prima a zero":
                            cella = next(r for r in pg.evaluate(RIGHE) if r[0] == "Capitale allocato")
                            assert cella[1] in ("€0", "0,00") and cella[3].startswith("+") and "(" not in cella[3] and "n/d" not in cella, (dove, cella)
                        elif etichetta == "senza voci":
                            assert pg.locator("#sez-confronto table").count() == 1 and pg.locator("#sez-confronto h3").all_inner_texts() == ["Obiettivi"], dove
                        elif etichetta == "senza obiettivi":
                            assert "Obiettivi" not in pg.locator("#sez-confronto h3").all_inner_texts() and pg.locator("#sez-confronto table").count() >= 1, dove
                            assert pg.locator("#sez-confronto svg").count() == 0, dove
                        elif etichetta == "senza voci né obiettivi":
                            assert pg.locator("#sez-confronto table, #sez-confronto svg, #sez-confronto h3").count() == 0, dove
                            # una riga dice perché la sezione è vuota: non sembra un guasto
                            assert "Le due revisioni non hanno grandezze in comune: non c'è niente da confrontare." in testo, (dove, testo)
                        elif etichetta == "tutto nullo":
                            assert len([r for r in righe if r[2:] == ND]) == 3 * len(presenti(base)), (dove, righe)
                            assert not [t for t in titoli if " · prima" in t], (dove, titoli)
            finally:
                br.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto nel browser: versione anonimizzata senza euro né nomi, con la testata che dice cosa resta")
def t_t17_browser_anonimo():
    sync_playwright, lancia = browser()
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, pieno, html_pieno = _cruscotto(*ora, extra=("--precedente", prima))
        rc, so, se, anon, html = _cruscotto(*ora, extra=("--precedente", prima, "--anonimo"))
        assert rc == 0, se[-300:]
        with sync_playwright() as p:
            br = lancia(p)
            try:
                page, errori, eccezioni, _ = _apri_cruscotto(br, html)
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                corpo = page.inner_text("body")
                completo = page.evaluate(TESTO_COMPLETO)
                assert "€" not in completo, completo[completo.index("€") - 60:completo.index("€") + 20]
                _senza_brutti(completo, "pagina anonima")
                for nome in [o["nome"] for o in pieno["obiettivi"]["obiettivi"]] + list(pieno["fiscalita"]["per_broker"]) + [f["file"] for f in pieno["fonti"]]:
                    assert nome not in completo, nome
                # nessun importo vero dell'utente (scritto all'italiana) nemmeno nelle tabelle chiuse: ogni importo del bundle
                # completo da 1.000 in su, senza fidarsi di come lo script classifica i campi
                veri = _importi_veri(mod, pieno)
                assert len(veri) > 20, sorted(veri)
                italiano = lambda v: f"{v:,}".replace(",", ".")                                 # noqa: E731
                trovati = [v for v in sorted(veri) if italiano(v) in completo]
                assert not trovati, trovati
                completo_pieno = _apri_cruscotto(br, html_pieno)[0].evaluate(TESTO_COMPLETO)       # il controllo può fallire: lì ci sono
                visti = [v for v in sorted(veri) if italiano(v) in completo_pieno]
                assert len(visti) >= 10, visti
                # le stesse sezioni, nello stesso ordine, della pagina completa: nessuna sparisce in silenzio
                pagina_piena = _apri_cruscotto(br, html_pieno)[0]
                sezioni = page.evaluate(ID_SEZIONI)
                assert sezioni == pagina_piena.evaluate(ID_SEZIONI) and len(sezioni) >= 9, sezioni
                assert page.locator("section .avviso", has_text="Sezione non disegnata").count() == 0
                # un campo a null, uno alla volta: nessun errore, nessun «null», nessuna sezione persa né saltata
                CAMPI_NULLI = [("indicatori", 0, "fonte"), ("obiettivi", "modello"), ("obiettivi", "obiettivi", 0, "profilo"),
                               ("obiettivi", "obiettivi", 0, "priorita"), ("pensione", "riscatto", "modalita"),
                               ("capitale_umano", "settore", "settore"), ("look_through", "n_posizioni"), ("glide_path", "anni", 1),
                               ("fiscalita", "zainetto", 0, "broker"), ("fiscalita", "zainetto", 0, "anno"),
                               ("confronto", "plugin_precedente"), ("look_through", "settori", 0, "nome"),
                               ("pensione", "netto", "scenari", 1, "nome"), ("capitale_umano", "voci", 1, "nome")]
                for percorso in CAMPI_NULLI:
                    variante, err_v, ecc_v, _ = _apri_cruscotto(br, _con_dati(html, _nullo(percorso)))
                    testo = variante.evaluate(TESTO_COMPLETO)
                    assert err_v == [] and ecc_v == [], (percorso, err_v, ecc_v)
                    _senza_brutti(testo, percorso)
                    assert variante.evaluate(ID_SEZIONI) == sezioni, (percorso, variante.evaluate(ID_SEZIONI))
                    assert variante.locator("section .avviso", has_text="Sezione non disegnata").count() == 0, percorso
                # la rete di sicurezza scatta davvero: un contenitore a null fa fallire il disegno di una sezione, che resta con
                # il suo id e una riga che lo dice; le altre sezioni, la console e il testo non ne risentono
                rotta, err_r, ecc_r, _ = _apri_cruscotto(br, _con_dati(html, _nullo(("capitale_umano", "proiezione"))))
                avviso = rotta.locator("#sez-capitale_umano .avviso")
                assert avviso.count() == 1 and avviso.inner_text() == "Sezione non disegnata in questa versione: Capitale umano", avviso.all_inner_texts()
                assert rotta.locator("section .avviso", has_text="Sezione non disegnata").count() == 1
                assert rotta.evaluate(ID_SEZIONI) == sezioni, rotta.evaluate(ID_SEZIONI)
                assert err_r == [] and ecc_r == [], (err_r, ecc_r)
                _senza_brutti(rotta.evaluate(TESTO_COMPLETO), "sezione non disegnata")
                # «invariato» si decide sul valore mostrato: 0,4 su un indice è una variazione, non zero
                def con_variazione(pagina_html, delta):
                    def modifica(bundle):
                        voce = next(v for v in bundle["confronto"]["voci"] if v["formato"] == "euro" and v["id"] == "capitale_allocato")
                        voce.update(prima=2.0, ora=2.0 + delta, delta=delta, delta_rel=delta / 2.0)
                    return _con_dati(pagina_html, modifica)
                def riga_capitale(pagina):
                    return next(r for r in pagina.evaluate("""() => Array.from(document.querySelectorAll("#sez-confronto tr"))
                        .map(r => r.textContent)""") if r.startswith("Capitale allocato"))
                piccola = riga_capitale(_apri_cruscotto(br, con_variazione(html, 0.4))[0])
                assert "invariato" not in piccola and "+0,40" in piccola, piccola
                assert "invariato" in riga_capitale(_apri_cruscotto(br, con_variazione(html, 0.0))[0])
                assert "invariato" in riga_capitale(_apri_cruscotto(br, con_variazione(html, 0.004))[0])     # a due decimali è 0,00
                assert "invariato" in riga_capitale(_apri_cruscotto(br, con_variazione(html_pieno, 0.3))[0])
                assert "invariato" not in riga_capitale(_apri_cruscotto(br, con_variazione(html_pieno, 20.0))[0])
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                assert "€" not in corpo, corpo[corpo.index("€") - 60:corpo.index("€") + 20]
                nota = page.inner_text("#nota-anonima")
                assert "Versione anonimizzata" in nota and "base 100 = capitale allocato" in nota, nota
                assert "età" in nota and "settore del lavoro" in nota and "ordine di grandezza del reddito" in nota, nota
                # la testata dice anche che cosa non c'è più della pensione e che i nomi delle classi restano come scritti
                assert "importi lordi" in nota and "tassi di sostituzione lordi della pensione" in nota, nota
                assert "nomi delle classi come li hai scritti" in nota, nota
                assert page.inner_text('[data-valore="capitale_allocato"]') == "100,0"
                assert "Obiettivo 1" in corpo and "Broker A" in corpo and "(indice)" in corpo
                for nome in [o["nome"] for o in pieno["obiettivi"]["obiettivi"]] + list(pieno["fiscalita"]["per_broker"]) + [f["file"] for f in pieno["fonti"]]:
                    assert nome not in corpo, nome
                pensione = page.inner_text("#sez-pensione")
                assert "Pensione INPS lorda" not in pensione and "Onere agevolato" not in pensione and "n/d" not in pensione, pensione[-900:]
                assert "Pensione netta" in pensione
                # nessuna grandezza lorda della pensione, nemmeno nelle tabelle chiuse e nei <title>: né la riga del tasso lordo,
                # né la fascia, né target e probabilità, né la colonna degli scenari, né il costo permanente del ponte; il tasso
                # di sostituzione netto c'è, e nessun «n/d» né contenitore vuoto al posto di ciò che manca
                tutta = page.evaluate("() => document.getElementById('sez-pensione').textContent")
                assert "lord" not in tutta.lower(), tutta[max(0, tutta.lower().find("lord") - 80):tutta.lower().find("lord") + 40]
                assert "Tasso di sostituzione netto" in pensione and "n/d" not in tutta and "Costo permanente" not in tutta, pensione[:900]
                assert "target" not in tutta.lower() and "Sostituzione netta" in tutta, tutta[:900]
                vuoti = page.evaluate("""() => ({ tabelle: Array.from(document.querySelectorAll("#sez-pensione table")).filter(t => !t.querySelector("tbody tr")).length,
                    grafici: Array.from(document.querySelectorAll("#sez-pensione svg")).filter(s => !s.querySelector("rect, line, circle, path, polygon")).length,
                    righe: Array.from(document.querySelectorAll("#sez-pensione .riga, #sez-pensione p, #sez-pensione td")).filter(e => !e.textContent.trim()).length })""")
                assert vuoti == {"tabelle": 0, "grafici": 0, "righe": 0}, vuoti
                colonne = page.evaluate("() => Array.from(document.querySelectorAll('#sez-pensione th')).map(t => t.textContent)")
                assert colonne == ["Scenario", "Pensione netta", "Sostituzione netta"], colonne
                assert "lord" not in page.evaluate("() => document.getElementById('sez-confronto').textContent").lower()
                # la pagina completa li ha ancora (la prova sopra può fallire)
                piena = _apri_cruscotto(br, html_pieno)[0]
                assert "Tasso di sostituzione lordo" in piena.inner_text("#sez-pensione") and "Costo permanente" in piena.inner_text("#sez-pensione")
                assert "Sostituzione lorda" in piena.evaluate("() => document.getElementById('sez-pensione').textContent")
                # gli avvisi della fiscalità sono tutti tolti, non solo quelli sulle singole posizioni: la riga lo dice così
                omessi = _apri_cruscotto(br, _con_dati(html, lambda b: b["fiscalita"].update(avvisi_omessi=3)))[0]
                assert "3 avvisi della fiscalità non riportati in questa versione" in omessi.inner_text("#sez-fiscalita"), omessi.inner_text("#sez-fiscalita")[-400:]
                normale = _apri_cruscotto(br, _con_dati(html_pieno, lambda b: b["fiscalita"].update(avvisi_omessi=1)))[0]
                assert "1 avviso sulle singole posizioni non riportati qui" in normale.inner_text("#sez-fiscalita")
                _senza_brutti(corpo, "testo visibile")
                # nessun «€» nemmeno negli attributi e nei <title> dei grafici, che inner_text non vede
                nascosti = page.evaluate("""() => Array.from(document.querySelectorAll("*")).filter(e => e.tagName !== "SCRIPT" && e.tagName !== "STYLE" &&
                    (Array.from(e.attributes).some(a => a.value.includes("€")) || (e.tagName.toLowerCase() === "title" && e.textContent.includes("€")))).map(e => e.tagName)""")
                assert nascosti == [], nascosti
                stretta, errori, eccezioni, _ = _apri_cruscotto(br, html, larghezza=375)
                assert stretta.evaluate("document.documentElement.scrollWidth") <= 375 and errori == [] and eccezioni == []
                assert "€" not in stretta.inner_text("body")
                # senza alcun importo la base è null: la testata non parla dell'indice
                senza_base = html.replace('"anonimo": {"base": "capitale allocato"', '"anonimo": {"base": null')
                assert senza_base != html
                page, errori, eccezioni, _ = _apri_cruscotto(br, senza_base)
                nota = page.inner_text("#nota-anonima")
                assert "Versione anonimizzata" in nota and "indice" not in nota and "base 100" not in nota, nota
                assert "Restano età, anni, percentuali e settore del lavoro" in nota and errori == [] and eccezioni == []
                # la pagina normale non ha la testata anonima
                page, errori, eccezioni, _ = _apri_cruscotto(br, _cruscotto(*ora, extra=("--precedente", prima))[4])
                assert page.locator("#nota-anonima").count() == 0 and "(indice)" not in page.inner_text("body")
            finally:
                br.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


RIGHE_CONFRONTO = """() => Array.from(document.querySelectorAll("#sez-confronto tbody tr"))
    .map(tr => Array.from(tr.querySelectorAll("td")).map(td => td.textContent))"""
LARGHEZZE_BARRE = """(etichetta) => Array.from(document.querySelectorAll('svg[aria-label="' + etichetta + '"] rect'))
    .map(r => r.getBBox().width)"""
ALTEZZE_COLONNE = """(etichetta) => Array.from(document.querySelectorAll('svg[aria-label="' + etichetta + '"] rect'))
    .map(r => r.getBBox().height)"""


@test("T17 cruscotto nel browser: «invariato» solo tra valori mostrati uguali, versamento con confidenza, barre degli importi in scala, n/d per un NaN")
def t_t17_browser_variazioni_barre():
    sync_playwright, lancia = browser()
    js = _json_esempio()
    tmp = tempfile.mkdtemp()
    try:
        prima, ora = _revisioni_di_prova(tmp)
        rc, so, se, b, html = _cruscotto(*ora, extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        rc, so, se, _, html_anon = _cruscotto(*ora, extra=("--precedente", prima, "--anonimo"))
        assert rc == 0, se[-300:]
        # due valori che si mostrano diversi con una variazione che arrotondata è zero, e due che si mostrano uguali
        def vicini(d):
            v = {x["id"]: x for x in d["confronto"]["voci"]}
            v["capitale_allocato"].update(prima=129999.4, ora=129999.6, delta=0.2, delta_rel=0.2 / 129999.4)
            v["target_azioni"].update(prima=0.67049, ora=0.67051, delta=0.00002)
            v["zainetto"].update(prima=1000.2, ora=1000.4, delta=0.2, delta_rel=0.2 / 1000.2)
            v["quota_azionaria_anno_0"].update(prima=0.4001, ora=0.4004, delta=0.0003)
        def piccoli(d):
            # indici sotto 1: la scala degli importi è il loro massimo, non 1
            for sc in d["pensione"]["netto"]["scenari"]:
                sc["pensione_netta_totale"] *= 0.005
            d["pensione"]["netto"]["netto_ultimo_stipendio"] *= 0.005
            for o in d["glide_path"]["obiettivi"]:
                o["capitale_proiettato"] = [x * 0.001 for x in o["capitale_proiettato"]]
        def scoperto(d):
            d["capitale_necessario"]["95%"] = float("nan")
        ponte = _json_variante("ponte.json", scoperto, prefisso="scoperto-browser-")
        rc, so, se, _, html_nan = _cruscotto(js["alloc.json"], ponte)
        assert rc == 0, se[-300:]
        PENSIONE, GLIDE = "Pensione netta per scenario contro l'ultimo stipendio netto", "Capitale proiettato per anno"
        with sync_playwright() as p:
            br = lancia(p)
            try:
                page, errori, eccezioni, _ = _apri_cruscotto(br, _con_dati(html, vicini))
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                righe = {r[0]: r[1:] for r in page.evaluate(RIGHE_CONFRONTO) if r}
                assert righe["Capitale allocato"] == ["€129.999", "€130.000", "+€1 (0,0%)"], righe["Capitale allocato"]
                assert righe["Quota azionaria del target"] == ["67,0%", "67,1%", "+0,1 punti"], righe["Quota azionaria del target"]
                assert righe["Zainetto fiscale (26% equivalente)"] == ["€1.000", "€1.000", "invariato"], righe["Zainetto fiscale (26% equivalente)"]
                assert righe["Quota azionaria del glide path, oggi"] == ["40,0%", "40,0%", "invariato"]
                assert "prima €129.999 · +€1 (0,0%)" in page.inner_text("#sez-indicatori"), page.inner_text("#sez-indicatori")[:400]
                # nella tabella degli obiettivi il versamento confrontato è quello con confidenza, e lo dice
                quantita = {r[1] for r in page.evaluate(RIGHE_CONFRONTO) if len(r) == 5}
                assert "Versamento mensile con confidenza" in quantita and "Versamento mensile" not in quantita, quantita
                # la pagina anonima: con indici sotto 1 la barra più lunga riempie la traccia come con gli indici veri
                page, errori, eccezioni, _ = _apri_cruscotto(br, html_anon)
                pieni = page.evaluate(LARGHEZZE_BARRE, PENSIONE)
                page, errori, eccezioni, _ = _apri_cruscotto(br, _con_dati(html_anon, piccoli))
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                ridotti = page.evaluate(LARGHEZZE_BARRE, PENSIONE)
                assert len(pieni) == len(ridotti) == 4 and abs(max(ridotti) - max(pieni)) < 0.5, (pieni, ridotti)
                assert max(page.evaluate(ALTEZZE_COLONNE, GLIDE)) >= 0.4 * 180, page.evaluate(ALTEZZE_COLONNE, GLIDE)
                _senza_brutti(page.evaluate(TESTO_COMPLETO), "anonima con indici piccoli")
                # un NaN di ponte-pensione.py arriva come null e si scrive «n/d»
                page, errori, eccezioni, _ = _apri_cruscotto(br, html_nan)
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                assert page.locator("#sez-pensione svg").count() >= 1, "la pagina è rimasta senza dati"
                testo = page.evaluate(TESTO_COMPLETO)
                assert "Necessario per il 95%: n/d" in testo, testo[-1500:]
                _senza_brutti(testo, "ponte con NaN")
            finally:
                br.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: la skill chiede conferma prima di pubblicare, comando e README allineati")
def t_t17_skill():
    skill_md = lambda s: os.path.join(SKILLS, s, "SKILL.md")
    skill = open(skill_md("it-revisione"), encoding="utf-8").read()
    assert "### 6. Cruscotto grafico" in skill, "it-revisione: manca il passo 6 «Cruscotto grafico»"
    passo = skill.split("### 6. Cruscotto grafico")[1].split("\n## ")[0]
    assert "${CLAUDE_SKILL_DIR}/assets/genera-cruscotto.py" in passo, passo[:300]
    assert "chiedi" in passo.lower() and "sì esplicito" in passo and "claude.ai" in passo and "Artifact" in passo, passo[:600]
    anti = skill.split("## Anti-pattern")[1].split("\n## ")[0]
    assert "senza conferma" in anti and "a mano" in anti, anti[-600:]
    assert os.path.isfile(os.path.join(ROOT, "commands", "cruscotto.md"))
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert "/cruscotto" in readme and "genera-cruscotto.py" in readme
    dati = readme.split("### Dove vanno i tuoi dati")[1].split("\n### ")[0]
    assert "Artifact" in dati and "conferma" in dati, dati[-600:]
    for s in ("it-pianificazione-obiettivi", "it-pianificazione", "it-rebalance"):
        assert "/cruscotto" in open(skill_md(s), encoding="utf-8").read(), s
    # revisione finale T17: i file di input degli script stanno nella stessa cartella e non si passano;
    # due file dello stesso tipo sono una scelta dell'utente, non un file da rigenerare
    for nome in ("piano.json", "capitale-umano.json", "ips.json"):
        assert nome in passo, f"il passo 6 deve nominare l'input {nome} da non passare"
    assert "stesso tipo" in passo and "chiedi all'utente" in passo.lower(), passo[:1500]
    comando = open(os.path.join(ROOT, "commands", "cruscotto.md"), encoding="utf-8").read()
    assert "--json" in comando and "input" in comando, comando
    # confronto tra revisioni e versione anonimizzata (spec §7.1, §7.2)
    passo3 = skill.split("### 3. Avanzamento")[1].split("### 4.")[0]
    assert "--solo-dati" in passo3 and "--archivia" in passo3 and "--precedente revisioni/" in passo3, passo3[-900:]
    passo5 = skill.split("### 5. Report")[1].split("### 6.")[0]
    assert "confronto" in passo5 and "patrimonio netto" in passo5.lower(), passo5
    assert "--precedente" in passo and "--anonimo" in passo and "anonimizzata" in passo and "facoltativ" in passo.lower()
    assert "sottrazioni" in anti and "anonimizzata" in anti, anti[-800:]
    contratto = skill.split("### Contratto di input")[1].split("\n## ")[0]
    assert "| Confronto |" in contratto and "confronto.voci" in contratto and "confronto.obiettivi" in contratto
    riga_confronto = next(r for r in contratto.splitlines() if r.startswith("| Confronto |"))
    assert "`versamento` è il versamento mensile con confidenza" in riga_confronto, riga_confronto
    modello = open(asset("it-revisione", "template-revisione.md"), encoding="utf-8").read()
    assert "Rispetto alla revisione del" in modello and "due valori che hai scritto tu" in modello
    assert "revisioni/" in dati and "anonimizzata" in dati and "ordine di grandezza del reddito" in dati, dati[-900:]
    nr = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read().split("## v0.12.0")[0]
    assert "confronto" in nr.lower() and "anonimizzata" in nr and "--solo-dati" in nr
    assert "--anonimo" in comando
    # il confronto si decide prima di archiviare, un errore di --precedente non perde la foto, il limite si dichiara
    assert "prima di archiviare" in passo3 and "rilancia senza `--precedente`" in passo3, passo3[-1500:]
    assert "ordine di grandezza del reddito" in passo and "ordine di grandezza del reddito" in comando
    out = readme.split("### Output")[1].split("\n## ")[0]
    assert "--anonimo" in out and "ordine di grandezza del reddito" in out and "senza nomi" not in out, out[-900:]
    assert "nomi che hai dato a obiettivi e broker" in dati, dati[-1500:]
    # ogni versione ha il suo Artifact: la pagina completa non va mai su quello nato dalla versione anonimizzata
    assert "si ripubblica sullo stesso Artifact" not in skill
    for testo in (passo, comando):
        assert "Ogni versione ha il suo Artifact" in testo and "nato dalla versione anonimizzata" in testo, testo[-1500:]
    assert "chiedi all'utente" in passo.split("Ogni versione ha il suo Artifact")[1][:600]
    assert "nato dalla versione anonimizzata" in anti, anti[-900:]
    # la pagina disegnata in un giorno successivo alla revisione vuole --data con la data della revisione
    for testo in (passo, comando):
        assert "--data AAAA-MM-GG" in testo and "foto di questa stessa revisione" in testo, testo[-1500:]
    assert "grandezze sono identiche" in passo and "--precedente revisioni/cruscotto-AAAA-MM-GG.json" in passo, passo[-2500:]
    assert "hai rilanciato senza" in passo, passo[:2500]
    # i file da non passare con --from: anche il bundle e le foto dell'archivio
    for testo in (passo, comando):
        assert "bundle.json" in testo and "revisioni/" in testo, testo[:1500]
    # versioni diverse del plugin: nel report, e il template lo richiama
    assert "versione del plugin" in passo5 and "riportalo nel report" in passo5, passo5
    assert "versione del plugin" in modello.split("## 2.")[1].split("## 3.")[0], "template-revisione: manca il richiamo alle versioni"
    # che cosa resta e che cosa no nella versione anonimizzata, la base dell'indice, gli importi pubblici
    for testo in (passo, comando, dati):
        assert "nomi delle classi come" in testo, testo[-1500:]
        assert "riga «Versione anonimizzata" in testo, testo[-1500:]
        assert "valore di default" in testo and "dati d'esempio" in testo and "rivela il fattore" in testo, testo[-1500:]
    assert "100 = il capitale allocato" not in passo + comando + dati
    assert "importi e tassi lordi della pensione" in passo and "probabilità del target" in passo and "tipo degli obiettivi" in passo, passo[-2500:]
    assert "punti percentuali" in contratto, contratto[-900:]
    assert "meno di un minuto" not in readme


@test("T16 look-through: il cruscotto riconosce il JSON, il bundle non porta posizioni né ISIN, la sezione in pagina")
def t_lt_cruscotto():
    js = _json_esempio()
    rc, so, se, b, html = _cruscotto(js["alloc.json"], js["lt.json"])
    assert rc == 0, se[-300:]
    lt, r = b["look_through"], json.load(open(js["lt.json"], encoding="utf-8"))
    assert set(lt) == {"copertura", "settori", "paesi", "titoli", "quota_primi_titoli", "n_posizioni", "n_senza_composizione",
                       "quota_senza_composizione", "n_titoli_diretti", "regioni", "valute", "quota_euro"}, set(lt)
    assert lt["settori"][0] == {"nome": "Finanza", "peso": r["settori"][0]["peso"]} and lt["n_senza_composizione"] == 1
    assert lt["paesi"][0]["nome"] == "Stati Uniti" and lt["titoli"][0]["nome"] == "Apple Inc." and lt["n_posizioni"] == 4
    for vietato in ("IE00B4L5Y983", "DE0007164600", "SAP SE", "iShares Core MSCI World", "BTP Futura"):
        assert vietato not in html, vietato
    assert lt["regioni"][0] == {"nome": "Nord America", "peso": r["regioni"][0]["peso"]} and lt["valute"][0]["nome"] == "Dollaro USA"
    assert lt["quota_euro"] == r["quota_euro"] and set(lt["copertura"]) == {"settori", "paesi", "titoli", "regioni", "valute"}
    assert "US0000000011" not in html and "US0000000011" not in json.dumps(b), "l'ISIN di un titolo è finito nella pagina"
    # un JSON della 0.12.0, senza le chiavi nuove: accettato, i due grafici mancano
    def come_prima(d):
        for k in ("regioni", "valute", "quota_euro"):
            d.pop(k)
        d["copertura"] = {k: d["copertura"][k] for k in ("settori", "paesi", "titoli")}
        for t in d["titoli"]:
            t.pop("isin")
    rc, _, se, b_v, html_vecchio = _cruscotto(_json_variante("lt.json", come_prima))
    assert rc == 0 and b_v["look_through"]["regioni"] is None and b_v["look_through"]["valute"] is None, se[-300:]
    assert "lt.json → look_through" in so and "look_through" in so.split("Sezioni:")[1], so
    # oltre otto valute: le altre si sommano in una voce; quota_euro nulla (nessuna posizione con le valute): niente nota
    def dieci_valute(d):
        d["valute"] += [{"voce": c, "nome": c, "peso": p} for c, p in
                        (("CHF", .009), ("AUD", .008), ("CAD", .007), ("SEK", .006), ("NOK", .004), ("DKK", .003))]
        d["quota_euro"] = None
    rc, _, se, b_10, html_10 = _cruscotto(_json_variante("lt.json", dieci_valute))
    assert rc == 0, se[-300:]
    v10 = b_10["look_through"]["valute"]
    assert len(v10) == 9 and v10[-1]["nome"] == "altre 2 valute" and abs(v10[-1]["peso"] - (.004 + .003)) < 1e-12, v10
    assert v10[7]["nome"] == "SEK" and b_10["look_through"]["quota_euro"] is None
    # una sola valuta oltre le prime otto: «altra 1 valuta»
    def nove_valute(d):
        d["valute"] += [{"voce": c, "nome": c, "peso": p} for c, p in
                        (("CHF", .009), ("AUD", .008), ("CAD", .007), ("SEK", .006), ("NOK", .004))]
        d["quota_euro"] = None
    rc, _, se, b_9, _ = _cruscotto(_json_variante("lt.json", nove_valute))
    assert rc == 0 and len(b_9["look_through"]["valute"]) == 9, se[-300:]
    assert b_9["look_through"]["valute"][-1] == {"nome": "altra 1 valuta", "peso": .004}, b_9["look_through"]["valute"]
    # revisione finale I1: una posizione diretta descritta a mano con una riga «titolo» è una posizione dell'utente e non
    # entra nella pagina; M3: N_TITOLI_REPORT taglia la lista e la quota insieme
    tmp = os.path.dirname(js["lt.json"])
    with open(os.path.join(FIXTURES, "composizione-look-through.csv"), encoding="utf-8") as f, \
         open(os.path.join(tmp, "comp-dirette.csv"), "w", encoding="utf-8") as g:
        g.write(f.read() + "IT0005454241;titolo;BTP Futura 2037;100\nDE0007164600;paese;DE;100\nDE0007164600;titolo;SAP SE;100\n")
    rc, out = run_script(asset(*LT), "--composizione", "comp-dirette.csv", "--posizioni", "broker-lt.json", "--json", "lt-dirette.json",
                         "--set", "N_TITOLI_REPORT=2", cwd=tmp)
    assert rc == 0 and "BTP Futura 2037" in out, out[-400:]                       # nel report a terminale sì
    r = json.load(open(os.path.join(tmp, "lt-dirette.json"), encoding="utf-8"))
    diretti = {t["nome"]: t["diretto"] for t in r["titoli"]}
    assert diretti == {"Apple Inc.": False, "MICROSOFT CORP": False, "NESTLE SA": False, "BTP Futura 2037": True, "SAP SE": True}, diretti
    assert r["n_titoli_report"] == 2 and abs(r["quota_primi_titoli"] - sum(t["peso"] for t in r["titoli"][:2])) < 1e-12
    rc, _, se, b_d, html_dirette = _cruscotto(os.path.join(tmp, "lt-dirette.json"))   # html resta la pagina di lt.json
    assert rc == 0, se[-300:]
    assert [t["nome"] for t in b_d["look_through"]["titoli"]] == [t["nome"] for t in r["titoli"] if not t["diretto"]][:2]
    # i titoli diretti tolti dalla pagina escono anche dalla quota: «I primi N titoli pesano X%» somma i titoli mostrati
    mostrati = [t for t in r["titoli"] if not t["diretto"]][:2]
    assert any(t["diretto"] for t in r["titoli"][:2]), "la prova vuole un titolo diretto tra i primi due"
    assert b_d["look_through"]["n_titoli_diretti"] == 2 and b_d["look_through"]["quota_primi_titoli"] == sum(t["peso"] for t in mostrati)
    assert b_d["look_through"]["quota_primi_titoli"] < r["quota_primi_titoli"], (b_d["look_through"]["quota_primi_titoli"], r["quota_primi_titoli"])
    for vietato in ("BTP Futura", "SAP SE", "IT0005454241", "DE0007164600"):
        assert vietato not in html_dirette, vietato
    # una posizione diretta con l'ISIN di un titolo di un ETF: il suo nome («Azioni del nonno») non rappresenta il titolo
    with open(os.path.join(FIXTURES, "composizione-look-through-v5.csv"), encoding="utf-8") as f, \
         open(os.path.join(tmp, "comp-nonno.csv"), "w", encoding="utf-8") as g:
        g.write(f.read() + "IE00B4L5Y983;titolo;SAP SE;2,00;DE0007164600\nDE0007164600;titolo;Azioni del nonno;100;DE0007164600\n")
    rc, out = run_script(asset(*LT), "--composizione", "comp-nonno.csv", "--posizioni", "broker-lt.json", "--json", "lt-nonno.json", cwd=tmp)
    assert rc == 0, out[-400:]
    r = json.load(open(os.path.join(tmp, "lt-nonno.json"), encoding="utf-8"))
    sap = [t for t in r["titoli"] if "DE0007164600" in t["isin"]]
    assert len(sap) == 1 and sap[0]["nome"] == "SAP SE" and sap[0]["diretto"] is False, sap
    assert not any("nonno" in t["nome"] for t in r["titoli"]), r["titoli"]
    rc, _, se, b_n, html_nonno = _cruscotto(os.path.join(tmp, "lt-nonno.json"))
    assert rc == 0, se[-300:]
    assert "SAP SE" in [t["nome"] for t in b_n["look_through"]["titoli"]] and b_n["look_through"]["n_titoli_diretti"] == 0
    assert "Azioni del nonno" not in html_nonno and "Azioni del nonno" not in json.dumps(b_n), "la posizione diretta è nella pagina"
    def peso_testo(d):
        d["titoli"][0]["peso"] = "5"
    rc, _, se, _, _ = _cruscotto(_json_variante("lt.json", peso_testo))
    assert rc == 1 and "non è un numero" in se, se[-300:]
    # Review Focus 5: un JSON di prima di una modifica delle chiavi si rifiuta con «manca …», senza traceback
    def senza(d):
        del d["quota_primi_titoli"]
    rc, so, se, _, _ = _cruscotto(_json_variante("lt.json", senza))
    assert rc == 1 and "manca quota_primi_titoli" in se and "variante-lt.json" in se and "Traceback" not in se, se[-300:]
    sync_playwright, lancia = browser()
    with sync_playwright() as p:
        br = lancia(p)
        try:
            page, errori, eccezioni, _ = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            assert page.locator("#sez-look_through svg").count() >= 5        # settori, regioni, paesi, valute, primi titoli
            testo = page.inner_text("#sez-look_through")
            assert "1 posizione senza composizione" in testo and "minimo della concentrazione" in testo, testo[:800]
            assert formato_it_percento(lt["copertura"]["settori"]) in testo, testo[:800]
            assert "Regioni (copertura" in testo and "Valute (copertura" in testo and "In euro:" in testo, testo[:1200]
            # l'ordine dei grafici (spec §7.3): settori, regioni, paesi, valute, primi titoli
            ordine = [testo.index(t + " (copertura") for t in ("Settori", "Regioni", "Paesi", "Valute", "Primi titoli")]
            assert ordine == sorted(ordine), ordine
            page, errori, eccezioni, _ = _apri_cruscotto(br, html_10)
            testo = page.inner_text("#sez-look_through")
            assert errori == [] and "Valute (copertura" in testo and "In euro:" not in testo, testo[:1200]
            page, errori, eccezioni, _ = _apri_cruscotto(br, html_vecchio)
            testo = page.inner_text("#sez-look_through")
            assert errori == [] and eccezioni == [] and "Regioni (copertura" not in testo and "Valute (copertura" not in testo, testo[:600]
            page, errori, eccezioni, _ = _apri_cruscotto(br, html_dirette)
            testo = page.inner_text("#sez-look_through")
            assert errori == [] and "2 titoli di posizioni dirette non mostrati" in testo and "BTP" not in testo, testo[-600:]
        finally:
            br.close()


@test("T16 look-through: skill, reference, revisione, README, CHANGELOG e ROADMAP allineati")
def t_lt_documentazione():
    ob = os.path.join(SKILLS, "it-pianificazione-obiettivi")
    skill = open(os.path.join(ob, "SKILL.md"), encoding="utf-8").read()
    step8 = skill.split("Step 8")[1]
    assert "${CLAUDE_SKILL_DIR}/assets/look-through-portafoglio.py" in step8 and "--posizioni" in step8 and "--isin" in step8
    assert 'version: "0.30"' in skill and "look-through-portafoglio.py" in skill.split("## Riferimenti")[1]
    ref = open(os.path.join(ob, "references", "composizione-etf.md"), encoding="utf-8").read()
    for parola in ("look-through", "titolo", "ISIN", "a mano", "copertura", "minimo"):
        assert parola in ref, parola
    assert "isin" in open(os.path.join(ob, "references", "capitale-umano.md"), encoding="utf-8").read()
    rev = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    assert 'version: "0.15"' in rev
    contratto = rev.split("### Contratto di input")[1].split("\n## ")[0]
    assert "look-through-portafoglio.py" in contratto and "senza_composizione" in contratto
    for parola in ("regioni", "M49", "Taiwan", "strumento;dimensione;voce;peso;isin", "valuta", "--copertura", "Cambio", "ISO 4217"):
        assert parola in ref, parola
    assert "--copertura" in step8 and "regioni" in step8 and "valute" in step8
    assert "regioni" in contratto and "valute" in contratto and "quota_euro" in contratto
    nr = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read().split("## v0.12.0")[0]
    assert "regioni" in nr and "colonna `isin`" in nr and "--copertura" in nr
    assert "look-through" in rev.split("### 3. Avanzamento")[1].split("### 4.")[0].lower()
    assert "look-through" in rev.split("### 6. Cruscotto grafico")[1].split("\n## ")[0].lower()
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert "Tutti i 21 script" in readme and "look-through-portafoglio.py" in readme
    assert "look-through" in readme.split("### Dove vanno i tuoi dati")[1].split("\n### ")[0].lower()
    assert "look-through" in open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read().split("## v0.11.0")[0].lower()
    t16 = open(os.path.join(ROOT, "ROADMAP.md"), encoding="utf-8").read().split("**T16")[1]
    assert "[x] **Look-through del portafoglio**" in t16 and "2026-11-01-look-through" in t16, t16[:1200]
    assert "regioni" in t16 and "ISIN dei titoli" in t16 and "valuta" in t16
    # revisione finale: Step 8 chiede di cercare «Hedged» prima di importare; reference e Riferimenti allineati alle valute
    assert "Hedged" in step8 and "Hedged" in ref.split("## Classi con copertura del cambio")[1].split("\n## ")[0], "manca il controllo dei nomi coperti"
    assert "settori, paesi, valute e titoli descrivono il collaterale" in ref and "quello francese di Amundi" not in ref
    assert "Escluse da tutte e tre le dimensioni" in ref
    riferimenti = skill.split("## Riferimenti")[1]
    assert "--copertura" in riferimenti and "valuta" in riferimenti and "`isin`" in riferimenti and "regioni" in riferimenti
    cu_ref = open(os.path.join(ob, "references", "capitale-umano.md"), encoding="utf-8").read()
    assert "cinque colonne" in cu_ref and "`valuta`" in cu_ref
    assert "colonne.valuta" in nr and "valuta_non_classificato" in nr and "il file non ha la colonna della valuta" in nr


@test("T17 cruscotto: ponte pensione e riscatto della laurea nella sezione Pensione")
def t_t17_ponte_riscatto():
    js = _json_esempio()
    L = lambda n: json.load(open(js[n], encoding="utf-8"))
    ponte, ris = L("ponte.json"), L("ris.json")
    # da soli bastano a far nascere la sezione Pensione
    rc, so, se, b, html = _cruscotto(js["ponte.json"], js["ris.json"])
    assert rc == 0, se[-300:]
    p, r = b["pensione"]["ponte"], b["pensione"]["riscatto"]
    assert b["pensione"]["inps"] is None and "pensione" in so.split("Sezioni:")[1]
    assert p["eta_uscita"] == ponte["eta_uscita"] and p["anni_ponte"] == ponte["anni_ponte"] == 7
    assert p["capitale_ponte"] == ponte["capitale_ponte"] and p["probabilita_successo"] == ponte["probabilita_successo"]
    assert p["capitale_necessario"] == {"85%": ponte["capitale_necessario"]["85%"], "95%": ponte["capitale_necessario"]["95%"]}
    assert p["rita"] == {k: ponte["rita"][k] for k in ("attiva", "eta_inizio", "rata_netta")}
    assert p["costo_permanente_lordo_annuo"] == ponte["costo_permanente_lordo_annuo"]
    assert r["onere_agevolato"] == ris["onere_agevolato"] and r["onere_ordinario"] == ris["onere_ordinario"]
    assert r["costo_netto"] == ris["costo_netto"] and r["anni_per_rientrare"] == ris["anni_per_rientrare"]
    assert r["eta_anticipata_con_riscatto"] == ris["eta_anticipata_con_riscatto"] and r["modalita"] == "agevolato"
    assert r["rate_mensili"] == ris["rate_mensili"] == 120                      # revisione finale I2: le rate dal JSON
    tmp = os.path.dirname(js["ris.json"])
    rc, out = run_script(asset("it-pianificazione", "riscatto-laurea.py"), "--from", "dati.json", "--from", "inps.json",
                         "--set", "RATE_MENSILI=1", "--json", "ris-unica.json", cwd=tmp)
    assert rc == 0, out[-300:]
    rc, _, se, b1, html_unica = _cruscotto(os.path.join(tmp, "ris-unica.json"))
    assert rc == 0 and b1["pensione"]["riscatto"]["rate_mensili"] == 1, se[-300:]
    # un JSON di prima di una modifica delle chiavi si rifiuta con «manca …»
    def senza(d):
        del d["capitale_necessario"]
    rc, _, se, _, _ = _cruscotto(_json_variante("ponte.json", senza))
    assert rc == 1 and "manca capitale_necessario" in se and "Traceback" not in se, se[-300:]
    sync_playwright, lancia = browser()
    with sync_playwright() as pw:
        br = lancia(pw)
        try:
            page, errori, eccezioni, _ = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            testo = page.inner_text("#sez-pensione")
            assert page.locator("#sez-pensione svg").count() >= 2, page.locator("#sez-pensione svg").count()
            assert "Ponte pensionistico" in testo and "uscita a 62" in testo and "69" in testo, testo[:600]
            assert formato_it_percento(ponte["probabilita_successo"]) in testo and "€120.704" in testo, testo[:900]
            assert "RITA" in testo and "Riscatto della laurea" in testo and "€31.033" in testo and "19,5 anni" in testo, testo[-900:]
            assert "73,3" in testo and "78,3" in testo and "in 120 rate" in testo, testo[-600:]
            for brutto in ("NaN", "undefined", "null"):
                assert brutto not in testo, brutto
            page, errori, eccezioni, _ = _apri_cruscotto(br, html_unica)
            testo = page.inner_text("#sez-pensione")
            assert errori == [] and "Unica soluzione" in testo and "120" not in testo, testo[-600:]
        finally:
            br.close()


@test("T17 cruscotto: gli avvisi dell'importatore che nominano le posizioni non entrano nella pagina")
def t_t17_avvisi_posizioni():
    # revisione finale T17: gli avvisi dell'importatore nominano la posizione (descrizione o ISIN), e il
    # testo del consenso dice che le posizioni non ci sono. Restano solo gli avvisi di zainetto e broker.
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(asset("it-tax-optimization", "importa-estratto-broker.py"),
                             os.path.join(FIXTURES, "estratto-pubblici-etc.csv"), "--broker", "Fineco",
                             "--anno", "2026", "--json", "b.json", cwd=tmp)
        assert rc == 0, out[-300:]
        broker = json.load(open(os.path.join(tmp, "b.json"), encoding="utf-8"))
        nomi = [p[k] for p in broker["posizioni"] for k in ("isin", "descrizione") if p.get(k)]
        assert any(n in a for a in broker["avvisi"] for n in nomi), "la fixture deve produrre avvisi sulle posizioni"
        rc, so, se, b, html = _cruscotto(os.path.join(tmp, "b.json"))
        assert rc == 0, se[-300:]
        for n in nomi:
            assert n not in html and n not in json.dumps(b, ensure_ascii=False), n
        assert b["fiscalita"]["avvisi_omessi"] >= 1, b["fiscalita"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T17 cruscotto: il ribilanciamento sui dati d'esempio lo dice nel JSON e nella pagina")
def t_t17_dati_esempio():
    js = _json_esempio()
    assert json.load(open(js["piano.json"], encoding="utf-8"))["dati_esempio"] is True
    rc, so, se, b, html = _cruscotto(js["piano.json"])
    assert rc == 0 and b["ribilanciamento"]["dati_esempio"] is True, se[-300:]
    # un piano da --dati non è d'esempio
    m, piano = _ribilancia(DATI_ESEMPIO=False)
    assert m.piano_json(piano, m.genera_ordini(piano))["dati_esempio"] is False
    sync_playwright, lancia = browser()
    with sync_playwright() as p:
        br = lancia(p)
        try:
            page, errori, eccezioni, _ = _apri_cruscotto(br, html)
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            for sez in ("#sez-ribilanciamento", "#sez-allocazione"):
                assert "dati di esempio" in page.inner_text(sez).lower(), sez
        finally:
            br.close()


@test("T17 cruscotto nel browser: il template aperto senza dati spiega come generarlo, senza errori")
def t_t17_template_vuoto():
    # Segnalato dal proprietario: aperto così com'è, il template andava in SyntaxError sul segnaposto e la
    # pagina restava vuota. Ora dice cosa fare; lo stesso vale per un blocco dati non leggibile.
    sync_playwright, lancia = browser()
    tpl = open(asset("it-revisione", "cruscotto.html"), encoding="utf-8").read()
    rotto = tpl.replace("__DATI_CRUSCOTTO__", '{"versione": 1, "probabilita": NaN}')
    with sync_playwright() as p:
        br = lancia(p)
        try:
            for html in (tpl, rotto):
                page, errori, eccezioni, _ = _apri_cruscotto(br, html)
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                testo = page.inner_text("#cruscotto")
                assert "genera-cruscotto.py" in testo and "/cruscotto" in testo, testo
                assert page.locator("section[id^=sez-]").count() == 0
        finally:
            br.close()


# ══════════════════════ O2 cruscotto: il nucleo di due redditi ══════════════════════

def _json_cu_nucleo():
    """Il JSON di capitale-umano.py sul nucleo d'esempio (due persone), come se fosse sui dati di chi lo usa (dati_esempio
    falso): la versione anonimizzata lo accetta."""
    cartella = os.path.dirname(_json_esempio()["cu.json"])
    path = os.path.join(cartella, "nucleo-cu.json")
    if not os.path.isfile(path):
        rc, so, se = _cu("--dati", asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), "--json", path, cwd=cartella)
        assert rc == 0, se[-300:]
        d = json.load(open(path, encoding="utf-8"))
        assert d["dati_esempio"] is True                 # il file d'esempio, anche passato con --dati
        _scrivi_json(path, dict(d, dati_esempio=False))
    return path


def _sorgenti_senza_cu():
    """I JSON d'esempio senza il capitale umano, con il piano di ribilanciamento scritto con --dati (la versione
    anonimizzata rifiuta quello d'esempio)."""
    return [f for f in _tutti_i_json() if not f.endswith(("piano.json", "cu.json"))] + [_piano_utente()]


@test("O2 cruscotto: il JSON dell'importatore della previdenza senza il CSV del fondo è riconosciuto e saltato")
def t_o2_cruscotto_importatore_solo_xml():
    tmp = tempfile.mkdtemp()
    try:
        vol = os.path.join(tmp, "vol.json")
        rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-volatilita.xml"),
                             "--set", "ANNO_CORRENTE=2026", "--json", vol)
        assert rc == 0, out[-300:]
        d = json.load(open(vol, encoding="utf-8"))
        assert "fp_versamento_annuo" not in d and "sigma_h_indicata" in d
        mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
        assert mod.riconosci(d) == "ignorato:importa-previdenza"
        rc, so, se, b, _ = _cruscotto(_json_esempio()["alloc.json"], vol, cartella=tmp)
        assert rc == 0 and "vol.json (importa-previdenza) ignorato: il cruscotto non lo usa" in so, (so[-400:], se[-400:])
        rc, so, se = run_script_split(asset("it-revisione", "genera-cruscotto.py"), "--from", vol, "-o", os.path.join(tmp, "s.html"), cwd=tmp)
        assert "non è un output riconosciuto" not in se, se[-400:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 cruscotto: n_persone nel bundle e classificato; un JSON senza la chiave vale 1")
def t_o2_cruscotto_n_persone():
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    base = _sorgenti_senza_cu()
    rc, so, se, nucleo, _ = _cruscotto(*base, _json_cu_nucleo())
    assert rc == 0, se[-300:]
    cu = nucleo["capitale_umano"]
    assert cu["n_persone"] == 2 and len(cu["voci"]) == 12, (cu.get("n_persone"), len(cu["voci"]))
    etichette = [v["nome"] for v in cu["voci"]]
    assert sum(1 for e in etichette if e.endswith(("(persona 1)", "(persona 2)"))) == 10, etichette
    # un JSON di una persona senza la chiave, com'è uno della 0.13.0
    senza = _cu_utente(lambda d: d.pop("n_persone"), prefisso="senza-n-persone-")
    assert "n_persone" not in json.load(open(senza, encoding="utf-8"))
    rc, so, se, una, _ = _cruscotto(*base, senza)
    assert rc == 0, se[-300:]
    assert una["capitale_umano"]["n_persone"] == 1, una["capitale_umano"].get("n_persone")
    assert "capitale_umano.n_persone" in mod.CAMPI_NON_EURO and mod.classifica("capitale_umano.n_persone") == "altro"
    # un valore che non è 1 né 2: l'errore dei dati fuori forma, con il file e la chiave
    for sbagliato in (3, 0, True, "2"):
        rotto = _cu_utente(lambda d, v=sbagliato: d.update(n_persone=v), prefisso="n-persone-sbagliato-")
        rc, so, se, _, _ = _cruscotto(*base, rotto)
        assert rc == 1 and se.lstrip().startswith("ERRORE:") and "n_persone" in se and "Traceback" not in se, (sbagliato, rc, se[-300:])
    # la versione anonimizzata: n_persone com'è, le dodici etichette invariate, nessun importo in chiaro
    rc, so, se, anon, html = _cruscotto(*base, _json_cu_nucleo(), extra=("--anonimo",))
    assert rc == 0, se[-300:]
    assert anon["capitale_umano"]["n_persone"] == 2
    assert [v["nome"] for v in anon["capitale_umano"]["voci"]] == etichette
    non_classificati = sorted({p for p, _ in mod.foglie_numeriche(nucleo) if mod.classifica(p) is None})
    assert not non_classificati, f"campi numerici non classificati: {non_classificati}"
    veri = {round(v) for p, v in mod.foglie_numeriche(nucleo) if mod.classifica(p) == "euro" and abs(v) >= 1000}
    rimasti = {round(v) for p, v in mod.foglie_numeriche(anon) if mod.classifica(p) == "euro"}
    assert veri and not (veri & rimasti), sorted(veri & rimasti)
    veri_tutti = _importi_veri(mod, nucleo)
    rimasti_tutti = {(p, round(abs(v))) for p, v in mod.foglie_numeriche(anon) if p not in NUMERI_NON_IMPORTI and round(abs(v)) in veri_tutti}
    assert veri <= veri_tutti and not rimasti_tutti, sorted(rimasti_tutti)
    blocco = re.search(r'<script id="dati" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert "€" not in blocco and json.loads(blocco) == anon


NUCLEO_NON_CONFRONTATO = "Capitale umano: non confrontato, perché tra le due revisioni è cambiato il numero dei redditi del nucleo."


@test("O2 cruscotto: se cambia il numero dei redditi il capitale umano esce dal confronto e la pagina lo dice, anche anonimizzata")
def t_o2_cruscotto_nucleo_cambiato():
    import copy
    mod = carica_modulo(asset("it-revisione", "genera-cruscotto.py"))
    base = _sorgenti_senza_cu()
    tmp = tempfile.mkdtemp()
    try:
        rc, so, se, b_una, _ = _cruscotto(*base, _cu_utente())
        assert rc == 0, se[-300:]
        rc, so, se, b_nucleo, _ = _cruscotto(*base, _json_cu_nucleo())
        assert rc == 0, se[-300:]
        assert b_una["capitale_umano"]["n_persone"] == 1 and b_nucleo["capitale_umano"]["n_persone"] == 2
        # le righe del capitale umano dalle strutture del modulo, non ricopiate: anche quelle aggiunte in futuro
        righe = [*mod._confronti_generati(b_una, b_nucleo), *mod._confronti_generati(b_nucleo, b_nucleo), *mod.CONFRONTI]
        voci_cu = {(r[0], r[1]) for r in righe if r[0] == "capitale_umano"}
        assert len(voci_cu) >= 4, voci_cu
        altre = set(mod.ORDINE_SEZIONI_CONFRONTO) - {"capitale_umano", "protezione"}   # qui nessun JSON di protezione
        c = mod.confronta(b_una, b_nucleo)
        assert c["nucleo_cambiato"] is True
        assert not [v for v in c["voci"] if v["sezione"] == "capitale_umano"], c["voci"]
        assert not {(v["sezione"], v["id"]) for v in c["voci"]} & voci_cu
        assert {v["sezione"] for v in c["voci"]} == altre, sorted({v["sezione"] for v in c["voci"]})
        assert mod.confronta(b_nucleo, b_una)["nucleo_cambiato"] is True
        stesso = mod.confronta(b_nucleo, b_nucleo)
        assert stesso["nucleo_cambiato"] is False
        assert {(v["sezione"], v["id"]) for v in stesso["voci"] if v["sezione"] == "capitale_umano"} == voci_cu
        assert len([v for v in stesso["voci"] if v["sezione"] == "capitale_umano"]) == 4
        # un bundle precedente senza n_persone, com'è un archivio della 0.13.0: vale 1
        vecchio = copy.deepcopy(b_una)
        del vecchio["capitale_umano"]["n_persone"]
        assert mod.confronta(vecchio, b_nucleo)["nucleo_cambiato"] is True
        k = mod.confronta(vecchio, b_una)
        assert k["nucleo_cambiato"] is False and {(v["sezione"], v["id"]) for v in k["voci"] if v["sezione"] == "capitale_umano"} == voci_cu
        # senza la sezione capitale_umano in uno dei due bundle non c'è nucleo da confrontare
        for senza_cu in (dict(b_una, capitale_umano=None), {k_: v for k_, v in b_una.items() if k_ != "capitale_umano"}):
            assert mod.confronta(senza_cu, b_nucleo)["nucleo_cambiato"] is False
            assert mod.confronta(b_nucleo, senza_cu)["nucleo_cambiato"] is False
        # la versione anonimizzata: il campo passa com'è e il capitale umano resta fuori dal confronto
        con_confronto = dict(b_nucleo, confronto=c)
        anon = mod.anonimizza(con_confronto)
        assert anon["confronto"]["nucleo_cambiato"] is True
        assert not [v for v in anon["confronto"]["voci"] if v["sezione"] == "capitale_umano"]
        # dalla riga di comando: il bundle, la pagina normale e quella anonimizzata, e lo stdout
        prima = _bundle_di(tmp, "prima.json", *base, _cu_utente(), data="2025-11-20")
        for extra in ((), ("--anonimo",)):
            rc, so, se, b, html = _cruscotto(*base, _json_cu_nucleo(), extra=("--precedente", prima, *extra))
            assert rc == 0, se[-300:]
            assert b["confronto"]["nucleo_cambiato"] is True and not [v for v in b["confronto"]["voci"] if v["sezione"] == "capitale_umano"]
            assert NUCLEO_NON_CONFRONTATO in so, so
        rc, so, se, b, _ = _cruscotto(*base, _cu_utente(), extra=("--precedente", prima))
        assert rc == 0 and b["confronto"]["nucleo_cambiato"] is False and NUCLEO_NON_CONFRONTATO not in so, so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 cruscotto: pagina con il nucleo nel browser, normale e anonimizzata")
def t_o2_cruscotto_browser():
    sync_playwright, lancia = browser()
    base = _sorgenti_senza_cu()
    tmp = tempfile.mkdtemp()
    try:
        prima = _bundle_di(tmp, "prima.json", *base, _cu_utente(), data="2025-11-20")
        pagine = {}
        for nome, extra in (("normale", ()), ("anonimizzata", ("--anonimo",))):
            rc, so, se, b, pagine[nome] = _cruscotto(*base, _json_cu_nucleo(), extra=("--precedente", prima, *extra))
            assert rc == 0 and b["confronto"]["nucleo_cambiato"] is True, se[-300:]
        rc, so, se, b_una, una = _cruscotto(*base, _cu_utente(), extra=("--precedente", prima))
        assert rc == 0, se[-300:]
        BARRE = "() => document.querySelectorAll('#sez-capitale_umano svg[aria-label=\"Bilancio patrimoniale totale\"] rect').length"
        GRAFICI = "() => Array.from(document.querySelectorAll('#sez-capitale_umano svg')).map(s => s.getAttribute('aria-label'))"
        with sync_playwright() as p:
            br = lancia(p)
            try:
                for nome, html in pagine.items():
                    page, errori, eccezioni, _ = _apri_cruscotto(br, html)
                    assert errori == [] and eccezioni == [], (nome, errori, eccezioni)
                    testo = page.inner_text("#sez-capitale_umano")
                    assert "Nucleo di due redditi: i valori sono la somma; l'asse dei grafici è l'età della persona 1." in testo, (nome, testo[:600])
                    assert page.evaluate(BARRE) == 12, (nome, page.evaluate(BARRE))
                    grafici = page.evaluate(GRAFICI)
                    assert sum(1 for g in grafici if g.endswith("per età della persona 1")) == 2, (nome, grafici)
                    confronto = page.inner_text("#sez-confronto")
                    assert "è cambiato il numero dei redditi" in confronto and NUCLEO_NON_CONFRONTATO in confronto, (nome, confronto[-600:])
                page, errori, eccezioni, _ = _apri_cruscotto(br, una)
                assert errori == [] and eccezioni == [], (errori, eccezioni)
                assert "Nucleo di due redditi" not in page.inner_text("body")
                assert "è cambiato il numero dei redditi" not in page.inner_text("#sez-confronto")
                assert not [g for g in page.evaluate(GRAFICI) if "persona 1" in (g or "")], page.evaluate(GRAFICI)
                assert page.evaluate(BARRE) == len(b_una["capitale_umano"]["voci"]) < 12, page.evaluate(BARRE)
            finally:
                br.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ══════════════════════ freshness · json · guardia ══════════════════════

# File con dati normativi che DEVONO portare almeno un marcatore «Verificato: AAAA-MM»:
# senza, i loro numeri resterebbero fuori dal controllo mensile di freshness.yml (F024).
OBBLIGATI_FRESHNESS = (
    "it-tax-optimization/references/aliquote-12-5-26.md",
    "it-tax-optimization/references/etf-trap-redditi-capitale.md",
    "it-tax-optimization/references/regime-dichiarativo.md",
    "it-tax-optimization/references/criptovalute.md",
    "it-tax-optimization/references/criptovalute-avanzate.md",
    "it-tax-optimization/references/criptovalute-casi-speciali.md",
    "it-tax-optimization/references/dividendi-esteri.md",
    "it-tax-optimization/references/successione-donazione.md",
    "it-tax-optimization/references/multi-intermediario.md",
    "it-tax-optimization/references/import-dati-broker.md",
    "it-tax-optimization/references/mappa-nuovo-tuir.md",
    "it-tax-optimization/references/polizze-rischio.md",
    "it-pianificazione/SKILL.md",
    "it-pianificazione/references/previdenza-obbligatoria.md",
    "it-pianificazione/references/previdenza-complementare.md",
    "it-pianificazione/references/superstiti-e-invalidita.md",
    "it-pianificazione/assets/netto-pensione.py",
    "it-pianificazione/assets/proiezione-inps.py",
    "it-pianificazione/assets/ponte-pensione.py",
    "it-pianificazione/assets/importa-previdenza.py",
    "it-pianificazione/assets/riscatto-laurea.py",
    "it-pianificazione-autonomi/references/casse-professionali.md",
    "it-pianificazione-autonomi/references/previdenza-gestione-separata.md",
    "it-pianificazione-autonomi/references/fiscalita-forfettario.md",
    "it-pianificazione-obiettivi/references/asset-location.md",
    "it-pianificazione-obiettivi/references/capitale-umano.md",
    "it-pianificazione-obiettivi/assets/capitale-umano.py",
    "it-pianificazione-obiettivi/assets/profili-capitale-umano.csv",
    "it-pianificazione-obiettivi/assets/fabbisogno-protezione.py",
    "it-rebalance/SKILL.md",
    "it-revisione/assets/genera-ips.py",
)


def marcatori_freshness():
    """[(file relativo a skills/, anno, mese)] per ogni «Verificato: AAAA-MM» nei .py, .md e .csv."""
    trovati = []
    for base, _, files in os.walk(SKILLS):
        for f in sorted(files):
            if f.endswith((".py", ".md", ".csv")):
                rel = os.path.relpath(os.path.join(base, f), SKILLS).replace(os.sep, "/")
                testo = open(os.path.join(base, f), encoding="utf-8", errors="replace").read()
                for m in re.finditer(r"Verificato: (\d{4})-(\d{2})", testo):
                    trovati.append((rel, int(m.group(1)), int(m.group(2))))
    return trovati


def tabella_freshness():
    """Tabella Markdown per il README: per ogni file la verifica più vecchia e fin quando vale."""
    piu_vecchia = {}
    for rel, a, m in marcatori_freshness():
        piu_vecchia[rel] = min(piu_vecchia.get(rel, (a, m)), (a, m))
    righe = ["| File | Verificato | Valido fino a |", "|---|---|---|"]
    for rel, (a, m) in sorted(piu_vecchia.items(), key=lambda kv: (kv[1], kv[0])):
        righe.append(f"| `{rel}` | {a}-{m:02d} | {a + 1}-{m:02d} |")
    return "\n".join(righe)


@test("freshness fiscale: i file normativi portano 'Verificato: AAAA-MM' e nessuno supera i 12 mesi")
def t_freshness():
    import datetime
    trovati = marcatori_freshness()
    marcati = {rel for rel, _, _ in trovati}
    mancanti = [rel for rel in OBBLIGATI_FRESHNESS if rel not in marcati]
    assert not mancanti, ("file normativi senza marcatore (verificarli alle fonti primarie e "
                          f"aggiungere «Verificato: AAAA-MM»): {mancanti}")
    oggi = datetime.date.today()
    for f, a, m in trovati:
        eta = (oggi.year - a) * 12 + (oggi.month - m)
        assert 0 <= eta <= 12, (f"{f}: dato normativo verificato {a}-{m:02d}, {eta} mesi fa. "
                                "È il design: i dati fiscali scadono — riverificare alle fonti "
                                "e aggiornare il marcatore.")


@test("pipeline --json: proiezione-inps scrive i risultati chiave su file")
def t_json():
    import json as _json
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "p.json")
    rc, log = run_script(asset("it-pianificazione", "proiezione-inps.py"),
                         "--set", "MONTANTE_ATTUALE=100_000.0", "--set", "RAL_ATTUALE=30_000.0",
                         "--set", "ETA_ATTUALE=37.0", "--set", "ETA_PENSIONAMENTO=67.0",
                         "--set", "CRESCITA_REALE_RAL=0.0", "--set", "PIL_REALE=0.02",
                         "--set", "COEFF_ESPLICITO=0.05", "--json", out)
    assert rc == 0, log[-300:]
    d = _json.load(open(out, encoding="utf-8"))
    shutil.rmtree(tmp, ignore_errors=True)
    atteso = (100_000 * 1.02 ** 30 + 30_000 * 0.33 * ((1.02 ** 30 - 1) / 0.02)) * 0.05
    assert abs(d["pensione_inps_lorda_annua"] - atteso) <= 2
    for k in ("montante_finale", "ral_finale", "tasso_sostituzione_lordo_vs_ral_finale"):
        assert k in d, f"chiave JSON mancante: {k}"


@test("T9 catena --json → --from: importa-previdenza → proiezione INPS → Monte Carlo → netto e ponte, stessi numeri")
def t_catena_previdenziale():
    # F027: la catena era promessa in SKILL.md e nel changelog ma nessuno script leggeva un JSON.
    import json as _json
    P = lambda n: asset("it-pianificazione", n)
    tmp = tempfile.mkdtemp()
    j = lambda n: os.path.join(tmp, n)
    leggi = lambda n: _json.load(open(j(n), encoding="utf-8"))
    try:
        rc, out = run_script(P("importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-test.xml"),
                             os.path.join(FIXTURES, "storico-fondo-test.csv"), "--anonimo", "--json", j("dati.json"))
        assert rc == 0, out[-300:]
        dati = leggi("dati.json")
        assert set(dati) >= {"montante_attuale", "ral_attuale", "eta_attuale", "fp_montante_attuale", "fp_versamento_annuo"}, dati
        assert "ROSSI" not in open(j("dati.json"), encoding="utf-8").read() and dati["eta_attuale"] == int(dati["eta_attuale"]), dati
        assert dati["ral_attuale"] == 31000 and dati["fp_montante_attuale"] == 2000, dati
        rc, out = run_script(P("proiezione-inps.py"), "--from", j("dati.json"), "--json", j("inps.json"))
        assert rc == 0 and "[from] dati.json: MONTANTE_ATTUALE=" in out and "RAL_ATTUALE=31000" in out, out[-400:]
        inps = leggi("inps.json")
        assert abs(euro(out, "PENSIONE LORDA ANNUA") - inps["pensione_inps_lorda_annua"]) <= 1
        assert inps["eta_pensionamento"] == 69 and "RAL: € 31.000 oggi" in out, out[:400]
        rc, out = run_script(P("montecarlo-pensione.py"), "--from", j("dati.json"), "--from", j("inps.json"),
                             "--set", "N_SIM=2000", "--json", j("mc.json"))
        assert rc == 0 and "[from] inps.json: PENSIONE_INPS_ANNUA=" in out and "[from] dati.json: FP_POT_ATTUALE=2000" in out, out[-500:]
        mc = leggi("mc.json")
        assert mc["pensione_inps_lorda"] == inps["pensione_inps_lorda_annua"] and mc["ral_finale"] == inps["ral_finale"], (mc, inps)
        assert mc["anni"] == inps["anni_al_pensionamento"]
        rc, out = run_script(P("netto-pensione.py"), "--from", j("mc.json"), "--json", j("netto.json"))
        assert rc == 0 and "[from] mc.json: PENSIONE_INPS_LORDA=" in out and "RENDITE_FP=" in out, out[-400:]
        netto = leggi("netto.json")
        mod = _modulo_previdenza("netto-pensione.py")
        atteso, _, _ = mod.netto_pensionato(inps["pensione_inps_lorda_annua"], mod.ADDIZIONALE_REGIONALE, mod.ADDIZIONALE_COMUNALE)
        assert abs(netto["netto_pensione_inps"] - atteso) < 0.01, (netto["netto_pensione_inps"], atteso)
        assert [s["rendita_lorda"] for s in netto["scenari"]] == [mc["rendita_fp"]["p10"], mc["rendita_fp"]["mediana"], mc["rendita_fp"]["p90"]]
        # revisione T9: mc.json è il montante alla vecchiaia (69), non all'uscita (62). Il ponte lo
        # rifiuta e dice come rigenerarlo; con il Monte Carlo fino all'uscita la catena regge.
        rc, out = run_script(P("ponte-pensione.py"), "--from", j("inps.json"), "--from", j("mc.json"),
                             "--set", "ETA_USCITA=62", "--set", "N_SIM=2000")
        eta_oggi = inps["eta_pensionamento"] - inps["anni_al_pensionamento"]
        assert rc == 1 and "ERRORE:" in out and f"--set ANNI={int(62 - eta_oggi)}" in out and "Traceback" not in out, (rc, out[-500:])
        rc, out = run_script(P("montecarlo-pensione.py"), "--from", j("dati.json"), "--from", j("inps.json"),
                             "--set", f"ANNI={int(62 - eta_oggi)}", "--set", "N_SIM=2000", "--json", j("mc-uscita.json"))
        assert rc == 0, out[-300:]
        mc_uscita = leggi("mc-uscita.json")
        rc, out = run_script(P("ponte-pensione.py"), "--from", j("inps.json"), "--from", j("mc-uscita.json"),
                             "--set", "ETA_USCITA=62", "--set", "N_SIM=2000", "--json", j("ponte.json"))
        assert rc == 0 and "[from] mc-uscita.json: MONTANTE_FP_ALL_USCITA=" in out, out[-400:]
        ponte = leggi("ponte.json")
        assert ponte["montante_fp_all_uscita"] == mc_uscita["montante_fp"]["mediana"] < mc["montante_fp"]["mediana"], ponte
        assert ponte["eta_pensione_vecchiaia"] == 69, ponte
        assert abs(ponte["rita"]["rata_lorda"] - mc_uscita["montante_fp"]["mediana"] / 5) < 0.01, ponte["rita"]
        # il montante forzato a mano con --set non passa dal controllo
        rc, out = run_script(P("ponte-pensione.py"), "--from", j("inps.json"), "--from", j("mc.json"),
                             "--set", "ETA_USCITA=62", "--set", "MONTANTE_FP_ALL_USCITA=100000", "--set", "N_SIM=500")
        assert rc == 0, out[-300:]
        # precedenza: --set prevale su --from; un JSON di un altro script → rc 1; file mancante → rc 1
        rc, out = run_script(P("montecarlo-pensione.py"), "--from", j("inps.json"), "--set", "PENSIONE_INPS_ANNUA=1.0",
                             "--set", "N_SIM=500", "--json", j("mc2.json"))
        assert rc == 0 and leggi("mc2.json")["pensione_inps_lorda"] == 1.0, out[-300:]
        rc, out = run_script(P("proiezione-inps.py"), "--from", j("mc.json"))
        assert rc == 1 and "nessuna delle chiavi attese" in out and "Traceback" not in out, (rc, out[-300:])
        # contestato in revisione T9: la posizione mista (retribuzioni prima del 1996) si perdeva nella
        # catena; ora la proiezione la legge dal JSON dell'importatore e lo dice prima del numero
        _json.dump(dict(dati, contributi_solo_dal_1996=True), open(j("mista.json"), "w", encoding="utf-8"))
        rc, out = run_script(P("proiezione-inps.py"), "--from", j("mista.json"))
        assert rc == 0 and "posizione mista" in out and "La mia pensione futura" in out, out[-400:]
        assert out.index("posizione mista") < out.index("PENSIONE LORDA ANNUA"), "avviso dopo il numero"
        rc, out = run_script(P("proiezione-inps.py"), "--from", j("dati.json"))
        assert "posizione mista" not in out, out[-300:]
        rc, out = run_script(P("proiezione-inps.py"), "--from", j("manca.json"))
        assert rc == 1 and "non trovato" in out, (rc, out[-300:])
        rc, out = run_script(P("netto-pensione.py"), "--help")
        assert "chiavi lette da --from" in out and "rendita_fp → RENDITE_FP" in out, out[-500:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T9 contratto di input della revisione: ogni chiave della tabella esiste nel JSON del suo script")
def t_contratto_revisione():
    # F031 e revisione T9: la tabella dice quale campo va in quale cella; una chiave rinominata in uno
    # script la romperebbe in silenzio. B12 e B13 della pensione stanno sulla stessa base (lorda).
    import json as _json
    skill = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    tabella = skill.split("### Contratto di input")[1].split("\n## ")[0]
    tmp = tempfile.mkdtemp()
    pian = asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx")
    lanci = {
        "mc.json": (asset("it-pianificazione", "montecarlo-pensione.py"), ["--set", "N_SIM=500"]),
        "netto.json": (asset("it-pianificazione", "netto-pensione.py"), []),
        "mco.json": (asset("it-pianificazione-obiettivi", "montecarlo-obiettivi.py"), [pian, "--set", "N_SIM=500"]),
        "alloc.json": (asset("it-pianificazione-obiettivi", "allocatore-capitale.py"), [pian]),
        "glide.json": (asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"), [pian]),
        "cu.json": (asset("it-pianificazione-obiettivi", "capitale-umano.py"),
                    ["--composizione", asset("it-pianificazione-obiettivi", "esempio-composizione.csv")]),
        "imp.json": (asset("it-tax-optimization", "importa-estratto-broker.py"),
                     [os.path.join(FIXTURES, "estratto-multibroker.csv"), os.path.join(FIXTURES, "zainetto-multibroker.csv"), "--anno", "2026"]),
        "lt.json": (asset("it-pianificazione-obiettivi", "look-through-portafoglio.py"),
                    ["--composizione", os.path.join(FIXTURES, "composizione-look-through.csv"),
                     "--posizioni", asset("it-pianificazione-obiettivi", "esempio-capitale-umano.json")]),
    }
    try:
        js = {}
        for nome, (script, argomenti) in lanci.items():
            rc, out = run_script(script, *argomenti, "--json", os.path.join(tmp, nome), cwd=tmp)
            assert rc == 0, f"{os.path.basename(script)}: {out[-300:]}"
            js[nome] = _json.load(open(os.path.join(tmp, nome), encoding="utf-8"))
        def valori(dato, percorso):
            """I valori al percorso «a.b», «a[].b» o «a[nome=x].b» (tutti gli elementi della lista o quello col nome)."""
            correnti = [dato]
            for pezzo in percorso.split("."):
                m = re.fullmatch(r"(\w+)(?:\[(?:(\w+)=\"?([^\]\"]*)\"?)?\])?", pezzo)
                chiave, filtro_k, filtro_v = m.groups()
                prossimi = []
                for c in correnti:
                    assert isinstance(c, dict) and chiave in c, f"manca «{chiave}» in {percorso}"
                    v = c[chiave]
                    if "[" in pezzo:
                        elementi = list(v.values()) if isinstance(v, dict) else v
                        if filtro_k:
                            elementi = [e for e in elementi if str(e.get(filtro_k)) == filtro_v]
                        assert elementi, f"{percorso}: nessun elemento"
                        prossimi.extend(elementi)
                    else:
                        prossimi.append(v)
                correnti = prossimi
            return correnti
        attese = (("mc.json", "tasso_sostituzione_lordo.mediana"), ("mc.json", "target"),
                  ("netto.json", 'scenari[nome="mediana"].tasso_sostituzione_netto'),
                  ("mco.json", "obiettivi[].probabilita_successo"), ("mco.json", "obiettivi[].gia"),
                  ("mco.json", "obiettivi[].target_oggi"), ("mco.json", "obiettivi[].priorita"),
                  ("alloc.json", "aggregato.azioni"), ("alloc.json", "aggregato.totale"), ("glide.json", "portafoglio"),
                  ("imp.json", "posizioni[].valore"), ("imp.json", "analisi.per_broker[].zainetto_in_scadenza"),
                  ("imp.json", "analisi.per_broker[].plus_realizzabili_a_costo_zero"),
                  ("cu.json", "esposizione_finanziaria"), ("cu.json", "esposizione_totale"),
                  ("cu.json", "settore.quota_settore_fin"), ("cu.json", "settore.sovrappeso"), ("cu.json", "eta_sorpasso"),
                  ("cu.json", "stato_sorpasso"), ("lt.json", "settori[].peso"), ("lt.json", "paesi[].nome"), ("lt.json", "titoli[].peso"),
                  ("lt.json", "copertura.settori"), ("lt.json", "quota_primi_titoli"), ("lt.json", "senza_composizione[].nome"))
        for nome, percorso in attese:
            assert percorso.replace("[]", "[") .split("[")[0].split(".")[-1] in tabella or percorso in tabella, \
                f"la tabella del contratto non nomina «{percorso}»"
            assert valori(js[nome], percorso), percorso
        riga = next(r for r in tabella.splitlines() if r.startswith("| Pensione, dipendenti"))
        assert "`tasso_sostituzione_lordo.mediana`" in riga and "`target`" in riga and "mai in B12" in riga, riga
        assert js["mc.json"]["target"] == 0.70 and 0 < js["mc.json"]["tasso_sostituzione_lordo"]["mediana"] < 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T9 --json di glide path e Monte Carlo degli obiettivi: gli stessi numeri dello stdout, chiavi del contratto")
def t_json_obiettivi():
    import json as _json
    OB = "it-pianificazione-obiettivi"
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(asset(OB, "glidepath-obiettivi.py"), "--json", os.path.join(tmp, "g.json"))
        assert rc == 0, out[-300:]
        g = _json.load(open(os.path.join(tmp, "g.json"), encoding="utf-8"))
        nomi = {o["nome"]: o for o in g["obiettivi"]}
        assert set(nomi) == {"Fondo di emergenza", "Anticipo casa", "Lungo termine / libertà"} and g["finestra"] == 7
        lungo = nomi["Lungo termine / libertà"]
        assert lungo["quota_azionaria"][:14] == [0.65] * 14 and lungo["quota_azionaria"][20] == 0.0 and len(lungo["quota_azionaria"]) == 21
        assert nomi["Anticipo casa"]["quota_azionaria"][7] is None, "terminante concluso → None"
        assert nomi["Fondo di emergenza"]["permanente"] and nomi["Fondo di emergenza"]["quota_azionaria"][20] == 0.0
        assert f"Lungo termine / libertà: {_euro_it(lungo['versamento_mensile'])}/mese" in out, lungo["versamento_mensile"]
        assert len(g["portafoglio"]) == 21 and all(0 <= x <= 1 for x in g["portafoglio"]) and g["portafoglio"][20] == 0.0
        assert _pct_it(g["portafoglio"][3] * 100, 0) + "%" in out.split("PORTAFOGLIO")[1], g["portafoglio"][3]
        rc, out = run_script(asset(OB, "montecarlo-obiettivi.py"), "--set", "N_SIM=3000", "--set", "MODELLO='bootstrap'",
                             "--json", os.path.join(tmp, "m.json"))
        assert rc == 0, out[-300:]
        m = _json.load(open(os.path.join(tmp, "m.json"), encoding="utf-8"))
        prob = _prob_obiettivi(out)
        for o in m["obiettivi"]:
            assert round(o["probabilita_successo"] * 100) == prob[o["nome"]], (o["nome"], o["probabilita_successo"], prob)
            assert o["capitale_finale"]["p10"] <= o["capitale_finale"]["mediana"] <= o["capitale_finale"]["p90"]
            assert o["versamento_confidenza"] >= o["versamento_deterministico"] >= 0 and o["confidenza"] == 0.85
        assert abs(sum(o["versamento_deterministico"] for o in m["obiettivi"]) - m["totale_versamento_deterministico"]) < 0.05
        assert m["modello"] == "bootstrap" and m["n_sim"] == 3000
        rs = m["rischio_sistemico"]
        assert rs and rs["tutti_falliscono"]["congiunta"] >= rs["tutti_falliscono"]["indipendenti"], rs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("guardia intestazioni: colonna spostata → errore esplicito, non dati sbagliati")
def t_guardia():
    from openpyxl import load_workbook
    tmp = tempfile.mkdtemp()
    rotto = os.path.join(tmp, "rotto.xlsx")
    shutil.copy(asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx"), rotto)
    wb = load_workbook(rotto)
    wb["Obiettivi"]["B4"] = "Colonna a caso"
    wb.save(rotto)
    rc, out = run_script(asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py"), rotto)
    shutil.rmtree(tmp, ignore_errors=True)
    assert rc != 0, "lo script deve FALLIRE su layout non riconosciuto"
    assert "NON riconosciuta" in out, out[-300:]


# ═══════════════════════════ EXCEL RICALCOLATI ═══════════════════════════
# openpyxl legge solo le cache salvate nei file: questi test ricalcolano gli
# xlsx con LibreOffice in locale italiano (scripts/ricalcola-excel.py). Senza
# LibreOffice i test sono saltati, salvo RICHIEDI_LIBREOFFICE=1 (la CI).

_RICALCOLATI = {}
VOLATILI = ("TODAY(", "NOW(", "RAND(", "RANDBETWEEN(")


def ricalcolatore():
    mod = carica_modulo(os.path.join(ROOT, "scripts", "ricalcola-excel.py"))
    if not mod.trova_soffice():
        if os.environ.get("RICHIEDI_LIBREOFFICE"):
            raise AssertionError("RICHIEDI_LIBREOFFICE è impostato ma LibreOffice non è installato")
        raise Salta("LibreOffice non installato")
    return mod


def xlsx_ricalcolati():
    """{xlsx del plugin: copia ricalcolata}, un solo ricalcolo per esecuzione della suite."""
    if not _RICALCOLATI:
        mod = ricalcolatore()
        originali = mod.tutti_gli_xlsx()
        _RICALCOLATI.update(zip(originali, mod.ricalcola(originali, tempfile.mkdtemp(prefix="ricalcolo-"))))
    return _RICALCOLATI


@test("ricalcolo Excel: LibreOffice ricalcola al caricamento, in locale italiano")
def t_ricalcolo():
    import zipfile
    from openpyxl import Workbook, load_workbook
    mod = ricalcolatore()
    tmp = tempfile.mkdtemp()
    wb = Workbook()
    ws = wb.active
    ws["A1"], ws["A2"], ws["A3"] = 5, "=A1*3", "=FIXED(1.5,1)"
    nuovo = os.path.join(tmp, "nuovo.xlsx")
    wb.save(nuovo)
    # Cache vecchia: A2 dichiara 6 (come se A1 valesse ancora 2), A3 "1.5".
    vecchio = os.path.join(tmp, "vecchio.xlsx")
    with zipfile.ZipFile(nuovo) as zi, zipfile.ZipFile(vecchio, "w") as zo:
        for voce in zi.infolist():
            dati = zi.read(voce.filename)
            if voce.filename == "xl/worksheets/sheet1.xml":
                dati = re.sub(rb"(<c r=\"A2\"[^>]*>\s*<f>A1\*3</f>)\s*(<v\s*/>|<v>\s*</v>)?", rb"\1<v>6</v>", dati)
                dati = re.sub(rb"(<c r=\"A3\")([^>]*>\s*<f>[^<]*</f>)\s*(<v\s*/>|<v>\s*</v>)?",
                              rb'\1 t="str"\2<v>1.5</v>', dati)
            zo.writestr(voce, dati)
    assert load_workbook(vecchio, data_only=True).active["A2"].value == 6, "fixture: cache vecchia non scritta"
    (out,) = mod.ricalcola([vecchio], os.path.join(tmp, "out"))
    ws = load_workbook(out, data_only=True).active
    assert ws["A2"].value == 15, f"cache non ricalcolata: A2 = {ws['A2'].value}"
    assert ws["A3"].value == "1,5", f"locale non italiano: FIXED(1.5;1) = {ws['A3'].value!r}"


@test("Excel: ricalcolati in locale italiano, nessuna cella in errore")
def t_excel_errori():
    mod = ricalcolatore()
    for orig, ricalcolato in xlsx_ricalcolati().items():
        trovati = mod.errori(ricalcolato)
        assert not trovati, f"{os.path.basename(orig)}: {len(trovati)} celle in errore, es. {trovati[:3]}"


@test("Excel: le cache consegnate coincidono col ricalcolo (file aggiornati prima del commit)")
def t_excel_cache():
    import math
    from openpyxl import load_workbook
    problemi = []
    for orig, ricalcolato in xlsx_ricalcolati().items():
        formule = load_workbook(orig)
        if any(isinstance(c.value, str) and any(v in c.value.upper() for v in VOLATILI)
               for ws in formule.worksheets for riga in ws.iter_rows() for c in riga):
            continue  # con OGGI() la cache dipende dal giorno: per questi file contano solo gli errori
        cache, nuovo = load_workbook(orig, data_only=True), load_workbook(ricalcolato, data_only=True)
        diverse = []
        for ws in formule.worksheets:
            for riga in ws.iter_rows():
                for c in riga:
                    if not (isinstance(c.value, str) and c.value.startswith("=")):
                        continue
                    a, b = cache[ws.title][c.coordinate].value, nuovo[ws.title][c.coordinate].value
                    numeri = all(isinstance(x, (int, float)) for x in (a, b))
                    if not (a == b or (numeri and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9))):
                        diverse.append(f"{ws.title}!{c.coordinate}: {a!r} → {b!r}")
        if diverse:
            problemi.append(f"{os.path.basename(orig)}: {len(diverse)} cache diverse, es. {diverse[:2]}")
    assert not problemi, ("; ".join(problemi) + ". Se le formule sono giuste: "
                          "python scripts/ricalcola-excel.py FILE --in-place")


# ═══════════════════════ T12: test che vincolano i numeri ═══════════════════════

# Struttura attesa di ogni xlsx del plugin: fogli nell'ordine, celle di ancoraggio e soglia minima di
# formule (il conteggio di oggi, arrotondato per difetto: un foglio svuotato per sbaglio emerge qui).
STRUTTURA_XLSX = {
    "it-pianificazione/assets/proiezione-pensione.xlsx": {
        "fogli": ["Input", "Coefficienti", "Pubblica", "Complementare", "Scenari"], "formule": 1090,
        "ancore": {("Input", "A5"): "Età corrente", ("Pubblica", "A57"): "RISULTATI FINALI A PENSIONAMENTO",
                   ("Complementare", "A57"): "RISULTATI FINALI A PENSIONAMENTO", ("Scenari", "A4"): "Voce"}},
    "it-pianificazione-autonomi/assets/proiezione-pensione-autonomi.xlsx": {
        "fogli": ["Input", "Coefficienti", "Previdenza", "Fiscalità", "Complementare", "Riepilogo"], "formule": 690,
        "ancore": {("Input", "A5"): "Età attuale", ("Previdenza", "A57"): "RISULTATI A PENSIONAMENTO",
                   ("Riepilogo", "A13"): "Tasso di sostituzione — totale"}},
    "it-pianificazione-obiettivi/assets/pianificatore-obiettivi.xlsx": {
        "fogli": ["Parametri", "Obiettivi", "Riepilogo"], "formule": 110,
        "ancore": {("Parametri", "A9"): "Profilo", ("Obiettivi", "A4"): "Obiettivo",
                   ("Obiettivi", "A16"): "TOTALE versamenti mensili", ("Riepilogo", "A4"): "RICONCILIAZIONE"}},
    "it-revisione/assets/cruscotto-patrimoniale.xlsx": {
        "fogli": ["Leggimi", "Patrimonio", "Allocazione", "Andamento", "Sintesi", "Azioni", "Rendimento TWR"], "formule": 415,
        "ancore": {("Patrimonio", "A21"): "PATRIMONIO NETTO", ("Allocazione", "A4"): "Classe",
                   ("Sintesi", "A12"): "Tasso di sostituzione proiettato", ("Rendimento TWR", "A5"): "Data"}},
    "it-revisione/assets/investment-policy-statement.xlsx": {
        "fogli": ["IPS"], "formule": 14,
        "ancore": {("IPS", "A1"): "Investment Policy Statement (IPS)", ("IPS", "A25"): "Totale"}},
    "it-revisione/assets/tracker-secchielli.xlsx": {
        "fogli": ["Leggimi", "Impostazioni", "Glide", "Posizioni", "Controllo", "Versamenti"], "formule": 145,
        "ancore": {("Impostazioni", "A2"): "Anno del piano (0 = partenza):", ("Posizioni", "A3"): "Strumento",
                   ("Controllo", "A18"): "TOTALE", ("Versamenti", "A3"): "Data"}},
}


@test("T12 Excel: ogni xlsx ha i fogli attesi, le celle di ancoraggio e almeno le formule di oggi")
def t_excel_struttura():
    from openpyxl import load_workbook
    for rel, attesa in STRUTTURA_XLSX.items():
        wb = load_workbook(os.path.join(SKILLS, rel))
        nome = os.path.basename(rel)
        assert wb.sheetnames == attesa["fogli"], f"{nome}: fogli {wb.sheetnames} ≠ {attesa['fogli']}"
        formule = sum(1 for ws in wb.worksheets for riga in ws.iter_rows() for c in riga
                      if isinstance(c.value, str) and c.value.startswith("="))
        assert formule >= attesa["formule"], f"{nome}: {formule} formule, attese almeno {attesa['formule']}"
        for (foglio, cella), testo in attesa["ancore"].items():
            assert str(wb[foglio][cella].value).strip() == testo, f"{nome}: {foglio}!{cella} = {wb[foglio][cella].value!r}, atteso {testo!r}"
        for ws in wb.worksheets:
            for riga in ws.iter_rows():
                for c in riga:
                    if isinstance(c.value, str) and c.value.startswith("="):
                        assert "#REF!" not in c.value and "#NAME?" not in c.value, f"{nome}: {ws.title}!{c.coordinate} = {c.value}"
    assert len(STRUTTURA_XLSX) == 6 == sum(1 for _ in __import__("glob").glob(os.path.join(SKILLS, "*", "assets", "*.xlsx"))), \
        "un xlsx nuovo o rimosso: aggiornare STRUTTURA_XLSX"


@test("Excel previdenziali: foglio Coefficienti con la tabella 2027-2028 del decreto, nessuna cella con il biennio vecchio")
def t_coefficienti_excel_2027():
    from openpyxl import load_workbook
    for skill, nome in (("it-pianificazione", "proiezione-pensione.xlsx"),
                        ("it-pianificazione-autonomi", "proiezione-pensione-autonomi.xlsx")):
        wb = load_workbook(asset(skill, nome))
        c = wb["Coefficienti"]
        tabella = {c[f"A{r}"].value: (c[f"B{r}"].value, c[f"C{r}"].value) for r in range(5, 20)}
        assert tabella == DECRETO_COEFF_2027, (nome, tabella)
        assert "2027-2028" in c["A1"].value and "16 ottobre 2026" in c["A2"].value, (nome, c["A1"].value, c["A2"].value)
        vecchie = [f"{ws.title}!{x.coordinate}" for ws in wb.worksheets for riga in ws.iter_rows() for x in riga
                   if isinstance(x.value, str) and re.search(r"2025-2026|2025-26|20 novembre 2024|1,5-2,2%", x.value)]
        assert not vecchie, f"{nome}: celle con il biennio o l'intervallo vecchio: {vecchie}"


@test("T12 Excel: Riepilogo del pianificatore e Patrimonio del cruscotto letti dal ricalcolo, tracker con cache uguali al ricalcolo")
def t_excel_valori_sentinella():
    from openpyxl import load_workbook
    ricalcolati = xlsx_ricalcolati()
    # pianificatore: la riconciliazione del Riepilogo ricostruita dai fogli a monte
    orig = asset("it-pianificazione-obiettivi", "pianificatore-obiettivi.xlsx")
    wb = load_workbook(ricalcolati[orig], data_only=True)
    r, o, par = wb["Riepilogo"], wb["Obiettivi"], wb["Parametri"]
    versamenti = sum(o[f"I{k}"].value or 0 for k in range(5, 15))
    assert abs(r["B5"].value - versamenti) < 0.01 and abs(r["B5"].value - o["I16"].value) < 0.01, (r["B5"].value, versamenti)
    assert r["B6"].value == par["B5"].value == 1200 and abs(r["B7"].value - (1200 - versamenti)) < 0.01
    assert r["B8"].value == ("Sostenibile" if r["B7"].value >= 0 else "NON sostenibile")
    per_priorita = {p: sum((o[f"I{k}"].value or 0) for k in range(5, 15) if o[f"G{k}"].value == p)
                    for p in ("essenziale", "importante", "desiderabile")}
    assert abs(r["B12"].value - per_priorita["essenziale"]) < 0.01 and abs(r["B14"].value - per_priorita["desiderabile"]) < 0.01
    # revisione T12: anche il totale «importante», e le tre priorità che ricompongono i versamenti
    assert abs(r["B13"].value - per_priorita["importante"]) < 0.01, (r["B13"].value, per_priorita)
    assert abs(r["B12"].value + r["B13"].value + r["B14"].value - r["B5"].value) < 0.01
    assert abs(r["B18"].value - sum(o[f"F{k}"].value or 0 for k in range(5, 15))) < 0.01 and r["B18"].value == 5000
    # cruscotto, modello consegnato: senza debiti il netto coincide con le attività e le quote sommano a 1
    orig = asset("it-revisione", "cruscotto-patrimoniale.xlsx")
    pat = load_workbook(ricalcolati[orig], data_only=True)["Patrimonio"]
    attivita = sum(pat[f"B{k}"].value or 0 for k in range(6, 14))
    passivita = sum(pat[f"B{k}"].value or 0 for k in range(17, 19))
    assert pat["B14"].value == attivita == 64000 and pat["B19"].value == passivita and pat["B21"].value == attivita - passivita
    assert abs(sum(pat[f"C{k}"].value for k in range(6, 14)) - 1) < 1e-9, "le quote sul netto devono sommare a 1"
    assert abs(pat["C6"].value - 40000 / 64000) < 1e-9
    # revisione T12: con passività a zero il modello non distingue netto e attività. La variante con
    # un mutuo (B17), un altro debito (B18) e una voce in B12 vincola netto = attività − passività,
    # quote sul netto (sommano a più di 1) e il totale delle attività esteso a B6:B13.
    tmp = tempfile.mkdtemp()
    try:
        wb = load_workbook(orig)
        wb["Patrimonio"]["B17"], wb["Patrimonio"]["B18"], wb["Patrimonio"]["B12"] = 20000, 5000, 1000
        variante = os.path.join(tmp, "debiti.xlsx")
        wb.save(variante)
        (ricalcolata,) = ricalcolatore().ricalcola([variante], os.path.join(tmp, "out"))
        v = load_workbook(ricalcolata, data_only=True)["Patrimonio"]
        assert (v["B14"].value, v["B19"].value, v["B21"].value) == (65000, 25000, 40000), \
            (v["B14"].value, v["B19"].value, v["B21"].value)
        assert abs(v["C6"].value - 1) < 1e-9 and abs(v["C12"].value - 1000 / 40000) < 1e-9, (v["C6"].value, v["C12"].value)
        assert abs(sum(v[f"C{k}"].value for k in range(6, 14)) - 65000 / 40000) < 1e-9, "quote non calcolate sul netto"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # tracker: le cache consegnate coincidono col ricalcolo, salvo le celle volatili (TODAY)
    import math
    orig = asset("it-revisione", "tracker-secchielli.xlsx")
    formule = load_workbook(orig)
    cache, nuovo = load_workbook(orig, data_only=True), load_workbook(ricalcolati[orig], data_only=True)
    confrontate, diverse = 0, []
    for ws in formule.worksheets:
        for riga in ws.iter_rows():
            for c in riga:
                if not (isinstance(c.value, str) and c.value.startswith("=")) or any(v in c.value.upper() for v in VOLATILI):
                    continue
                a, b = cache[ws.title][c.coordinate].value, nuovo[ws.title][c.coordinate].value
                confrontate += 1
                numeri = all(isinstance(x, (int, float)) for x in (a, b))
                if not (a == b or (numeri and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9))):
                    diverse.append(f"{ws.title}!{c.coordinate}: {a!r} → {b!r}")
    assert confrontate >= 139 and not diverse, (confrontate, diverse[:3])


# Valori chiusi sui default (seed 42). Cambiano se cambia la meccanica, ma anche se cambiano i parametri
# normativi di netto-pensione.py (scaglioni, detrazioni, addizionali, contributi) o la serie
# rendimenti-storici.csv con la CPI (montecarlo-pensione e ponte-pensione: vale anche per
# PROB_PONTE_DEFAULT e il capitale necessario). Si aggiornano insieme al dato, seguendo il «Calendario»
# del README, e la modifica va detta nel changelog.
MC_PENSIONE_MEDIANA_DEFAULT = 169_205
NETTO_TASSO_NETTO_MEDIANA_DEFAULT = 0.9693


@test("T12 --json previdenziali: chiavi e valori chiusi di montecarlo-pensione, netto-pensione e ponte-pensione")
def t_json_previdenziali():
    P = lambda n: asset("it-pianificazione", n)
    tmp = tempfile.mkdtemp()
    try:
        j = os.path.join(tmp, "x.json")
        rc, out = run_script(P("montecarlo-pensione.py"), "--json", j)
        assert rc == 0, out[-300:]
        mc = json.load(open(j, encoding="utf-8"))
        assert set(mc) >= {"montante_fp", "rendita_fp", "pensione_inps_lorda", "ral_finale", "anni", "tasso_sostituzione_lordo", "prob_target", "target"}, sorted(mc)
        assert mc["montante_fp"]["mediana"] == MC_PENSIONE_MEDIANA_DEFAULT, mc["montante_fp"]
        assert mc["montante_fp"]["p10"] < mc["montante_fp"]["mediana"] < mc["montante_fp"]["p90"]
        assert mc["rendita_fp"]["mediana"] == round(mc["montante_fp"]["mediana"] * 0.05), mc["rendita_fp"]
        assert abs(mc["tasso_sostituzione_lordo"]["mediana"] - (21000 + mc["rendita_fp"]["mediana"]) / 45000) < 1e-3
        assert euro(out, "mediana simulata") == MC_PENSIONE_MEDIANA_DEFAULT, "lo stdout e il JSON devono dire la stessa mediana"
        rc, out = run_script(P("netto-pensione.py"), "--json", j)
        assert rc == 0, out[-300:]
        ne = json.load(open(j, encoding="utf-8"))
        mediana = next(s for s in ne["scenari"] if s["nome"] == "mediana")
        assert mediana["tasso_sostituzione_netto"] == NETTO_TASSO_NETTO_MEDIANA_DEFAULT, mediana
        assert abs(mediana["pensione_netta_totale"] - (ne["netto_pensione_inps"] + mediana["rendita_netta"])) < 0.01
        assert mediana["tasso_sostituzione_netto"] > mediana["tasso_sostituzione_lordo"], "il netto batte il lordo"
        rc, out = run_script(P("ponte-pensione.py"), "--json", j)
        assert rc == 0, out[-300:]
        po = json.load(open(j, encoding="utf-8"))
        assert po["probabilita_successo"] == 0.2107 and round(po["probabilita_successo"] * 100, 1) == PROB_PONTE_DEFAULT, po
        assert po["capitale_necessario"]["85%"] < po["capitale_necessario"]["95%"], po["capitale_necessario"]
        assert po["capitale_necessario"] == {"85%": 53167.0, "95%": 58619.0}, po["capitale_necessario"]
        assert po["rita"]["rata_lorda"] == 50000 and po["rita"]["aliquota"] == 0.105 and po["anni_ponte"] == 7
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("T12 rami avanzati: curvatura del glide path, buffer del decumulo, coefficiente a età frazionaria, sensibilità al PIL")
def t_rami_avanzati():
    motore = _modulo_obiettivi("motore_bootstrap.py")
    # CURVATURA 0,5: a metà finestra la frazione trattenuta supera quella lineare (sqrt(0,5) > 0,5)
    lin, curva = motore.frazioni_glide(10, 10, 1.0), motore.frazioni_glide(10, 10, 0.5)
    assert abs(lin[5] - 0.5) < 1e-9 and abs(curva[5] - 0.5 ** 0.5) < 1e-9 and curva[5] > lin[5], (lin[5], curva[5])
    assert all(c >= l for c, l in zip(curva, lin)) and curva[0] == lin[0] == 1.0
    gp = asset("it-pianificazione-obiettivi", "glidepath-obiettivi.py")
    tmp = tempfile.mkdtemp()
    try:
        g_lin = json.load(open(_json_di(gp, "--json", os.path.join(tmp, "l.json")), encoding="utf-8"))
        g_cur = json.load(open(_json_di(gp, "--set", "CURVATURA=0.5", "--json", os.path.join(tmp, "c.json")), encoding="utf-8"))
        lungo_l = next(o for o in g_lin["obiettivi"] if o["nome"].startswith("Lungo"))["quota_azionaria"]
        lungo_c = next(o for o in g_cur["obiettivi"] if o["nome"].startswith("Lungo"))["quota_azionaria"]
        # a 3 anni dalla scadenza (indice 17 su orizzonte 20, finestra di 7): lineare 0,65 × 3/7 ≈ 0,279, curva 0,65 × sqrt(3/7) ≈ 0,426
        assert abs(lungo_l[17] - 0.65 * 3 / 7) < 1e-3 and lungo_c[17] > lungo_l[17] and abs(lungo_c[17] - 0.65 * (3 / 7) ** 0.5) < 1e-3
        assert g_cur["curvatura"] == 0.5 and any("curvatura" in sc for sc in g_cur["scarti_dal_foglio"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # decumulo: il buffer cambia davvero i percorsi (0 contro 2 anni), probabilità in [0, 1]
    dec = _modulo_obiettivi("decumulo-obiettivi.py")
    p0, f0, _ = dec.monte_carlo(dec.PRELIEVO_ANNUO_REALE, 0)
    p2, f2, _ = dec.monte_carlo(dec.PRELIEVO_ANNUO_REALE, 2)
    assert 0 < p0 <= 1 and 0 < p2 <= 1 and (p0, f0) != (p2, f2), (p0, p2)
    # proiezione-inps: coefficiente interpolato sui dodicesimi e tabella di sensibilità monotona nel PIL
    pi = _modulo_previdenza("proiezione-inps.py")
    assert abs(pi.coeff_vigente(67.5) - (pi.COEFF_VIGENTI[67] + pi.COEFF_VIGENTI[68]) / 2) < 1e-12
    assert pi.coeff_vigente(67) == pi.COEFF_VIGENTI[67] and pi.coeff_vigente(80) == pi.COEFF_VIGENTI[71] and pi.coeff_vigente(50) == pi.COEFF_VIGENTI[57]
    rc, out = run_script(asset("it-pianificazione", "proiezione-inps.py"))
    assert rc == 0 and "COEFF_ESPLICITO impostato" not in out, out[-300:]
    righe = [r for r in out.split("SENSIBILITÀ")[1].splitlines() if re.match(r"\s+\d+,\d%\s", r)]
    tabella = [[_da_it(x) for x in re.findall(r"(\d+,\d)%", r)] for r in righe]
    assert len(tabella) == 3 and all(len(r) == 4 for r in tabella), tabella
    for col in range(1, 4):
        assert tabella[0][col] < tabella[1][col] < tabella[2][col], f"colonna {col}: il tasso deve crescere col PIL {tabella}"
    for r in tabella:
        assert r[1] > r[2] > r[3], f"a parità di PIL, più riduzione dei coefficienti → tasso più basso {r}"


def _json_di(script, *args):
    """Lancia lo script e ritorna il percorso del JSON scritto (l'argomento dopo --json)."""
    rc, out = run_script(script, *args)
    assert rc == 0, out[-300:]
    return args[list(args).index("--json") + 1]


@test("T12 fixture realistiche: BOM, unità «(EUR)» e segno «-» nello storico del fondo, estratto INPS con xmlns")
def t_fixture_realistiche():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    quote, nav, vers = m.leggi_storico_fondo(os.path.join(FIXTURES, "storico-fondo-bom-unita-segno.csv"))
    assert quote == {"FONDO TEST COMPARTO AZIONARIO": 125.0, "FONDO TEST COMPARTO OBBLIGAZIONARIO": 150.0}, quote
    assert nav["FONDO TEST COMPARTO AZIONARIO"][1] == 10.4 and nav["FONDO TEST COMPARTO OBBLIGAZIONARIO"][1] == 5.2, nav
    assert vers[2025] == {"iscritto": 1000.0, "azienda": 0.0, "TFR": 1000.0}, dict(vers[2025])
    anag, righe = m.leggi_estratto_inps(os.path.join(FIXTURES, "estratto-inps-xmlns.xml"))
    assert anag["Cognome"] == "ROSSI" and len(righe) == 2 and sum(r["settimane"] for r in righe) == 104, (anag, righe)
    rc, out = run_script(asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-xmlns.xml"),
                         os.path.join(FIXTURES, "storico-fondo-bom-unita-segno.csv"), "--anonimo")
    assert rc == 0 and "MONTANTE FONDO: ≈ € 2.080" in out and "\ufeff" not in out, out[-500:]
    # il BOM davanti alla prima intestazione non deve far perdere la colonna della data
    assert "colonne non riconosciute" not in out


def tabella_test():
    """Tabella Markdown per il README: per ogni strumento del plugin (script, Excel, CSV) i test che lo
    esercitano, cioè quelli che nominano il file, direttamente o tramite un helper o una costante."""
    import ast
    from collections import Counter
    sorgente = open(os.path.abspath(__file__), encoding="utf-8").read()
    albero = ast.parse(sorgente)
    linee = sorgente.splitlines()

    def segmento(nodo):
        # le righe intere del nodo: ast.get_source_segment rispezza tutto il file a ogni chiamata, e su
        # migliaia di nodi costava decine di secondi (oltre il minuto sulla CI Windows)
        return "\n".join(linee[nodo.lineno - 1:nodo.end_lineno])

    funzioni, costanti = {}, {}   # nome → (nome del test o None, sorgente); costante → sorgente
    for nodo in albero.body:
        if isinstance(nodo, ast.FunctionDef):
            nome = next((d.args[0].value for d in nodo.decorator_list
                         if isinstance(d, ast.Call) and getattr(d.func, "id", "") == "test" and d.args), None)
            funzioni[nodo.name] = (nome, segmento(nodo))
        elif isinstance(nodo, ast.Assign):
            for t in nodo.targets:
                if isinstance(t, ast.Name):
                    costanti[t.id] = segmento(nodo)
    strumenti = []
    for skill in sorted(os.listdir(SKILLS)):
        cartella = os.path.join(SKILLS, skill, "assets")
        if os.path.isdir(cartella):
            for f in sorted(os.listdir(cartella)):
                if f.endswith((".py", ".xlsx", ".csv")) and (f != "motore_bootstrap.py" or skill == "it-pianificazione"):
                    strumenti.append((f"{skill}/assets/{f}", f))

    # per ogni funzione, una volta sola: gli identificatori che nomina e le funzioni che chiama
    # (cercarli con una regex per ogni strumento e ogni simbolo costava decine di secondi)
    parole = {fn: set(re.findall(r"\w+", src)) for fn, (_, src) in funzioni.items()}
    chiamate = {fn: set(re.findall(r"\b(\w+)\(", src)) for fn, (_, src) in funzioni.items()}

    righe = ["| Strumento | Test che lo esercitano |", "|---|---|"]
    for rel, base in strumenti:
        simboli = {c for c, src in costanti.items() if base in src}
        toccano = {fn for fn, (nome, src) in funzioni.items() if base in src or parole[fn] & simboli}
        for _ in range(3):   # chiusura: chi chiama un helper che tocca il file tocca il file
            helper = {fn for fn in toccano if funzioni[fn][0] is None}
            toccano |= {fn for fn in funzioni if chiamate[fn] & helper}
        nomi = Counter(funzioni[fn][0].split(":")[0] for fn in toccano if funzioni[fn][0])
        totale = sum(nomi.values())
        voci = [f"{n} ×{k}" if k > 1 else n for n, k in sorted(nomi.items())]
        righe.append(f"| `{rel}` | {totale}: " + "; ".join(voci[:6]) + (" …" if len(voci) > 6 else "") + " |")
    return "\n".join(righe)


@test("T12 README: la tabella strumenti ↔ test è quella generata dal runner (--tabella-test)")
def t_tabella_test():
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--tabella-test"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr[-300:]
    generata = r.stdout.strip()
    assert generata.startswith("| Strumento | Test che lo esercitano |"), generata[:200]
    righe = generata.splitlines()[2:]
    assert len(righe) >= 20, f"solo {len(righe)} strumenti"
    senza = [r for r in righe if "| 0: " in r]
    assert not senza, f"strumenti senza alcun test: {senza}"
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    marcatore = "<!-- generata con: python tests/run_tests.py --tabella-test -->"
    assert marcatore in readme, "README senza la tabella strumenti ↔ test"
    nel_readme = readme.split(marcatore)[1].strip().split("\n\n")[0].strip()
    assert nel_readme == generata, ("la tabella del README è diversa da quella generata: "
                                    "rigenerarla con python tests/run_tests.py --tabella-test")


@test("runner: --only/--skip filtrano i test per sottostringa del nome")
def t_filtro():
    me = os.path.abspath(__file__)
    r = subprocess.run([sys.executable, me, "--only", "freshness"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    # conta la selezione, non l'esito: quel test scade per design con i marcatori, e qui non deve fermare la CI
    # delle PR, che lo esclude apposta (issue #72)
    assert re.search(r"(?m)^[01]/1 test passati", r.stdout), r.stdout[-400:]
    assert "freshness fiscale" in r.stdout
    r = subprocess.run([sys.executable, me, "--skip", "freshness", "--only", "igiene"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    attesi = sum(1 for v in globals().values() if getattr(v, "__test__", False)
                 and "igiene" in v.__nome__.lower() and "freshness" not in v.__nome__.lower())
    assert f"{attesi}/{attesi} test passati" in r.stdout, r.stdout[-400:]
    assert "freshness" not in r.stdout
    r = subprocess.run([sys.executable, me, "--only", "nome-inesistente"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode != 0, "nessun test selezionato deve essere un errore, non un verde vuoto"


@test("runner: la tabella dello stato dei dati normativi elenca i file obbligati con la scadenza")
def t_tabella_dati_normativi():
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--tabella-freshness"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr[-300:]
    assert r.stdout.startswith("| File | Verificato | Valido fino a |"), r.stdout[:200]
    for rel in OBBLIGATI_FRESHNESS:
        assert f"| `{rel}` |" in r.stdout, f"{rel} assente dalla tabella"


# Il nome non contiene la parola del filtro: la CI delle PR lancia la suite con --skip su quella parola,
# e questo test deve girare lì (la tabella dipende dai marcatori, non dalla data di oggi).
@test("igiene: la tabella «Stato dei dati normativi» del README è quella generata dal runner")
def t_tabella_dati_normativi_readme():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    marcatore = "<!-- generata con: python tests/run_tests.py --tabella-freshness -->"
    assert marcatore in readme, "README senza la tabella dello stato dei dati normativi"
    nel_readme = readme.split(marcatore)[1].strip().split("\n\n")[0].strip()
    assert nel_readme == tabella_freshness(), ("la tabella del README è diversa da quella generata: "
                                               "rigenerarla con python tests/run_tests.py --tabella-freshness")


# ═══════════════════════ T14: authoring, documentazione e packaging ═══════════════════════

def _frontmatter(path):
    """(frontmatter, corpo) di un file Markdown: il frontmatter è tra i primi due «---»."""
    testo = open(path, encoding="utf-8").read()
    assert testo.startswith("---\n"), f"{path}: manca il frontmatter"
    _, fm, corpo = testo.split("---\n", 2)
    return fm, corpo


def _yaml_stretto(fm, nome):
    """Il sottoinsieme di YAML che usiamo, controllato senza dipendenze: chiave: valore, con i
    valori che contengono «: » o « #» tra virgolette doppie (un parser stretto come PyYAML
    altrimenti li rifiuta), e mappe indentate di due spazi. Restituisce {chiave: valore}."""
    out, padre = {}, None
    for riga in fm.splitlines():
        if not riga.strip():
            continue
        m = re.fullmatch(r"( {2})?([a-z][\w-]*):(?: (.*))?", riga)
        assert m, f"{nome}: riga non valida nel frontmatter «{riga[:60]}»"
        rientro, chiave, valore = m.groups()
        if valore is None:
            assert not rientro, f"{nome}: mappa annidata oltre il primo livello ({chiave})"
            padre = chiave
            out[chiave] = {}
            continue
        if valore.startswith('"'):
            assert re.fullmatch(r'"[^"\\]*"', valore), f"{nome}: {chiave} tra virgolette malformato"
            valore = valore[1:-1]
        else:
            assert ": " not in valore and " #" not in valore and not re.match(r"[\[\]{}>|*&!%@`'\"]", valore), \
                f"{nome}: il valore di {chiave} va tra virgolette doppie (YAML stretto)"
            # revisione T14: senza PyYAML in CI, «version: 0.20» passava come stringa; YAML la legge 0.2
            assert valore.lower() not in ("null", "~", "yes", "no", "on", "off"), f"{nome}: {chiave}: {valore!r} è ambiguo in YAML"
            if re.fullmatch(r"[-+]?\d+(\.\d*)?([eE][-+]?\d+)?", valore):
                valore = float(valore) if any(c in valore for c in ".eE") else int(valore)
            valore = {"true": True, "false": False}.get(valore, valore)
        if rientro:
            assert padre, f"{nome}: {chiave} indentato senza una mappa"
            out[padre][chiave] = valore
        else:
            padre = None
            out[chiave] = valore
    try:  # se PyYAML c'è, conferma con il parser vero
        import yaml
        assert yaml.safe_load(fm) == out, f"{nome}: PyYAML legge il frontmatter in modo diverso"
    except ImportError:
        pass
    return out


@test("T14 skill: description entro 1.024 caratteri, YAML stretto, metadata.version uguale a README e CHANGELOG")
def t_frontmatter_skill():
    # F023: sei description oltre 1.024 caratteri e «: » non quotati, che un parser YAML stretto
    # (quello dell'upload di skill fuori da Claude Code) rifiuta; nessuna versione per skill;
    # 202 righe di «Note per l'iterazione» caricate nel contesto a ogni uso della skill.
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    tabella = dict(re.findall(r"\| `(it-[\w-]+)` \| ✅ v([\d.]+)", readme))
    changelog = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    for skill in sorted(os.listdir(SKILLS)):
        fm, corpo = _frontmatter(os.path.join(SKILLS, skill, "SKILL.md"))
        d = _yaml_stretto(fm, skill)
        assert set(d) <= {"name", "description", "metadata", "when_to_use", "license"}, f"{skill}: chiavi {sorted(d)}"
        assert d["name"] == skill, f"{skill}: name {d['name']!r}"
        assert 200 <= len(d["description"]) <= 1024, f"{skill}: description di {len(d['description'])} caratteri"
        assert re.search(r"\bNON\b", d["description"]), f"{skill}: la description dichiara cosa non copre"
        ver = d["metadata"].get("version", "")
        assert re.fullmatch(r"\d+\.\d+", ver), f"{skill}: metadata.version {ver!r} (stringa «0.x»)"
        assert tabella.get(skill) == ver, f"{skill}: README dice v{tabella.get(skill)}, il frontmatter {ver}"
        sezione = changelog.split(f"\n### {skill}\n")[1]
        assert re.match(r"\s*#### v" + re.escape(ver) + r"\b", sezione), f"{skill}: CHANGELOG senza la voce v{ver} in testa"
        assert not re.search(r"^#{2,4} Note per|In quest'iterazione|Questa è la versione|^- \*?\*?v0\.\d+", corpo, re.M), \
            f"{skill}: note d'iterazione nel SKILL.md"
        # revisione T14: ogni asset della skill è spiegato nei Riferimenti (le note spostate in CHANGELOG
        # erano l'unico posto che descriveva ponte-pensione, netto-pensione, tracker e generatore dell'IPS)
        riferimenti = corpo.split("\n## Riferimenti")[1] if "\n## Riferimenti" in corpo else ""
        cartella_assets = os.path.join(SKILLS, skill, "assets")
        if os.path.isdir(cartella_assets):
            for f in sorted(os.listdir(cartella_assets)):
                if f.endswith((".py", ".xlsx")) and f != "motore_bootstrap.py":
                    assert f"assets/{f}" in riferimenti, f"{skill}: assets/{f} non è nei Riferimenti"
    # ricongiunzione e totalizzazione non sono gestite: fuori dai trigger, dichiarate escluse; il riscatto della
    # laurea dalla T13 sì (riscatto-laurea.py), quindi è un trigger e non più un'esclusione
    d = _yaml_stretto(_frontmatter(os.path.join(SKILLS, "it-pianificazione", "SKILL.md"))[0], "it-pianificazione")
    trigger, esclusioni = d["description"].split("NON copre")
    assert not re.search(r"ricongiunzione|totalizzazione", trigger), "it-pianificazione: trigger non gestiti"
    assert all(x in esclusioni for x in ("ricongiunzione", "totalizzazione")), esclusioni
    assert "riscatto della laurea" in trigger and "riscatto" not in esclusioni, (trigger[-300:], esclusioni)


@test("T14 comandi: alias sottili delle skill, uno per skill e come nel README")
def t_comandi_alias():
    # F057: i 6 comandi duplicavano a mano i workflow delle skill (già divergenti) ed entravano
    # tra gli strumenti che Claude può invocare da solo.
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    uso = dict(re.findall(r"^/([\w-]+)\s+→ (it-[\w-]+)", readme, re.M))
    cartella = os.path.join(ROOT, "commands")
    visti = {}
    for nome in sorted(os.listdir(cartella)):
        fm, corpo = _frontmatter(os.path.join(cartella, nome))
        d = _yaml_stretto(fm, f"commands/{nome}")
        comando = nome[:-3]
        assert d.get("disable-model-invocation") is True, \
            f"/{comando}: disable-model-invocation: true (Claude carica la skill, non il comando)"
        assert d.get("argument-hint", "").startswith("["), f"/{comando}: argument-hint"
        assert len(d.get("description", "")) <= 250, f"/{comando}: description lunga"
        skill = re.findall(r"`(it-[\w-]+)`", corpo)
        assert skill and len(set(skill)) == 1, f"/{comando}: deve rimandare a una sola skill, trovate {set(skill)}"
        assert os.path.isfile(os.path.join(SKILLS, skill[0], "SKILL.md")), f"/{comando}: skill {skill[0]} inesistente"
        assert "$ARGUMENTS" in corpo, f"/{comando}: senza $ARGUMENTS"
        assert len([r for r in corpo.splitlines() if r.strip()]) <= 4, f"/{comando}: non è un alias sottile"
        assert uso.get(comando) == skill[0], f"README: /{comando} → {uso.get(comando)}, il comando → {skill[0]}"
        visti[skill[0]] = comando
    assert set(visti) == set(os.listdir(SKILLS)), f"skill senza comando: {set(os.listdir(SKILLS)) - set(visti)}"


@test("T14 manifest: nessun campo sconosciuto in plugin.json, upstream in metadata, validate --strict in CI")
def t_manifest_strict():
    # F061: «upstream» al top level è un campo sconosciuto (warning, e rc 1 con --strict).
    # Campi della documentazione ufficiale, plugins-reference, tabella «Fields» (letta il 24/10/2026).
    noti = {"$schema", "name", "displayName", "version", "description", "author", "homepage", "repository",
            "license", "keywords", "metadata", "icon", "documentationUrl", "supportUrl", "privacyPolicyUrl",
            "termsOfServiceUrl", "defaultEnabled", "dependencies", "settings", "userConfig", "types", "channels",
            "skills", "commands", "agents", "hooks", "mcpServers", "lspServers", "outputStyles", "workflows",
            "experimental"}
    pl = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    assert set(pl) <= noti, f"campi sconosciuti in plugin.json: {set(pl) - noti}"
    assert pl["metadata"]["upstream"]["repo"] == "anthropics/financial-services", pl.get("metadata")
    ci = open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8").read()
    assert re.search(r"run: claude plugin validate \. --strict\b", ci), "job validate senza --strict"
    assert "CHANGELOG.md" in open(os.path.join(ROOT, "scripts", "pacchetto.py"), encoding="utf-8").read()


@test("T14 README e CHANGELOG: aggiornamenti spiegati, voce del changelog per la versione del manifest")
def t_changelog_aggiornamenti():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    for atteso in ("claude plugin update wealth-management-it@wm-it", "--scope project", "Enable auto-update",
                   "/reload-plugins", "[CHANGELOG.md](CHANGELOG.md)"):
        assert atteso in readme, f"README: manca «{atteso}»"
    assert "aggiornamenti con un comando" not in readme, "README: l'auto-update è spento di default per questo marketplace"
    assert not re.search(r"^\*\*v0\.\d", readme, re.M), "README: lo storico delle versioni sta in CHANGELOG.md"
    ver = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))["version"]
    changelog = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    versioni = re.findall(r"^## (v[\d.]+|Non rilasciato)", changelog, re.M)
    assert f"v{ver}" in versioni, f"CHANGELOG.md senza la voce v{ver} del manifest"
    assert versioni.index(f"v{ver}") <= 1 and versioni[0] in ("Non rilasciato", f"v{ver}"), \
        f"CHANGELOG.md: la voce più recente deve essere «Non rilasciato» o v{ver}, trovate {versioni[:3]}"
    assert "## Storia delle skill" in changelog


@test("T14 reference: indice delle sezioni nelle reference di almeno 100 righe")
def t_indici_reference():
    # F066: 21 reference da 100 righe in su senza indice; Claude ne legge l'inizio per decidere dove andare.
    for f in sorted(glob.glob(os.path.join(SKILLS, "*", "references", "*.md"))):
        testo = open(f, encoding="utf-8").read()
        if testo.count("\n") < 100:
            continue
        rel = os.path.relpath(f, SKILLS)
        assert "\n## Indice\n" in testo, f"{rel}: manca «## Indice»"
        h2, in_codice = [], False
        for r in testo.split("\n"):
            if r.startswith("```"):
                in_codice = not in_codice
            elif not in_codice and r.startswith("## ") and r != "## Indice":
                h2.append(r[3:].strip())
        voci = re.findall(r"^- (.+)$", testo.split("\n## Indice\n")[1].split("\n## ")[0], re.M)
        assert voci == h2, f"{rel}: l'indice non corrisponde alle sezioni ({len(voci)} voci, {len(h2)} sezioni)"
        assert testo.index("\n## Indice\n") < testo.index("\n## " + h2[0] + "\n"), f"{rel}: l'indice va prima delle sezioni"


@test("T14 postura e fonti: leve come scenari in skill e reference, certificati e compensazione come nella norma")
def t_postura_fonti_t14():
    # Revisione T14: la rilettura del § 2.6 aveva corretto le skill ma non le reference condivise, e
    # nessun test ne vincolava l'esito; idem la verifica del § 2.7 sui certificati.
    pian = open(os.path.join(SKILLS, "it-pianificazione", "SKILL.md"), encoding="utf-8").read()
    auto = open(os.path.join(SKILLS, "it-pianificazione-autonomi", "SKILL.md"), encoding="utf-8").read()
    for nome, testo in (("it-pianificazione", pian), ("it-pianificazione-autonomi", auto)):
        passo5 = testo.split("### Step 5")[1].split("\n## ")[0]
        assert "scenari" in passo5 and "Raccomandazioni" not in passo5.split("\n")[0], f"{nome}: Step 5 come scenari"
        assert "raccomandazioni d'azione" not in testo.lower() and "Raccomandazioni d'azione" not in testo, nome
    p1 = next(r for r in pian.splitlines() if "Pattern P1" in r)
    assert "non un importo consigliato" in p1, p1
    vietate = ("Massimizzare contributo deducibile", "fino a saturarlo", "Praticamente impossibile fare di meglio",
               "DEVE versare", "A: fondo, sempre", "quasi sempre la scelta", "opportunità prioritaria",
               "prima di raccomandare", "raddoppia tipicamente")
    for cartella, _, files in os.walk(SKILLS):
        for f in files:
            if f.endswith(".md"):
                testo = open(os.path.join(cartella, f), encoding="utf-8").read()
                for v in vietate:
                    assert v not in testo, f"{os.path.relpath(os.path.join(cartella, f), SKILLS)}: «{v}»"
                assert not re.search(r"skill v0\.\d|\bv0\.\d+ non ", testo), f"{f}: versione di skill superata nel testo"
    imp = open(asset("it-tax-optimization", "importa-estratto-broker.py"), encoding="utf-8").read()
    assert "vendere per caricare" not in imp and "venderle caricherebbe lo zainetto" in imp
    assert "ponte-pensione.py" in pian.split("### Step 5")[1] and "4-bis" in pian and "Uscita anticipata e RITA" in pian
    # § 2.7 e revisione T14: le cinque lettere dell'art. 68 c. 5 e l'eccezione dei certificati protetti
    tax = open(os.path.join(SKILLS, "it-tax-optimization", "SKILL.md"), encoding="utf-8").read()
    riga = next(r for r in tax.splitlines() if r.startswith("| **Reddito diverso**"))
    for atteso in ("lett. c, c-bis, c-ter, c-quater, c-quinquies", "art. 68 c. 4 e 5", "capitale protetto", "art. 44 c. 2 lett. c n. 2",
                   "dal 2027 art. 46 c. 2 lett. b n. 2"):
        assert atteso in riga, f"riga dei redditi diversi senza «{atteso}»"
    ips = open(asset("it-revisione", "genera-ips.py"), encoding="utf-8").read()
    marcatore = ips.split("# Verificato: 2026-10 — plus ETF")[1].split("POLICY_FISCALITA = [")[0]
    verificato, fuori = marcatore.split("# Fuori dal marcatore")
    assert "certificat" not in verificato and "Non verificata" not in ips, "certificati dentro il marcatore"
    assert "capitale protetto" in fuori and "c, c-bis, c-ter, c-quater e" in verificato, marcatore


@test("pacchetto: lo zip per Cowork contiene solo il plugin, nome = versione del manifest")
def t_pacchetto():
    import zipfile
    script = os.path.join(ROOT, "scripts", "pacchetto.py")
    ver = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))["version"]
    tmp = tempfile.mkdtemp()
    try:
        rc, out = run_script(script, "--out", tmp, "--tag", f"v{ver}", cwd=ROOT)
        assert rc == 0, out[-400:]
        zpath = os.path.join(tmp, f"wealth-management-it-v{ver}.zip")
        assert os.path.exists(zpath), f"zip atteso: {zpath}; presenti: {os.listdir(tmp)}"
        nomi = zipfile.ZipFile(zpath).namelist()
        radice = "wealth-management-it/"
        assert all(n.startswith(radice) for n in nomi), "tutto deve stare sotto wealth-management-it/"
        for atteso in (radice + ".claude-plugin/plugin.json", radice + "README.md", radice + "CHANGELOG.md",
                       radice + "LICENSE", radice + "NOTICE",  # Apache-2.0 §4: licenza e attribuzione
                       radice + "commands/pensione.md",
                       radice + "skills/it-tax-optimization/SKILL.md",
                       radice + "skills/it-pianificazione/assets/proiezione-inps.py"):
            assert atteso in nomi, f"manca {atteso}"
        for vietato in ("/tests/", "/.github/", "/.remember/", "__pycache__", ".DS_Store",
                        "/.git/", "/scripts/", "/dist/", "/ordini/"):
            assert not any(vietato in n for n in nomi), f"nello zip non deve esserci {vietato}"
        # il tag deve coincidere con la versione del manifest
        rc, out = run_script(script, "--out", tmp, "--tag", "v9.9.9", cwd=ROOT)
        assert rc != 0 and "9.9.9" in out, "tag ≠ manifest deve fallire citando le versioni"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═══════════════════════════════ RUNNER ═══════════════════════════════

def seleziona(tests, only, skip):
    """Filtra i test per sottostringa (case-insensitive) del nome dichiarato."""
    def nome(fn):
        return fn.__nome__.lower()
    if only:
        tests = [fn for fn in tests if any(o.lower() in nome(fn) for o in only)]
    if skip:
        tests = [fn for fn in tests if not any(k.lower() in nome(fn) for k in skip)]
    return tests


def main():
    import argparse
    for flusso in (sys.stdout, sys.stderr):   # ✅ e ❌ anche su una console Windows in cp1252
        try:
            flusso.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Test suite del plugin wealth-management-it.")
    ap.add_argument("--only", action="append", metavar="NOME",
                    help="esegui solo i test il cui nome contiene NOME (ripetibile)")
    ap.add_argument("--skip", action="append", metavar="NOME",
                    help="salta i test il cui nome contiene NOME (ripetibile)")
    ap.add_argument("--tabella-freshness", action="store_true",
                    help="stampa la tabella Markdown dello stato dei dati normativi (per il README) ed esce")
    ap.add_argument("--tabella-test", action="store_true",
                    help="stampa la tabella Markdown strumenti ↔ test (per il README) ed esce")
    args = ap.parse_args()
    if args.tabella_freshness:
        print(tabella_freshness())
        sys.exit(0)
    if args.tabella_test:
        print(tabella_test())
        sys.exit(0)

    print("=" * 74)
    print("TEST SUITE — wealth-management-it")
    print("=" * 74)
    tests = [v for v in globals().values() if getattr(v, "__test__", False)]
    tests = seleziona(tests, args.only, args.skip)
    if not tests:
        print("Nessun test selezionato: controlla --only/--skip.")
        sys.exit(2)
    for fn in tests:
        fn()
    ok = sum(1 for _, esito, _ in RISULTATI if esito)
    saltati = sum(1 for _, esito, _ in RISULTATI if esito is None)
    eseguiti = len(RISULTATI) - saltati
    for nome, esito, dett in RISULTATI:
        if esito is None:
            print(f"  ⏭️  {nome} — saltato: {dett}")
            continue
        print(("  ✅ " if esito else "  ❌ ") + nome)
        if not esito:
            print("       → " + dett)
    print("-" * 74)
    print(f"{ok}/{eseguiti} test passati" + (f", {saltati} saltati" if saltati else ""))
    sys.exit(0 if ok == eseguiti else 1)


if __name__ == "__main__":
    main()
