import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ApiError,
  api,
  type Catalog,
  local,
  type Position,
  save,
  shareText,
  stats,
  type Turn,
} from "./game";
import { dictionary, Locale, languageFor, languages, useLocale } from "./i18n";
import { Bulb, Check, Credits, Logo, Moon } from "./icons";
import { MapPanel } from "./Map";
import { Photo } from "./Photo";
import "./style.css";

function Modal({
  label,
  close,
  children,
}: {
  label: string;
  close: () => void;
  children: ReactNode;
}) {
  const { t } = useLocale();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal-dialog"
      aria-label={label}
      onClose={close}
    >
      <div className="modal-header">
        <h2 className="modal-title">{label}</h2>
        <button
          type="button"
          className="modal-close"
          aria-label={t.close}
          onClick={() => ref.current?.close()}
        >
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}

function PhotoTitle({ turn }: { turn: Turn }) {
  const { t } = useLocale();
  const [name, setName] = useState<string | null>();
  useEffect(() => {
    let current = true;
    api<string>(`games/${turn.game}/${turn.number}/title/`)
      .then((value) => {
        if (current) setName(value);
      })
      .catch(() => {
        if (current) setName(null);
      });
    return () => {
      current = false;
    };
  }, [turn.game, turn.number]);
  return (
    <>
      <dt>{t.title}</dt>
      <dd>{name === null ? t.original : (name ?? t.loading)}</dd>
    </>
  );
}

function searchKey(value: string) {
  return value.trim().toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
}

function inRegion(city: Catalog["cities"][number], region: number) {
  return (
    region === -1 ||
    (region === 0 ? city.country === "RU" : city.region === region)
  );
}

function Setup({
  catalog,
  start,
  busy,
}: {
  catalog: Catalog;
  start: (body: object) => void;
  busy: boolean;
}) {
  const { t, city, country, format, areaName } = useLocale();
  const [area, setArea] = useState(-1);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("classic");
  const [level, setLevel] = useState("standard");
  const active = catalog.cities.find((c) => c.id === area);
  const [region, setRegion] = useState(-1);
  const regions = [0, ...Object.keys(t.regions).map(Number)].filter((id) =>
    catalog.cities.some((c) => inRegion(c, id)),
  );
  function chooseRegion(id: number) {
    setRegion(id);
    setArea(id);
    setQuery("");
  }
  const mapCities = useMemo(
    () => catalog.cities.filter((c) => inRegion(c, region)),
    [catalog.cities, region],
  );
  const term = searchKey(query);
  const cities = mapCities.filter((c) =>
    searchKey(
      `${city(c.name)} ${c.name} ${country(c.country)} ${c.country}`,
    ).includes(term),
  );
  const scope = areaName(region);
  const challenge = new URLSearchParams(location.search).get("challenge");
  return (
    <main className="workspace setup">
      <section className="picker">
        <h1>{t.heading}</h1>
        <p className="modal-body">{t.intro}</p>
        {challenge ? (
          <>
            <h2 className="modal-title">{t.invited}</h2>
            <button
              type="button"
              disabled={busy}
              className="confirm-btn"
              onClick={() => start({ challenge })}
            >
              {t.challenge}
            </button>
            <a href="/">{t.different}</a>
          </>
        ) : (
          <>
            <div className="areas">
              <button
                type="button"
                aria-pressed={region === -1}
                onClick={() => chooseRegion(-1)}
              >
                {t.world}
              </button>
              {regions.length > 0 && (
                <select
                  aria-label={t.region}
                  data-selected={region !== -1}
                  value={region !== -1 ? region : ""}
                  onChange={(e) => chooseRegion(Number(e.target.value))}
                >
                  <option value="" disabled>
                    {t.region}
                  </option>
                  {regions.map((id) => (
                    <option key={id} value={id}>
                      {areaName(id)}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <label className="city-search" htmlFor="search">
              {t.choose}
              <span>
                {t.cities} · {format(cities.length)}
              </span>
            </label>
            <input
              id="search"
              type="search"
              placeholder={t.search}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setArea(region);
              }}
            />
            <div key={region} className="cities">
              {active && (
                <button type="button" onClick={() => chooseRegion(region)}>
                  ← {scope}
                </button>
              )}
              {cities.map((c) => (
                <button
                  type="button"
                  key={c.id}
                  aria-description={country(c.country)}
                  aria-pressed={c.id === area}
                  onClick={() => setArea(c.id === area ? region : c.id)}
                >
                  <span>{city(c.name)}</span>
                  <span className="country-label" aria-hidden="true">
                    {country(c.country)}
                  </span>
                </button>
              ))}
              {!cities.length && <p className="modal-body">{t.empty}</p>}
            </div>
            <div className="settings">
              <label>
                {t.mode}
                <select value={mode} onChange={(e) => setMode(e.target.value)}>
                  <option value="classic">{t.classic}</option>
                  <option value="daily">{t.daily}</option>
                  <option value="practice">{t.practice}</option>
                </select>
              </label>
              <label>
                {t.level}
                <select
                  value={level}
                  onChange={(e) => setLevel(e.target.value)}
                >
                  <option value="easy">{t.easy}</option>
                  <option value="standard">{t.standard}</option>
                  <option value="hard">{t.hard}</option>
                </select>
              </label>
            </div>
            <p className="modal-body">
              {mode === "daily"
                ? t.dailyInfo
                : mode === "practice"
                  ? t.practiceInfo
                  : t.classicInfo}
            </p>
            <button
              type="button"
              className="confirm-btn"
              disabled={busy}
              onClick={() => start({ area, mode, level })}
            >
              {busy
                ? t.loading
                : `${t.play} · ${active ? city(active.name) : scope}`}
            </button>
          </>
        )}
      </section>
      <section className="map-panel" aria-label={t.chooseMap}>
        <div className="map-bar">
          <span className="city-name">
            {active ? city(active.name) : scope}
          </span>
          <span className="mode-label">
            {t.cities} · {format(mapCities.length)}
          </span>
        </div>
        <MapPanel
          tiles={catalog.tiles}
          cities={mapCities}
          active={active}
          select={setArea}
        />
      </section>
    </main>
  );
}

function focusCopyField(field: HTMLTextAreaElement | null) {
  field?.focus();
}

function Summary({ turn }: { turn: Turn }) {
  const locale = useLocale();
  const { t, format, points, distance, city } = locale;
  const [notice, setNotice] = useState<"copied" | "manual" | null>(null);
  const [fallback, setFallback] = useState("");
  if (!turn.summary) return null;
  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice("copied");
      setFallback("");
    } catch {
      setFallback(value);
      setNotice("manual");
    }
  }
  return (
    <main className="finish">
      <section className="modal-dialog">
        <h1>{t.complete}</h1>
        <p className="city-name">
          {format(turn.score)} / {points(25000)}
        </p>
        <ol>
          {turn.summary.map((r) => (
            <li key={r.number}>
              <span>
                {r.number}. {city(r.city)}
              </span>
              <span>{distance(r.distance)}</span>
              <strong>{format(r.score)}</strong>
            </li>
          ))}
        </ol>
        <div className="flex flex-wrap gap-[8px]">
          <button
            type="button"
            className="pill-btn"
            onClick={() =>
              copy(shareText(turn.score, turn.summary ?? [], locale, turn.area))
            }
          >
            {t.copy}
          </button>
          <button
            type="button"
            className="pill-btn"
            onClick={() =>
              copy(`${location.origin}/?challenge=${turn.challenge}`)
            }
          >
            {t.link}
          </button>
        </div>
        <p role="status">{notice && t[notice]}</p>
        {fallback && (
          <textarea
            readOnly
            ref={focusCopyField}
            aria-label={t.manual}
            value={fallback}
            onFocus={(e) => e.target.select()}
          />
        )}
        <a className="confirm-btn" href="/">
          {t.again}
        </a>
      </section>
    </main>
  );
}

function App() {
  const [language, setLanguage] = useState(() =>
    languageFor(local("language") || navigator.language),
  );
  const locale = useMemo(() => dictionary(language), [language]);
  const { t, city, points, format, distance } = locale;
  useEffect(() => {
    document.documentElement.lang = language;
    document.title = `Pinframe · ${t.game}`;
    save("language", language);
  }, [language, t]);
  const [light, setLight] = useState(local("theme") === "light");
  const [catalog, setCatalog] = useState<Catalog>();
  const [error, setError] = useState<
    "loadError" | "expired" | "limit" | "failed" | "unavailable" | null
  >(null);
  const [turn, setTurn] = useState<Turn>();
  const [pin, setPin] = useState<Position>();
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState(false);
  const [modal, setModal] = useState<"credits" | "stats" | null>(null);
  const personal = stats();
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    save("theme", light ? "light" : "dark");
  }, [light]);
  useEffect(() => {
    api<Catalog>("cities/")
      .then(setCatalog)
      .catch(() => setError("loadError"));
  }, []);
  async function request(body: object, action?: string) {
    setBusy(true);
    setError(null);
    try {
      const next = await api<Turn>(
        action && turn
          ? `games/${turn.game}/${turn.number}/${action}/`
          : "games/",
        body,
      );
      if (next.number !== turn?.number) setPin(undefined);
      if (next.result && !turn?.result) {
        save("rounds", String(personal.rounds + 1));
        if (next.summary) {
          save("games", String(personal.games + 1));
          save("best", String(Math.max(personal.best, next.score)));
        }
      }
      setTurn(next);
    } catch (e) {
      if (!(e instanceof ApiError)) setError("failed");
      else if (e.status === 429) setError("limit");
      else if (e.status === 404) setError("expired");
      else if (e.status === 400) setError("unavailable");
      else setError("failed");
    } finally {
      setBusy(false);
    }
  }
  const credits = turn?.credits;
  const result = turn?.result;
  return (
    <Locale.Provider value={locale}>
      <div className="app">
        <header className="header">
          <a
            className="brand"
            aria-label={`Pinframe · ${t.newGame}`}
            href="/"
            title={t.newGame}
          >
            <Logo />
            <span className="brand-name">Pinframe</span>
          </a>
          <div className="header-controls">
            <label className="language-picker">
              <span aria-hidden="true">{language.toUpperCase()}</span>
              <select
                aria-label={t.language}
                value={language}
                onChange={(e) => setLanguage(languageFor(e.target.value))}
              >
                {Object.entries(languages).map(([code, label]) => (
                  <option key={code} lang={code} value={code}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {turn && !finished ? (
              <button
                type="button"
                className="pill-btn"
                aria-haspopup="dialog"
                onClick={() => setModal("credits")}
              >
                <Credits />
                {t.credits}
              </button>
            ) : (
              <button
                type="button"
                className="pill-btn"
                onClick={() => setModal("stats")}
              >
                {t.stats}
              </button>
            )}
            <button
              type="button"
              role="switch"
              aria-label={t.theme}
              aria-checked={light}
              className="theme-switch"
              onClick={() => setLight(!light)}
            >
              <span className="theme-switch-knob">
                <Moon />
              </span>
            </button>
          </div>
        </header>
        {error && (
          <div className="alert" role="alert">
            {t[error]} <a href="/">{t.restart}</a>
          </div>
        )}
        {!catalog ? (
          !error && (
            <p className="center" role="status">
              {t.loadingCities}
            </p>
          )
        ) : !catalog.cities.length ? (
          <p className="center" role="status">
            {t.none}
          </p>
        ) : !turn ? (
          <Setup catalog={catalog} start={request} busy={busy} />
        ) : finished ? (
          <Summary turn={turn} />
        ) : (
          <main className="workspace round">
            <Photo key={turn.image} src={turn.image} />
            <section className="map-panel" aria-label={t.guess}>
              <div className="map-bar">
                <div className="map-meta">
                  <div className="city-block">
                    <span className="city-name">{city(turn.city.name)}</span>
                    <span className="city-country">
                      {locale.country(turn.city.country)}
                    </span>
                  </div>
                  <span className="round-counter">
                    {turn.mode === "practice"
                      ? `${t.round} ${turn.number}`
                      : `${turn.number} / 5`}
                  </span>
                  <span className="mode-label">{t[turn.mode]}</span>
                </div>
                <div className="score-display">{points(turn.score)}</div>
              </div>
              <MapPanel
                key={turn.image}
                tiles={catalog.tiles}
                turn={turn}
                place={setPin}
              />
              <div className="action-bar">
                {result ? (
                  <>
                    <div role="status" className="result">
                      {distance(result.distance)} · +{points(result.score)}
                    </div>
                    <button
                      type="button"
                      disabled={busy}
                      className="confirm-btn"
                      onClick={() =>
                        turn.summary ? setFinished(true) : request({}, "next")
                      }
                    >
                      {turn.summary ? t.summary : t.next}
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      type="button"
                      className="hint-btn"
                      aria-pressed={!!turn.hint}
                      disabled={busy || !!turn.hint}
                      onClick={() => request({}, "hint")}
                    >
                      <Bulb />
                      {turn.hint ? t.hintOn : t.hint}
                      <span className="hint-penalty">−{points(250)}</span>
                    </button>
                    <button
                      type="button"
                      className="confirm-btn"
                      disabled={!pin || busy}
                      onClick={() =>
                        pin && request({ lat: pin[0], lon: pin[1] }, "guess")
                      }
                    >
                      <Check />
                      {t.confirm}
                    </button>
                  </>
                )}
              </div>
            </section>
          </main>
        )}
        {modal && (
          <Modal label={t[modal]} close={() => setModal(null)}>
            {modal === "credits" && credits ? (
              <>
                <p className="modal-body">
                  {turn?.panorama && t.panorama} {t.changes}
                </p>
                <dl className="modal-list">
                  {turn && <PhotoTitle turn={turn} />}
                  <dt>{t.author}</dt>
                  <dd>
                    {credits.provider === "mapillary" ? (
                      <a
                        href={
                          "https://www.mapillary.com/app/user/" +
                          encodeURIComponent(credits.author)
                        }
                        target="_blank"
                        rel="noreferrer"
                      >
                        {credits.author}
                      </a>
                    ) : (
                      credits.author
                    )}
                  </dd>
                  <dt>{t.source}</dt>
                  <dd>
                    <a href={credits.source} target="_blank" rel="noreferrer">
                      {credits.provider === "commons"
                        ? "Wikimedia Commons"
                        : credits.provider === "panoramax"
                          ? "Panoramax"
                          : "Mapillary"}
                    </a>
                  </dd>
                  <dt>{t.license}</dt>
                  <dd>
                    <a
                      href={credits.license_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {credits.license}
                    </a>
                  </dd>
                </dl>
              </>
            ) : (
              <>
                <p className="modal-body">{t.stored}</p>
                <dl className="modal-list">
                  <dt>{t.rounds}</dt>
                  <dd>{format(personal.rounds)}</dd>
                  <dt>{t.games}</dt>
                  <dd>{format(personal.games)}</dd>
                  <dt>{t.best}</dt>
                  <dd>{points(personal.best)}</dd>
                </dl>
              </>
            )}
          </Modal>
        )}
      </div>
    </Locale.Provider>
  );
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
