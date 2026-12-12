import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";
import { router } from "expo-router";
import { ShieldCheck, Search, Users } from "lucide-react-native";

import { useAuthStore } from "../src/store/auth";
import { getPreference, setPreference } from "../src/storage/platformStorage";
import { useTheme } from "../src/theme/useTheme";
import { radius, spacing } from "../src/theme/tokens";
import { Button, Heading, Body, Card, Screen } from "../src/components/Primitives";

const ONBOARDING_KEY = "talkshield.onboarding.complete";
const pages = [
  { icon: Search, title: "Identify unknown callers", copy: "Search a number and understand available community and risk signals." },
  { icon: ShieldCheck, title: "Recognize suspicious activity", copy: "TalkShield gives cautionary warning-only assessments, never automatic blocking." },
  { icon: Users, title: "Help the community", copy: "Submit reports or false-positive disputes to improve shared context." },
];

export default function Onboarding() {
  const { colors } = useTheme();
  const token = useAuthStore((state) => state.token);
  const [page, setPage] = useState(0);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void (async () => {
      const complete = await getPreference(ONBOARDING_KEY);
      if (complete === "true") {
        router.replace(token ? "/(tabs)" : "/(auth)/login");
      } else {
        setReady(true);
      }
    })();
  }, [token]);

  const complete = async () => {
    await setPreference(ONBOARDING_KEY, "true");
    router.replace(token ? "/(tabs)" : "/(auth)/login");
  };

  if (!ready) return <Screen><View style={{ flex: 1 }} /></Screen>;
  const current = pages[page];
  const Icon = current.icon;

  return (
    <Screen>
      <View style={{ flexDirection: "row", justifyContent: "flex-end", paddingTop: spacing.md }}>
        <Button label="Skip onboarding" secondary onPress={() => void complete()} />
      </View>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: "center", gap: spacing.xl }}>
        <Card style={{ alignItems: "center", paddingVertical: spacing.xxl }}>
          <View style={{ width: 88, height: 88, borderRadius: 44, alignItems: "center", justifyContent: "center", backgroundColor: colors.elevated }}>
            <Icon size={42} color={colors.primary} />
          </View>
          <View style={{ height: spacing.lg }} />
          <Heading size="display">{current.title}</Heading>
          <View style={{ height: spacing.sm }} />
          <Body muted>{current.copy}</Body>
        </Card>
        <View style={{ flexDirection: "row", justifyContent: "center", gap: spacing.sm }}>
          {pages.map((_, index) => (
            <View key={index} style={{ width: index === page ? 24 : 8, height: 8, borderRadius: radius.pill, backgroundColor: index === page ? colors.primary : colors.border }} />
          ))}
        </View>
        <Button
          label={page === pages.length - 1 ? "Get started" : "Next"}
          onPress={page === pages.length - 1 ? () => void complete() : () => setPage((value) => value + 1)}
        />
      </ScrollView>
    </Screen>
  );
}
