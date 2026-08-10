/**
 * Inline stroke icons. Kept local rather than pulling an icon package so the
 * bundle stays small and nothing is fetched at runtime.
 */
type P = { className?: string };

const base = (className?: string) => ({
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.75,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  className,
});

export const IconShield = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M12 3l7 3v6c0 4.2-2.9 7.9-7 9-4.1-1.1-7-4.8-7-9V6l7-3z" />
    <path d="M9.2 12.2l2 2 3.6-3.9" />
  </svg>
);

export const IconHome = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M4 10.2L12 4l8 6.2V19a1 1 0 01-1 1h-4v-6H9v6H5a1 1 0 01-1-1z" />
  </svg>
);

export const IconTarget = ({ className }: P) => (
  <svg {...base(className)}>
    <circle cx="12" cy="12" r="8" />
    <circle cx="12" cy="12" r="4" />
    <circle cx="12" cy="12" r="1" />
  </svg>
);

export const IconMoney = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M12 3v18" />
    <path d="M16 7.5c0-1.7-1.8-2.5-4-2.5s-4 .9-4 2.6c0 3.7 8 1.9 8 5.6 0 1.8-1.8 2.8-4 2.8s-4-.9-4-2.6" />
  </svg>
);

export const IconTruck = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M3 7a1 1 0 011-1h9v9H4a1 1 0 01-1-1z" />
    <path d="M13 10h4l3 3v2a1 1 0 01-1 1h-6z" />
    <circle cx="7.5" cy="17.5" r="1.8" />
    <circle cx="16.5" cy="17.5" r="1.8" />
  </svg>
);

export const IconBulb = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M9 17h6" />
    <path d="M10 20.5h4" />
    <path d="M12 3a5.5 5.5 0 00-3.2 10c.5.4.8 1 .9 1.6h4.6c.1-.6.4-1.2.9-1.6A5.5 5.5 0 0012 3z" />
  </svg>
);

export const IconUsers = ({ className }: P) => (
  <svg {...base(className)}>
    <circle cx="9.5" cy="8" r="3.2" />
    <path d="M3.5 19a6 6 0 0112 0" />
    <path d="M16.5 5.6a3 3 0 010 5.6M17.5 14.4a5.6 5.6 0 013 4.6" />
  </svg>
);

export const IconAlert = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M12 4.5l8.5 14.5h-17z" />
    <path d="M12 10v3.5" />
    <path d="M12 16.4h.01" />
  </svg>
);

export const IconEye = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12z" />
    <circle cx="12" cy="12" r="2.7" />
  </svg>
);

export const IconLayers = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M12 3.5l8.5 4.2-8.5 4.2-8.5-4.2z" />
    <path d="M3.5 12.2l8.5 4.2 8.5-4.2" />
    <path d="M3.5 16.4l8.5 4.1 8.5-4.1" />
  </svg>
);

export const IconArrowRight = ({ className }: P) => (
  <svg {...base(className)}>
    <path d="M5 12h13" />
    <path d="M13 6.5l5.5 5.5-5.5 5.5" />
  </svg>
);
