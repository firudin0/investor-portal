import { ReactNode, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import RegionMap from "../components/RegionMap";
import {
  fetchSubsidies,
  fmtNum,
  resolveRegions,
  ResolvedRegion,
  SubsidyData,
  SubsidyRecord,
} from "../api/subsidies";
import { usePageMeta } from "../seo";

// Kateqoriyaların sırası və miqdar vahidi
const CATEGORIES = ["Bağçılıq", "Birillik bitkilər", "İstixana", "Heyvandarlıq", "Məhsul subsidiyası"];
const HA_CATEGORIES = new Set(["Bağçılıq", "Birillik bitkilər", "İstixana"]);
const QUICK: Record<string, number[]> = {
  ha: [1, 3, 5, 10],
  ton: [1, 10, 50, 100],
  baş: [10, 50, 100, 500],
};
const SHEET_LABEL: Record<SubsidyRecord["rejim"], string> = {
  umumi: "Ümumi qaydalar",
  azad: "İşğaldan azad edilmiş ərazilər vərəqi",
  nmr: "Naxçıvan MR vərəqi",
};
const RAYON_LABEL: Record<string, string> = { Naxçıvan: "Naxçıvan şəhəri" };
const ECON_LABEL: Record<string, string> = { Naxçıvan: "Naxçıvan MR" };

type Sort = "mebleg" | "ad" | "min_sahe";
type RegionStatus = "none" | "ok" | "partial" | "out" | "pending";

interface Row {
  rec: SubsidyRecord;
  region: RegionStatus;
  partialNote: string | null;
  minOk: boolean;
  minNote: string | null;
  total: number | null;
}

function azn(v: number) {
  return `${fmtNum(v)} AZN`;
}

export default function SubsidyPage() {
  usePageMeta({
    title: "Subsidiya kalkulyatoru",
    description: "Bağçılıq, birillik bitkilər, istixana, heyvandarlıq və məhsul subsidiyalarının məbləğlərini rayon və miqdara görə hesablayın.",
    path: "/subsidiya",
  });

  const [data, setData] = useState<SubsidyData | null>(null);
  const [error, setError] = useState(false);
  const [params, setParams] = useSearchParams();

  const kat = CATEGORIES.includes(params.get("kat") ?? "") ? params.get("kat")! : CATEGORIES[0];
  const rayon = params.get("rayon") ?? "";
  const bitki = params.get("bitki") ?? "";
  const qtyRaw = params.get("miqdar") ?? "1";
  const qty = Math.max(0, Number(qtyRaw.replace(",", ".")) || 0);
  const onlyEligible = params.get("uygun") === "1";
  const sort = (["mebleg", "ad", "min_sahe"].includes(params.get("sira") ?? "") ? params.get("sira") : "mebleg") as Sort;

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === "") next.delete(k);
      else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  useEffect(() => {
    fetchSubsidies().then(setData).catch(() => setError(true));
  }, []);

  const resolved = useMemo(() => (data ? resolveRegions(data) : new Map<string, ResolvedRegion | null>()), [data]);

  const geo = data?.cografiya;
  const rayon2econ = useMemo(() => {
    const m: Record<string, string> = {};
    if (geo) for (const [e, l] of Object.entries(geo.iqtisadi_rayonlar)) l.forEach((r) => (m[r] = e));
    return m;
  }, [geo]);

  // Bağçılıq vərəqi: NMR -> Naxçıvan vərəqi; işğaldan azad edilmiş rayon -> azad vərəqi;
  // qismən azad edilmiş rayon (yalnız bəzi kəndləri) -> hər iki vərəq; qalanları -> ümumi vərəq.
  const liberated = geo?.isgaldan_azad;
  const bagModes: SubsidyRecord["rejim"][] | null = !rayon
    ? null
    : rayon2econ[rayon] === "Naxçıvan"
      ? ["nmr"]
      : liberated?.rayonlar.includes(rayon)
        ? ["azad"]
        : liberated?.qismen_rayonlar.includes(rayon)
          ? ["azad", "umumi"]
          : ["umumi"];
  const bagKey = bagModes?.join(",") ?? "";

  const inCategory = useMemo(() => {
    if (!data) return [];
    const modes = bagKey ? bagKey.split(",") : null;
    return data.records.filter(
      (r) => r.kateqoriya === kat && (kat !== "Bağçılıq" || !modes || modes.includes(r.rejim))
    );
  }, [data, kat, bagKey]);

  const crops = useMemo(
    () => [...new Set(inCategory.map((r) => r.bitki))].sort((a, b) => a.localeCompare(b, "az")),
    [inCategory]
  );
  const activeBitki = crops.includes(bitki) ? bitki : "";
  const ghTypes = useMemo(
    () => (kat === "İstixana" ? [...new Set(inCategory.map((r) => r.istixana_novu).filter((x): x is string => !!x))] : []),
    [inCategory, kat]
  );
  const novu = params.get("novu") ?? "";
  const activeNovu = ghTypes.includes(novu) ? novu : "";
  const filtered = inCategory.filter(
    (r) => (!activeBitki || r.bitki === activeBitki) && (!activeNovu || r.istixana_novu === activeNovu)
  );

  const qtyUnit = HA_CATEGORIES.has(kat)
    ? "ha"
    : kat === "Məhsul subsidiyası"
      ? "ton"
      : (() => {
          const units = [...new Set(filtered.map((r) => r.vahid))];
          return units.length === 1 ? units[0] : "baş";
        })();

  const rows: Row[] = useMemo(() => {
    return filtered.map((rec) => {
      const reg = resolved.get(rec.id);
      let region: RegionStatus = "none";
      let partialNote: string | null = null;
      if (reg === null || reg === undefined) region = "pending";
      else if (rayon) {
        if (!reg.rayonlar.has(rayon)) region = "out";
        else if (reg.qismen[rayon]) {
          region = "partial";
          partialNote = reg.qismen[rayon];
        } else region = "ok";
      }
      let minOk = true;
      let minNote: string | null = null;
      if (rec.vahid === qtyUnit && rec.vahid === "ha" && rec.min_sahe_ha != null && qty < rec.min_sahe_ha) {
        minOk = false;
        minNote = `Minimum sahə ${fmtNum(rec.min_sahe_ha)} ha tələb olunur`;
      }
      if (rec.vahid === qtyUnit && rec.vahid === "baş" && rec.min_bas != null && qty < rec.min_bas) {
        minOk = false;
        minNote = `Minimum ${fmtNum(rec.min_bas)} baş tələb olunur`;
      }
      const total = rec.vahid === qtyUnit ? rec.mebleg * qty : null;
      return { rec, region, partialNote, minOk, minNote, total };
    });
  }, [filtered, resolved, rayon, qty, qtyUnit]);

  const visible = rows
    .filter((r) => r.region !== "out")
    .filter((r) => !onlyEligible || (r.region !== "pending" && r.minOk))
    .sort((a, b) => {
      if (sort === "ad") return a.rec.ad.localeCompare(b.rec.ad, "az");
      if (sort === "min_sahe") return (a.rec.min_sahe_ha ?? 0) - (b.rec.min_sahe_ha ?? 0) || b.rec.mebleg - a.rec.mebleg;
      return b.rec.mebleg - a.rec.mebleg;
    });

  // Xəritə: seçilmiş kateqoriya və bitki üzrə subsidiyası olan rayonlar (bağçılıqda bütün vərəqlər)
  const covered = useMemo(() => {
    const s = new Set<string>();
    if (!data) return s;
    for (const r of data.records) {
      if (r.kateqoriya !== kat || (activeBitki && r.bitki !== activeBitki)) continue;
      resolved.get(r.id)?.rayonlar.forEach((x) => s.add(x));
    }
    return s;
  }, [data, kat, activeBitki, resolved]);

  if (error) return <p className="error-text">Məlumat yüklənmədi. Bir az sonra yenidən cəhd edin.</p>;
  if (!data || !geo) return <p className="meta">Yüklənir...</p>;

  const rules = Object.fromEntries(data.elave_qaydalar.map((r) => [r.id, r]));
  const borderRule = rules["serhedyani-kendler"];
  // Sərhədyanı +100 AZN/ha əkin sahəsinə aiddir: yalnız hektarla ölçülən kateqoriyalarda göstərilir
  const borderVillages = rayon && HA_CATEGORIES.has(kat) ? geo.serhedyani[rayon] : undefined;

  const categoryStats = (c: string) => {
    const list = data.records.filter((r) => r.kateqoriya === c);
    const amounts = list.map((r) => r.mebleg);
    const units = [...new Set(list.map((r) => r.vahid))];
    return {
      n: list.length,
      range: `${fmtNum(Math.min(...amounts))} - ${fmtNum(Math.max(...amounts))} AZN`,
      unit: units.length === 1 ? `/${units[0]}` : "",
    };
  };

  return (
    <div className="subsidy-page">
      <section className="subsidy-hero">
        <h1>Subsidiya kalkulyatoru</h1>
        <p className="lead">
          Fəaliyyət sahənizi, rayonunuzu və miqdarı seçin: tətbiq oluna biləcək subsidiyaları, vahidə düşən məbləği və
          təxmini cəmi görəcəksiniz.
        </p>
      </section>

      <div className="category-cards" role="tablist" aria-label="Subsidiya kateqoriyaları">
        {CATEGORIES.map((c) => {
          const st = categoryStats(c);
          return (
            <button
              key={c}
              role="tab"
              aria-selected={c === kat}
              className={`category-card${c === kat ? " is-active" : ""}`}
              onClick={() => update({ kat: c, bitki: null, novu: null })}
            >
              <span className="category-name">{c}</span>
              <span className="category-meta">{st.n} subsidiya növü</span>
              <span className="category-range">
                {st.range}
                {st.unit}
              </span>
            </button>
          );
        })}
      </div>

      <section className="subsidy-filters card">
        <div className="filter-grid">
          <div className="filter-fields">
            <label>
              Rayon
              <select value={rayon} onChange={(e) => update({ rayon: e.target.value })}>
                <option value="">Bütün rayonlar</option>
                {Object.entries(geo.iqtisadi_rayonlar).map(([e, list]) => (
                  <optgroup key={e} label={ECON_LABEL[e] ?? e}>
                    {[...list].sort((a, b) => a.localeCompare(b, "az")).map((r) => (
                      <option key={r} value={r}>
                        {RAYON_LABEL[r] ?? r}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>
            <label>
              {kat === "Heyvandarlıq" ? "İstiqamət" : "Bitki"}
              <select value={activeBitki} onChange={(e) => update({ bitki: e.target.value })}>
                <option value="">Hamısı</option>
                {crops.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
            {kat === "İstixana" && (
              <label>
                İstixana növü
                <select value={activeNovu} onChange={(e) => update({ novu: e.target.value })}>
                  <option value="">Hamısı</option>
                  {ghTypes.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Miqdar ({qtyUnit})
              <input
                type="number"
                min={0}
                step="any"
                inputMode="decimal"
                value={qtyRaw}
                onChange={(e) => update({ miqdar: e.target.value })}
              />
            </label>
            <div className="quick-buttons" aria-label="Sürətli seçim">
              {(QUICK[qtyUnit] ?? [1, 10, 100]).map((v) => (
                <button
                  key={v}
                  type="button"
                  className={`chip${qty === v ? " is-active" : ""}`}
                  onClick={() => update({ miqdar: String(v) })}
                >
                  {fmtNum(v)} {qtyUnit}
                </button>
              ))}
            </div>
            {rayon && (
              <p className="meta selected-rayon">
                Seçilmiş rayon: <strong>{RAYON_LABEL[rayon] ?? rayon}</strong> (
                {rayon2econ[rayon] === "Naxçıvan" ? "Naxçıvan MR" : `${rayon2econ[rayon]} iqtisadi rayonu`}){" "}
                <button type="button" className="link-button inline" onClick={() => update({ rayon: null })}>
                  Təmizlə
                </button>
              </p>
            )}
          </div>
          <RegionMap selected={rayon} highlighted={covered} onSelect={(r) => update({ rayon: r })} />
        </div>
      </section>

      {kat === "Bağçılıq" && bagModes && bagKey !== "umumi" && (
        <p className="info-line">
          {bagKey === "nmr" && <>{RAYON_LABEL[rayon] ?? rayon} Naxçıvan MR ərazisindədir: bağçılıq üzrə «{SHEET_LABEL.nmr}» məbləğləri göstərilir.</>}
          {bagKey === "azad" && <>{rayon} işğaldan azad edilmiş ərazidir: bağçılıq üzrə «{SHEET_LABEL.azad}» məbləğləri göstərilir.</>}
          {bagKey === "azad,umumi" && (
            <>
              {rayon} rayonunun yalnız bir hissəsi işğaldan azad edilmiş ərazidir: «{SHEET_LABEL.azad}» məbləğləri həmin
              kəndlərə, «{SHEET_LABEL.umumi}» məbləğləri rayonun qalan ərazisinə aiddir.
            </>
          )}
        </p>
      )}

      {borderVillages && borderRule && (
        <section className="border-panel">
          <h2>Sərhədyanı rayon</h2>
          <p>
            {RAYON_LABEL[rayon] ?? rayon} rayonunda {borderVillages.length} inzibati ərazi dairəsi sərhədyanı siyahıdadır.
            Sərhədyanı kəndlərdə əkin subsidiyası hər hektar üçün {fmtNum(borderRule.artim?.azn_ha ?? 0)} AZN artırılır.
            Bu artım aşağıdakı cəmlərə qatılmayıb.
            {borderRule.aid_qeydler.length === 0 && " Hansı subsidiya növlərinə aid olduğu dəqiqləşdirilir."}
          </p>
          <details open>
            <summary>Sərhədyanı kəndlərin siyahısı ({borderVillages.length})</summary>
            <ul className="village-list">
              {borderVillages.map((v) => (
                <li key={v}>{v}</li>
              ))}
            </ul>
          </details>
        </section>
      )}

      <section className="subsidy-results">
        <div className="results-toolbar">
          <h2>
            Nəticələr <span className="count">{visible.length}</span>
          </h2>
          <div className="toolbar-controls">
            <button
              type="button"
              className={`toggle${onlyEligible ? " is-active" : ""}`}
              aria-pressed={onlyEligible}
              onClick={() => update({ uygun: onlyEligible ? null : "1" })}
            >
              Yalnız uyğun olanlar
            </button>
            <label className="sort-label">
              Sıralama
              <select value={sort} onChange={(e) => update({ sira: e.target.value === "mebleg" ? null : e.target.value })}>
                <option value="mebleg">Məbləğ (çoxdan aza)</option>
                <option value="ad">Ad (A-Z)</option>
                <option value="min_sahe">Minimum sahə</option>
              </select>
            </label>
          </div>
        </div>

        {visible.length === 0 ? (
          <div className="empty-state">
            Seçilmiş şərtlərə uyğun subsidiya tapılmadı. Rayonu, bitkini və ya miqdarı dəyişin.
          </div>
        ) : (
          <ul className="card-list subsidy-cards">
            {visible.map((row) => (
              <SubsidyCard key={row.rec.id} row={row} data={data} rayon={rayon} qty={qty} qtyUnit={qtyUnit} />
            ))}
          </ul>
        )}
      </section>

      <footer className="subsidy-footer">
        <p>
          <strong>Məlumat xarakterlidir.</strong> Müraciət {data.meta.muraciet} vasitəsilə. Məlumat üçün: {data.meta.elaqe}.
          Mənbə: {data.meta.menbe}.
        </p>
        <details>
          <summary>Qaydalara dair qeydlər</summary>
          {data.meta.qeydler.map((q) => (
            <div key={`${q.fayl}${q.vereq}`} className="source-notes">
              <p className="meta">
                {q.fayl}
                {q.vereq ? `, «${q.vereq}» vərəqi` : ""}
              </p>
              <ul>
                {q.metnler.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          ))}
        </details>
      </footer>
    </div>
  );
}

function SubsidyCard({
  row,
  data,
  rayon,
  qty,
  qtyUnit,
}: {
  row: Row;
  data: SubsidyData;
  rayon: string;
  qty: number;
  qtyUnit: string;
}) {
  const { rec } = row;
  const ia = data.cografiya.isgaldan_azad;
  const inLiberated = !rayon || ia.rayonlar.includes(rayon) || ia.qismen_rayonlar.includes(rayon) || rayon in ia.kendler;
  // İşğaldan azad edilmiş ərazilərə aid artım başqa rayon seçiləndə göstərilmir
  const rules = data.elave_qaydalar.filter(
    (r) => rec.elave_qaydalar.includes(r.id) && (r.cografiya !== "isgaldan_azad" || inLiberated)
  );
  const gh = rec.istixana_novu ? data.istixana_novleri[rec.istixana_novu] : null;
  const conditions: [string, ReactNode][] = [];
  const regionText = rec.bolge.metn === "NMR" ? "Naxçıvan MR" : (rec.bolge.metn ?? "Bütün respublika üzrə");
  conditions.push([
    "Bölgə",
    regionText.length > 90 ? (
      <details className="region-more">
        <summary>{rec.bolge.rayonlar.length} rayon (siyahı)</summary>
        <p>{regionText}</p>
      </details>
    ) : (
      regionText
    ),
  ]);
  if (rec.ekin_novu) conditions.push(["Əkin", rec.ekin_novu]);
  if (rec.ekin_dovru) conditions.push(["Əkin dövrü", rec.ekin_dovru]);
  if (rec.suvarma) conditions.push(["Suvarma", rec.suvarma]);
  if (rec.yukseklik) conditions.push(["Yüksəklik tələbi, m", rec.yukseklik.metn]);
  if (rec.min_sahe_ha != null) conditions.push(["Minimum sahə", rec.min_sahe_metn && rec.min_sahe_metn !== String(rec.min_sahe_ha) ? rec.min_sahe_metn : `${fmtNum(rec.min_sahe_ha)} ha`]);
  if (rec.min_bas != null) conditions.push(["Minimum say", `${fmtNum(rec.min_bas)} baş`]);
  if (rec.ting) conditions.push(["Ting sayı, sxem", rec.ting]);
  if (rec.uygun_olmadiqda_metn)
    conditions.push(["Tələblərə cavab vermədikdə", rec.uygun_olmadiqda_mebleg != null ? azn(rec.uygun_olmadiqda_mebleg) : rec.uygun_olmadiqda_metn]);

  const cardClass = `card subsidy-card${row.region === "pending" ? " is-pending" : ""}${!row.minOk ? " is-unmet" : ""}`;

  return (
    <li className={cardClass}>
      <div className="badge-row">
        {rec.kateqoriya === "Bağçılıq" && <span className="badge badge-sheet">{SHEET_LABEL[rec.rejim]}</span>}
        {rec.istixana_novu && <span className="badge badge-sheet">{rec.istixana_novu} istixana</span>}
        {row.region === "pending" && <span className="badge badge-pending">Bölgə tələbi dəqiqləşdirilir</span>}
        {rayon && row.region === "ok" && row.minOk && <span className="badge badge-ok">Uyğundur</span>}
        {row.region === "partial" && <span className="badge badge-partial">{row.partialNote}</span>}
        {!row.minOk && <span className="badge badge-unmet">{row.minNote}</span>}
      </div>
      {rec.bitki !== rec.ad && <p className="subsidy-type">{rec.bitki}</p>}
      <h3>{rec.ad}</h3>
      <div className="amount-row">
        <div>
          <span className="amount-label">Vahidə düşən məbləğ</span>
          <span className="amount">
            {azn(rec.mebleg)}
            <small> / {rec.vahid}</small>
          </span>
        </div>
        <div>
          <span className="amount-label">Təxmini cəm</span>
          {row.total != null ? (
            <span className="amount amount-total">
              {azn(row.total)}
              <small>
                {" "}
                ({fmtNum(qty)} {qtyUnit})
              </small>
            </span>
          ) : (
            <span className="meta">Vahid {rec.vahid}; miqdar {qtyUnit} ilə verilib</span>
          )}
        </div>
      </div>

      {row.region === "pending" && rec.bolge.qeyd && <p className="card-note">{rec.bolge.qeyd}.</p>}

      <dl className="conditions">
        {conditions.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      {rec.diger_telebler && (
        <details className="more">
          <summary>Digər tələblər</summary>
          <p>{rec.diger_telebler}</p>
        </details>
      )}
      {gh && (
        <details className="more">
          <summary>İstixananın texniki tələbləri ({gh.telebler.length})</summary>
          <ul>
            {gh.telebler.map((t) => (
              <li key={t.basliq}>
                <strong>{t.basliq}.</strong> {t.metn}
              </li>
            ))}
          </ul>
        </details>
      )}

      {rules.map((r) => (
        <p key={r.id} className="card-note rule-note">
          {r.artim?.faiz != null && <strong>+{r.artim.faiz}% (cəmə daxil deyil). </strong>}
          {r.artim?.azn_ha != null && <strong>+{r.artim.azn_ha} AZN/ha (cəmə daxil deyil). </strong>}
          {r.metn.replace(/^\d+\.\s*/, "")}
        </p>
      ))}
      {rec.xeberdarliq.map((w) => (
        <p key={w} className="card-note">
          {w}
        </p>
      ))}
      {rec.qeyd && <p className="meta">Qeyd: {rec.qeyd}</p>}
      <p className="meta source">
        Mənbə: {rec.menbe.fayl.replace(/\.xlsx$/, "")}, «{rec.menbe.vereq}» vərəqi, sətir {rec.menbe.setir}
      </p>
    </li>
  );
}
