# -*- coding: utf-8 -*-
"""
backend/src/data/subsidies.json faylını docs/akia/ qovluğundakı AKİA mənbələrindən qurur.

Mənbələr (yalnız bunlar oxunur, heç nə əl ilə əlavə edilmir):
  - Bağçılıq subsidiyası qaydaları.xlsx      (Ümumi, İşğaldan azad edilmiş ərazilər, Naxçıvan MR, Məhsul subsidiyası)
  - Birillik və istixanada ... qaydaları.xlsx (Birilliklər əkin subsidiyası, Birilliklər üzrə məhsul)
  - Heyvandarlıq subsidiyası qaydaları.xlsx
  - Müasir nəsil istixanalara dəstək.pdf      (istixana növləri üzrə texniki tələblər)
  - Sərhədyanı rayonlar və kəndlər.xlsx       (sərhədyanı rayonlar və onların inzibati ərazi dairələri)
  - İxtisaslaşmış intensiv heyvandarlıq / Yarımintensiv qoyunçuluq EKTİS PDF-ləri (EKTİS tələbləri)

Şəxsi məlumat yoxdur. Sərhədyanı faylındakı obyekt identifikasiya nömrələri götürülmür.
Bölgə mətnləri rayon siyahısına çevrilir. Tanınmayan rayon adı olarsa skript xəta ilə dayanır.

İşə salma (investor-portal qovluğundan):
  python -I scripts/gen_subsidies.py
Tələb: openpyxl, pdfplumber
"""
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

import openpyxl
import pdfplumber

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "akia"
OUT = ROOT / "backend" / "src" / "data" / "subsidies.json"

F_BAG = "Bağçılıq subsidiyası qaydaları.xlsx"
F_BIR = "Birillik və istixanada becərilən bitkilər üzrə əkin və məhsul subsidiyası qaydaları.xlsx"
F_HEY = "Heyvandarlıq subsidiyası qaydaları.xlsx"
F_IST = "Müasir nəsil istixanalara dəstək.pdf"
F_SER = "Sərhədyanı rayonlar və kəndlər.xlsx"
F_EKTIS_INT = "İxtisaslaşmış_intensiv_heyvandarlıq_EKTİS_24.11.2026.pdf"
F_EKTIS_QOY = "Yarımintensiv_qoyunçuluq_-_EKTİS_məlumatları_24.11.2026.pdf"

# ----------------------------------------------------------------------------------------
# Coğrafiya. Rayon adları xəritə faylı (rayonlar.geojson) ilə eynidir.
# 14 iqtisadi rayon: 7 iyul 2021-ci il, 1386 nömrəli Fərman.
# "KTN investor siyahı.xlsx" (Ümumi siyahı) faylındakı 64 rayon-iqtisadi rayon cütü ilə tutuşdurulub:
# fərq yoxdur. O faylda olmayan 10 rayon: Bakı, Sumqayıt, Gəncə, Naftalan, Xocalı, Şuşa, Xankəndi,
# Kəlbəcər, Laçın, Şirvan.
# ----------------------------------------------------------------------------------------
ECON = {
    "Bakı": ["Bakı"],
    "Abşeron-Xızı": ["Abşeron", "Xızı", "Sumqayıt"],
    "Dağlıq Şirvan": ["Ağsu", "İsmayıllı", "Qobustan", "Şamaxı"],
    "Gəncə-Daşkəsən": ["Daşkəsən", "Goranboy", "Göygöl", "Samux", "Gəncə", "Naftalan"],
    "Qarabağ": ["Ağcabədi", "Ağdam", "Bərdə", "Füzuli", "Xocalı", "Xocavənd", "Şuşa", "Tərtər", "Xankəndi"],
    "Qazax-Tovuz": ["Ağstafa", "Gədəbəy", "Qazax", "Şəmkir", "Tovuz"],
    "Quba-Xaçmaz": ["Quba", "Qusar", "Xaçmaz", "Şabran", "Siyəzən"],
    "Lənkəran-Astara": ["Astara", "Cəlilabad", "Lənkəran", "Lerik", "Masallı", "Yardımlı"],
    "Mərkəzi Aran": ["Ağdaş", "Göyçay", "Kürdəmir", "Ucar", "Yevlax", "Zərdab", "Mingəçevir"],
    "Mil-Muğan": ["Beyləqan", "İmişli", "Saatlı", "Sabirabad"],
    "Şəki-Zaqatala": ["Balakən", "Qax", "Qəbələ", "Oğuz", "Zaqatala", "Şəki"],
    "Şərqi Zəngəzur": ["Cəbrayıl", "Kəlbəcər", "Laçın", "Qubadlı", "Zəngilan"],
    "Şirvan-Salyan": ["Biləsuvar", "Hacıqabul", "Neftçala", "Salyan", "Şirvan"],
    "Naxçıvan": ["Babək", "Culfa", "Kəngərli", "Ordubad", "Sədərək", "Şahbuz", "Şərur", "Naxçıvan"],
}
ALL = [r for lst in ECON.values() for r in lst]
RAYON2ECON = {r: e for e, lst in ECON.items() for r in lst}
NMR = ECON["Naxçıvan"]
# İşğaldan azad edilmiş ərazilər: KTN-in verdiyi siyahı (03.12.2026). Mənbə fayllarında yoxdur.
#   tam: rayonun bütün ərazisi; qismən: yalnız rayonun işğaldan azad edilmiş kəndləri.
#   Ağcabədi və Bərdə daxil deyil.
LIBERATED_FULL = ["Kəlbəcər", "Laçın", "Qubadlı", "Zəngilan", "Cəbrayıl", "Şuşa", "Xankəndi", "Xocalı", "Xocavənd"]
LIBERATED_PARTIAL = ["Ağdam", "Füzuli", "Tərtər"]
LIBERATED_SOURCE = "KTN tərəfindən verilmiş siyahı (03.12.2026)"
NOTE_LIB_PART = "Rayonun yalnız işğaldan azad edilmiş kəndlərinə aiddir"
NOTE_LIB_EXCL = "Rayonun işğaldan azad edilmiş kəndləri istisna olmaqla"
# Dağlıq rayonlar üzrə qeydlər (kartof, tərəvəz): siyahı yoxdur, hər rayonda şərtlə göstərilir.
NOTE_MOUNT = "Dağlıq ərazilərdə"
NOTE_MOUNT_EXCL = "Dağlıq ərazilər istisna olmaqla"
NEGATE = {NOTE_LIB_PART: NOTE_LIB_EXCL, NOTE_MOUNT: NOTE_MOUNT_EXCL}
# Boş yer: elave_qaydalar[id=serhedyani-kendler].aid_qeydler = [] (rəsmi siyahı gələndə doldurulur,
# skript yenidən işə salınanda köhnə subsidies.json-dan saxlanılır).
# İşğaldan azad edilmiş ərazilərə bağlı qeydlər bolge.dinamik saxlayır: səhifə rayonları
# cografiya.isgaldan_azad-dan özü hesablayır. Siyahı boş olsa, qeyd "yoxlanilmali" olur.
MISSING_LIBERATED = "İşğaldan azad edilmiş ərazilərin siyahısı mənbələrdə yoxdur"


def negate(note):
    """Qismən şərtin əksi: 'digər' qeyd həmin rayonda qalan əraziyə aiddir."""
    if note in NEGATE:
        return NEGATE[note]
    return (note[7:] if note.startswith("Yalnız ") else note) + " istisna olmaqla"

# Mənbələrdəki yazılış fərqləri -> xəritədəki ad
ALIAS = {"astar": "Astara", "lənkaran": "Lənkəran", "neftaçala": "Neftçala", "ücar": "Ucar",
         "bakı şəhəri": "Bakı", "naxçıvan mr": None}

TR = str.maketrans({"ə": "e", "Ə": "e", "ı": "i", "İ": "i", "I": "i", "ö": "o", "Ö": "o", "ü": "u",
                    "Ü": "u", "ğ": "g", "Ğ": "g", "ş": "s", "Ş": "s", "ç": "c", "Ç": "c"})


def fold(s):
    s = unicodedata.normalize("NFC", str(s))
    return re.sub(r"[^a-z0-9]+", " ", s.translate(TR).lower()).strip()


FOLD2RAYON = {fold(r): r for r in ALL}
FOLD2RAYON.update({fold(k): v for k, v in ALIAS.items() if v})
FOLD2ECON = {fold(e): e for e in ECON}

WARNINGS = []


def clean(v):
    if v is None:
        return None
    s = re.sub(r"[ \t ]+", " ", str(v).replace("\r", "")).strip()
    s = re.sub(r"\s*\n\s*", " ", s)
    return s or None


def num(v):
    """Rəqəm: 8000, '2 000', '0,30', '800 /' -> float/int. Rəqəm deyilsə None."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else float(v)
    s = str(v).strip().rstrip("/").strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if re.fullmatch(r"\d+(\.\d+)?", s):
        f = float(s)
        return int(f) if f.is_integer() else f
    return None


def read_sheet(ws):
    """Birləşdirilmiş xanaların dəyərini aşağı/sağa yayır. {setir: {sutun_herfi: deyer}} qaytarır."""
    grid = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None and str(c.value).strip() != "":
                grid.setdefault(c.row, {})[c.column_letter] = c.value
    for rng in ws.merged_cells.ranges:
        tl = ws.cell(rng.min_row, rng.min_col).value
        if tl is None:
            continue
        for r in range(rng.min_row, rng.max_row + 1):
            for col in range(rng.min_col, rng.max_col + 1):
                letter = openpyxl.utils.get_column_letter(col)
                grid.setdefault(r, {}).setdefault(letter, tl)
    return grid


# ----------------------------------------------------------------------------------------
# Bölgə mətni -> rayon siyahısı
# ----------------------------------------------------------------------------------------
def region(text, ctx):
    """Qaytarır: dict(metn, tip, rayonlar, qismen, qeyd). tip: hamisi | siyahi | diger | yoxlanilmali"""
    t = clean(text)
    out = dict(metn=t, tip="siyahi", rayonlar=[], qismen={}, qeyd=None)
    if not t:
        out.update(tip="hamisi", rayonlar=list(ALL))
        return out
    f = fold(t)
    if "butun" in f:
        out.update(tip="hamisi", rayonlar=list(ALL))
        return out
    if re.fullmatch(r"(diger (erazil\w*|rayon\w*))", f):
        out["tip"] = "diger"            # bacı qeydlər bilindikdən sonra doldurulur
        return out
    if f in ("nmr", "naxcivan mr", "naxcivan mr si uzre"):
        out["rayonlar"] = list(NMR)
        return out
    if "isgaldan azad" in f:
        if f.startswith("qarabag ve serqi zengezur") or f.startswith("isgaldan azad"):
            out.update(tip="yoxlanilmali", qeyd=MISSING_LIBERATED, dinamik=dict(elave=["isgaldan_azad"]))
            return out
    if f == "qarabag iqtisadi rayonunun diger erazileri":
        # Qarabağ iqtisadi rayonu - işğaldan azad edilmiş ərazilər
        out.update(tip="yoxlanilmali", qeyd=MISSING_LIBERATED,
                   dinamik=dict(iqtisadi="Qarabağ", cix=["isgaldan_azad"]))
        return out

    found, unresolved = [], []
    s = t
    # "X rayonunun A və B kəndlərinə" -> qismən
    for m in re.finditer(r"([A-ZÇƏĞİÖŞÜ][\wəğıöşüçİ]+) rayonunun ([^,]+?) (kənd\w*)", s):
        ray = FOLD2RAYON.get(fold(m.group(1)))
        if not ray:
            unresolved.append(m.group(1))
            continue
        found.append(ray)
        out["qismen"][ray] = "Yalnız " + clean(m.group(2)) + (" kəndləri" if m.group(3).startswith("kəndlər") else " kəndi")
    s = re.sub(r"([A-ZÇƏĞİÖŞÜ][\wəğıöşüçİ]+) rayonunun ([^,]+?) kənd\w*", " ", s)
    # "(22 rayon- " / "(15 rayon)" və ümumi sözlər
    s = re.sub(r"İxtisaslaşmış rayonlar üzrə", " ", s)
    s = re.sub(r"\(\s*\d+\s*rayon\s*-?\)?", " ", s)
    # iqtisadi rayonlar (uzundan qısaya)
    for e in sorted(ECON, key=len, reverse=True):
        if e in ("Bakı", "Naxçıvan"):
            continue
        pat = re.compile(re.escape(e), re.I)
        if pat.search(s):
            found += ECON[e]
            s = pat.sub(" ", s)
    if re.search(r"Naxçıvan MR|NMR", s):
        found += NMR
        s = re.sub(r"Naxçıvan MR(-sı)?( üzrə)?|NMR", " ", s)
    s = s.replace("habelə", ",")
    for w in ["iqtisadi rayonları", "iqtisadi rayonu", "İqtisadi Rayonu", "İqtisadi rayonları", "rayonlarında",
              "rayonlarına", "rayonları", "şəhərində", "şamil edilir", "üzrə", ".", ")", "("]:
        s = s.replace(w, " ")
    for tok in re.split(r",| və ", s):
        tok = clean(tok)
        if not tok:
            continue
        ray = FOLD2RAYON.get(fold(tok))
        if ray:
            found.append(ray)
        else:
            unresolved.append(tok)
    if unresolved:
        raise SystemExit(f"[XƏTA] {ctx}: tanınmayan bölgə adı {unresolved!r} (mətn: {t!r})")
    out["rayonlar"] = sorted(set(found), key=ALL.index)
    return out


def resolve_diger(records):
    """'Digər rayonlar/ərazilər' = bütün rayonlar - eyni vərəqdə eyni bitki üzrə sadalanan bölgələr."""
    for r in records:
        b = r["bolge"]
        if b["tip"] != "diger":
            continue
        b["diger"] = True
        sib, unknown, sib_ids = set(), [], []
        for o in records:
            if o is r or o["menbe"]["vereq"] != r["menbe"]["vereq"] or o["bitki"] != r["bitki"]:
                continue
            if o["bolge"].get("diger"):                       # başqa "digər" qeyd bacı sayılmır
                continue
            if o["bolge"]["tip"] in ("siyahi", "yoxlanilmali"):
                sib |= set(o["bolge"]["rayonlar"])
                sib_ids.append(o["id"])
            if o["bolge"].get("dinamik") and o["bolge"]["qeyd"] not in unknown:
                unknown.append(o["bolge"]["qeyd"])
        if not sib_ids:
            raise SystemExit(f"[XƏTA] {r['id']}: 'digər' bölgə üçün bacı qeyd tapılmadı")
        if unknown:
            # Çıxılmalı bölgələrdən biri rəsmi siyahıdan asılıdır: "digər" də ondan asılı olur
            b.update(tip="yoxlanilmali", rayonlar=[], dinamik=dict(cix_qeydler=sib_ids),
                     qeyd="Eyni bitki üzrə ayrıca sadalanan bölgələrdən başqa rayonlar; müəyyən edilə bilmir: "
                          + "; ".join(unknown))
            continue
        # Bacı qeydin qismən rayonları çıxılmır: orada "digər" qeyd qalan əraziyə aiddir
        sib_part, full = {}, set()
        for o in records:
            if o["id"] in sib_ids:
                full |= {x for x in o["bolge"]["rayonlar"] if x not in o["bolge"]["qismen"]}
                for x, note in o["bolge"]["qismen"].items():
                    sib_part.setdefault(x, negate(note))
        b["rayonlar"] = [x for x in ALL if x not in full]
        b["qismen"] = {x: n for x, n in sib_part.items() if x not in full}
        b["qeyd"] = "Eyni bitki üzrə ayrıca sadalanan bölgələrdən başqa bütün rayonlar"


# ----------------------------------------------------------------------------------------
# Sahə sütunlarının çevrilməsi
# ----------------------------------------------------------------------------------------
def height(v):
    t = clean(v)
    if not t:
        return None
    s = t.replace(" ", "")
    m = re.fullmatch(r"([^\d<>]*)(<|>)(\d+)", s)
    if m:
        return dict(metn=t, min=int(m.group(3)) if m.group(2) == ">" else None,
                    max=int(m.group(3)) if m.group(2) == "<" else None, rayon=FOLD2RAYON.get(fold(m.group(1))) if m.group(1) else None)
    m = re.fullmatch(r"(\d+)-(\d+)", s)
    if m:
        return dict(metn=t, min=int(m.group(1)), max=int(m.group(2)), rayon=None)
    WARNINGS.append(f"Hündürlük tanınmadı: {t!r}")
    return dict(metn=t, min=None, max=None, rayon=None)


def area(v):
    t = clean(v)
    if not t:
        return None, None
    n = num(t)
    if n is not None:
        return n, t
    m = re.match(r"(\d+(?:[.,]\d+)?)", t)
    return (num(m.group(1)) if m else None), t


def irrigation(name):
    f = fold(name)
    if "temin olunmamis" in f:
        return "müasir suvarma yoxdur"
    if "damci suvarma" in f:
        return "damcı suvarma"
    if re.search(r"temin olunmus|temin edilmis", f):
        return "müasir suvarma var"
    return None


# Bitki/heyvan açarı: ada görə, sıralama vacibdir (dar olan əvvəl)
CROPS = [
    ("diger bitkiler", "Digər bitkilər"), ("diger denliler", "Digər dənlilər"), ("diger paxlalilar", "Digər paxlalılar"),
    ("yer findigi", "Yer fındığı"), ("gilemeyve", "Giləmeyvə"), ("tarlaqoruyucu", "Tarlaqoruyucu meşə zolaqları"),
    ("seftali", "Şaftalı, nektarin, ərik"), ("saftali", "Şaftalı, nektarin, ərik"), ("naringi", "Naringi və portağal"),
    ("limon", "Limon və kinkan"), ("qaragile", "Qaragilə"), ("qaragat", "Qarağat"), ("boyurtken", "Böyürtkən"),
    ("moruq", "Moruq"), ("aroniya", "Aroniya"), ("kivi", "Kivi"), ("qizilgul", "Qızılgül"), ("uzum", "Üzüm"),
    ("cay", "Çay"), ("findiq", "Fındıq"), ("nar", "Nar"), ("zeytun", "Zeytun"), ("erik", "Ərik"), ("puste", "Püstə"),
    ("armud", "Armud"), ("alma", "Alma"), ("gilas", "Gilas"), ("xurma", "Xurma"), ("badam", "Badam"), ("qoz", "Qoz"),
    ("sabalid", "Şabalıd"), ("celtik", "Çəltik"), ("qargidali", "Qarğıdalı"), ("dari", "Darı"), ("sorqo", "Sorqo"),
    ("bugda", "Buğda"), ("arpa", "Arpa"), ("zeferan", "Zəfəran"), ("gunebaxan", "Günəbaxan"), ("kartof", "Kartof"),
    ("terevez", "Tərəvəz"), ("bostan", "Bostan bitkiləri"), ("yonca", "Yonca"), ("meyve", "Meyvə"),
    ("pambiq", "Pambıq"), ("tutun", "Tütün"), ("seker cugunduru", "Şəkər çuğunduru"), ("soya", "Soya"),
    ("biyan", "Biyan kökü"),
]


def crop(name):
    f = fold(name)
    for key, label in CROPS:
        if re.search(r"\b" + key + r"\b", f):
            return label
    WARNINGS.append(f"Bitki açarı tapılmadı: {name!r}")
    return clean(re.split(r"[(\-]", name)[0])


def greenhouse_type(name):
    f = fold(name)
    if "istixana" not in f:
        return None
    if "diger polietilen" in f:
        return "Digər polietilen örtüklü"
    gen = "4-cü nəsil" if re.search(r"\b4 cu nesil", f) else "3-cü nəsil" if re.search(r"\b3 cu nesil", f) else None
    cover = "şüşə" if "suse" in f else "polikarbonat" if "polikarbonat" in f else "yüksək keyfiyyətli polietilen" if "polietilen" in f else None
    if not gen or not cover:
        WARNINGS.append(f"İstixana növü tanınmadı: {name!r}")
        return None
    return f"{gen} {cover} örtüklü"


def notes_from(grid, rows, col):
    out = []
    for r in rows:
        v = clean(grid.get(r, {}).get(col))
        if v and fold(v).startswith("qeyd"):
            out.append(v)
    return out


def base_record(rid, kat, ad, vahid, mebleg, fayl, vereq, setir):
    return dict(id=rid, kateqoriya=kat, ad=ad, bitki=None, vahid=vahid, mebleg=mebleg, mebleg_metn=None,
                ekin_dovru=None, ekin_novu=None, suvarma=None, istixana_novu=None,
                bolge=None, yukseklik=None, min_sahe_ha=None, min_sahe_metn=None, min_bas=None,
                ting=None, uygun_olmadiqda_mebleg=None, uygun_olmadiqda_metn=None,
                diger_telebler=None, texniki_telebler=None, qeyd=None, elaqeli_senedler=[], ss=None,
                elave_qaydalar=[],
                rejim="umumi", xeberdarliq=[], menbe=dict(fayl=fayl, vereq=vereq, setir=setir))


# ----------------------------------------------------------------------------------------
# 1. Bağçılıq
# ----------------------------------------------------------------------------------------
def parse_bag():
    wb = openpyxl.load_workbook(SRC / F_BAG, data_only=True)
    recs, notes = [], {}
    layouts = {
        # vərəq: (rejim, sütunlar: ad, dövr, məbləğ, bölgə, hündürlük, sahə, ting, uyğun olmadıqda, digər, qeyd)
        "Ümumi": ("umumi", "B C D E F G H I J K"),
        "İşğaldan azad edilmiş ərazilər": ("azad", "A B C D E F G H I J"),
        "Naxçıvan MR": ("nmr", "A B C D E F G H I J"),
    }
    for sheet, (rejim, cols) in layouts.items():
        ws = wb[sheet]
        g = read_sheet(ws)
        cA, cDov, cM, cB, cH, cS, cT, cU, cD, cQ = cols.split()
        notes[f"{F_BAG}|{sheet}"] = notes_from(g, range(1, ws.max_row + 1), cA)
        for r in range(3, ws.max_row + 1):
            row = g.get(r, {})
            ad, m = clean(row.get(cA)), num(row.get(cM))
            if not ad or m is None or fold(ad).startswith("qeyd"):
                continue
            rec = base_record(f"bag-{rejim}-{r}", "Bağçılıq", ad, "ha", m, F_BAG, sheet, r)
            rec["rejim"] = rejim
            rec["bitki"] = crop(ad)
            rec["ekin_dovru"] = clean(row.get(cDov))
            dm = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d\d) - (\d\d)\.(\d\d)\.(\d\d)", rec["ekin_dovru"] or "")
            if rec["ekin_dovru"] and not dm:
                rec["xeberdarliq"].append(f"Əkin dövrü xanası mənbədə qüsurludur: {rec['ekin_dovru']!r}")
            elif dm and (dm[6], dm[5], dm[4]) <= (dm[3], dm[2], dm[1]):
                rec["xeberdarliq"].append(f"Əkin dövrünün sonu başlanğıcdan əvvəldir: {rec['ekin_dovru']!r}")
            hgt = height(row.get(cH))
            breg = row.get(cB)
            if hgt and hgt.get("rayon"):          # "Lerik<300": bölgə = həmin rayon
                breg = hgt["rayon"]
            if rejim == "nmr" and not clean(breg):
                breg = "NMR"
            rec["bolge"] = region(breg, f"{sheet}!{r}")
            if hgt:
                hgt.pop("rayon", None)
            rec["yukseklik"] = hgt
            rec["min_sahe_ha"], rec["min_sahe_metn"] = area(row.get(cS))
            rec["ting"] = clean(row.get(cT))
            u = clean(row.get(cU))
            rec["uygun_olmadiqda_mebleg"], rec["uygun_olmadiqda_metn"] = num(u), u
            rec["diger_telebler"] = clean(row.get(cD))
            rec["qeyd"] = clean(row.get(cQ))
            recs.append(rec)
    # Ümumi vərəq: birləşmiş "Astara, Lənkəran və Masallı, Lerik" xanası ikinci sətirdə Lerik<300 kimi ayrılıb.
    # Birinci sətirdən Lerik çıxarılır, çünki Lerik üçün ayrıca (hündürlük şərtli) sətir var.
    for rec in recs:
        if rec["rejim"] != "umumi":
            continue
        twins = [o for o in recs if o is not rec and o["rejim"] == "umumi" and o["ad"] == rec["ad"]
                 and o["bolge"]["rayonlar"] == ["Lerik"]]
        if twins and "Lerik" in rec["bolge"]["rayonlar"] and len(rec["bolge"]["rayonlar"]) > 1:
            rec["bolge"]["rayonlar"].remove("Lerik")
            rec["bolge"]["qeyd"] = "Lerik üçün hündürlük şərtli ayrıca sətir var"

    ws = wb["Məhsul subsidiyası"]
    g = read_sheet(ws)
    for r in range(3, ws.max_row + 1):
        row = g.get(r, {})
        ad, m = clean(row.get("B")), num(row.get("C"))
        if not ad or m is None:
            continue
        rec = base_record(f"bag-mehsul-{r}", "Məhsul subsidiyası", ad, "ton", m, F_BAG, "Məhsul subsidiyası", r)
        rec["bitki"] = crop(ad)
        rec["bolge"] = region(row.get("D"), f"Məhsul subsidiyası!{r}")
        rec["diger_telebler"] = clean(row.get("E"))
        rec["qeyd"] = clean(row.get("F"))
        recs.append(rec)
    return recs, notes


# ----------------------------------------------------------------------------------------
# 2. İstixana PDF: növlər üzrə texniki tələblər
# ----------------------------------------------------------------------------------------
GH_HEADINGS = [
    ("4-cü nəsil və daha müasir şüşə örtüklü istixanalar", "4-cü nəsil şüşə örtüklü"),
    ("4-cü nəsil və daha müasir polikarbonat örtüklü istixanalar", "4-cü nəsil polikarbonat örtüklü"),
    ("4-cü nəsil və daha müasir yüksək keyfiyyətli polietilen örtüklü istixanalar", "4-cü nəsil yüksək keyfiyyətli polietilen örtüklü"),
    ("3-cü nəsil şüşə örtüklü istixanalar", "3-cü nəsil şüşə örtüklü"),
    ("3-cü nəsil polikarbonat örtüklü istixanalar", "3-cü nəsil polikarbonat örtüklü"),
    ("3-cü nəsil yüksək keyfiyyətli polietilen örtüklü istixanalar", "3-cü nəsil yüksək keyfiyyətli polietilen örtüklü"),
    ("Digər polietilen örtüklü istixanalar", "Digər polietilen örtüklü"),
]
GH_TITLES = ["Metal konstruksiya və örtük sistemi", "İsitmə sistemi", "Torpaqsız becərmə sistemi",
             "Torpaqlı və ya torpaqsız", "Damlama suvarma və fertiqasiya sistemi", "Soyutma və nəmləndirmə sistemi",
             "Avtomatik ventilyasiya sistemi", "Ventilyasiya sistemi", "Hava dövriyyəsi fanları",
             "Sensorlar və monitorinq sistemi", "Kölgələndirmə pərdələri", "Avtomatik idarəetmə sistemi",
             "Texnoloji avadanlıqlar"]


def parse_greenhouse_pdf():
    with pdfplumber.open(SRC / F_IST) as pdf:
        lines = [ln.strip() for p in pdf.pages for ln in (p.extract_text() or "").splitlines()]
    # 1-ci səhifədəki məbləğ siyahısı (xlsx ilə tutuşdurmaq üçün)
    amounts = {}
    for ln in lines[:15]:
        m = re.match(r"(.+?) istixana(?:lar)? (\d+) azn$", ln)
        if m:
            amounts[m.group(1)] = int(m.group(2))
    idx = [(i, key) for i, ln in enumerate(lines) for h, key in GH_HEADINGS if ln == h]
    if len(idx) != len(GH_HEADINGS):
        raise SystemExit(f"[XƏTA] İstixana PDF: {len(idx)} başlıq tapıldı, {len(GH_HEADINGS)} gözlənilirdi")
    note = next((ln for ln in lines if ln.startswith("Qeyd:")), None)
    out = {}
    for n, (i, key) in enumerate(idx):
        end = idx[n + 1][0] if n + 1 < len(idx) else len(lines)
        body = " ".join(ln for ln in lines[i + 1:end] if not ln.startswith("Qeyd:"))
        body = re.sub(r"\s+", " ", body)
        pos = sorted({m.start() for t in GH_TITLES for m in re.finditer(re.escape(t) + r"\s?[-–]", body)})
        items = []
        if pos:
            for a, b in zip(pos, pos[1:] + [len(body)]):
                chunk = body[a:b].strip()
                parts = re.split(r"\s?[-–]\s?", chunk, maxsplit=1)
                items.append(dict(basliq=parts[0].strip(), metn=parts[1].strip() if len(parts) > 1 else ""))
        else:
            items.append(dict(basliq="Ümumi tələblər", metn=body.strip()))
        hm = re.search(r"minimum hündürlü\w* (\d+(?:\.\d+)?) metr", body)
        out[key] = dict(telebler=items, min_hundurluk_m=num(hm.group(1)) if hm else None)
    return out, amounts, note


# ----------------------------------------------------------------------------------------
# 3. Birillik və istixana bitkiləri
# ----------------------------------------------------------------------------------------
def parse_birillik(gh):
    wb = openpyxl.load_workbook(SRC / F_BIR, data_only=True)
    recs, notes = [], {}
    sheet = "Birilliklər əkin subsidiyası"
    ws = wb[sheet]
    g = read_sheet(ws)
    notes[f"{F_BIR}|{sheet}"] = [clean(x) for x in re.split(r"\n\s*(?=\d\.)", str(g.get(107, {}).get("B", ""))) if clean(x) and clean(x) != "Qeyd:"]
    for r in range(3, ws.max_row + 1):
        row = g.get(r, {})
        ad, m = clean(row.get("B")), num(row.get("D"))
        if not ad or m is None or fold(ad).startswith("qeyd"):
            continue
        gtype = greenhouse_type(ad)
        kat = "İstixana" if gtype else "Birillik bitkilər"
        rec = base_record(f"bir-ekin-{r}", kat, ad, "ha", m, F_BIR, sheet, r)
        rec["ss"] = num(row.get("A"))       # mənbədəki S/S (bənd) nömrəsi; qeyd 6 "1-34-cü bənd"ə istinad edir
        rec["bitki"] = crop(ad)
        rec["ekin_novu"] = clean(row.get("C"))
        rec["suvarma"] = irrigation(ad)
        breg = row.get("E")
        if re.search(r"dağlıq rayonlarda və naxçıvan", ad, re.I):
            # Dağlıq rayonların siyahısı yoxdur: hər rayonda "dağlıq ərazilərdə" şərti ilə, NMR-da şərtsiz
            rec["bolge"] = dict(
                metn="Dağlıq rayonlar və Naxçıvan MR", tip="siyahi", rayonlar=list(ALL),
                qismen={x: NOTE_MOUNT for x in ALL if x not in NMR},
                qeyd="Naxçıvan MR-da bütün ərazidə, digər rayonlarda yalnız dağlıq ərazilərdə",
            )
        else:
            rec["bolge"] = region(breg, f"{sheet}!{r}")
        rec["diger_telebler"] = clean(row.get("F"))
        rec["qeyd"] = clean(row.get("G"))
        if gtype:
            rec["istixana_novu"] = gtype
            info = gh.get(gtype)
            if not info:
                raise SystemExit(f"[XƏTA] {sheet}!{r}: istixana növü PDF-də yoxdur: {gtype}")
            rec["texniki_telebler"] = gtype      # cografiya yox, "istixana_novleri" bölməsinə açar
            if info["min_hundurluk_m"]:
                rec["diger_telebler"] = (rec["diger_telebler"] + "; " if rec["diger_telebler"] else "") + \
                    f"İstixananın minimum hündürlüyü {str(info['min_hundurluk_m']).replace('.', ',')} m"
            rec["elaqeli_senedler"].append(F_IST)
        recs.append(rec)

    sheet = "Birilliklər üzrə məhsul"
    ws = wb[sheet]
    g = read_sheet(ws)
    notes[f"{F_BIR}|{sheet}"] = notes_from(g, range(1, ws.max_row + 1), "A")
    for r in range(3, ws.max_row + 1):
        row = g.get(r, {})
        ad, m = clean(row.get("B")), num(row.get("C"))
        if not ad or m is None or fold(ad).startswith("qeyd"):
            continue
        rec = base_record(f"bir-mehsul-{r}", "Məhsul subsidiyası", ad, "ton", m, F_BIR, sheet, r)
        rec["bitki"] = crop(ad)
        rec["suvarma"] = irrigation(ad)
        rec["bolge"] = region(row.get("D"), f"{sheet}!{r}")
        rec["diger_telebler"] = clean(row.get("E"))
        rec["qeyd"] = clean(row.get("F"))
        recs.append(rec)
    return recs, notes


# ----------------------------------------------------------------------------------------
# 4. Heyvandarlıq
# ----------------------------------------------------------------------------------------
UNIT = {"ton": "ton", "baş": "baş", "ədəd": "ədəd", "kq": "kq", "min ədəd": "min ədəd"}


def parse_heyvandarliq():
    wb = openpyxl.load_workbook(SRC / F_HEY, data_only=True)
    sheet = wb.sheetnames[0]
    ws = wb[sheet]
    g = read_sheet(ws)
    recs = []
    for r in range(3, ws.max_row + 1):
        row = g.get(r, {})
        istiq, ad, vahid, ms = clean(row.get("B")), clean(row.get("C")), clean(row.get("D")), clean(row.get("F"))
        if not ad or not ms:
            continue
        mm = re.match(r"([\d\s.,]+)\s*manat/(.+)$", ms)
        if not mm:
            raise SystemExit(f"[XƏTA] {sheet}!{r}: məbləğ tanınmadı: {ms!r}")
        m = num(mm.group(1))
        if vahid not in UNIT or clean(mm.group(2)) != vahid:
            raise SystemExit(f"[XƏTA] {sheet}!{r}: vahid uyğunsuzluğu {vahid!r} / {ms!r}")
        rec = base_record(f"hey-{r}", "Heyvandarlıq", ad, vahid, m, F_HEY, sheet, r)
        rec["bitki"] = istiq
        rec["mebleg_metn"] = ms
        cond = clean(row.get("G"))
        rec["diger_telebler"] = cond
        if cond and re.search(r"Yalnız Naxçıvan Muxtar Respublikasında", cond):
            rec["bolge"] = region("NMR", f"{sheet}!{r}")
            rec["bolge"]["metn"] = "Yalnız Naxçıvan MR"
        else:
            rec["bolge"] = region(None, f"{sheet}!{r}")
        if cond:
            mb = re.search(r"(\d+) (?:baş )?və ya daha artıq", cond)
            rec["min_bas"] = int(mb.group(1)) if mb else None
            mo = re.search(r"(\d+) ha və ya daha çox örüş", cond)
            if mo:
                rec["min_sahe_ha"] = int(mo.group(1))
                rec["min_sahe_metn"] = f"{mo.group(1)} ha örüş-otlaq"
            if re.search(r"ixtisaslaşmış intensiv", cond, re.I):
                rec["elaqeli_senedler"].append(F_EKTIS_INT)
            if re.search(r"yarım-?intensiv qoyunçuluq", cond, re.I):
                rec["elaqeli_senedler"].append(F_EKTIS_QOY)
        recs.append(rec)
    return recs


# ----------------------------------------------------------------------------------------
# 5. EKTİS PDF-ləri: bölmə və tələb siyahısı (heç bir şəxsi məlumat yoxdur, yalnız forma sahələri)
# ----------------------------------------------------------------------------------------
def parse_ektis(fname):
    with pdfplumber.open(SRC / fname) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        tables = [t for p in pdf.pages for t in p.extract_tables()]
    lines = text.splitlines()
    title = clean(" ".join(lines[:2]))
    sections = {m.group(1): clean(m.group(2)) for m in re.finditer(r"(?m)^(\d+)\. (.+)$", text)}
    items = []
    for t in tables:
        for row in t[1:]:
            cells = [clean(c) for c in row if clean(c)]
            if not cells or not re.fullmatch(r"\d+(\.\d+)*", cells[0]):
                continue
            no = cells[0]
            items.append(dict(no=no, bolme=sections.get(no.split(".")[0]), melumat=cells[1] if len(cells) > 1 else None,
                              min_teleb=(cells[2] if len(cells) > 2 and cells[2] not in ("—", "-") else None)))
    return dict(fayl=fname, basliq=title, bendler=items)


# ----------------------------------------------------------------------------------------
# 6. Sərhədyanı rayonlar və kəndlər
# ----------------------------------------------------------------------------------------
def parse_border():
    wb = openpyxl.load_workbook(SRC / F_SER, data_only=True)
    ws = wb[wb.sheetnames[0]]
    out = {}
    header = {c.column: clean(c.value) for c in ws[2] if clean(c.value)}
    for col, name in header.items():
        ray = FOLD2RAYON.get(fold(name))
        if not ray:
            raise SystemExit(f"[XƏTA] Sərhədyanı: tanınmayan rayon {name!r}")
        # Rayonun 3 sütunu: identifikasiya nömrəsi (götürülmür), İƏD adı, məqsədli istifadə növü
        vil = []
        for r in range(4, ws.max_row + 1):
            v = clean(ws.cell(r, col + 1).value)
            if v and v not in vil:
                vil.append(v)
        out[ray] = vil
    return out


# ----------------------------------------------------------------------------------------
# 7. Birillik vərəqinin qeydlərindən əlavə qaydalar (cəmə qatılmır, yalnız göstərilir)
# ----------------------------------------------------------------------------------------
def extra_rules(records, notes, official):
    bir_notes = notes.get(f"{F_BIR}|Birilliklər əkin subsidiyası", [])

    def note(n):
        t = next((x for x in bir_notes if x.startswith(f"{n}.")), None)
        if not t:
            raise SystemExit(f"[XƏTA] Birillik vərəqində {n}-ci qeyd tapılmadı")
        return t

    ekin = [r for r in records if r["menbe"]["vereq"] == "Birilliklər əkin subsidiyası"]
    rules = []

    # Qeyd 1: sığortalanmalı bitkilər və 7 ha
    t1 = note(1)
    crops = [c for c in ["Buğda", "Arpa", "Qarğıdalı", "Günəbaxan", "Çəltik"] if c.lower() in t1.lower()]
    m7 = re.search(r"minimum ölçüsü (\d+) hektar", t1)
    if len(crops) != 5 or not m7:
        raise SystemExit("[XƏTA] Qeyd 1 gözlənilən formada deyil")
    rules.append(dict(
        id="sigorta-min-sahe", metn=t1, menbe=dict(fayl=F_BIR, vereq="Birilliklər əkin subsidiyası", qeyd=1),
        bitkiler=crops, sahe_ha=int(m7.group(1)),
        aid_qeydler=[r["id"] for r in ekin if r["bitki"] in crops],
        cografiya=None, artim=None,
        izah="Mətndə 7 ha sığortalanmalı hər bitki üzrə cəmi əkin sahəsinin minimum ölçüsü kimi verilib. "
             "Subsidiya üçün min sahə kimi tətbiq edilmir (min_sahe_ha boş qalır).",
    ))

    # Qeyd 6: işğaldan azad edilmiş kəndlərdə məskunlaşan sakinlər üçün +50%
    t6 = note(6)
    m50 = re.search(r"(\d+)\s*%\s*artırılmaqla", t6)
    mb = re.search(r"(\d+)-(\d+)-cü bənddə", t6)
    if not m50 or not mb or "yonca" not in t6:
        raise SystemExit("[XƏTA] Qeyd 6 gözlənilən formada deyil")
    lo, hi = int(mb.group(1)), int(mb.group(2))
    rules.append(dict(
        id="azad-kend-sakinleri", metn=t6, menbe=dict(fayl=F_BIR, vereq="Birilliklər əkin subsidiyası", qeyd=6),
        artim=dict(faiz=int(m50.group(1))),
        aid_qeydler=[r["id"] for r in ekin if (r.get("ss") and lo <= r["ss"] <= hi) or r["bitki"] == "Yonca"],
        cografiya="isgaldan_azad",
    ))

    # Qeyd 7: sərhədyanı kəndlər üçün +100 AZN/ha
    t7 = note(7)
    m100 = re.search(r"(\d+) AZN", t7)
    if not m100:
        raise SystemExit("[XƏTA] Qeyd 7 gözlənilən formada deyil")
    rules.append(dict(
        id="serhedyani-kendler", metn=t7, menbe=dict(fayl=F_BIR, vereq="Birilliklər əkin subsidiyası", qeyd=7),
        artim=dict(azn_ha=int(m100.group(1))),
        # Boş yer: rəsmi siyahı gələndə doldurulur (qeyd id-ləri)
        aid_qeydler=list(official["serhedyani_aid_qeydler"]),
        aid_qeydler_bos="Mətndə 'bu Qərarın 2-ci hissəsi' deyilir; hansı qeydləri əhatə etdiyi mənbələrdə göstərilmir",
        cografiya="serhedyani", cografiya_menbe=F_SER,
    ))

    by_id = {r["id"]: r for r in records}
    for rule in rules:
        for rid in rule["aid_qeydler"]:
            if rid not in by_id:
                raise SystemExit(f"[XƏTA] {rule['id']}: naməlum qeyd id {rid!r}")
            by_id[rid].setdefault("elave_qaydalar", []).append(rule["id"])
    return rules


# ----------------------------------------------------------------------------------------
# 8. Rəsmi siyahılar üçün boş yerlər: köhnə subsidies.json-dan saxlanılır
# ----------------------------------------------------------------------------------------
def load_official():
    off = dict(
        isgaldan_azad=dict(
            rayonlar=list(LIBERATED_FULL), qismen_rayonlar=list(LIBERATED_PARTIAL),
            qismen_qeyd=NOTE_LIB_PART, istisna_qeyd=NOTE_LIB_EXCL, kendler={}, menbe=LIBERATED_SOURCE,
        ),
        serhedyani_aid_qeydler=[],
    )
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        ia = old.get("cografiya", {}).get("isgaldan_azad")
        if isinstance(ia, dict):
            off["isgaldan_azad"]["kendler"] = dict(ia.get("kendler") or {})   # kənd səviyyəsi: boş yer
        rule = next((r for r in old.get("elave_qaydalar", []) if r.get("id") == "serhedyani-kendler"), None)
        if rule:
            off["serhedyani_aid_qeydler"] = list(rule.get("aid_qeydler") or [])
    ia = off["isgaldan_azad"]
    names = ia["rayonlar"] + ia["qismen_rayonlar"] + list(ia["kendler"])
    assert not set(ia["rayonlar"]) & set(ia["qismen_rayonlar"]), "rayon həm tam, həm qismən"
    bad = [n for n in names if n not in ALL]
    if bad:
        raise SystemExit(f"[XƏTA] Rəsmi siyahıda xəritədə olmayan rayon adı: {bad}")
    return off


def official_list(name, official):
    """(rayonlar, qismen) qaytarır; siyahı boşdursa None."""
    if name == "isgaldan_azad":
        ia = official["isgaldan_azad"]
        full = list(ia["rayonlar"])
        part = {r: ia["qismen_qeyd"] for r in ia["qismen_rayonlar"] if r not in full}
        part.update({r: "Yalnız " + ", ".join(v) + " kəndləri" for r, v in ia["kendler"].items() if r not in full and v})
        return (full + list(part), part) if (full or part) else None
    raise SystemExit(f"[XƏTA] naməlum siyahı {name}")


def resolve_dynamic(records, official):
    """bolge.dinamik olan qeydlərin rayonlarını rəsmi siyahılardan hesablayır (səhifədəki məntiqin eynisi)."""
    by_id = {r["id"]: r for r in records}
    done = {}

    def solve(r, stack=()):
        d = r["bolge"].get("dinamik")
        if not d:
            return set(r["bolge"]["rayonlar"]), dict(r["bolge"]["qismen"])
        if r["id"] in done:
            return done[r["id"]]
        if r["id"] in stack:
            raise SystemExit(f"[XƏTA] dövri istinad: {r['id']}")
        res, qismen = set(d.get("baza", [])), {}
        if d.get("iqtisadi"):
            res |= set(ECON[d["iqtisadi"]])
        ok = True
        for name in d.get("elave", []):
            got = official_list(name, official)
            if got is None:
                ok = False
                continue
            res |= set(got[0])
            qismen.update(got[1])
        for name in d.get("cix", []):
            got = official_list(name, official)
            if got is None:
                ok = False
                continue
            res -= set(r_ for r_ in got[0] if r_ not in got[1])   # qismən rayonlar tam çıxılmır
            for x, note in got[1].items():
                if x in res:
                    qismen.setdefault(x, negate(note))
        if d.get("cix_qeydler"):
            res, full = set(ALL), set()
            for sid in d["cix_qeydler"]:
                sub = solve(by_id[sid], stack + (r["id"],))
                if sub is None:
                    ok = False
                    continue
                full |= {x for x in sub[0] if x not in sub[1]}
                for x, note in sub[1].items():
                    qismen.setdefault(x, negate(note))
            res -= full
            qismen = {x: n for x, n in qismen.items() if x not in full}
        out = (res, qismen) if ok else None
        done[r["id"]] = out
        return out

    for r in records:
        if not r["bolge"].get("dinamik"):
            continue
        got = solve(r)
        if got is None:
            continue                                     # yoxlanilmali qalır
        r["bolge"]["rayonlar"] = sorted(got[0], key=ALL.index)
        r["bolge"]["qismen"] = got[1]
        r["bolge"]["tip"] = "diger" if r["bolge"]["dinamik"].get("cix_qeydler") else "siyahi"
        r["bolge"]["qeyd"] = "Rəsmi siyahı əsasında"


# ----------------------------------------------------------------------------------------
def main():
    official = load_official()
    gh, gh_amounts, gh_note = parse_greenhouse_pdf()
    bag, n1 = parse_bag()
    bir, n2 = parse_birillik(gh)
    hey = parse_heyvandarliq()
    records = bag + bir + hey
    resolve_diger(records)
    resolve_dynamic(records, official)

    # İstixana məbləğləri PDF ilə xlsx arasında üst-üstə düşməlidir
    for rec in records:
        if rec["istixana_novu"]:
            pdf_m = gh_amounts.get(rec["istixana_novu"])
            if pdf_m is not None and pdf_m != rec["mebleg"]:
                raise SystemExit(f"[XƏTA] {rec['id']}: istixana məbləği PDF {pdf_m} ≠ xlsx {rec['mebleg']}")

    # Yoxlamalar
    ids = [r["id"] for r in records]
    assert len(ids) == len(set(ids)), "təkrarlanan id"
    for r in records:
        assert r["bolge"]["rayonlar"] or r["bolge"]["tip"] == "yoxlanilmali", f"{r['id']}: bölgə boşdur"
        bad = [x for x in r["bolge"]["rayonlar"] if x not in ALL]
        assert not bad, f"{r['id']}: {bad}"
        if r["xeberdarliq"]:
            WARNINGS.extend(f"{r['id']}: {w}" for w in r["xeberdarliq"])
    banned = re.compile(r'"(name|org|ids|phone|fin|voen)"\s*:')

    notes = {**n1, **n2}
    rules = extra_rules(records, notes, official)
    if gh_note:
        notes[f"{F_IST}|"] = [gh_note]
    missing = []
    if official_list("isgaldan_azad", official) is None:
        missing.append(MISSING_LIBERATED)
    if not official["serhedyani_aid_qeydler"]:
        missing.append("Sərhədyanı +100 AZN/ha qaydasının hansı subsidiya qeydlərinə aid olduğu mənbələrdə göstərilmir")
    data = dict(
        meta=dict(
            generated=date.today().isoformat(),
            menbe="AKİA",
            muraciet="EKTİS (eagro.az)", elaqe="1652",
            fayllar=[F_BAG, F_BIR, F_HEY, F_IST, F_SER, F_EKTIS_INT, F_EKTIS_QOY],
            kateqoriyalar=["Bağçılıq", "Birillik bitkilər", "İstixana", "Heyvandarlıq", "Məhsul subsidiyası"],
            qeydler=[dict(fayl=k.split("|")[0], vereq=k.split("|")[1] or None, metnler=v) for k, v in notes.items() if v],
            bos_meseleler=missing,
            bos_yerler=("Rəsmi siyahı gələndə yalnız bunlar doldurulur: "
                        "cografiya.isgaldan_azad.kendler ({rayon: [kənd]}), "
                        "elave_qaydalar[serhedyani-kendler].aid_qeydler (qeyd id-ləri)"),
        ),
        elave_qaydalar=rules,
        cografiya=dict(
            iqtisadi_rayonlar=ECON,
            isgaldan_azad=official["isgaldan_azad"],
            naxcivan=NMR,
            serhedyani=parse_border(),
        ),
        istixana_novleri={k: dict(v, mebleg_pdf=gh_amounts.get(k), fayl=F_IST) for k, v in gh.items()},
        senedler=dict(
            intensiv_heyvandarliq=parse_ektis(F_EKTIS_INT),
            yarimintensiv_qoyunculuq=parse_ektis(F_EKTIS_QOY),
        ),
        records=records,
    )
    txt = json.dumps(data, ensure_ascii=False, indent=1)
    if banned.search(txt):
        raise SystemExit("[XƏTA] çıxışda qadağan açar var")
    OUT.write_text(txt, encoding="utf-8")

    from collections import Counter
    print(f"Yazıldı: {OUT.relative_to(ROOT)}  ({len(records)} qeyd, {OUT.stat().st_size // 1024} KB)")
    for k, v in Counter(r["kateqoriya"] for r in records).items():
        print(f"  {k}: {v}")
    print(f"  Sərhədyanı rayon: {len(data['cografiya']['serhedyani'])}")
    for w in WARNINGS:
        print("  [diqqət]", w)


if __name__ == "__main__":
    main()
