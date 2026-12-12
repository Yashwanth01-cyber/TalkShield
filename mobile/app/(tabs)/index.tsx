import { Pressable, ScrollView, View } from "react-native";
import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { Search, ClipboardPlus, ShieldCheck, UserRound } from "lucide-react-native";

import { api } from "../../src/services/api";
import { useAuthStore } from "../../src/store/auth";
import { useTheme } from "../../src/theme/useTheme";
import { spacing } from "../../src/theme/tokens";
import { Body, Card, Heading, Screen } from "../../src/components/Primitives";

export default function HomeScreen() {
  const { colors } = useTheme();
  const user = useAuthStore((state) => state.user);
  const readiness = useQuery({ queryKey: ["readiness"], queryFn: api.readiness, retry: false });

  const shortcuts = [
    { label: "Lookup a caller", icon: Search, route: "/(tabs)/lookup" as const },
    { label: "Submit a report", icon: ClipboardPlus, route: "/(tabs)/reports" as const },
    { label: "Account & security", icon: UserRound, route: "/(tabs)/profile" as const },
  ];

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: spacing.lg, paddingVertical: spacing.lg }}>
        <View style={{ gap: spacing.xs }}>
          <Body muted>{user?.email ? "Protected account" : "TalkShield"}</Body>
          <Heading size="title">Good to see you</Heading>
        </View>

        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.md }}>
            <ShieldCheck size={28} color={readiness.data?.status === "ready" ? colors.success : colors.warning} />
            <View style={{ flex: 1, gap: spacing.xs }}>
              <Heading size="heading">Protection status</Heading>
              <Body muted>
                {readiness.isPending
                  ? "Checking backend availability"
                  : readiness.data?.status === "ready"
                    ? "TalkShield services are available."
                    : "Services are currently unavailable."}
              </Body>
            </View>
          </View>
        </Card>

        <Heading size="heading">Quick actions</Heading>
        {shortcuts.map((item) => {
          const Icon = item.icon;
          return (
            <Pressable key={item.label} accessibilityRole="button" onPress={() => router.push(item.route)}>
              <Card>
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.md }}>
                  <Icon size={22} color={colors.primary} />
                  <Body>{item.label}</Body>
                </View>
              </Card>
            </Pressable>
          );
        })}

        <Card>
          <Heading size="heading">Recent lookup activity</Heading>
          <View style={{ height: spacing.sm }} />
          <Body muted>No lookup history is stored locally. Lookups remain transient on this device.</Body>
        </Card>
      </ScrollView>
    </Screen>
  );
}
