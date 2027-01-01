// Codeprüfung des Panels (läuft in „Prüfen“): nur Regeln, die echte Fehler finden – keine Stilfragen.
// Bekannte Browser-Namen stehen unten, damit „nicht definiert“ nur bei echten Tippfehlern anschlägt.
const browser = Object.fromEntries(`window document customElements HTMLElement localStorage sessionStorage console setTimeout clearTimeout
  setInterval clearInterval requestAnimationFrame cancelAnimationFrame requestIdleCallback navigator location fetch Event CustomEvent
  ResizeObserver MutationObserver IntersectionObserver PerformanceObserver URL URLSearchParams Blob Image Intl matchMedia getComputedStyle
  performance AbortController history screen Notification AudioContext FileReader atob btoa crypto structuredClone queueMicrotask
  WebSocket TextEncoder TextDecoder DOMParser SpeechSynthesisUtterance speechSynthesis KeyboardEvent PointerEvent Node Element
  SVGElement innerWidth innerHeight devicePixelRatio alert confirm prompt self globalThis CSS DOMRect HTMLCanvasElement`
  .split(/\s+/).filter(Boolean).map((n) => [n, "readonly"]));

export default [
  {
    files: ["custom_components/hauswerk/frontend/*.js"],
    languageOptions: { ecmaVersion: 2024, sourceType: "script", globals: browser },
    rules: {
      "no-undef": "error",
      "no-dupe-class-members": "error",
      "no-dupe-keys": "error",
      "no-duplicate-case": "error",
      "no-unreachable": "error",
      "no-self-assign": "error",
      "no-cond-assign": "error",
      "use-isnan": "error",
      "valid-typeof": "error",
      "no-unsafe-negation": "error",
      "no-import-assign": "error",
      "no-func-assign": "error",
      "no-class-assign": "error",
      "no-const-assign": "error",
    },
  },
];
