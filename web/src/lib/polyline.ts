export interface LatLng {
  lat: number;
  lng: number;
}

/** Google's encoded polylines: differences between points, in base 64 from "?". */
export function decode(line: string): LatLng[] {
  const points: LatLng[] = [];
  let [at, lat, lng] = [0, 0, 0];
  const next = (): number | null => {
    let [value, shift] = [0, 0];
    while (at < line.length) {
      const bits = line.charCodeAt(at++) - 63;
      value |= (bits & 31) << shift;
      shift += 5;
      if (bits < 32) return value & 1 ? ~(value >> 1) : value >> 1;
    }
    return null;
  };
  while (at < line.length) {
    const [north, east] = [next(), next()];
    if (north === null || east === null) break;
    points.push({ lat: (lat += north) / 1e5, lng: (lng += east) / 1e5 });
  }
  return points;
}
