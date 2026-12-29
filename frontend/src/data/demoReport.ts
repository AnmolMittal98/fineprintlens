import type { WebScanResponse } from "@/types";

/**
 * Zero-key instant interactive preview report for public and GitHub visitors.
 * Lets anyone experience the full FinePrintLens UX before pasting their own free Gemini key.
 */
export const DEMO_PREVIEW_REPORT: WebScanResponse = {
  filename: "sample_apartment_lease.pdf",
  document_type: "Residential Apartment Lease Agreement",
  detected_region: "US-IL",
  region_label: "Illinois, USA",
  region_confidence: "explicit",
  total_pages: 5,
  verified_count: 3,
  total_findings: 3,
  grounding_score: 1.0,
  pii_redactions: {
    emails: 0,
    phones: 0,
    addresses: 1,
    ids: 0,
  },
  model_used: "instant-preview",
  elapsed_ms: 120,
  findings: [
    {
      clause_title: "Three-Month Early Termination Penalty",
      everyday_summary:
        "Leaving early costs three full months of rent ($7,200), even if someone else rents the unit immediately.",
      severity: "High",
      category: "Termination",
      regional_norm: "Aggressive / Negotiable",
      regional_context:
        "Illinois law requires landlords to make reasonable efforts to re-rent a vacated unit, making a flat no-mitigation three-month penalty overly aggressive.",
      exact_quote:
        "Payment of this three-month rent early termination penalty is non-negotiable and applies in full even if Landlord immediately re-leases the Premises to a replacement tenant without any vacancy loss.",
      page_number: 4,
      plain_english_risk:
        "If you break the lease early for a job move or emergency, you owe $7,200 even if the landlord collects rent from a new tenant the next day.",
      suggested_pushback_point:
        "Ask to cap the fee at actual vacancy loss or reduce it once a replacement tenant moves in.",
      suggested_redline:
        "Landlord shall make reasonable efforts to re-lease the Premises, and any early termination fee shall be reduced dollar-for-dollar by rent collected from a replacement tenant.",
      verified: true,
      verified_page: 4,
      match_score: 100.0,
      match_method: "exact",
    },
    {
      clause_title: "Mandatory $450 Move-Out Fee",
      everyday_summary:
        "You must pay a non-refundable $450 move-out fee even if you leave the apartment spotless.",
      severity: "Medium",
      category: "Financial/Fees",
      regional_norm: "Aggressive / Negotiable",
      regional_context:
        "Move-in or move-out fees are sometimes used in Chicago instead of security deposits, but charging both a full deposit and a $450 flat move-out fee is negotiable.",
      exact_quote:
        "Tenant agrees to pay a mandatory non-refundable $450.00 administrative and move-out turnover fee upon vacating the Premises, regardless of the cleanliness or physical condition of the apartment.",
      page_number: 3,
      plain_english_risk:
        "The landlord automatically deducts $450 upon move-out without having to show any cleaning or repair receipts.",
      suggested_pushback_point:
        "Ask to waive the flat turnover fee since you are already providing a full refundable security deposit.",
      suggested_redline:
        "No move-out administrative fee shall apply if the Premises are returned in broom-clean condition, ordinary wear and tear excepted.",
      verified: true,
      verified_page: 3,
      match_score: 100.0,
      match_method: "exact",
    },
    {
      clause_title: "60-Day Automatic Renewal with 6% Hike",
      everyday_summary:
        "Your lease locks in for another full year at 6% higher rent unless you cancel 60 days early.",
      severity: "Medium",
      category: "Auto-Renewal",
      regional_norm: "Standard in Region",
      regional_context:
        "A 60-day renewal notice window is common in Illinois residential leases, though many landlords will agree to month-to-month conversion if asked upfront.",
      exact_quote:
        "Upon expiration of the Initial Term, this Agreement shall automatically renew for an additional full twelve (12) month fixed term at a 6% increased monthly rent unless Tenant delivers written notice of non-renewal to Landlord at least sixty (60) calendar days prior to the expiration date.",
      page_number: 5,
      plain_english_risk:
        "Missing the 60-day notice window binds you to another 12 months with an automatic rent hike.",
      suggested_pushback_point:
        "Request a 30-day notice window and automatic conversion to month-to-month instead of a 12-month lock-in.",
      suggested_redline:
        "Upon expiration of the Initial Term, this Agreement shall convert to a month-to-month tenancy terminable by either party on 30 days' written notice.",
      verified: true,
      verified_page: 5,
      match_score: 100.0,
      match_method: "exact",
    },
  ],
  pages: {
    "3": "9. MISCELLANEOUS FEES AND MOVE-OUT ADMINISTRATIVE CHARGES\n\nIn addition to standard monthly rent and the refundable security deposit described in Section 3, Tenant agrees to pay a mandatory non-refundable $450.00 administrative and move-out turnover fee upon vacating the Premises, regardless of the cleanliness or physical condition of the apartment. This non-refundable $450.00 fee shall be automatically deducted from Tenant's final ledger or security deposit without requiring itemized proof of actual cleaning or repair costs.",
    "4": "12. EARLY TERMINATION AND SURRENDER PENALTY\n\nIf Tenant elects to terminate this Agreement prior to the scheduled expiration date for any reason, including job relocation or personal hardship, Tenant must provide thirty (30) days' written notice and pay an unconditional early termination penalty equal to three (3) full months of base rent ($7,200.00) in certified funds prior to surrendering keys. Payment of this three-month rent early termination penalty is non-negotiable and applies in full even if Landlord immediately re-leases the Premises to a replacement tenant without any vacancy loss.",
    "5": "14. AUTOMATIC RENEWAL AND NOTICE DEADLINE\n\nUpon expiration of the Initial Term, this Agreement shall automatically renew for an additional full twelve (12) month fixed term at a 6% increased monthly rent unless Tenant delivers written notice of non-renewal to Landlord at least sixty (60) calendar days prior to the expiration date. Failure to provide written non-renewal notice at least sixty (60) days before lease end irrevocably binds Tenant to a new twelve-month lease term without any option to convert to a month-to-month tenancy.",
  },
};
