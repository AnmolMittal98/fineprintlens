export type Severity = "High" | "Medium" | "Low";

export type ClauseCategory =
  | "Auto-Renewal"
  | "Financial/Fees"
  | "Termination"
  | "IP/Non-Compete"
  | "Liability"
  | "Privacy/Data"
  | "Other";

export type RegionalNorm =
  | "Standard in Region"
  | "Aggressive / Negotiable"
  | "Unusual Red Flag";

export type RegionConfidence = "explicit" | "inferred" | "unknown";

export interface VerifiedFinding {
  clause_title: string;
  everyday_summary: string;
  severity: Severity;
  category: ClauseCategory;
  regional_norm: RegionalNorm;
  regional_context: string;
  exact_quote: string;
  page_number: number;
  plain_english_risk: string;
  suggested_pushback_point: string;
  suggested_redline: string;
  verified: boolean;
  verified_page: number | null;
  match_score: number;
  match_method: "exact" | "fuzzy" | "unverified";
}

export interface WebScanResponse {
  filename: string;
  document_type: string;
  detected_region: string;
  region_label: string;
  region_confidence: RegionConfidence;
  total_pages: number;
  verified_count: number;
  total_findings: number;
  grounding_score: number;
  pii_redactions: {
    emails?: number;
    phones?: number;
    addresses?: number;
    ids?: number;
  };
  findings: VerifiedFinding[];
  model_used: string;
  elapsed_ms: number;
  pages: Record<string, string>;
}

export interface SampleItem {
  filename: string;
  size_kb: number;
}
