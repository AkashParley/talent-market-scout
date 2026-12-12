export function Terrain() {
  return (
    <svg className="terrain" viewBox="0 0 500 420" aria-hidden="true">
      <defs>
        <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">
          <path
            d="M28 0H0V28"
            stroke="#b1ddd6"
            strokeOpacity=".12"
            fill="none"
          />
        </pattern>
        <linearGradient id="beam">
          <stop stopColor="#8affc9" stopOpacity=".02" />
          <stop offset="1" stopColor="#8affc9" stopOpacity=".36" />
        </linearGradient>
      </defs>
      <rect width="500" height="420" fill="url(#grid)" />
      <g stroke="#6bd8bf" strokeWidth=".85" fill="none" opacity=".52">
        {Array.from({ length: 41 }, (_, i) => (
          <path
            key={i}
            transform={"translate(290 203) scale(" + (0.16 + i * 0.047) + ")"}
            d="M-175 -12 C-210 -74 -100 -67 -89 -132 S-20 -199 44 -127 S185 -130 157 -25 S218 86 94 107 S-14 182 -57 96 S-145 58 -175 -12Z"
          />
        ))}
      </g>
      <g
        transform="translate(264 196)"
        fill="none"
        stroke="#b8ffe6"
        strokeOpacity=".45"
      >
        {[57, 113, 168].map((r) => (
          <circle key={r} r={r} />
        ))}
        <path
          d="M0 0L15 -167A168 168 0 0 1 152 -72Z"
          stroke="none"
          fill="url(#beam)"
        />
        <path d="M0 0L152 -72" stroke="#c1ffea" strokeOpacity="1" />
        {[
          [0, 0],
          [98, -47],
          [-77, -81],
          [-106, 48],
          [53, 94],
        ].map(([x, y], i) => (
          <g key={i} transform={"translate(" + x + " " + y + ")"}>
            <circle r={i ? 12 : 22} fill="#afffd8" fillOpacity=".13" />
            <circle r={i ? 4 : 7} fill={i ? "#acffe2" : "#f9ffb9"} />
          </g>
        ))}
      </g>
    </svg>
  );
}
