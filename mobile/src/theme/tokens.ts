export const palette = {
  dark: {
    background: "#0B1020",
    surface: "#141C2E",
    elevated: "#1C2740",
    primary: "#5B8CFF",
    accent: "#31C8A0",
    text: "#F5F7FF",
    muted: "#A6B0C3",
    border: "#29344D",
    danger: "#FF6B6B",
    warning: "#F6B73C",
    success: "#31C8A0",
  },
  light: {
    background: "#F5F7FB",
    surface: "#FFFFFF",
    elevated: "#EDF2FA",
    primary: "#356AE6",
    accent: "#168C70",
    text: "#172033",
    muted: "#687386",
    border: "#DCE3EE",
    danger: "#C93B3B",
    warning: "#B96B00",
    success: "#168C70",
  },
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };
export const radius = { sm: 10, md: 16, lg: 22, pill: 999 };
export const typography = {
  display: { fontSize: 34, lineHeight: 40, fontWeight: "800" as const },
  title: { fontSize: 24, lineHeight: 30, fontWeight: "800" as const },
  heading: { fontSize: 18, lineHeight: 24, fontWeight: "700" as const },
  body: { fontSize: 16, lineHeight: 23, fontWeight: "400" as const },
  label: { fontSize: 14, lineHeight: 20, fontWeight: "700" as const },
  caption: { fontSize: 13, lineHeight: 18, fontWeight: "500" as const },
};
