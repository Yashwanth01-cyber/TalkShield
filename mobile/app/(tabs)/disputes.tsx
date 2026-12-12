import { useState } from "react";
import { ScrollView, Text } from "react-native";
import { useMutation } from "@tanstack/react-query";

import { api } from "../../src/services/api";
import { useTheme } from "../../src/theme/useTheme";
import { spacing, typography } from "../../src/theme/tokens";
import { Body, Button, Card, Field, Heading, Screen } from "../../src/components/Primitives";

export default function DisputesScreen() {
  const { colors } = useTheme();
  const [phone, setPhone] = useState("");
  const [region, setRegion] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      api.submitDispute({
        phone_number: phone.trim(),
        reason: reason.trim(),
        region: region.trim().toUpperCase() || undefined,
      }),
    onSuccess: (value) => {
      setError("");
      setSuccess("Dispute submitted for review.");
      setPhone("");
      setReason("");
      void value;
    },
    onError: (value) => {
      setSuccess("");
      setError(value instanceof Error ? value.message : "Could not submit the dispute.");
    },
  });

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: spacing.lg, paddingVertical: spacing.lg }}>
        <Heading size="title">Submit a dispute</Heading>
        <Card>
          <Body muted>Use this when you believe a caller classification is a false positive. Submitting a dispute does not delete community reports.</Body>
        </Card>
        <Field label="Caller phone number" value={phone} onChangeText={setPhone} placeholder="+14155550100" keyboardType="phone-pad" />
        <Field label="Region (optional)" value={region} onChangeText={(value) => setRegion(value.toUpperCase().slice(0, 2))} placeholder="US" autoCapitalize="characters" />
        <Field
          label="Reason"
          value={reason}
          onChangeText={setReason}
          multiline
          numberOfLines={5}
          placeholder="Explain why the classification may be incorrect"
          style={{ minHeight: 120, textAlignVertical: "top" }}
        />
        <Body muted>Do not include sensitive personal information.</Body>
        {success ? <Text style={[typography.label, { color: colors.success }]}>{success}</Text> : null}
        {error ? <Text style={[typography.label, { color: colors.danger }]}>{error}</Text> : null}
        <Button
          label="Submit dispute"
          loading={mutation.isPending}
          disabled={!phone.trim() || reason.trim().length < 10}
          onPress={() => mutation.mutate()}
        />
      </ScrollView>
    </Screen>
  );
}
