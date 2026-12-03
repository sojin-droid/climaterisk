// UTCI heat-stress days drawn only at the weather stations (docs/VISUAL_BOARD_KO.md): one
// circle per station, no interpolation, no value between stations.
import { GeoJSON } from "react-leaflet";
import L from "leaflet";
import {
  fmtDays,
  paletteColor,
  type BoardKey,
  type BoardMeta,
  type BoardStationCollection,
  type BoardStationFeature,
  type PaletteSpec,
} from "../../lib/board";

export type Station = BoardStationFeature["properties"];

/** Circle markers of a points layer, filled by the palette of `quantity` (null -> shared.null). */
export function UtciStationLayer({
  fc,
  palettes,
  quantity,
  onPick,
}: {
  fc: BoardStationCollection;
  palettes: PaletteSpec;
  quantity: string;
  onPick: (station: Station) => void;
}) {
  return (
    <GeoJSON
      data={fc as never}
      pointToLayer={(feature, latlng) =>
        L.circleMarker(latlng, {
          radius: 6,
          weight: 1,
          color: "#ffffff",
          opacity: 1,
          fillColor: paletteColor(palettes, quantity, (feature as BoardStationFeature).properties.value),
          fillOpacity: 1,
        })
      }
      onEachFeature={(feature, layer) => {
        layer.on("click", () => onPick((feature as BoardStationFeature).properties));
      }}
    />
  );
}

/** Every key's value of one station, how many years it rests on, and why it has none. */
export function StationPanel({
  station,
  meta,
  keys,
  spec,
}: {
  station: Station;
  meta: BoardMeta;
  keys: BoardKey[];
  spec: PaletteSpec | null;
}) {
  return (
    <div data-testid="station-panel" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div>
        <strong>{station.name}</strong> <span className="hint">관측소 {station.id}</span>
      </div>
      <table style={{ fontSize: 12, width: "100%" }}>
        <tbody>
          {keys.map((k) => (
            <tr key={k.key}>
              <td>
                {spec && (
                  <span
                    aria-hidden
                    style={{
                      display: "inline-block",
                      width: 10,
                      height: 10,
                      marginRight: 6,
                      borderRadius: 5,
                      background: paletteColor(spec, k.quantity, station.values[k.key]),
                    }}
                  />
                )}
                {k.label}
              </td>
              <td style={{ textAlign: "right" }}>
                {fmtDays(station.values[k.key], k.scale)}
                {station.key_reasons?.[k.key] && (
                  <div className="hint" data-testid={`key-reason-${k.key}`} style={{ fontSize: 11 }}>
                    {station.key_reasons[k.key]}
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {station.n_valid_years !== null && <div className="hint">사용 연수 {station.n_valid_years}년</div>}
      {station.reason && (
        <div className="hint" data-testid="station-reason">
          값 없음 사유: {station.reason}
        </div>
      )}
      {meta.risk_caveat && (
        <div className="hint" data-testid="risk-caveat">
          {meta.risk_caveat}
        </div>
      )}
    </div>
  );
}

/** Collapsible list of the stations (sorted by id): a keyboard-reachable way to pick one. */
export function StationList({
  fc,
  onPick,
  open,
  onToggle,
}: {
  fc: BoardStationCollection;
  onPick: (station: Station) => void;
  /** Open state kept by the parent so a key switch (which remounts this list) keeps it open. */
  open: boolean;
  onToggle: (open: boolean) => void;
}) {
  const stations = fc.features.map((f) => f.properties).sort((a, b) => a.id - b.id);
  return (
    <details
      data-testid="station-list"
      open={open}
      onToggle={(e) => onToggle((e.currentTarget as HTMLDetailsElement).open)}
    >
      <summary style={{ cursor: "pointer", fontSize: 12 }}>관측소 {stations.length}개</summary>
      <div style={{ display: "flex", flexDirection: "column", gap: 2, maxHeight: 240, overflow: "auto" }}>
        {stations.map((s) => (
          <button key={s.id} className="btn secondary" style={{ textAlign: "left" }} onClick={() => onPick(s)}>
            {s.name} ({s.id})
          </button>
        ))}
      </div>
    </details>
  );
}
