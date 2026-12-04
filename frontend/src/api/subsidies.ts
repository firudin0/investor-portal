// Subsidiya kalkulyatoru: subsidies.json tipləri və rayon hesablaması.
// Rayon məntiqi scripts/gen_subsidies.py-dakı resolve_dynamic ilə eynidir: işğaldan azad edilmiş
// ərazilərin siyahısı (cografiya.isgaldan_azad) dəyişəndə səhifə rayonları özü hesablayır.

export type RegionType = "hamisi" | "siyahi" | "diger" | "yoxlanilmali";

export interface RegionDynamic {
  baza?: string[];
  iqtisadi?: string;
  elave?: string[];
  cix?: string[];
  cix_qeydler?: string[];
}

export interface SubsidyRegion {
  metn: string | null;
  tip: RegionType;
  rayonlar: string[];
  qismen: Record<string, string>;
  qeyd: string | null;
  dinamik?: RegionDynamic;
}

export interface Range {
  metn: string;
  min: number | null;
  max: number | null;
}

export interface SubsidyRecord {
  id: string;
  kateqoriya: string;
  ad: string;
  bitki: string;
  vahid: string;
  mebleg: number;
  mebleg_metn: string | null;
  ekin_dovru: string | null;
  ekin_novu: string | null;
  suvarma: string | null;
  istixana_novu: string | null;
  bolge: SubsidyRegion;
  yukseklik: Range | null;
  min_sahe_ha: number | null;
  min_sahe_metn: string | null;
  min_bas: number | null;
  ting: string | null;
  uygun_olmadiqda_mebleg: number | null;
  uygun_olmadiqda_metn: string | null;
  diger_telebler: string | null;
  texniki_telebler: string | null;
  qeyd: string | null;
  elaqeli_senedler: string[];
  elave_qaydalar: string[];
  rejim: "umumi" | "azad" | "nmr";
  xeberdarliq: string[];
  menbe: { fayl: string; vereq: string; setir: number };
}

export interface ExtraRule {
  id: string;
  metn: string;
  artim: { faiz?: number; azn_ha?: number } | null;
  aid_qeydler: string[];
  cografiya: string | null;
  sahe_ha?: number;
  izah?: string;
}

export interface GreenhouseType {
  telebler: { basliq: string; metn: string }[];
  min_hundurluk_m: number | null;
}

export interface SubsidyData {
  meta: {
    generated: string;
    menbe: string;
    muraciet: string;
    elaqe: string;
    kateqoriyalar: string[];
    qeydler: { fayl: string; vereq: string | null; metnler: string[] }[];
    bos_meseleler: string[];
  };
  elave_qaydalar: ExtraRule[];
  cografiya: {
    iqtisadi_rayonlar: Record<string, string[]>;
    isgaldan_azad: {
      rayonlar: string[];
      qismen_rayonlar: string[];
      qismen_qeyd: string;
      istisna_qeyd: string;
      kendler: Record<string, string[]>;
    };
    naxcivan: string[];
    serhedyani: Record<string, string[]>;
  };
  istixana_novleri: Record<string, GreenhouseType>;
  records: SubsidyRecord[];
}

export async function fetchSubsidies(): Promise<SubsidyData> {
  const response = await fetch("/api/subsidies");
  if (!response.ok) throw new Error("subsidies");
  return response.json();
}

export interface ResolvedRegion {
  rayonlar: Set<string>;
  qismen: Record<string, string>;
}

/** Hər qeyd üçün rayon siyahısı; rəsmi siyahıdan asılı olub siyahı boşdursa null (dəqiqləşdirilir). */
export function resolveRegions(data: SubsidyData): Map<string, ResolvedRegion | null> {
  const all = Object.values(data.cografiya.iqtisadi_rayonlar).flat();
  const byId = new Map(data.records.map((r) => [r.id, r]));
  const out = new Map<string, ResolvedRegion | null>();

  const ia = data.cografiya.isgaldan_azad;
  // Qismən şərtin əksi: "digər" qeyd həmin rayonda qalan əraziyə aiddir
  const negate = (note: string): string => {
    if (note === ia.qismen_qeyd) return ia.istisna_qeyd;
    if (note === "Dağlıq ərazilərdə") return "Dağlıq ərazilər istisna olmaqla";
    return `${note.startsWith("Yalnız ") ? note.slice(7) : note} istisna olmaqla`;
  };

  const official = (name: string): ResolvedRegion | null => {
    if (name === "isgaldan_azad") {
      const full = ia.rayonlar ?? [];
      const qismen: Record<string, string> = {};
      for (const r of ia.qismen_rayonlar ?? []) if (!full.includes(r)) qismen[r] = ia.qismen_qeyd;
      for (const [r, v] of Object.entries(ia.kendler ?? {})) {
        if (!full.includes(r) && v.length) qismen[r] = `Yalnız ${v.join(", ")} kəndləri`;
      }
      const list = [...full, ...Object.keys(qismen)];
      return list.length ? { rayonlar: new Set(list), qismen } : null;
    }
    return null;
  };

  const solve = (rec: SubsidyRecord, stack: string[] = []): ResolvedRegion | null => {
    const d = rec.bolge.dinamik;
    if (!d) return { rayonlar: new Set(rec.bolge.rayonlar), qismen: rec.bolge.qismen };
    if (out.has(rec.id)) return out.get(rec.id)!;
    if (stack.includes(rec.id)) return null;
    let res = new Set<string>(d.baza ?? []);
    let qismen: Record<string, string> = {};
    let ok = true;
    if (d.iqtisadi) data.cografiya.iqtisadi_rayonlar[d.iqtisadi]?.forEach((r) => res.add(r));
    for (const name of d.elave ?? []) {
      const got = official(name);
      if (!got) { ok = false; continue; }
      got.rayonlar.forEach((r) => res.add(r));
      Object.assign(qismen, got.qismen);
    }
    for (const name of d.cix ?? []) {
      const got = official(name);
      if (!got) { ok = false; continue; }
      got.rayonlar.forEach((r) => { if (!(r in got.qismen)) res.delete(r); });
      for (const [r, note] of Object.entries(got.qismen)) if (res.has(r) && !(r in qismen)) qismen[r] = negate(note);
    }
    if (d.cix_qeydler?.length) {
      res = new Set(all);
      const full = new Set<string>();
      for (const sid of d.cix_qeydler) {
        const sib = byId.get(sid);
        const got = sib ? solve(sib, [...stack, rec.id]) : null;
        if (!got) { ok = false; continue; }
        got.rayonlar.forEach((r) => { if (!(r in got.qismen)) full.add(r); });
        for (const [r, note] of Object.entries(got.qismen)) if (!(r in qismen)) qismen[r] = negate(note);
      }
      full.forEach((r) => res.delete(r));
      qismen = Object.fromEntries(Object.entries(qismen).filter(([r]) => !full.has(r)));
    }
    const result = ok ? { rayonlar: res, qismen } : null;
    out.set(rec.id, result);
    return result;
  };

  for (const rec of data.records) out.set(rec.id, solve(rec));
  return out;
}

// Rəqəm: minlik ayırıcı nazik boşluq, onluq vergül, maksimum 1 onluq, mln/mlrd qısaltması.
export function fmtNum(value: number, decimals = 1): string {
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${fmtNum(value / 1e9)} mlrd`;
  if (abs >= 1e6) return `${fmtNum(value / 1e6)} mln`;
  const fixed = (Math.round(value * 10 ** decimals) / 10 ** decimals).toFixed(decimals);
  const [int, frac] = fixed.split(".");
  const intPart = int.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return frac && Number(frac) !== 0 ? `${intPart},${frac}` : intPart;
}
