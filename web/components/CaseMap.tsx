"use client";

import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import type { CircleMarker, LayerGroup, Map as LeafletMap } from "leaflet";
import { nice, urgencyColor } from "../lib/caseStyle";
import type { CaseRow } from "../lib/casesApi";

interface Props {
  cases: CaseRow[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

type Leaflet = typeof import("leaflet");

// Peshawar, the area of our fake data. The map zooms to the cases as soon as there are some.
const START_VIEW: [number, number] = [34.0151, 71.5249];

export default function CaseMap({ cases, selectedId, onSelect }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const layer = useRef<LayerGroup | null>(null);
  const lib = useRef<Leaflet | null>(null);
  const markers = useRef(new Map<string, CircleMarker>());
  const pick = useRef(onSelect);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    pick.current = onSelect;
  }, [onSelect]);

  // Create the map once. Leaflet needs the browser, so it is loaded here and not on the server.
  useEffect(() => {
    let cancelled = false;
    const shown = markers.current;
    void import("leaflet").then((mod) => {
      if (cancelled || !box.current || map.current) return;
      const L = ("default" in mod ? mod.default : mod) as Leaflet;
      lib.current = L;
      const created = L.map(box.current).setView(START_VIEW, 12);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(created);
      layer.current = L.layerGroup().addTo(created);
      map.current = created;
      setReady(true);
    });
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
      layer.current = null;
      shown.clear();
      setReady(false);
    };
  }, []);

  // One circle per case: its colour is the urgency and its size grows with the number of reports.
  useEffect(() => {
    const L = lib.current;
    if (!ready || !L || !map.current || !layer.current) return;
    layer.current.clearLayers();
    markers.current.clear();
    const points: [number, number][] = [];
    for (const c of cases) {
      const marker = L.circleMarker([c.lat, c.lng], {
        radius: 8 + Math.min(c.report_count, 10),
        color: "#1f2937",
        weight: 1,
        fillColor: urgencyColor(c.urgency_score),
        fillOpacity: 0.85,
      });
      marker.bindTooltip(`${nice(c.category)} · urgency ${c.urgency_score} · ${c.report_count} report(s)`);
      marker.on("click", () => pick.current(c.id));
      marker.addTo(layer.current);
      markers.current.set(c.id, marker);
      points.push([c.lat, c.lng]);
    }
    if (points.length > 0) map.current.fitBounds(L.latLngBounds(points).pad(0.2), { maxZoom: 16 });
  }, [cases, ready]);

  // Outline the selected case
  useEffect(() => {
    if (!ready) return;
    markers.current.forEach((marker, id) => {
      const selected = id === selectedId;
      marker.setStyle({ weight: selected ? 4 : 1, color: selected ? "#2563eb" : "#1f2937" });
      if (selected) marker.bringToFront();
    });
    const chosen = cases.find((c) => c.id === selectedId);
    if (chosen && map.current) map.current.panTo([chosen.lat, chosen.lng]);
  }, [selectedId, cases, ready]);

  return <div ref={box} className="relative z-0 h-80 w-full rounded-lg border border-slate-300 lg:h-[32rem]" />;
}
