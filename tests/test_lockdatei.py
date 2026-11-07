"""Lockdatei: vollständig, mit Prüfsummen und passend zu den direkten Abhängigkeiten in requirements.txt."""
import os
import re

WURZEL = os.path.join(os.path.dirname(__file__), "..")


def _pins(name):
    pins = {}
    for z in open(os.path.join(WURZEL, name), encoding="utf-8"):
        m = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([^\s\;]+)", z)
        if m:
            pins[m.group(1).lower().replace("_", "-")] = m.group(2)
    return pins


def test_direkte_pins_in_der_lockdatei():
    direkt, lock = _pins("requirements.txt"), _pins("requirements.lock")
    abweichend = {k: (v, lock.get(k)) for k, v in direkt.items() if lock.get(k) != v}
    assert not abweichend, f"requirements.lock neu erzeugen (docs/einrichtung.md): {abweichend}"


def test_jedes_paket_mit_pruefsumme():
    text = open(os.path.join(WURZEL, "requirements.lock"), encoding="utf-8").read()
    bloecke = re.split(r"\n(?=[A-Za-z0-9_.-]+==)", text)
    pakete = [b for b in bloecke if re.match(r"[A-Za-z0-9_.-]+==", b)]
    assert len(pakete) == len(_pins("requirements.lock")) >= 10
    assert all("--hash=sha256:" in b for b in pakete)


def test_workflows_installieren_nur_aus_der_lockdatei():
    for name in ("ci.yml", "taeglich.yml", "aaii.yml"):
        text = open(os.path.join(WURZEL, ".github", "workflows", name), encoding="utf-8").read()
        zeilen = [z for z in text.splitlines() if "pip install" in z]
        assert zeilen, name
        for z in zeilen:
            assert "--require-hashes" in z and "requirements.lock" in z and "--no-build-isolation" in z, (name, z)


def test_psycopg_und_binaerpaket_gleiche_version():
    lock = _pins("requirements.lock")
    assert lock["psycopg"] == lock["psycopg-binary"]
