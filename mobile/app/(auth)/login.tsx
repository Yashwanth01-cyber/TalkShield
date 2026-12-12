import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { useForm, Controller } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { router } from "expo-router";
import { Eye, EyeOff } from "lucide-react-native";

import { api } from "../../src/services/api";
import { useAuthStore } from "../../src/store/auth";
import { useTheme } from "../../src/theme/useTheme";
import { spacing, typography } from "../../src/theme/tokens";
import { Button, Field, Heading, Body, Screen } from "../../src/components/Primitives";

const schema = z.object({
  email: z.string().email("Enter a valid email."),
  password: z.string().min(1, "Enter your password."),
});

export default function LoginScreen() {
  const { colors } = useTheme();
  const setSession = useAuthStore((state) => state.setSession);
  const [error, setError] = useState("");
  const [visible, setVisible] = useState(false);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });

  const submit = form.handleSubmit(async (values) => {
    setError("");
    try {
      const login = await api.login(values.email.trim().toLowerCase(), values.password);
      await setSession(login.access_token);
      const user = await api.profile();
      await setSession(login.access_token, user);
      router.replace("/(tabs)");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    }
  });

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: "center", gap: spacing.xl }}>
        <View style={{ gap: spacing.sm }}>
          <Heading size="display">Welcome back</Heading>
          <Body muted>Sign in to TalkShield.</Body>
        </View>
        <Controller
          control={form.control}
          name="email"
          render={({ field }) => (
            <Field label="Email" value={field.value} onChangeText={field.onChange} autoCapitalize="none" keyboardType="email-address" autoComplete="email" error={form.formState.errors.email?.message} />
          )}
        />
        <Controller
          control={form.control}
          name="password"
          render={({ field }) => (
            <View style={{ gap: spacing.sm }}>
              <Field label="Password" value={field.value} onChangeText={field.onChange} secureTextEntry={!visible} autoComplete="password" error={form.formState.errors.password?.message} />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={visible ? "Hide password" : "Show password"}
                onPress={() => setVisible((value) => !value)}
                style={{ position: "absolute", right: 14, top: 38 }}
              >
                {visible ? <EyeOff size={21} color={colors.muted} /> : <Eye size={21} color={colors.muted} />}
              </Pressable>
            </View>
          )}
        />
        {error ? <Text style={[typography.label, { color: colors.danger }]}>{error}</Text> : null}
        <Button label="Sign in" loading={form.formState.isSubmitting} onPress={() => void submit()} />
        <Pressable accessibilityRole="button" onPress={() => router.push("/(auth)/register")} style={{ alignItems: "center" }}>
          <Text style={[typography.label, { color: colors.primary }]}>Create account</Text>
        </Pressable>
      </ScrollView>
    </Screen>
  );
}
