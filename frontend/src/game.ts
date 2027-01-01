import { english } from "./i18n";
export type Position = [number, number];
export type City = {
  id: number;
  name: string;
  country: string;
  region: number | null;
  center: Position;
  radius: number;
};
export type Tiles = { url: string; credit: string; link: string };
export type Catalog = { cities: City[]; tiles: Tiles };
export type Result = {
  city: string;
  number: number;
  score: number;
  distance: number;
  actual: Position;
  guess: Position;
};
export type Turn = {
  game: string;
  area: number;
  number: number;
  city: City;
  score: number;
  mode: "classic" | "daily" | "practice";
  level: string;
  image: string;
  panorama: boolean;
  challenge: string | null;
  credits: {
    author: string;
    source: string;
    license: string;
    license_url: string;
    provider: string;
  };
  district: string;
  hint: [number, number, number] | null;
  result: Result | null;
  summary: Result[] | null;
};

export const distance = english.distance;
export function shareText(
  score: number,
  rows: Result[],
  locale = english,
  area = 0,
) {
  const { city, t, format, points, distance } = locale;
  const cities = new Set(rows.map((r) => r.city));
  return `Pinframe · ${area < 0 ? locale.areaName(area) : cities.size === 1 ? city(rows[0].city) : t.Russia}\n${format(score)} / ${points(25000)}\n${rows.map((r) => distance(r.distance)).join(" · ")}`;
}
export function local(key: string) {
  try {
    return localStorage.getItem(`pinframe.${key}`);
  } catch {
    return null;
  }
}
export function save(key: string, value: string) {
  try {
    localStorage.setItem(`pinframe.${key}`, value);
  } catch {
    /* Private browsing may disable storage. */
  }
}
export function stats() {
  return {
    games: Number(local("games")),
    best: Number(local("best")),
    rounds: Number(local("rounds")),
  };
}

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(String(status));
  }
}
export async function api<T>(url: string, body?: object): Promise<T> {
  const response = await fetch(`/api/v1/${url}`, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json();
}
