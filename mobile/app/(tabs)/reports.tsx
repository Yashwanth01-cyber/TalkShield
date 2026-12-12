import { useState } from "react";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";

import { api } from "../../src/services/api";
import type { ReportCategory } from "../../src/types/api";
import { useTheme } from "../../src/theme/useTheme";
import { radius, spacing, typography } from "../../src/theme/tokens";
import { Body, Button, Card, Field, Heading, RiskBadge, Screen } from "../../src/components/Primitives";

const categories: ReportCategory[] = [
  "spam", "telemarketing", "financial_fraud", "phishing_attempt",
  "impersonation", "harassment", "suspicious_activity", "other",
];

export default function ReportsScreen() {
  const { colors } = useTheme();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"submit" | "history">("submit");
  const [phone, setPhone] = useState("");
  const [region, setRegion] = useState("");
  const [category, setCategory] = useState<ReportCategory>("spam");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const history = useQuery({
    queryKey: ["report-history"],
    queryFn: () => api.reportHistory(),
  });

  const submit = useMutation({
    mutationFn: () =>
      api.submitReport({
        phone_number: phone.trim(),
        category,
        description: description.trim() || undefined,
        region: region.trim().toUpperCase() || undefined,
      }),
    onSuccess: (value) => {
      setError("");
      setSuccess("Report submitted. Thank you for the community contribution.");
      setPhone("");
      setDescription("");
      void queryClient.invalidateQueries({ queryKey: ["report-history"] });
      setMode("history");
      void value;
    },
    onError: (value) => {
      setSuccess("");
      setError(value instanceof Error ? value.message : "Could not submit the report.");
    },
  });

  return (
    <Screen>
      <ScrollView
        refreshControl={mode === "history" ? <RefreshControl refreshing={history.isRefetching} onRefresh={() => void history.refetch()} /> : undefined}
        contentContainerStyle={{ gap: spacing.lg, paddingVertical: spacing.lg }}
      >
        <Heading size="title">Community reports</Heading>
        <View style={{ flexDirection: "row", gap: spacing.sm }}>
          {(["submit", "history"] as const).map((item) => (
            <Pressable
              key={item}
              accessibilityRole="button"
              onPress={() => setMode(item)}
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
              <Text style={[typography.label, { color: mode === item ? "#FFFFFF" : colors.text }]}>
                {item === "submit" ? "Submit" : "My reports"}
              </Text>
            </Pressable>
          ))}
        </View>

        {mode === "submit" ? (
          <View style={{ gap: spacing.lg }}>
            <Field label="Caller phone number" value={phone} onChangeText={setPhone} placeholder="+14155550100" keyboardType="phone-pad" />
            <Field label="Region (optional)" value={region} onChangeText={(value) => setRegion(value.toUpperCase().slice(0, 2))} placeholder="US" autoCapitalize="characters" />
            <View style={{ gap: spacing.sm }}>
              <Text style={[typography.label, { color: colors.text }]}>Category</Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.sm }}>
                {categories.map((item) => (
                  <Pressable
                    key={item}
                    accessibilityRole="button"
                    onPress={() => setCategory(item)}
                    style={{
                      paddingHorizontal: 12,
                      paddingVertical: 9,
                      borderRadius: radius.pill,
                      borderWidth: 1,
                      borderColor: category === item ? colors.primary : colors.border,
                      backgroundColor: category === item ? colors.primary : colors.surface,
                    }}
                  >
                    <Text style={[typography.caption, { color: category === item ? "#FFFFFF" : colors.text }]}>
                      {item.replaceAll("_", " ")}
                    </Text>
                  </Pressable>
                ))}
              </View>
            </View>
            <Field
              label="Description"
              value={description}
              onChangeText={setDescription}
              multiline
              numberOfLines={4}
              placeholder="Briefly describe the incident"
              style={{ minHeight: 110, textAlignVertical: "top" }}
            />
            <Body muted>Do not include passwords, OTPs, financial details, or other personal information.</Body>
            {success ? <Text style={[typography.label, { color: colors.success }]}>{success}</Text> : null}
            {error ? <Text style={[typography.label, { color: colors.danger }]}>{error}</Text> : null}
            <Button label="Submit report" loading={submit.isPending} disabled={!phone.trim()} onPress={() => submit.mutate()} />
          </View>
        ) : (
          <View style={{ gap: spacing.md }}>
            <Card>
              <View style={{ gap: spacing.sm }}>
                <Heading size="heading">False-positive dispute</Heading>
                <Body muted>Challenge a caller classification without deleting community reports.</Body>
                <Button label="Submit a dispute" secondary onPress={() => router.push("/(tabs)/disputes")} />
              </View>
            </Card>
            {history.isPending ? <Body muted>Loading reports...</Body> : null}
            {history.isError ? <Body muted>Report history is unavailable.</Body> : null}
            {!history.isPending && history.data?.items.length === 0 ? (
              <Card><Body muted>You have not submitted any community reports.</Body></Card>
            ) : null}
            {history.data?.items.map((item) => (
              <Card key={item.id}>
                <View style={{ gap: spacing.sm }}>
                  <RiskBadge label={item.report_status.toUpperCase()} tone={item.report_status === "rejected" ? "high" : "unknown"} />
                  <Heading size="heading">{item.category.replaceAll("_", " ")}</Heading>
                  {item.description ? <Body>{item.description}</Body> : null}
                  <Body muted>{new Date(item.created_at).toLocaleString()}</Body>
                  <Body muted>Caller risk: {item.caller_risk_level}; classification: {item.caller_classification.replaceAll("_", " ")}</Body>
                </View>
              </Card>
            ))}
          </View>
        )}
      </ScrollView>
    </Screen>
  );
}
