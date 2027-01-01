import L from "leaflet";
export const pin = L.divIcon({
  className: "pinframe-marker-icon",
  iconSize: [44, 52],
  iconAnchor: [22, 48],
  html: `
            <div class="guess-pin" aria-hidden="true">
              <svg width="40" height="48" viewBox="0 0 40 48" fill="none">
                <path d="M20 2C10.6 2 3 9.6 3 19c0 11.4 13.8 23.6 16.2 25.7a1.2 1.2 0 0 0 1.6 0C23.2 42.6 37 30.4 37 19 37 9.6 29.4 2 20 2Z" fill="#f4f4f6" stroke="#101115" stroke-width="2.5"/>
                <circle cx="20" cy="19" r="6.5" fill="#1b1d23"/>
                <circle cx="20" cy="19" r="2.5" fill="#d9a441"/>
              </svg>
            </div>
          `,
});
