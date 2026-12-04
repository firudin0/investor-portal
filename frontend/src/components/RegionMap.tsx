import { useEffect, useMemo, useState } from "react";

// Rayon xəritəsi: public/data/rayonlar.geojson, əlavə kitabxana olmadan SVG ilə çəkilir.
type Ring = number[][];
interface Feature {
  properties: { rayon: string };
  geometry: { type: "Polygon"; coordinates: Ring[] } | { type: "MultiPolygon"; coordinates: Ring[][] };
}

const W = 640;

interface Props {
  selected: string;
  highlighted: Set<string>;
  onSelect: (rayon: string) => void;
}

export default function RegionMap({ selected, highlighted, onSelect }: Props) {
  const [features, setFeatures] = useState<Feature[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [hover, setHover] = useState<string | null>(null);

  useEffect(() => {
    fetch("/data/rayonlar.geojson")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((g) => setFeatures(g.features))
      .catch(() => setFailed(true));
  }, []);

  const shapes = useMemo(() => {
    if (!features) return null;
    const polys = (f: Feature): Ring[][] =>
      f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const f of features)
      for (const p of polys(f))
        for (const [x, y] of p[0]) {
          minX = Math.min(minX, x); maxX = Math.max(maxX, x);
          minY = Math.min(minY, y); maxY = Math.max(maxY, y);
        }
    const k = Math.cos((((minY + maxY) / 2) * Math.PI) / 180);
    const scale = W / ((maxX - minX) * k);
    const height = (maxY - minY) * scale;
    const px = (x: number) => ((x - minX) * k * scale).toFixed(1);
    const py = (y: number) => ((maxY - y) * scale).toFixed(1);
    const items = features.map((f) => ({
      rayon: f.properties.rayon,
      d: polys(f)
        .map((p) => p.map((ring) => "M" + ring.map(([x, y]) => `${px(x)},${py(y)}`).join("L") + "Z").join(""))
        .join(""),
    }));
    return { items, height };
  }, [features]);

  if (failed) return <p className="meta">Xəritə yüklənmədi. Rayonu siyahıdan seçin.</p>;
  if (!shapes) return <p className="meta">Xəritə yüklənir...</p>;

  return (
    <div className="region-map">
      <svg viewBox={`0 0 ${W} ${shapes.height.toFixed(0)}`} role="group" aria-label="Rayon xəritəsi">
        {shapes.items.map((s) => {
          const cls = [
            "map-rayon",
            highlighted.has(s.rayon) ? "is-covered" : "",
            s.rayon === selected ? "is-selected" : "",
          ].join(" ");
          return (
            <path
              key={s.rayon}
              d={s.d}
              className={cls}
              tabIndex={0}
              role="button"
              aria-label={s.rayon}
              aria-pressed={s.rayon === selected}
              onClick={() => onSelect(s.rayon === selected ? "" : s.rayon)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(s.rayon === selected ? "" : s.rayon);
                }
              }}
              onMouseEnter={() => setHover(s.rayon)}
              onMouseLeave={() => setHover(null)}
            >
              <title>{s.rayon}</title>
            </path>
          );
        })}
      </svg>
      <div className="map-legend">
        <span className="map-hover">{hover ?? selected ?? ""}</span>
        <span><i className="lg lg-covered" /> Seçilmiş filtr üzrə subsidiya var</span>
        <span><i className="lg lg-selected" /> Seçilmiş rayon</span>
      </div>
    </div>
  );
}
