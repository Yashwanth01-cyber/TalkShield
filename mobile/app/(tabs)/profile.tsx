import { Pressable, ScrollView, Text, View } from "react-native";
import { router } from "expo-router";
import Constants from "expo-constants";

import { useAuthStore } from "../../src/store/auth";
import { useThemeStore, type ThemeMode } from "../../src/store/theme";
import { useTheme } from "../../src/theme/useTheme";
import { radius, spacing, typography } from "../../src/theme/tokens";
import { Button, Card, Heading, Body, Screen } from "../../src/components/Primitives";

const themeOptions: ThemeMode[] = ["system", "light", "dark"];

export default function ProfileScreen() {
  const { colors } = useTheme();
  const user = useAuthStore((state) => state.user);
  const clearSession = useAuthStore((state) => state.clearSession);
  const mode = useThemeStore((state) => state.mode);
  const setMode = useThemeStore((state) => state.setMode);

  const logout = async () => {
    await clearSession();
    router.replace("/(auth)/login");
  };

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: spacing.lg, paddingVertical: spacing.lg }}>
        <Heading size="title">Profile & security</Heading>
        <Card>
          <View style={{ gap: spacing.sm }}>
            <Heading size="heading">Account</Heading>
            <Body>{user?.email ?? "Account information unavailable"}</Body>
            <Body muted>Status: {user?.is_active ? "Active" : "Unavailable"}</Body>
          </View>
        </Card>

        <Card>
          <View style={{ gap: spacing.md }}>
            <Heading size="heading">Appearance</Heading>
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              {themeOptions.map((item) => (
                <Pressable
                  key={item}
                  accessibilityRole="button"
                  onPress={() => void setMode(item)}
                  style={{
                    flex: 1,
                    minHeight: 44,
                    alignItems: "center",
                    justifyContent: "center",
                    borderRadius: radius.pill,
                    backgroundColor: mode === item ? colors.primary : colors.surface,
                    borderWidth: 1,
                    borderColor: mode === item ? colors.primary : colors.border,
                  }}
                >
                  <Text style={[typography.caption, { color: mode === item ? "#FFFFFF" : colors.text }]}>{item}</Text>
                </Pressable>
              ))}
            </View>
          </View>
        </Card>

        <Card>
          <Heading size="heading">Privacy</Heading>
          <View style={{ height: spacing.sm }} />
          <Body muted>Phone numbers are sent for lookup only and are not added to local history. Access tokens are stored securely on this device.</Body>
        </Card>

        <Body muted>TalkShield app version {Constants.expoConfig?.version ?? "1.0.0"}</Body>
        <Button label="Sign out" secondary onPress={() => void logout()} />
      </ScrollView>
    </Screen>
  );
}
