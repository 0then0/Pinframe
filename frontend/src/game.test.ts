import { expect, it } from "vitest";
import { distance, type Result, shareText } from "./game";
import { dictionary, languageFor } from "./i18n";

const row: Result = {
  number: 1,
  city: "Voronezh",
  distance: 1220,
  score: 2010,
  actual: [51, 39],
  guess: [51, 40],
};
it("formats distances at street and city scales", () => {
  expect(distance(28.6)).toBe("29 m");
  expect(distance(1220)).toBe("1.22 km");
});
it("shares results without leaking answers", () => {
  const text = shareText(2010, [row]);
  expect(text).toContain("Voronezh");
  expect(text).toContain("1.22 km");
  expect(text).not.toContain("51");
  expect(shareText(4000, [row, { ...row, city: "Kazan" }])).toContain("Russia");
});

it("localizes scores, shared city names and decimal distances", () => {
  const ru = dictionary(languageFor("ru-RU"));
  expect(ru.points(1)).toBe("1 очко");
  expect(ru.points(22)).toBe("22 очка");
  expect(ru.points(111)).toBe("111 очков");
  expect(shareText(2010, [row], ru)).toContain("Воронеж");
  expect(ru.city("New city")).toBe("New city");
  expect(dictionary(languageFor("pt-BR")).distance(1230)).toBe("1,23 km");
  expect(languageFor("ar")).toBe("en");
});

it("identifies world challenges and translates countries", () => {
  const ru = dictionary("ru");
  expect(shareText(2000, [row], ru, -3)).toContain("Азия");
  expect(ru.country("JP")).toBe("Япония");
  expect(shareText(2000, [row], ru, -1)).toContain("Весь мир");
});
