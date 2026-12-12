import { useState } from "react";
import { ScrollView, Text, View } from "react-native";
import { useMutation } from "@tanstack/react-query";

import { api } from "../../src/services/api";
import type { CallerLookup } from "../../src/types/api";
import { useTheme } from "../../src/theme/useTheme";
import { spacing, typography } from "../../src/theme/tokens";
import { Body, Button, Card, Field, Heading, RiskBadge, Screen } from "../../src/components/Primitives";

export default function LookupScreen() {
  const { colors } = useTheme();
  const [phone, setPhone] = useState("");
  const [region, setRegion] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<CallerLookup | null>(null);
  const mutation = useMutation({
    mutationFn: () => api.lookup(phone.trim(), region.trim().toUpperCase() || undefined),
    onSuccess: (value) => { setError(""); setResult(value); },
    onError: (value) => setError(value instanceof Error ? value.message : "Lookup failed."),
  });

  const riskTone =
    result?.risk_level === "critical" || result?.risk_level === "high"
      ? "high"
      : result?.risk_level === "medium"
        ? "medium"
        : result?.risk_level === "low"
          ? "low"
          : "unknown";

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: spacing.lg, paddingVertical: spacing.lg }}>
        <Heading size="title">Caller lookup</Heading>
        <Field
          label="Phone number"
          value={phone}
          onChangeText={setPhone}
          placeholder="+14155550100"
          keyboardType="phone-pad"
          autoComplete="tel"
        />
        <Field
          label="Region (optional)"
          value={region}
          onChangeText={(value) => setRegion(value.toUpperCase().slice(0, 2))}
          placeholder="US"
          autoCapitalize="characters"
        />
        {error ? <Text style={[typography.label, { color: colors.danger }]}>{error}</Text> : null}
        <Button
          label="Check caller"
          loading={mutation.isPending}
          disabled={!phone.trim()}
          onPress={() => mutation.mutate()}
        />

        {result ? (
          <Card>
            <View style={{ gap: spacing.md }}>
              <RiskBadge label={result.risk_level.toUpperCase()} tone={riskTone} />
              <Heading size="heading">
                {result.found ? "Community information available" : "No community record found"}
              </Heading>
              <Body muted>
                {result.found
                  ? `Classification: ${result.classification.replaceAll("_", " ")}`
                  : "Unknown does not mean safe or fraudulent."}
              </Body>
              {result.reputation_score !== null ? (
                <Body>Reputation score: {result.reputation_score}/100</Body>
              ) : null}
              <Body muted>
                Reports: {result.total_reports}. Recommendation: {result.recommendation.replaceAll("_", " ")}.
              </Body>
              {result.signals.map((signal) => (
                <View key={signal.code} style={{ borderTopColor: colors.border, borderTopWidth: 1, paddingTop: spacing.sm }}>
                  <Body>{signal.description}</Body>
                </View>
              ))}
              {riskTone === "high" ? (
                <Card style={{ backgroundColor: colors.elevated }}>
                  <Body>Do not share OTPs or banking credentials. Verify unexpected requests through official channels.</Body>
                </Card>
              ) : null}
            </View>
          </Card>
        ) : null}
      </ScrollView>
    </Screen>
  );
}
