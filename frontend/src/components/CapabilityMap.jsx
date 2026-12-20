import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { formatFacilityType, formatTraumaTier } from '../lib/labels';

function makeDotIcon(color, size = 14) {
  return L.divIcon({
    className: 'rs-map-dot',
    html: `<span style="display:block;width:${size}px;height:${size}px;border-radius:9999px;background:${color};border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,0.3);"></span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export default function CapabilityMap({
  center = [20.2961, 85.8245],
  facilities = [],
  recommended = null,
  nearest = null,
  offline = false,
  onPickCenter = null,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const tileLayerRef = useRef(null);
  const overlayRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, { center, zoom: 12, zoomControl: true });
    overlayRef.current = L.layerGroup().addTo(map);
    if (onPickCenter) {
      map.on('click', (e) => onPickCenter(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5))));
    }
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
      tileLayerRef.current = null;
    }
    if (!offline) {
      const layer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 18,
      });
      layer.addTo(map);
      tileLayerRef.current = layer;
    }
  }, [offline]);

  useEffect(() => {
    const map = mapRef.current;
    const grp = overlayRef.current;
    if (!map || !grp) return;
    grp.clearLayers();

    L.marker(center, { icon: makeDotIcon('#C81E2B', 18) })
      .bindPopup('<strong>Crash spot</strong>')
      .addTo(grp);

    for (const fac of facilities) {
      const isRec = recommended && fac.id === recommended.id;
      const isNear = nearest && fac.id === nearest.id && (!recommended || recommended.id !== nearest.id);
      const color = !fac.is_accepting
        ? '#8A8C91'
        : isRec
        ? '#1A6B4A'
        : isNear
        ? '#9A5B00'
        : fac.facility_type === 'blood_bank'
        ? '#C81E2B'
        : '#141517';
      const typeLabel =
        fac.trauma_tier && fac.trauma_tier !== 'none'
          ? formatTraumaTier(fac.trauma_tier)
          : formatFacilityType(fac.facility_type);
      const popupHtml = `
        <div style="font-family:'IBM Plex Sans',sans-serif;font-size:13px;min-width:170px;">
          <strong>${escapeHtml(fac.name)}</strong><br/>
          <span>${escapeHtml(typeLabel)}</span><br/>
          <span>${fac.is_accepting ? 'Open for cases' : 'Full / paused'}</span>
          ${fac.phone ? `<br/><a href="tel:${escapeHtml(fac.phone)}">${escapeHtml(fac.phone)}</a>` : ''}
        </div>
      `;
      L.marker([fac.lat, fac.lng], { icon: makeDotIcon(color, isRec ? 18 : 13) })
        .bindPopup(popupHtml)
        .addTo(grp);
    }

    if (nearest && (!recommended || nearest.id !== recommended.id) && nearest.geometry?.length) {
      L.polyline(nearest.geometry, { color: '#9A5B00', weight: 2.5, dashArray: '6 6' }).addTo(grp);
    }
    if (recommended && recommended.geometry?.length) {
      L.polyline(recommended.geometry, { color: '#1A6B4A', weight: 4 }).addTo(grp);
    }

    map.setView(center, map.getZoom());
  }, [center, facilities, recommended, nearest]);

  return (
    <div
      ref={containerRef}
      className={`map-frame ${offline ? 'offline-map-bg' : ''}`}
      aria-label="Map of nearby hospitals"
    />
  );
}

function escapeHtml(str) {
  return String(str || '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}
