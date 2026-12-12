export type RiskLevel = "unknown" | "low" | "medium" | "high" | "critical";
export type WarningRecommendation = "no_warning" | "caution" | "warn" | "strong_warning";
export type CallerClassification =
  | "unrated" | "safe" | "unknown" | "telemarketing" | "spam"
  | "suspected_fraud" | "confirmed_fraud";

export interface User {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface SignalExplanation {
  code: string;
  impact: number;
  description: string;
}

export interface CallerLookup {
  found: boolean;
  risk_level: RiskLevel;
  reputation_score: number | null;
  classification: CallerClassification;
  recommendation: WarningRecommendation;
  algorithm_version: string;
  total_reports: number;
  signals: SignalExplanation[];
}

export type ReportCategory =
  | "spam" | "telemarketing" | "financial_fraud" | "phishing_attempt"
  | "impersonation" | "harassment" | "suspicious_activity" | "other";

export interface ReportCreate {
  phone_number: string;
  category: ReportCategory;
  description?: string;
  region?: string;
}

export interface ReportResponse {
  id: string;
  category: ReportCategory;
  description: string | null;
  report_status: "pending" | "verified" | "rejected" | "quarantined";
  created_at: string;
  caller_risk_level: RiskLevel;
  caller_classification: CallerClassification;
  caller_reputation_score: number;
  caller_recommendation: WarningRecommendation;
}

export interface ReportSummary {
  id: string;
  category: ReportCategory;
  description: string | null;
  report_status: "pending" | "verified" | "rejected" | "quarantined";
  created_at: string;
  caller_risk_level: RiskLevel;
  caller_classification: CallerClassification;
}

export interface ReportList {
  items: ReportSummary[];
  total: number;
}

export interface DisputeCreate {
  phone_number: string;
  reason: string;
  region?: string;
}

export interface DisputeResponse {
  id: string;
  reason: string;
  dispute_status: "pending" | "under_review" | "accepted" | "rejected";
  created_at: string;
  caller_risk_level: RiskLevel;
  caller_classification: CallerClassification;
}
