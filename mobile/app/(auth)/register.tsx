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
  password: z.string()
    .min(10, "Use at least 10 characters.")
    .max(128)
    .regex(/[A-Z]/, "Add an uppercase letter.")
    .regex(/[a-z]/, "Add a lowercase letter.")
    .regex(/\d/, "Add a digit.")
    .regex(/[^A-Za-z0-9]/, "Add a special character."),
  confirm: z.string(),
}).refine((value) => value.password === value.confirm, {
  message: "Passwords do not match.",
  path: ["confirm"],
});

export default function RegisterScreen() {
  const { colors } = useTheme();
  const setSession = useAuthStore((state) => state.setSession);
  const [error, setError] = useState("");
  const [visible, setVisible] = useState(false);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { email: "", password: "", confirm: "" } });

  const submit = form.handleSubmit(async (values) => {
    setError("");
    try {
      await api.register(values.email.trim().toLowerCase(), values.password);
      const login = await api.login(values.email.trim().toLowerCase(), values.password);
      await setSession(login.access_token);
      const user = await api.profile();
      await setSession(login.access_token, user);
      router.replace("/(tabs)");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    }
  });

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: "center", gap: spacing.lg }}>
        <View style={{ gap: spacing.sm }}>
          <Heading size="title">Create account</Heading>
          <Body muted>Use a strong, unique password.</Body>
        </View>
        <Controller control={form.control} name="email" render={({ field }) =>
          <Field label="Email" value={field.value} onChangeText={field.onChange} autoCapitalize="none" keyboardType="email-address" autoComplete="email" error={form.formState.errors.email?.message} />
        } />
        <Controller control={form.control} name="password" render={({ field }) =>
          <View style={{ gap: spacing.sm }}>
            <Field label="Password" value={field.value} onChangeText={field.onChange} secureTextEntry={!visible} autoComplete="new-password" error={form.formState.errors.password?.message} />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={visible ? "Hide passwords" : "Show passwords"}
              onPress={() => setVisible((value) => !value)}
              style={{ position: "absolute", right: 14, top: 38 }}
            >
              {visible ? <EyeOff size={21} color={colors.muted} /> : <Eye size={21} color={colors.muted} />}
            </Pressable>
          </View>
        } />
        <Controller control={form.control} name="confirm" render={({ field }) =>
          <Field label="Confirm password" value={field.value} onChangeText={field.onChange} secureTextEntry={!visible} autoComplete="new-password" error={form.formState.errors.confirm?.message} />
        } />
        {error ? <Text style={[typography.label, { color: colors.danger }]}>{error}</Text> : null}
        <Button label="Create account" loading={form.formState.isSubmitting} onPress={() => void submit()} />
        <Pressable accessibilityRole="button" onPress={() => router.back()} style={{ alignItems: "center" }}>
          <Text style={[typography.label, { color: colors.primary }]}>Back to sign in</Text>
        </Pressable>
      </ScrollView>
    </Screen>
  );
}
