import { useColorScheme } from "react-native";

import { useThemeStore } from "../store/theme";
import { palette } from "./tokens";

export function useTheme() {
  const system = useColorScheme();
  const mode = useThemeStore((state) => state.mode);
  const resolved = mode === "system" ? (system ?? "light") : mode;
  return { mode, resolved, colors: palette[resolved] };
}
