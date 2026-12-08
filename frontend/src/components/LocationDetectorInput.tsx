import { ExternalLink, Loader2, LocateFixed, MapPin, Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { apiRequest } from "@/lib/api";
import type { PredefinedLocation } from "@/lib/types";

interface ReverseGeoResponse {
  location_name: string;
  display_name: string;
  city?: string | null;
  osm_url: string;
}

interface SearchGeoResponse {
  results: { location_name: string; display_name: string }[];
}

export function LocationDetectorInput({
  id = "location-input",
  value,
  onChange,
  placeholder = "Detect or type your area (e.g., Main Library, Downtown)",
  presets = [],
}: {
  id?: string;
  value: string;
  onChange: (nextValue: string) => void;
  placeholder?: string;
  presets?: PredefinedLocation[];
}) {
  const [detecting, setDetecting] = useState(false);
  const [searching, setSearching] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [detectedCoords, setDetectedCoords] = useState<{ lat: number; lon: number; osmUrl: string } | null>(null);
  const [suggestions, setSuggestions] = useState<{ location_name: string; display_name: string }[]>([]);

  const handleDetectLocation = () => {
    setErrorMsg(null);
    setStatusMsg(null);
    setSuggestions([]);

    if (!("geolocation" in navigator)) {
      setErrorMsg("Browser geolocation is not supported on this device. Please type or search your area.");
      return;
    }

    setDetecting(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        try {
          const data = await apiRequest<ReverseGeoResponse>(
            `/public/location/reverse?lat=${lat}&lon=${lon}`,
            { skipAuth: true }
          );
          onChange(data.location_name);
          setDetectedCoords({ lat, lon, osmUrl: data.osm_url });
          setStatusMsg(`Detected: ${data.location_name}`);
        } catch (err) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Map lookup unavailable. Please type or pick your location."
          );
        } finally {
          setDetecting(false);
        }
      },
      (geoErr) => {
        setDetecting(false);
        if (geoErr.code === geoErr.PERMISSION_DENIED) {
          setErrorMsg("Location permission was denied. Allow location access or enter your area below.");
        } else {
          setErrorMsg("Could not read GPS position. Please search or enter your location manually.");
        }
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleMapSearch = async () => {
    const q = value.trim();
    if (q.length < 2) return;
    setErrorMsg(null);
    setSearching(true);
    try {
      const res = await apiRequest<SearchGeoResponse>(
        `/public/location/search?q=${encodeURIComponent(q)}`,
        { skipAuth: true }
      );
      setSuggestions(res.results || []);
      if (!res.results?.length) setStatusMsg("No map places matched; using your typed text.");
    } catch {
      setErrorMsg("Map search unavailable; your typed location will still be saved.");
    } finally {
      setSearching(false);
    }
  };

  const bbox = detectedCoords
    ? `${detectedCoords.lon - 0.008},${detectedCoords.lat - 0.006},${detectedCoords.lon + 0.008},${detectedCoords.lat + 0.006}`
    : null;

  return (
    <div className="space-y-2.5">
      <div className="flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <MapPin className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
          <Input
            id={id}
            value={value}
            placeholder={placeholder}
            className="pl-9"
            onChange={(e) => {
              onChange(e.target.value);
              setSuggestions([]);
            }}
          />
        </div>
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={handleDetectLocation}
            disabled={detecting}
            title="Detect using Browser Location & Maps API"
          >
            {detecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <LocateFixed className="h-4 w-4 text-indigo-600" />}
            {detecting ? "Detecting..." : "Detect"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={handleMapSearch}
            disabled={searching || value.trim().length < 2}
            title="Search place on map"
          >
            {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
          </Button>
        </div>
      </div>

      {statusMsg && <p className="text-xs font-medium text-emerald-700">{statusMsg}</p>}
      {errorMsg && <p className="text-xs text-amber-700">{errorMsg}</p>}

      {suggestions.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-white divide-y divide-slate-100 text-xs shadow-xs">
          {suggestions.map((s, idx) => (
            <button
              key={idx}
              type="button"
              className="flex w-full flex-col px-3 py-2 text-left hover:bg-indigo-50"
              onClick={() => {
                onChange(s.location_name);
                setSuggestions([]);
                setStatusMsg(`Selected: ${s.location_name}`);
              }}
            >
              <span className="font-medium text-slate-900">{s.location_name}</span>
              <span className="truncate text-slate-500">{s.display_name}</span>
            </button>
          ))}
        </div>
      )}

      {detectedCoords && bbox && (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
          <iframe
            title="Detected Map Preview"
            className="h-36 w-full border-0"
            src={`https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${detectedCoords.lat},${detectedCoords.lon}`}
          />
          <div className="flex items-center justify-between px-3 py-1.5 text-[11px] text-slate-500">
            <span>Detected via OpenStreetMap</span>
            <a
              href={detectedCoords.osmUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
            >
              View full map <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </div>
      )}

      {presets.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-0.5">
          {presets.slice(0, 5).map((loc) => (
            <button
              key={loc.name}
              type="button"
              onClick={() => {
                onChange(loc.name);
                setSuggestions([]);
                setDetectedCoords(null);
                setStatusMsg(null);
              }}
              className={`rounded-full border px-2.5 py-0.5 text-[11px] transition-colors ${
                value === loc.name
                  ? "border-indigo-600 bg-indigo-50 font-medium text-indigo-700"
                  : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
              }`}
            >
              {loc.name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
