import { useEffect, useState } from "react";
import { fetchIndicators, Indicator, IndicatorsData } from "../api/client";

const OTHER = "Digər iqtisadi rayonlar";
const UNASSIGNED = "Təyin edilməyib";

const CARD_NOTES: Record<string, string> = {
  serab:
    "Siyahıda mövcud və yeni istehsalçılar fərqləndirilməyib, bazadakı 5-in neçəsinin daxil olduğu dəqiqləşdirilməlidir.",
};

// Thin-space thousands separator, decimal comma, at most 1 decimal.
function fmt(value: number, decimals = 1): string {
  const fixed = (Math.round(value * 10 ** decimals) / 10 ** decimals).toFixed(decimals);
  const [int, frac] = fixed.split(".");
  const intPart = int.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return frac && Number(frac) !== 0 ? `${intPart},${frac}` : intPart;
}

// Survey data comes in base units (ha, baş); program targets in "min ha", "min baş".
function toProgUnit(value: number, ind: Indicator): string {
  const scaled = ind.prog_unit.startsWith("min ") ? value / 1000 : value;
  return `${fmt(scaled)} ${ind.prog_unit}`;
}

function fmtDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

function Bar({ value, variant }: { value: number | null; variant: "main" | "verified" }) {
  const width = Math.max(0, Math.min(value ?? 0, 100));
  return (
    <div className="progress-track">
      <div className={`progress-fill progress-fill-${variant}`} style={{ width: `${width}%` }} />
    </div>
  );
}

function RegionTable({ ind }: { ind: Indicator }) {
  if (ind.by_region_hidden || !ind.by_region) {
    return <p className="meta">Şəxsi məlumatın qorunması üçün rayon bölgüsü göstərilmir.</p>;
  }
  const unassigned = ind.by_region.find((r) => r.region === UNASSIGNED && r.amount === 0);
  const rows = ind.by_region.filter((r) => r !== unassigned);
  const other = rows.find((r) => r.region === OTHER);
  const label = (region: string) => (region === UNASSIGNED ? "Rayonu göstərilməyib" : region);
  const share = (amount: number) => (ind.potential > 0 ? (100 * amount) / ind.potential : 0);

  return (
    <>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th>İqtisadi rayon</th>
              <th className="num">Qeyd</th>
              <th className="num">Bəyan edilən artım</th>
              <th className="num">Payı</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.region}>
                <td>
                  {label(r.region)}
                  {r.region === OTHER && "*"}
                </td>
                <td className="num">{fmt(r.n, 0)}</td>
                <td className="num">
                  {fmt(r.amount)} {ind.data_unit}
                </td>
                <td className="num">
                  <span className="share">
                    {fmt(share(r.amount))}%
                    <span className="share-bar" style={{ width: `${share(r.amount)}%` }} />
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td>Cəmi</td>
              <td className="num">{fmt(ind.n, 0)}</td>
              <td className="num">
                {fmt(ind.potential)} {ind.data_unit}
              </td>
              <td className="num">100%</td>
            </tr>
          </tfoot>
        </table>
      </div>
      {other && <p className="table-note">* {other.n_regions} iqtisadi rayon birləşdirilib.</p>}
      {unassigned && (
        <p className="table-note">
          Cəmə rayonu göstərilməyən {fmt(unassigned.n, 0)} qeyd daxildir (bəyan edilən artım: 0).
        </p>
      )}
    </>
  );
}

function IndicatorCard({ ind }: { ind: Indicator }) {
  const over = (ind.coverage ?? 0) >= 100;
  const review = ind.review;
  const target = ind.hedef_raw.startsWith("~") ? `~${fmt(ind.hedef ?? 0)}` : fmt(ind.hedef ?? 0);

  return (
    <li className="card indicator-card">
      <p className="indicator-section">{ind.section}</p>
      <h3>{ind.title}</h3>

      <p className="indicator-target">
        Baza: {ind.baza === null ? "göstərilməyib" : `${fmt(ind.baza)} ${ind.prog_unit}`}
        <span className="arrow"> → </span>
        Hədəf: {target} {ind.prog_unit}
      </p>
      {ind.gap !== null && <p className="meta">Lazım olan artım: {toProgUnit(ind.gap, ind)}</p>}

      <div className="progress-row">
        <div className="progress-label">
          <span>Sorğuda bəyan edilən artım</span>
          <strong>{toProgUnit(ind.potential, ind)}</strong>
        </div>
        <div className="progress-line">
          <Bar value={ind.coverage} variant="main" />
          <span className="progress-pct">{ind.coverage === null ? "" : `${fmt(ind.coverage)}%`}</span>
        </div>
        {over && <p className="progress-over">Bəyan edilən artım lazım olan artımı üstələyir</p>}
      </div>

      <div className="progress-row">
        <div className="progress-label">
          <span>Yoxlanılmış qeydlər üzrə</span>
          <strong>{toProgUnit(ind.potential_verified, ind)}</strong>
        </div>
        <div className="progress-line">
          <Bar value={ind.coverage_verified} variant="verified" />
          <span className="progress-pct">
            {ind.coverage_verified === null ? "" : `${fmt(ind.coverage_verified)}%`}
          </span>
        </div>
        <p className="meta progress-hint">EKTİS/VÖEN göstərilən və yoxlanmalı olmayan qeydlər</p>
      </div>

      {review && (
        <p className="card-note">
          {review.n ? `${fmt(review.n, 0)} qeyd yoxlanmalıdır` : "Bir neçə qeyd yoxlanmalıdır"}
          {review.amount !== undefined && ` (${toProgUnit(review.amount, ind)})`}: cəmə daxildir,
          rəqəmlər arasında uyğunsuzluq var.
        </p>
      )}
      {CARD_NOTES[ind.key] && <p className="card-note">{CARD_NOTES[ind.key]}</p>}
      {ind.concentrated && (
        <p className="card-note">Artımın böyük hissəsi bir neçə iri layihənin payına düşür.</p>
      )}
      {ind.planted_2026 != null && (
        <p className="meta">2026-da salınan: {fmt(ind.planted_2026)} ha (cəmə əlavə edilmir).</p>
      )}
      {ind.contest_ha != null && (
        <p className="meta">İnvestisiya müsabiqələri üzrə: {fmt(ind.contest_ha)} ha (cəmə əlavə edilmir).</p>
      )}

      <details className="region-details">
        <summary>
          {fmt(ind.n, 0)} qeyd · Rayon bölgüsü
        </summary>
        <RegionTable ind={ind} />
      </details>
    </li>
  );
}

export default function PotentialPage() {
  const [data, setData] = useState<IndicatorsData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchIndicators()
      .then(setData)
      .catch(() => setError("Məlumat yüklənmədi. Bir az sonra yenidən cəhd edin."));
  }, []);

  return (
    <section className="potential-page">
      <h1>Hədəflər və bəyan edilən potensial</h1>
      <p className="lead">
        1044 nömrəli Dövlət Proqramının (2026-2030) əsas hədəf indikatorları və sahibkar, fermer və
        bağbanların sorğuda bəyan etdiyi artım potensialı.
      </p>
      {data && (
        <p className="meta">
          Məlumat tarixi: {fmtDate(data.meta.generated)} · Bölgü: {data.meta.region_level}
        </p>
      )}

      {!data && !error && <p>Yüklənir...</p>}
      {error && <p className="error-text">{error}</p>}

      {data && (
        <>
          <ul className="card-list indicator-grid">
            {data.indicators.map((ind) => (
              <IndicatorCard key={ind.key} ind={ind} />
            ))}
          </ul>

          <div className="method-notes">
            <h2>Metodika qeydləri</h2>
            <ul>
              {data.meta.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
              <li>Rəqəmlər sorğu cavablarına əsaslanır, rəsmi statistika deyil.</li>
            </ul>
          </div>
        </>
      )}
    </section>
  );
}
