import L from "leaflet";
import { useEffect, useRef, useState } from "react";
import type { City, Position, Tiles, Turn } from "./game";
import { useLocale } from "./i18n";
import { Minus, Plus } from "./icons";
import { pin } from "./marker";

type Options =
  | {
      tiles: Tiles;
      cities: City[];
      select: (id: number) => void;
      active?: City;
      turn?: never;
      place?: never;
    }
  | {
      tiles: Tiles;
      turn: Turn;
      place: (pos: Position) => void;
      cities?: never;
      select?: never;
      active?: never;
    };
export function MapPanel({
  tiles,
  cities,
  select,
  active,
  turn,
  place,
}: Options) {
  const { t, city: cityName } = useLocale();
  const lastPin = useRef<L.LatLng | null>(null);
  const element = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const [placed, setPlaced] = useState(false);
  const [failed, setFailed] = useState(false);
  const minZoom = cities ? 0 : 2;
  const city = turn?.city;
  const result = turn?.result;
  const hint = turn?.hint;
  const lat = city?.center[0],
    lon = city?.center[1],
    radius = city?.radius;
  useEffect(() => {
    if (!element.current) return;
    const m = L.map(element.current, {
      zoomControl: false,
      zoomAnimation: false,
      worldCopyJump: true,
      minZoom,
      maxZoom: 18,
    });
    setMap(m);
    const link = document.createElement("a");
    link.href = tiles.link;
    link.rel = "noopener noreferrer";
    link.target = "_blank";
    link.textContent = tiles.credit;
    L.tileLayer(tiles.url, {
      attribution: `© ${link.outerHTML}`,
      maxZoom: 18,
      referrerPolicy: "strict-origin-when-cross-origin",
    })
      .on("tileerror", () => setFailed(true))
      .on("tileload", () => setFailed(false))
      .addTo(m);
    const observer = new ResizeObserver(() => m.invalidateSize());
    observer.observe(element.current);
    if (lat !== undefined && lon !== undefined && radius) {
      m.fitBounds(L.latLng(lat, lon).toBounds(radius * 1.65), { maxZoom: 14 });
    }
    return () => {
      observer.disconnect();
      m.remove();
    };
  }, [tiles, lat, lon, radius, minZoom]);
  useEffect(() => {
    if (!map) return;
    const m = map;
    const layers = L.layerGroup().addTo(m);
    if (cities) {
      for (const c of cities) {
        const button = document.createElement("button");
        button.className = "city-dot";
        button.setAttribute("aria-label", `${t.select} · ${cityName(c.name)}`);
        button.onclick = () => select(c.id);
        L.marker(c.center, {
          icon: L.divIcon({
            html: button,
            className: "city-icon",
            iconSize: [26, 26],
          }),
          keyboard: false,
        })
          .bindTooltip(
            Object.assign(document.createElement("span"), {
              textContent: cityName(c.name),
            }),
          )
          .addTo(layers);
      }
    } else if (place) {
      if (!result) {
        let marker: L.Marker | undefined;
        function choose(pos: L.LatLng, update = true) {
          const loc = pos.wrap();
          if (!marker) {
            marker = L.marker(loc, {
              icon: pin,
              draggable: true,
              title: t.yourGuess,
            }).addTo(layers);
            marker.on("dragend", () => {
              if (marker) choose(marker.getLatLng());
            });
          }
          lastPin.current = loc;
          marker.setLatLng(loc);
          if (update) place?.([loc.lat, loc.lng]);
          setPlaced(true);
        }
        if (lastPin.current) choose(lastPin.current, false);
        function click(e: L.LeafletMouseEvent) {
          choose(e.latlng);
        }
        function keydown(e: L.LeafletKeyboardEvent) {
          if (e.originalEvent.key === "Enter") {
            e.originalEvent.preventDefault();
            choose(m.getCenter());
          }
        }
        m.on("click", click).on("keydown", keydown);
        return () => {
          m.off("click", click).off("keydown", keydown);
          layers.remove();
        };
      } else {
        L.marker(result.guess, { icon: pin, title: t.yourGuess }).addTo(layers);
        L.polyline([result.guess, result.actual], {
          color: "#d9a441",
          dashArray: "5 5",
        }).addTo(layers);
        L.circleMarker(result.actual, {
          color: "#101115",
          weight: 3,
          fillColor: "#d9a441",
          fillOpacity: 1,
          radius: 10,
        })
          .addTo(layers)
          .bindTooltip(t.location, {
            permanent: true,
            direction: "top",
            offset: [0, -10],
          });
      }
    }
    return () => {
      layers.remove();
    };
  }, [map, cities, place, select, result, t, cityName]);
  useEffect(() => {
    if (!map || !result) return;
    map.fitBounds([result.guess, result.actual], {
      paddingTopLeft: [42, 92],
      paddingBottomRight: [50, 36],
      maxZoom: 17,
    });
  }, [map, result]);
  useEffect(() => {
    const m = map;
    if (!m || !cities) return;
    if (active) m.setView(active.center, 11);
    else
      m.fitBounds(
        cities.map((c) => c.center),
        { padding: [36, 36], maxZoom: 11 },
      );
  }, [cities, active, map]);
  useEffect(() => {
    const m = map;
    if (!m || !hint || result) return;
    const circle = L.circle([hint[0], hint[1]], {
      radius: hint[2],
      color: "#d9a441",
      weight: 1.75,
      dashArray: "6 5",
      fillOpacity: 0.14,
      interactive: false,
    }).addTo(m);
    const bounds = circle.getBounds();
    if (lastPin.current) bounds.extend(lastPin.current);
    m.fitBounds(bounds, {
      paddingTopLeft: [28, 55],
      paddingBottomRight: [50, 28],
    });
    return () => {
      circle.remove();
    };
  }, [hint, result, map]);
  return (
    <div className="map-wrap">
      <div
        id="map"
        ref={element}
        role="application"
        aria-label={cities ? t.cities : t.mapHelp}
      />
      {(turn || failed) && (
        <div className="map-status-banner" role="status">
          <span className="status-dot" />
          {failed
            ? t.mapError
            : result
              ? t.gold
              : turn?.district || (placed ? t.placed : t.place)}
        </div>
      )}
      <div className="map-zoom-stack">
        <button
          type="button"
          className="circle-btn"
          aria-label={t.mapIn}
          onClick={() => map?.zoomIn()}
        >
          <Plus />
        </button>
        <button
          type="button"
          className="circle-btn"
          aria-label={t.mapOut}
          onClick={() => map?.zoomOut()}
        >
          <Minus />
        </button>
      </div>
    </div>
  );
}
