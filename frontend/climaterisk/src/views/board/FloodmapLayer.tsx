// Official flood-map class polygons (환경부 홍수위험지도, 공공누리 제4유형) for the current map
// view. The server reads the map files in memory per request; here the latest view lives only in
// React state: no localStorage / IndexedDB / service worker, no module-level cache. Features are
// fill-only (weight 0): clipped rings may run along the view box and must not draw an edge.
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import { GeoJSON, useMap } from "react-leaflet";
import {
  FloodmapRefusedError,
  codeColor,
  codeOpacity,
  getFloodmapView,
  type BoardMeta,
  type FloodmapView,
  type PaletteSpec,
} from "../../lib/board";

export type FloodmapState =
  | { kind: "zoom" }
  | { kind: "loading" }
  | { kind: "ok"; summary: FloodmapSummary }
  | { kind: "refused"; message: string }
  | { kind: "error"; message: string };

/** What the side panel needs of a view: no geometry (the polygons stay inside the layer). */
export type FloodmapSummary = Pick<
  FloodmapView,
  "files_read" | "no_map" | "unreadable" | "notes" | "n_unknown_class" | "unknown_codes"
>;

const summarise = (v: FloodmapView): FloodmapSummary => ({
  files_read: v.files_read,
  no_map: v.no_map,
  unreadable: v.unreadable,
  notes: v.notes,
  n_unknown_class: v.n_unknown_class ?? 0,
  unknown_codes: v.unknown_codes ?? [],
});

const DEBOUNCE_MS = 300;

/** Draws the polygons of the visible view; reports the outcome of the latest request through `onState`. */
export function FloodmapLayer({
  meta,
  rp,
  palettes,
  onState,
}: {
  meta: BoardMeta;
  rp: number;
  palettes: PaletteSpec;
  onState: (s: FloodmapState) => void;
}) {
  const map = useMap();
  const [drawn, setDrawn] = useState<{ id: number; view: FloodmapView } | null>(null);
  const latestId = useRef(0);
  const onStateRef = useRef(onState);
  onStateRef.current = onState;
  // SVG (not the map's canvas) so each polygon is an element with its own fill / stroke
  const renderer = useMemo(() => L.svg(), []);
  const quantity = meta.quantity ?? "floodmap_depth_class";
  const minZoom = meta.min_zoom ?? 13;

  // another layer or return period: the old polygons must not stay under the new label
  useEffect(() => {
    setDrawn(null);
  }, [meta.layer, rp]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    let controller: AbortController | null = null;

    const cancel = () => {
      if (timer !== null) clearTimeout(timer);
      timer = null;
      controller?.abort();
      controller = null;
    };

    const load = () => {
      cancel();
      const id = ++latestId.current;
      if (map.getZoom() < minZoom) {
        setDrawn(null);
        onStateRef.current({ kind: "zoom" });
        return;
      }
      onStateRef.current({ kind: "loading" });
      timer = setTimeout(() => {
        const b = map.getBounds();
        const ctl = new AbortController();
        controller = ctl;
        getFloodmapView(meta.layer, rp, [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], ctl.signal)
          .then((view) => {
            if (id !== latestId.current) return;
            setDrawn({ id, view });
            onStateRef.current({ kind: "ok", summary: summarise(view) });
          })
          .catch((e: Error) => {
            if (id !== latestId.current || e.name === "AbortError") return;
            setDrawn(null);
            onStateRef.current(
              e instanceof FloodmapRefusedError
                ? { kind: "refused", message: e.message }
                : { kind: "error", message: e.message },
            );
          });
      }, DEBOUNCE_MS);
    };

    map.on("moveend zoomend", load);
    load();
    return () => {
      map.off("moveend zoomend", load);
      latestId.current += 1; // anything still in flight is now stale
      cancel();
    };
  }, [map, meta.layer, rp, minZoom]);

  if (!drawn) return null;
  return (
    <GeoJSON
      key={drawn.id}
      data={drawn.view as never}
      interactive={false}
      style={((f?: { properties?: { code?: string } }) => ({
        fillColor: codeColor(palettes, quantity, f?.properties?.code ?? null),
        fillOpacity: codeOpacity(palettes, quantity, f?.properties?.code ?? null),
        weight: 0,
        stroke: false,
        renderer,
      })) as never}
    />
  );
}

const FAMILY_LABELS: Record<string, string> = { national: "국가하천", local: "지방하천", urban: "도시침수" };
const REASON_LABELS: Record<string, string> = {
  no_file_for_rp: "이 빈도의 지도 없음",
  empty_file: "빈 지도 파일",
  map_unreadable: "파일을 읽을 수 없음",
  index_stale: "지도 목록(색인)이 오래됨 — 모델 탭 실행으로 갱신",
  crs_unsupported: "좌표계를 지원하지 않음",
};
const reasonText = (r: string) => REASON_LABELS[r] ?? r;

/** Side-panel block: zoom note, files read, basins without a map, notes and the licence line. */
export function FloodmapPanel({ state, meta }: { state: FloodmapState | null; meta: BoardMeta }) {
  return (
    <div data-testid="floodmap-panel" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {state?.kind === "loading" && <div className="hint" data-testid="floodmap-loading">불러오는 중…</div>}
      {(state === null || state.kind === "zoom") && (
        <div className="hint" data-testid="floodmap-zoom-note">
          도시 단위로 확대하면 홍수위험지도가 보입니다 (확대 {meta.min_zoom ?? 13} 이상)
        </div>
      )}
      {state?.kind === "refused" && <div className="hint" data-testid="floodmap-refused">{state.message}</div>}
      {state?.kind === "error" && (
        <div className="hint" role="alert" data-testid="floodmap-error">{state.message}</div>
      )}
      {state?.kind === "ok" && (
        <>
          <div data-testid="floodmap-files">읽은 지도 파일 {state.summary.files_read.length}개</div>
          {state.summary.no_map.length > 0 && (
            <ul className="hint" data-testid="floodmap-no-map" style={{ margin: 0, paddingLeft: 18 }}>
              {state.summary.no_map.map((m) => (
                <li key={`${m.basin}|${m.family}|${m.rp}`}>
                  유역 {m.basin} · {FAMILY_LABELS[m.family] ?? m.family} {m.rp}년: {reasonText(m.reason)}
                </li>
              ))}
            </ul>
          )}
          {state.summary.unreadable.length > 0 && (
            <ul className="hint" data-testid="floodmap-unreadable" style={{ margin: 0, paddingLeft: 18 }}>
              {state.summary.unreadable.map((u) => (
                <li key={u.file}>{u.file}: {reasonText(u.reason)}</li>
              ))}
            </ul>
          )}
          {state.summary.n_unknown_class > 0 && (
            <div className="hint" data-testid="floodmap-unknown-class">
              등급 미상 조각 {state.summary.n_unknown_class}개 (코드 {state.summary.unknown_codes.join(", ")})
            </div>
          )}
          {state.summary.notes.length > 0 && (
            <ul className="hint" data-testid="floodmap-notes" style={{ margin: 0, paddingLeft: 18 }}>
              {state.summary.notes.map((n) => <li key={n}>{n}</li>)}
            </ul>
          )}
        </>
      )}
      <div className="hint" data-testid="floodmap-licence">
        공공누리 제4유형 · 이 컴퓨터 화면에서만 표시, 저장하지 않음
      </div>
    </div>
  );
}
