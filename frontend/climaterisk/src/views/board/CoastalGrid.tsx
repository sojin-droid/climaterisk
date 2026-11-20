// Coastal flood depth drawn as one PNG overlay (server-encoded 3x3 block maxima of the 3-arcsec
// grid); a click is answered from the native 90 m cell: sea, dry land (0 m) and a missing
// terrain tile are three different answers, never all "0".
import { ImageOverlay } from "react-leaflet";
import { gridImageUrl, type BoardKey, type BoardMeta, type GridLookup } from "../../lib/board";

/** The PNG of `keyName`; `bounds` from the layer meta; alpha already in the picture. */
export function CoastalGridOverlay({ meta, keyName }: { meta: BoardMeta; keyName: string }) {
  if (!meta.bounds) return null;
  return (
    <ImageOverlay
      key={`${meta.layer}|${keyName}`}
      url={gridImageUrl(meta.layer, keyName)}
      bounds={meta.bounds}
      opacity={1}
      className="board-grid-image"
    />
  );
}

const fmtDepth = (v: number | null | undefined): string => {
  if (v === null || v === undefined || Number.isNaN(v)) return "값 없음";
  if (v === 0) return "0 m (침수 없음)";
  return v < 0.01 ? "< 0.01 m" : `${v.toFixed(2)} m`;
};

/** Answer of the clicked cell: all keys when land, one state line when sea or no data. */
export function GridPanel({ hit, meta }: { hit: GridLookup; meta: BoardMeta }) {
  const keys: BoardKey[] = meta.keys ?? [];
  return (
    <div data-testid="grid-panel" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div className="hint">
        {hit.lat.toFixed(4)}°N {hit.lon.toFixed(4)}°E · 칸 약 {Math.round(hit.res_deg * 111000)} m
      </div>
      {hit.state === "sea" && <strong>바다</strong>}
      {hit.state === "no_data" && <strong>값 없음 (지형 타일 없음)</strong>}
      {hit.state === "land" && (
        <table style={{ fontSize: 12, width: "100%" }}>
          <tbody>
            {keys.map((k) => (
              <tr key={k.key}>
                <td>{k.label}</td>
                <td style={{ textAlign: "right" }}>{fmtDepth(hit.values[k.key])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
