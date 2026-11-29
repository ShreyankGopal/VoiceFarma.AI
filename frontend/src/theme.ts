// Design tokens for VoiceFarma.AI (from /app/design_guidelines.json). Light theme only.
// Plain key = background, `on` partner = text/icon on it.
import { useMemo } from "react";
import { Appearance, StyleSheet, useColorScheme, ViewStyle, TextStyle, ImageStyle } from "react-native";

type NamedStyles<T> = { [P in keyof T]: ViewStyle | TextStyle | ImageStyle };

export type ColorScheme = "light" | "dark";

const light = {
  surface: "#F9F9F7",
  onSurface: "#1C1C1C",
  surfaceSecondary: "#FFFFFF",
  onSurfaceSecondary: "#1C1C1C",
  surfaceTertiary: "#F1F0E9",
  onSurfaceTertiary: "#1C1C1C",
  surfaceInverse: "#2B2D2C",
  onSurfaceInverse: "#FFFFFF",
  muted: "#5C5E5D",

  brand: "#E07A5F",
  onBrand: "#FFFFFF",
  brandPrimary: "#D7694C",
  onBrandPrimary: "#FFFFFF",
  brandSecondary: "#3D8C66",
  onBrandSecondary: "#FFFFFF",
  brandTertiary: "#F2E3DF",
  onBrandTertiary: "#4A2C23",

  success: "#3D8C66",
  onSuccess: "#FFFFFF",
  successSoft: "#E3F1EA",
  warning: "#E69F00",
  onWarning: "#2B2D2C",
  warningSoft: "#FFF3D6",
  error: "#C0392B",
  onError: "#FFFFFF",
  errorSoft: "#FBE7E4",
  info: "#4A6FA5",
  onInfo: "#FFFFFF",
  infoSoft: "#E6EDF7",

  border: "#E4E3DF",
  borderStrong: "#AFAEA9",
  divider: "#E4E3DF",
  pressed: "rgba(28, 28, 28, 0.05)",
  disabled: "rgba(28, 28, 28, 0.2)",
  focused: "#D7694C",
  shadow: "#000000",
};

export type ThemeColors = typeof light;

export const defaultScheme = "light" satisfies ColorScheme;

export const themes: { light: ThemeColors; dark?: ThemeColors } = { light };

export const spacing = { xs: 8, sm: 12, md: 16, lg: 24, xl: 32, xxl: 40, xxxl: 48 };
export const radius = { sm: 8, md: 12, lg: 20, pill: 999 };
export const font = { sm: 14, base: 16, lg: 18, xl: 22, xxl: 28 };

export function setColorScheme(scheme: ColorScheme | null) {
  Appearance.setColorScheme?.(scheme ?? "unspecified");
}

setColorScheme?.(themes.dark ? null : defaultScheme);

export function useTheme(): { scheme: ColorScheme; colors: ThemeColors } {
  const system = useColorScheme();
  const scheme: ColorScheme = (system === "light" || system === "dark") && themes[system] ? system : defaultScheme;
  return { scheme, colors: themes[scheme] ?? themes.light };
}

export const colors = light;

export function makeStyles<T extends NamedStyles<T> | NamedStyles<any>>(
  factory: (colors: ThemeColors) => T & NamedStyles<any>,
): () => T {
  return function useStyles(): T {
    const { colors } = useTheme();
    return useMemo(() => StyleSheet.create(factory(colors)) as T, [colors]);
  };
}
