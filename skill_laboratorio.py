"""Installa o toglie la skill «laboratorio» di Claude. Non tocca mai una skill con lo stesso nome messa da altri o modificata."""
import hashlib, os, shutil, sys

QUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "skills")
SKILL = os.path.join(BASE, "laboratorio")
SEGNO = "origine-cruscotto-daily.txt"  # impronta del testo installato: dice che la skill è nostra e intatta


def _impronta(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def nostra():
    """True se la cartella contiene solo la nostra skill, non modificata (anche se una copia si è interrotta a metà)"""
    p = os.path.join(SKILL, "SKILL.md")
    try:
        if os.path.islink(SKILL):
            return False
        c = set(os.listdir(SKILL)) - {".DS_Store", SEGNO + ".tmp"}
        if not c:
            return True
        with open(os.path.join(SKILL, SEGNO), encoding="utf-8") as f:
            return c <= {SEGNO, "SKILL.md", "SKILL.md.tmp"} and (not os.path.exists(p) or _impronta(p) in f.read().split())
    except OSError:
        return False


def _metti(nome, corpo):
    p = os.path.join(SKILL, nome)
    try:
        with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            f.write(corpo)
        os.replace(p + ".tmp", p)
    finally:
        if os.path.exists(p + ".tmp"):
            os.remove(p + ".tmp")


def installa(dest, python):
    if os.path.lexists(SKILL) and not nostra():
        return "Skill «laboratorio»: ne hai già una tua (o l'hai modificata), non la tocco."
    with open(os.path.join(QUI, "skill-laboratorio", "SKILL.md"), encoding="utf-8") as f:
        t = f.read()
    t = t.replace("{PYTHON}", python.replace("\\", "/")).replace("{STRUMENTO}", os.path.join(dest, "lab_registro.py").replace("\\", "/"))
    os.makedirs(SKILL, exist_ok=True)
    p, nuova = os.path.join(SKILL, "SKILL.md"), hashlib.sha256(t.encode("utf-8")).hexdigest()
    # prima il segno con l'impronta vecchia e la nuova, poi il testo: se si interrompe, la skill resta riconoscibile
    _metti(SEGNO, "\n".join(([_impronta(p)] if os.path.exists(p) else []) + [nuova]))
    _metti("SKILL.md", t)
    _metti(SEGNO, nuova)
    return "Skill «laboratorio» installata: nelle sessioni nuove di Claude scrivi «metti nel laboratorio ...»."


def rimuovi():
    if not os.path.lexists(SKILL):
        return ""
    if not nostra():
        return "Skill «laboratorio»: è tua o l'hai modificata, la lascio dov'è."
    shutil.rmtree(SKILL)
    return "Skill «laboratorio» tolta."


if __name__ == "__main__":  # installa <cartella del cruscotto> <python> | rimuovi
    print(installa(sys.argv[2], sys.argv[3]) if sys.argv[1] == "installa" else rimuovi())
