import type { ReactNode } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputProps,
  type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { useTheme } from "../theme/useTheme";
import { radius, spacing, typography } from "../theme/tokens";

export function Screen({
  children,
  scroll = false,
  style,
}: {
  children: ReactNode;
  scroll?: boolean;
  style?: ViewStyle;
}) {
  const { colors } = useTheme();
  return (
    <SafeAreaView
      edges={["top", "left", "right"]}
      style={[styles.screen, { backgroundColor: colors.background }, style]}
    >
      {children}
    </SafeAreaView>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  const { colors } = useTheme();
  return (
    <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.border }, style]}>
      {children}
    </View>
  );
}

export function Heading({ children, size = "title" }: { children: ReactNode; size?: "display" | "title" | "heading" }) {
  const { colors } = useTheme();
  return <Text style={[typography[size], { color: colors.text }]}>{children}</Text>;
}

export function Body({ children, muted = false }: { children: ReactNode; muted?: boolean }) {
  const { colors } = useTheme();
  return (
    <Text style={[typography.body, { color: muted ? colors.muted : colors.text }]}>
      {children}
    </Text>
  );
}

export function Button({
  label,
  onPress,
  loading = false,
  secondary = false,
  disabled = false,
}: {
  label: string;
  onPress: () => void;
  loading?: boolean;
  secondary?: boolean;
  disabled?: boolean;
}) {
  const { colors } = useTheme();
  const background = secondary ? colors.surface : colors.primary;
  const foreground = secondary ? colors.primary : "#FFFFFF";
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled || loading}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        { backgroundColor: background, borderColor: secondary ? colors.primary : background, opacity: disabled || pressed ? 0.72 : 1 },
      ]}
    >
      {loading ? <ActivityIndicator color={foreground} /> : (
        <Text style={[typography.label, { color: foreground }]}>{label}</Text>
      )}
    </Pressable>
  );
}

export function Field({
  label,
  error,
  ...props
}: TextInputProps & { label: string; error?: string }) {
  const { colors } = useTheme();
  return (
    <View style={styles.field}>
      <Text style={[typography.label, { color: colors.text }]}>{label}</Text>
      <TextInput
        {...props}
        accessibilityLabel={props.accessibilityLabel ?? label}
        placeholderTextColor={colors.muted}
        style={[
          styles.input,
          {
            color: colors.text,
            backgroundColor: colors.surface,
            borderColor: error ? colors.danger : colors.border,
          },
        ]}
      />
      {error ? <Text style={[typography.caption, { color: colors.danger }]}>{error}</Text> : null}
    </View>
  );
}

export function RiskBadge({ label, tone = "unknown" }: { label: string; tone?: "low" | "medium" | "high" | "unknown" | "critical" }) {
  const { colors } = useTheme();
  const palette = {
    low: colors.success,
    medium: colors.warning,
    high: colors.danger,
    critical: colors.danger,
    unknown: colors.muted,
  };
  return (
    <View style={[styles.badge, { backgroundColor: palette[tone] }]}>
      <Text style={[typography.caption, { color: "#FFFFFF", fontWeight: "800" }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, paddingHorizontal: spacing.lg },
  card: { borderRadius: radius.lg, borderWidth: 1, padding: spacing.lg },
  button: {
    minHeight: 50,
    borderRadius: radius.md,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  field: { gap: spacing.sm },
  input: {
    minHeight: 52,
    borderRadius: radius.md,
    borderWidth: 1,
    paddingHorizontal: spacing.lg,
    fontSize: 16,
  },
  badge: { alignSelf: "flex-start", borderRadius: radius.pill, paddingHorizontal: 10, paddingVertical: 6 },
});
