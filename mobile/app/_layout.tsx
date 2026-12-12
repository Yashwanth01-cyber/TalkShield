import { useEffect } from "react";
import { ActivityIndicator, View } from "react-native";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Stack, useRouter, useSegments } from "expo-router";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";

import { useAuthStore } from "../src/store/auth";
import { useThemeStore } from "../src/store/theme";
import { useTheme } from "../src/theme/useTheme";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30_000 },
  },
});

function AppShell() {
  const router = useRouter();
  const segments = useSegments();
  const hydrated = useAuthStore((state) => state.hydrated);
  const token = useAuthStore((state) => state.token);
  const restore = useAuthStore((state) => state.restore);
  const restoreTheme = useThemeStore((state) => state.restore);
  const { resolved } = useTheme();

  useEffect(() => {
    void restore();
    void restoreTheme();
  }, [restore, restoreTheme]);

  useEffect(() => {
    if (!hydrated) return;
    const root = segments[0];
    if (!token && root === "(tabs)") {
      router.replace("/(auth)/login");
    } else if (token && root === "(auth)") {
      router.replace("/(tabs)");
    }
  }, [hydrated, token, segments, router]);

  if (!hydrated) {
    return (
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <>
      <StatusBar style={resolved === "dark" ? "light" : "dark"} />
      <Stack screenOptions={{ headerShown: false }} />
    </>
  );
}

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <QueryClientProvider client={queryClient}>
        <AppShell />
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}
