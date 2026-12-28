import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, ChevronDown, ChevronRight, Copy, Volume2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { RegionalNorm, Severity, VerifiedFinding } from "@/types";

interface RiskCardProps {
  finding: VerifiedFinding;
  regionLabel: string;
  number: number;
  expanded: boolean;
  onToggleExpand: () => void;
  isSpeaking: boolean;
  speechSupported: boolean;
  selectedForReply: boolean;
  onToggleReply: () => void;
  onToggleSpeak: () => void;
  onInspectPage: (pageNum: number, finding: VerifiedFinding) => void;
}

const SEVERITY_DOT: Record<Severity, { dot: string; rule: string; label: string }> = {
  High: {
    dot: "bg-[#ff3b30]",
    rule: "border-[#ff3b30]/45",
    label: "High impact",
  },
  Medium: {
    dot: "bg-[#ff9500]",
    rule: "border-[#ff9500]/50",
    label: "Moderate",
  },
  Low: {
    dot: "bg-[#0071e3]",
    rule: "border-[#0071e3]/40",
    label: "Minor",
  },
};

const NORM_TEXT: Record<RegionalNorm, { label: string; color: string }> = {
  "Standard in Region": {
    label: "Common locally",
    color: "text-[#248a3d] dark:text-[#30d158]",
  },
  "Aggressive / Negotiable": {
    label: "Negotiable",
    color: "text-[#b25000] dark:text-[#ff9f0a]",
  },
  "Unusual Red Flag": {
    label: "Unusual here",
    color: "text-[#d70015] dark:text-[#ff453a]",
  },
};

export function RiskCard({
  finding,
  regionLabel,
  number,
  expanded,
  onToggleExpand,
  isSpeaking,
  speechSupported,
  selectedForReply,
  onToggleReply,
  onToggleSpeak,
  onInspectPage,
}: RiskCardProps) {
  const [showTip, setShowTip] = useState(false);
  const [copied, setCopied] = useState(false);

  const sev = SEVERITY_DOT[finding.severity];
  const norm = NORM_TEXT[finding.regional_norm] || NORM_TEXT["Aggressive / Negotiable"];
  const inspectPage = finding.verified_page ?? finding.page_number;
  const plainOneLiner =
    finding.everyday_summary?.trim() || finding.plain_english_risk;

  async function handleCopy() {
    const copyText = finding.suggested_redline
      ? `${finding.suggested_pushback_point}\n\nSuggested wording: "${finding.suggested_redline}"`
      : finding.suggested_pushback_point;
    try {
      await navigator.clipboard.writeText(copyText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard unavailable
    }
  }

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className="px-4 py-4 transition-colors sm:px-6 sm:py-4.5"
    >
      {/* Row header: numbered index + title + local norm + page + quiet right controls */}
      <div className="flex items-start justify-between gap-3">
        <button
          type="button"
          aria-expanded={expanded}
          onClick={onToggleExpand}
          className="group flex min-w-0 flex-1 items-start gap-3 text-left focus:outline-none"
        >
          {/* Crisp tabular item number (1, 2, 3...) */}
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--surface-subtle)] text-[12px] font-semibold tabular-nums text-[var(--ink-secondary)]">
            {number}
          </span>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[13px]">
              <span
                className={cn("h-2 w-2 shrink-0 rounded-full", sev.dot)}
                title={sev.label}
              />
              <h3 className="font-semibold tracking-[-0.01em] text-[var(--ink)] group-hover:text-[var(--accent)] transition-colors">
                {finding.clause_title}
              </h3>
              <span className="text-[var(--ink-muted)]" aria-hidden="true">
                ·
              </span>
              <span className={cn("font-medium", norm.color)}>{norm.label}</span>
              <span className="text-[var(--ink-muted)]" aria-hidden="true">
                ·
              </span>
              <span className="font-medium text-[var(--ink-muted)]">
                Page {inspectPage}
              </span>
            </div>

            {/* When collapsed, keep the 1-line plain English summary scannable */}
            {!expanded && (
              <p className="mt-1 line-clamp-1 text-[14px] text-[var(--ink-secondary)]">
                {plainOneLiner}
              </p>
            )}
          </div>
        </button>

        {/* Quiet sibling controls: touch-friendly speaker + Reply checkbox + chevron */}
        <div className="flex shrink-0 items-center gap-1.5 pt-0.5 sm:gap-2.5">
          {speechSupported && (
            <button
              type="button"
              onClick={onToggleSpeak}
              aria-label={isSpeaking ? "Stop reading aloud" : "Listen aloud"}
              title={isSpeaking ? "Stop" : "Listen"}
              className={cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-full transition sm:h-7 sm:w-7",
                isSpeaking
                  ? "bg-[var(--accent)] text-white"
                  : "text-[var(--ink-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
              )}
            >
              {isSpeaking ? (
                <span className="flex h-3 items-end gap-[2px]" aria-hidden="true">
                  <motion.span
                    animate={{ height: ["35%", "100%", "40%"] }}
                    transition={{ duration: 0.55, repeat: Infinity }}
                    className="w-[2px] rounded-full bg-white"
                  />
                  <motion.span
                    animate={{ height: ["90%", "30%", "95%"] }}
                    transition={{ duration: 0.45, repeat: Infinity }}
                    className="w-[2px] rounded-full bg-white"
                  />
                  <motion.span
                    animate={{ height: ["45%", "85%", "35%"] }}
                    transition={{ duration: 0.6, repeat: Infinity }}
                    className="w-[2px] rounded-full bg-white"
                  />
                </span>
              ) : (
                <Volume2 className="h-4 w-4" />
              )}
            </button>
          )}

          <button
            type="button"
            onClick={onToggleReply}
            aria-pressed={selectedForReply}
            aria-label={selectedForReply ? "Remove from reply email" : "Add to reply email"}
            className="inline-flex h-9 items-center gap-1.5 px-1 text-xs font-medium text-[var(--ink-muted)] transition hover:text-[var(--ink)] sm:h-7 sm:px-0"
          >
            <span
              className={cn(
                "flex h-4 w-4 items-center justify-center rounded-[5px] border transition",
                selectedForReply
                  ? "border-[var(--accent)] bg-[var(--accent)] text-white"
                  : "border-[var(--border-strong)] bg-transparent"
              )}
            >
              {selectedForReply && <Check className="h-3 w-3 stroke-[3]" />}
            </span>
            <span className="hidden sm:inline">Reply</span>
          </button>

          <button
            type="button"
            onClick={onToggleExpand}
            aria-label={expanded ? `Collapse item ${number}` : `Expand item ${number}`}
            className="inline-flex h-9 w-9 items-center justify-center rounded-full text-[var(--ink-muted)] transition hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)] sm:h-7 sm:w-7"
          >
            <motion.span
              animate={{ rotate: expanded ? 180 : 0 }}
              transition={{ duration: 0.16 }}
              className="inline-flex"
            >
              <ChevronDown className="h-4 w-4" />
            </motion.span>
          </button>
        </div>
      </div>

      {/* Expandable body: Quote FIRST -> Plain English SECOND -> Local Norm THIRD -> Suggested Response */}
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: "easeInOut" }}
            className="overflow-hidden"
          >
            <div className="mt-3 sm:pl-9">
              {/* FIRST: Exact offending line from the contract */}
              <blockquote
                onClick={() => onInspectPage(inspectPage, finding)}
                title={`Click to view full Page ${inspectPage}`}
                className={cn(
                  "cursor-pointer border-l-2 pl-3.5 text-[13.5px] leading-relaxed text-[var(--ink-secondary)] transition hover:text-[var(--ink)]",
                  sev.rule
                )}
              >
                “{finding.exact_quote}”{" "}
                <span className="whitespace-nowrap text-[12px] font-medium text-[var(--accent)] hover:underline">
                  View Page {inspectPage}
                </span>
              </blockquote>

              {/* SECOND: Everyday 1-line plain English meaning */}
              <p className="mt-3 text-[15px] font-medium leading-snug tracking-[-0.01em] text-[var(--ink)]">
                {plainOneLiner}
              </p>

              {/* THIRD: Calm regional norm note */}
              {finding.regional_context && (
                <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--ink-muted)]">
                  <span className="font-medium text-[var(--ink-secondary)]">
                    {regionLabel}:
                  </span>{" "}
                  {finding.regional_context}
                </p>
              )}

              {/* FOURTH: Understated Suggested Response disclosure */}
              <div className="mt-3">
                <button
                  type="button"
                  aria-expanded={showTip}
                  onClick={() => setShowTip((v) => !v)}
                  className="inline-flex items-center gap-1 text-[13px] font-medium text-[var(--accent)] hover:underline"
                >
                  <motion.span
                    animate={{ rotate: showTip ? 90 : 0 }}
                    transition={{ duration: 0.16 }}
                    className="inline-flex"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </motion.span>
                  <span>
                    {showTip ? "Hide suggested response" : "Suggested response"}
                  </span>
                </button>

                <AnimatePresence initial={false}>
                  {showTip && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.18, ease: "easeInOut" }}
                      className="overflow-hidden"
                    >
                      <div className="mt-2.5 flex items-start justify-between gap-4 pl-4 text-[13.5px] leading-relaxed text-[var(--ink-secondary)]">
                        <div className="space-y-1.5">
                          <p>{finding.suggested_pushback_point}</p>
                          {finding.suggested_redline && (
                            <p className="text-[12.5px] italic text-[var(--ink-muted)]">
                              “{finding.suggested_redline}”
                            </p>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={handleCopy}
                          className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-[var(--accent)] transition hover:bg-[var(--accent-soft)]"
                        >
                          {copied ? (
                            <>
                              <Check className="h-3.5 w-3.5" />
                              Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              Copy
                            </>
                          )}
                        </button>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.article>
  );
}
