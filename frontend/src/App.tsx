import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  Briefcase,
  Check,
  Copy,
  Download,
  Dumbbell,
  ExternalLink,
  FileText,
  HelpCircle,
  Home,
  KeyRound,
  Mail,
  Moon,
  Plane,
  Play,
  RotateCcw,
  Shield,
  SlidersHorizontal,
  Square,
  Sun,
  Upload,
  Volume2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type {
  RegionalNorm,
  SampleItem,
  Severity,
  VerifiedFinding,
  WebScanResponse,
} from "@/types";
import { DEMO_PREVIEW_REPORT } from "@/data/demoReport";
import { useSpeech } from "@/hooks/useSpeech";
import { ScanStage } from "@/components/ScanStage";
import { RiskCard } from "@/components/RiskCard";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";

const REGION_OPTIONS = [
  { value: "auto", label: "Auto-detect from contract" },
  { value: "United States (General)", label: "US — General" },
  { value: "California, USA", label: "US — California" },
  { value: "New York, USA", label: "US — New York" },
  { value: "Illinois, USA", label: "US — Illinois" },
  { value: "Delhi NCR, India", label: "India — Delhi NCR" },
  { value: "Maharashtra, India", label: "India — Maharashtra" },
  { value: "Karnataka, India", label: "India — Karnataka" },
  { value: "Kerala, India", label: "India — Kerala" },
  { value: "United Kingdom", label: "United Kingdom" },
  { value: "European Union", label: "European Union" },
  { value: "Thailand", label: "Thailand" },
];

const SAMPLE_ITEMS: Record<
  string,
  { title: string; subtitle: string; icon: typeof Home }
> = {
  "sample_apartment_lease.pdf": {
    title: "Home Lease",
    subtitle: "5 pages",
    icon: Home,
  },
  "sample_startup_offer_piia.pdf": {
    title: "Job Offer",
    subtitle: "5 pages",
    icon: Briefcase,
  },
  "sample_gym_saas_agreement.pdf": {
    title: "Gym Plan",
    subtitle: "5 pages",
    icon: Dumbbell,
  },
  "sample_prompt_injection.pdf": {
    title: "Safety Test",
    subtitle: "4 pages",
    icon: Shield,
  },
  "PW_EN_THIB_Universal.pdf": {
    title: "Travel Policy",
    subtitle: "46 pages",
    icon: Plane,
  },
};

const BYOK_STORAGE_KEY = "clausecatcher_gemini_key_session";
const BYOK_LOCAL_STORAGE_KEY = "clausecatcher_gemini_key_device";

/**
 * Pure React JSX highlighter (ZERO dangerouslySetInnerHTML — prevents DOM XSS).
 */
function renderHighlightedPage(pageText: string, quote: string) {
  const tokens = quote
    .trim()
    .split(/\s+/)
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (tokens.length < 3) return pageText;

  const fullRegex = new RegExp(`(${tokens.join("\\s+")})`, "i");
  const prefixRegex = new RegExp(`(${tokens.slice(0, 12).join("\\s+")})`, "i");
  const match = pageText.match(fullRegex) || pageText.match(prefixRegex);
  if (!match || match.index === undefined) return pageText;

  const start = match.index;
  const end = start + match[0].length;
  return (
    <Fragment>
      {pageText.slice(0, start)}
      <mark className="quote-hit">{pageText.slice(start, end)}</mark>
      {pageText.slice(end)}
    </Fragment>
  );
}

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function normalizePastedKey(raw: string): string {
  let cleaned = raw.trim();
  if (cleaned.startsWith("GEMINI_API_KEY=")) {
    cleaned = cleaned.slice("GEMINI_API_KEY=".length).trim();
  }
  if (
    cleaned.length >= 2 &&
    ((cleaned.startsWith('"') && cleaned.endsWith('"')) ||
      (cleaned.startsWith("'") && cleaned.endsWith("'")))
  ) {
    cleaned = cleaned.slice(1, -1).trim();
  }
  return cleaned;
}

function findingKey(f: VerifiedFinding, idx: number): string {
  return `${idx}::${f.clause_title}::${f.page_number}`;
}

type SegmentTab = "all" | "negotiate" | "standard";

export default function App() {
  const [darkMode, setDarkMode] = useState(false);
  const [redactPii, setRedactPii] = useState(true);
  const [model, setModel] = useState("gemini-3.5-flash-lite");
  const [regionHint, setRegionHint] = useState("auto");
  const [byokRequired, setByokRequired] = useState(false);
  const [freeScansLeft, setFreeScansLeft] = useState(0);
  const [rememberOnDevice, setRememberOnDevice] = useState(() => {
    try {
      return Boolean(window.localStorage.getItem(BYOK_LOCAL_STORAGE_KEY));
    } catch {
      return false;
    }
  });
  const [byokKey, setByokKey] = useState(() => {
    try {
      return (
        window.sessionStorage.getItem(BYOK_STORAGE_KEY) ||
        window.localStorage.getItem(BYOK_LOCAL_STORAGE_KEY) ||
        ""
      );
    } catch {
      return "";
    }
  });
  const [editingKey, setEditingKey] = useState(false);
  const [samples, setSamples] = useState<SampleItem[]>([]);
  const [dragging, setDragging] = useState(false);

  const [lastSource, setLastSource] = useState<
    { type: "sample"; name: string } | { type: "upload"; file: File } | null
  >(null);
  const [scanningFile, setScanningFile] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<WebScanResponse | null>(null);
  const [activeTab, setActiveTab] = useState<SegmentTab>("all");
  const [expandedKeys, setExpandedKeys] = useState<string[]>([]);

  const [selectedReplyKeys, setSelectedReplyKeys] = useState<string[]>([]);
  const [replyOpen, setReplyOpen] = useState(false);
  const [replyTone, setReplyTone] = useState<"friendly" | "firm">("friendly");
  const [copiedReply, setCopiedReply] = useState(false);

  const [proofModal, setProofModal] = useState<{
    pageNum: number;
    finding: VerifiedFinding;
  } | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const { speakingId, supported: speechSupported, toggleSpeak, stop: stopSpeech } =
    useSpeech();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  useEffect(() => {
    try {
      const cleaned = byokKey.trim();
      if (cleaned) {
        window.sessionStorage.setItem(BYOK_STORAGE_KEY, cleaned);
        if (rememberOnDevice) {
          window.localStorage.setItem(BYOK_LOCAL_STORAGE_KEY, cleaned);
        } else {
          window.localStorage.removeItem(BYOK_LOCAL_STORAGE_KEY);
        }
      } else {
        window.sessionStorage.removeItem(BYOK_STORAGE_KEY);
        window.localStorage.removeItem(BYOK_LOCAL_STORAGE_KEY);
      }
    } catch {
      // storage unavailable
    }
  }, [byokKey, rememberOnDevice]);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => {
        if (typeof d.byok_required === "boolean") {
          setByokRequired(d.byok_required);
        }
        if (typeof d.free_scans_remaining_today === "number") {
          setFreeScansLeft(d.free_scans_remaining_today);
        }
      })
      .catch(() => {});

    fetch("/api/samples")
      .then((r) => r.json())
      .then((d) => setSamples(d.samples || []))
      .catch(() => {});
  }, []);

  async function pasteKeyFromClipboard() {
    try {
      const text = await navigator.clipboard.readText();
      const cleaned = normalizePastedKey(text || "");
      if (cleaned) {
        setByokKey(cleaned);
        setEditingKey(false);
        setError(null);
      }
    } catch {
      setError("Paste permission blocked — tap the box and paste your key manually.");
    }
  }

  function applyScanResult(data: WebScanResponse) {
    setReport(data);
    setActiveTab("all");

    const sevOrder: Record<Severity, number> = { High: 0, Medium: 1, Low: 2 };
    const normOrder: Record<RegionalNorm, number> = {
      "Unusual Red Flag": 0,
      "Aggressive / Negotiable": 1,
      "Standard in Region": 2,
    };
    const sortedEntries = data.findings
      .map((f, idx) => ({ f, key: findingKey(f, idx) }))
      .sort(
        (a, b) =>
          (normOrder[a.f.regional_norm] ?? 1) -
            (normOrder[b.f.regional_norm] ?? 1) ||
          sevOrder[a.f.severity] - sevOrder[b.f.severity] ||
          a.f.page_number - b.f.page_number
      );

    // Start with item #1 expanded and #2+ cleanly collapsed for effortless scanning
    setExpandedKeys(sortedEntries.length > 0 ? [sortedEntries[0].key] : []);

    const autoKeys = sortedEntries
      .filter(
        ({ f }) =>
          f.regional_norm === "Unusual Red Flag" ||
          (f.severity === "High" && f.regional_norm !== "Standard in Region")
      )
      .map(({ key }) => key);
    setSelectedReplyKeys(autoKeys);
  }

  function buildAuthHeaders(): Record<string, string> {
    const cleaned = normalizePastedKey(byokKey);
    return cleaned ? { "X-Gemini-Api-Key": cleaned } : {};
  }

  function needsKeyBeforeScan(): boolean {
    if (byokRequired && !byokKey.trim()) {
      setEditingKey(true);
      setError(
        "Enter your free Google AI Studio Gemini API key first (or tap Instant Preview to try without a key)."
      );
      return true;
    }
    return false;
  }

  async function runUploadScan(file: File, overrideRegion?: string) {
    if (needsKeyBeforeScan()) return;
    stopSpeech();
    setError(null);
    setReport(null);
    setLastSource({ type: "upload", file });
    setScanningFile(file.name);

    const activeRegion = overrideRegion ?? regionHint;
    const form = new FormData();
    form.append("file", file);
    form.append("redact_pii", redactPii ? "true" : "false");
    form.append("model", model);
    if (activeRegion && activeRegion !== "auto") {
      form.append("region", activeRegion);
    }

    try {
      const res = await fetch("/api/scan", {
        method: "POST",
        headers: buildAuthHeaders(),
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Scan failed (${res.status})`);
      applyScanResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not scan that file.");
    } finally {
      setScanningFile(null);
    }
  }

  async function runSampleScan(sampleName: string, overrideRegion?: string) {
    if (needsKeyBeforeScan()) return;
    stopSpeech();
    setError(null);
    setReport(null);
    setLastSource({ type: "sample", name: sampleName });
    setScanningFile(sampleName);

    const activeRegion = overrideRegion ?? regionHint;
    const params = new URLSearchParams({
      redact_pii: redactPii ? "true" : "false",
      model,
    });
    if (activeRegion && activeRegion !== "auto") {
      params.set("region", activeRegion);
    }

    try {
      const res = await fetch(
        `/api/scan-sample/${encodeURIComponent(sampleName)}?${params}`,
        { method: "POST", headers: buildAuthHeaders() }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Scan failed (${res.status})`);
      applyScanResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not scan sample.");
    } finally {
      setScanningFile(null);
    }
  }

  function openInstantDemoPreview() {
    stopSpeech();
    setError(null);
    setLastSource({ type: "sample", name: "sample_apartment_lease.pdf" });
    applyScanResult(DEMO_PREVIEW_REPORT);
  }

  function handleChangeRegionAndRescan(nextRegion: string) {
    setRegionHint(nextRegion);
    if (!lastSource) return;
    if (lastSource.type === "sample") {
      runSampleScan(lastSource.name, nextRegion);
    } else {
      runUploadScan(lastSource.file, nextRegion);
    }
  }

  function resetToHome() {
    stopSpeech();
    setReport(null);
    setError(null);
    setScanningFile(null);
    setActiveTab("all");
    setExpandedKeys([]);
    setSelectedReplyKeys([]);
  }

  const counts = useMemo(() => {
    if (!report) return { worthAsking: 0, standard: 0, unusual: 0 };
    const standard = report.findings.filter(
      (f) => f.regional_norm === "Standard in Region"
    ).length;
    const unusual = report.findings.filter(
      (f) => f.regional_norm === "Unusual Red Flag"
    ).length;
    return {
      worthAsking: report.total_findings - standard,
      standard,
      unusual,
    };
  }, [report]);

  const orderedEntries = useMemo(() => {
    if (!report) return [];
    const sevOrder: Record<Severity, number> = { High: 0, Medium: 1, Low: 2 };
    const normOrder: Record<RegionalNorm, number> = {
      "Unusual Red Flag": 0,
      "Aggressive / Negotiable": 1,
      "Standard in Region": 2,
    };
    return report.findings
      .map((finding, origIdx) => ({ finding, key: findingKey(finding, origIdx) }))
      .filter(({ finding }) => {
        if (activeTab === "negotiate") {
          return finding.regional_norm !== "Standard in Region";
        }
        if (activeTab === "standard") {
          return finding.regional_norm === "Standard in Region";
        }
        return true;
      })
      .sort(
        (a, b) =>
          (normOrder[a.finding.regional_norm] ?? 1) -
            (normOrder[b.finding.regional_norm] ?? 1) ||
          sevOrder[a.finding.severity] - sevOrder[b.finding.severity] ||
          a.finding.page_number - b.finding.page_number
      );
  }, [report, activeTab]);

  const allVisibleExpanded =
    orderedEntries.length > 0 &&
    orderedEntries.every(({ key }) => expandedKeys.includes(key));

  function toggleExpandAll() {
    if (allVisibleExpanded) {
      setExpandedKeys([]);
    } else {
      setExpandedKeys(orderedEntries.map(({ key }) => key));
    }
  }

  function toggleSingleExpand(key: string) {
    setExpandedKeys((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }

  const selectedReplyFindings = useMemo(() => {
    if (!report) return [];
    const keySet = new Set(selectedReplyKeys);
    return report.findings.filter((f, idx) => keySet.has(findingKey(f, idx)));
  }, [report, selectedReplyKeys]);

  const draftReplyText = useMemo(() => {
    if (!report || selectedReplyFindings.length === 0) return "";
    const greeting =
      replyTone === "friendly"
        ? `Hi,\n\nThanks for sending over the ${report.document_type || "agreement"}! Before I sign, could we look at ${
            selectedReplyFindings.length === 1 ? "one quick item" : "a few quick items"
          }?\n`
        : `Hello,\n\nThank you for sharing the ${report.document_type || "agreement"}. Before signing, I would like the following ${
            selectedReplyFindings.length === 1 ? "clause" : "clauses"
          } updated:\n`;

    const bullets = selectedReplyFindings
      .map((f, i) => {
        const page = f.verified_page ?? f.page_number;
        const redline = f.suggested_redline
          ? `\n   Suggested wording: "${f.suggested_redline}"`
          : "";
        return `${i + 1}. ${f.clause_title} (Page ${page}): ${f.suggested_pushback_point}${redline}`;
      })
      .join("\n\n");

    const closing =
      replyTone === "friendly"
        ? "\n\nHappy to jump on a quick call if that's easier. Thanks!"
        : "\n\nPlease share a revised copy reflecting these updates so we can proceed. Thank you.";

    return `${greeting}\n${bullets}${closing}`;
  }, [report, selectedReplyFindings, replyTone]);

  const totalPiiScrubbed = report
    ? (report.pii_redactions?.emails || 0) +
      (report.pii_redactions?.phones || 0) +
      (report.pii_redactions?.addresses || 0) +
      (report.pii_redactions?.ids || 0)
    : 0;

  const verdictHeadline = (() => {
    if (!report || report.total_findings === 0) return "Nothing unusual found";
    if (counts.worthAsking > 0) {
      return `${counts.worthAsking} ${
        counts.worthAsking === 1 ? "thing" : "things"
      } worth asking about`;
    }
    return `${counts.standard} standard local ${
      counts.standard === 1 ? "term" : "terms"
    }`;
  })();

  function buildSummarySpeech(): string {
    if (!report) return "";
    if (report.total_findings === 0) {
      return `Good news. We checked ${report.total_pages} pages and found nothing unusual.`;
    }
    const regionPart =
      report.region_label && report.region_label !== "General / Unspecified"
        ? `Compared with normal contracts in ${report.region_label}. `
        : "";
    const highlights = report.findings
      .slice(0, 3)
      .map((f, i) => {
        const line = f.everyday_summary || f.plain_english_risk;
        return `Number ${i + 1}: ${line}`;
      })
      .join(" ");
    return `${verdictHeadline}. ${regionPart}${highlights}`;
  }

  function exportJson() {
    if (!report) return;
    const { pages: _pages, ...clean } = report;
    downloadBlob(
      `${report.filename.replace(/\.pdf$/i, "")}_report.json`,
      JSON.stringify(
        {
          disclaimer:
            "Plain-English contract helper, not legal advice. Verify major commitments with a local attorney.",
          ...clean,
        },
        null,
        2
      ),
      "application/json"
    );
  }

  function exportMarkdown() {
    if (!report) return;
    const lines = [
      `# FinePrintLens Report: ${report.filename}`,
      ``,
      `> Plain-English contract helper, not legal advice.`,
      ``,
      `- **Document**: ${report.document_type}`,
      `- **Region**: ${report.region_label}`,
      `- **Verified Quotes**: ${report.verified_count}/${report.total_findings} (${(report.grounding_score * 100).toFixed(0)}%)`,
      ``,
    ];
    report.findings.forEach((f, i) => {
      lines.push(
        `## ${i + 1}. ${f.clause_title} (Page ${f.verified_page ?? f.page_number})`,
        `> "${f.exact_quote}"`,
        ``,
        `**In plain English:** ${f.everyday_summary || f.plain_english_risk}`,
        ``,
        `**${report.region_label} (${f.regional_norm}):** ${f.regional_context}`,
        ``,
        `**Suggested response:** ${f.suggested_pushback_point}`,
        ``
      );
    });
    downloadBlob(
      `${report.filename.replace(/\.pdf$/i, "")}_report.md`,
      lines.join("\n"),
      "text/markdown"
    );
  }

  function toggleReplySelection(key: string) {
    setSelectedReplyKeys((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }

  async function copyDraftReply() {
    try {
      await navigator.clipboard.writeText(draftReplyText);
      setCopiedReply(true);
      window.setTimeout(() => setCopiedReply(false), 1600);
    } catch {
      // Clipboard unavailable
    }
  }

  const hasUserKey = byokKey.trim().length > 0;
  const showInlineKeyCard = byokRequired && (!hasUserKey || editingKey);

  return (
    <div className="min-h-screen bg-[var(--canvas)] text-[var(--ink)]">
      {/* Frosted Apple-style top navigation bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--surface)]/80 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-5">
          <button
            type="button"
            onClick={resetToHome}
            className="text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)] transition hover:opacity-75 focus:outline-none"
          >
            FinePrintLens
          </button>

          <div className="flex items-center gap-1">
            {/* Help dialog */}
            <Dialog>
              <DialogTrigger asChild>
                <button
                  type="button"
                  aria-label="How it works"
                  title="How it works"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[var(--ink-muted)] transition hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
                >
                  <HelpCircle className="h-[18px] w-[18px]" />
                </button>
              </DialogTrigger>
              <DialogContent className="max-w-sm p-6">
                <DialogTitle className="text-[17px] tracking-[-0.02em]">
                  How it works
                </DialogTitle>
                <DialogDescription className="mt-1 text-[13px]">
                  Three quiet steps to read any contract clearly.
                </DialogDescription>
                <ol className="mt-5 space-y-4 text-sm">
                  <li>
                    <div className="font-semibold text-[var(--ink)]">
                      1. Choose a PDF
                    </div>
                    <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
                      Personal details like emails, phones, addresses, and IDs are removed on your device first.
                    </p>
                  </li>
                  <li>
                    <div className="font-semibold text-[var(--ink)]">
                      2. Read the exact line, then plain English
                    </div>
                    <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
                      Every flagged line is verified against the real PDF page and compared with local norms.
                    </p>
                  </li>
                  <li>
                    <div className="font-semibold text-[var(--ink)]">
                      3. Listen or draft a reply
                    </div>
                    <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
                      Tap the speaker to hear any item aloud, or select numbered items to draft a polite reply email.
                    </p>
                  </li>
                </ol>
              </DialogContent>
            </Dialog>

            {/* Settings popover */}
            <Popover>
              <PopoverTrigger asChild>
                <button
                  type="button"
                  aria-label="Settings"
                  title="Settings"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[var(--ink-muted)] transition hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
                >
                  <SlidersHorizontal className="h-[18px] w-[18px]" />
                </button>
              </PopoverTrigger>
              <PopoverContent className="w-80 p-4">
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-[13px] font-semibold">
                        Hide personal info
                      </div>
                      <div className="text-[12px] text-[var(--ink-muted)]">
                        Scrub emails, phones, addresses &amp; IDs locally
                      </div>
                    </div>
                    <Switch checked={redactPii} onCheckedChange={setRedactPii} />
                  </div>

                  <div className="border-t border-[var(--border)] pt-3">
                    <label className="block">
                      <span className="mb-1.5 block text-[12px] font-medium text-[var(--ink-muted)]">
                        Region for local norms
                      </span>
                      <select
                        value={regionHint}
                        onChange={(e) => setRegionHint(e.target.value)}
                        className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-2 text-base text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none sm:py-1.5 sm:text-[13px]"
                      >
                        {REGION_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>

                  <div className="border-t border-[var(--border)] pt-3">
                    <div className="mb-1.5 text-[12px] font-medium text-[var(--ink-muted)]">
                      Speed
                    </div>
                    <div className="grid grid-cols-2 rounded-lg bg-[var(--segment-bg)] p-0.5 text-xs font-medium">
                      <button
                        type="button"
                        onClick={() => setModel("gemini-3.5-flash-lite")}
                        className={cn(
                          "rounded-md py-1.5 transition",
                          model === "gemini-3.5-flash-lite"
                            ? "bg-[var(--surface)] text-[var(--ink)] shadow-xs"
                            : "text-[var(--ink-muted)]"
                        )}
                      >
                        Fast
                      </button>
                      <button
                        type="button"
                        onClick={() => setModel("gemini-3.5-flash")}
                        className={cn(
                          "rounded-md py-1.5 transition",
                          model === "gemini-3.5-flash"
                            ? "bg-[var(--surface)] text-[var(--ink)] shadow-xs"
                            : "text-[var(--ink-muted)]"
                        )}
                      >
                        Thorough
                      </button>
                    </div>
                  </div>

                  <div className="border-t border-[var(--border)] pt-3">
                    <label className="block">
                      <span className="mb-1 flex items-center justify-between text-[12px] font-medium text-[var(--ink-muted)]">
                        <span>
                          Your Gemini API key{byokRequired ? " (required)" : " (optional)"}
                        </span>
                        <a
                          href="https://aistudio.google.com/apikey"
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 text-[var(--accent)] hover:underline"
                        >
                          Get free key
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      </span>
                      <input
                        type="password"
                        value={byokKey}
                        onChange={(e) => setByokKey(e.target.value)}
                        placeholder={
                          byokRequired
                            ? "Paste your Google AI Studio key"
                            : "Uses local .env if blank"
                        }
                        className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-2 text-base text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none sm:py-1.5 sm:text-xs"
                      />
                      <span className="mt-1 block text-[11px] text-[var(--ink-muted)]">
                        Stored only in this browser tab; never saved on the server.
                      </span>
                    </label>
                  </div>
                </div>
              </PopoverContent>
            </Popover>

            {/* Theme toggle */}
            <button
              type="button"
              onClick={() => setDarkMode((v) => !v)}
              aria-label="Toggle dark mode"
              title="Toggle appearance"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[var(--ink-muted)] transition hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
            >
              {darkMode ? (
                <Sun className="h-[18px] w-[18px]" />
              ) : (
                <Moon className="h-[18px] w-[18px]" />
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-5 pb-20 pt-8 sm:pt-12">
        {/* Clean error banner */}
        <AnimatePresence>
          {error && (
            <motion.div
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              className="mb-6 flex items-center justify-between gap-4 rounded-xl bg-[#ff3b30]/10 px-4 py-3 text-[13px] text-[#d70015] dark:text-[#ff453a]"
            >
              <span>{error}</span>
              <button
                type="button"
                onClick={() => setError(null)}
                className="font-medium underline"
              >
                Dismiss
              </button>
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence mode="wait">
          {/* STAGE 1: Serene Apple/Google Home */}
          {!scanningFile && !report && (
            <motion.section
              key="home"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.22 }}
              className="mx-auto max-w-xl"
            >
              <div className="text-center">
                <h1 className="text-[32px] font-semibold leading-tight tracking-[-0.03em] text-[var(--ink)] sm:text-[40px]">
                  Read the fine print in seconds.
                </h1>
                <p className="mt-3 text-[15px] text-[var(--ink-muted)]">
                  Drop a contract PDF to see exact quotes, plain English, and local norms.
                </p>
              </div>

              {/* Hosted BYOK Key Card (mobile-friendly 1-tap Paste + optional Remember on device) */}
              {showInlineKeyCard && (
                <div className="mt-6 rounded-2xl bg-[var(--surface)] p-4 shadow-[0_1px_3px_rgba(0,0,0,0.06)] ring-1 ring-[var(--border)] sm:p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2 text-[14px] font-semibold text-[var(--ink)]">
                      <KeyRound className="h-4 w-4 text-[var(--accent)]" />
                      <span>Use your own free Gemini API key</span>
                    </div>
                    <a
                      href="https://aistudio.google.com/apikey"
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex shrink-0 items-center gap-1 text-[12px] font-medium text-[var(--accent)] hover:underline"
                    >
                      Get free key
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  <p className="mt-1 text-[12.5px] text-[var(--ink-muted)]">
                    Tap <strong>Get free key</strong> (30 sec with Google), copy it, then tap <strong>Paste</strong> below. Never saved on the server.
                  </p>
                  <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                    <input
                      type="password"
                      value={byokKey}
                      onChange={(e) => setByokKey(e.target.value)}
                      placeholder="AIza..."
                      aria-label="Gemini API key"
                      className="min-w-0 flex-1 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 py-2.5 text-base text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:bg-[var(--surface)] focus:outline-none sm:py-2 sm:text-[13px]"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={pasteKeyFromClipboard}
                        className="flex-1 rounded-xl bg-[var(--surface-subtle)] px-4 py-2.5 text-[13px] font-medium text-[var(--ink)] ring-1 ring-[var(--border)] transition hover:bg-[var(--segment-bg)] sm:flex-none sm:py-2"
                      >
                        Paste
                      </button>
                      {hasUserKey && (
                        <button
                          type="button"
                          onClick={() => setEditingKey(false)}
                          className="flex-1 rounded-xl bg-[var(--accent)] px-4 py-2.5 text-[13px] font-medium text-white hover:bg-[var(--accent-hover)] sm:flex-none sm:py-2"
                        >
                          Done
                        </button>
                      )}
                    </div>
                  </div>
                  <label className="mt-3 inline-flex cursor-pointer items-center gap-2 text-[12px] text-[var(--ink-muted)]">
                    <input
                      type="checkbox"
                      checked={rememberOnDevice}
                      onChange={(e) => setRememberOnDevice(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--border-strong)] accent-[var(--accent)]"
                    />
                    <span>Remember key on this phone / browser</span>
                  </label>
                </div>
              )}

              {!byokRequired && freeScansLeft > 0 && !hasUserKey && (
                <p className="mt-5 text-center text-[12.5px] text-[var(--ink-muted)]">
                  Free hosted scans available today: {freeScansLeft} · Or add your own free key in Settings anytime
                </p>
              )}

              {byokRequired && hasUserKey && !editingKey && (
                <div className="mt-5 flex items-center justify-center gap-2 text-[12.5px] text-[var(--ink-muted)]">
                  <span className="h-2 w-2 rounded-full bg-[#248a3d]" />
                  <span>
                    Using your Gemini key ({rememberOnDevice ? "saved on device" : "tab-only"})
                  </span>
                  <span>·</span>
                  <button
                    type="button"
                    onClick={() => setEditingKey(true)}
                    className="font-medium text-[var(--accent)] hover:underline"
                  >
                    Change
                  </button>
                </div>
              )}

              {/* Clean Apple-style upload card (no nested interactive controls) */}
              <div
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  const file = e.dataTransfer.files[0];
                  if (file) runUploadScan(file);
                }}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                className={cn(
                  "mt-6 flex cursor-pointer flex-col items-center justify-center rounded-2xl bg-[var(--surface)] px-5 py-10 text-center shadow-[0_1px_3px_rgba(0,0,0,0.06)] ring-1 transition sm:px-6 sm:py-11",
                  dragging
                    ? "ring-2 ring-[var(--accent)]"
                    : "ring-[var(--border)] hover:ring-[var(--border-strong)]"
                )}
              >
                <Upload className="h-7 w-7 text-[var(--ink-muted)]" />
                <p className="mt-3.5 text-[16px] font-medium text-[var(--ink)]">
                  Tap or drop a PDF here
                </p>
                <p className="mt-1 text-[13px] text-[var(--ink-muted)]">
                  Up to 100 pages · Personal info hidden on your device
                </p>
                <span className="mt-5 inline-flex items-center rounded-full bg-[var(--accent)] px-6 py-2.5 text-[14px] font-medium text-white transition hover:bg-[var(--accent-hover)]">
                  Choose PDF
                </span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) runUploadScan(file);
                    e.target.value = "";
                  }}
                />
              </div>

              {/* Sibling zero-key Instant Preview CTA */}
              <div className="mt-3 text-center">
                <button
                  type="button"
                  onClick={openInstantDemoPreview}
                  className="inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-[13.5px] font-medium text-[var(--accent)] transition hover:bg-[var(--accent-soft)]"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  Try instant preview (no key needed)
                </button>
              </div>

              {/* Clean grouped list of live sample contracts */}
              {samples.length > 0 && (
                <div className="mt-8">
                  <p className="mb-2.5 px-1 text-xs font-medium text-[var(--ink-muted)]">
                    Or run a live scan on a sample contract
                  </p>
                  <div className="divide-y divide-[var(--border)] overflow-hidden rounded-2xl bg-[var(--surface)] shadow-[0_1px_3px_rgba(0,0,0,0.05)] ring-1 ring-[var(--border)]">
                    {samples.map((s) => {
                      const meta = SAMPLE_ITEMS[s.filename] || {
                        title: s.filename.replace(/\.pdf$/i, ""),
                        subtitle: `${s.size_kb} KB`,
                        icon: FileText,
                      };
                      const Icon = meta.icon;
                      return (
                        <button
                          key={s.filename}
                          type="button"
                          onClick={() => runSampleScan(s.filename)}
                          className="flex w-full items-center justify-between px-4 py-3 text-left transition hover:bg-[var(--surface-subtle)]/70"
                        >
                          <div className="flex items-center gap-3">
                            <Icon className="h-4 w-4 text-[var(--ink-muted)]" />
                            <span className="text-[14px] font-medium text-[var(--ink)]">
                              {meta.title}
                            </span>
                          </div>
                          <span className="text-[13px] text-[var(--ink-muted)]">
                            {meta.subtitle}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </motion.section>
          )}

          {/* STAGE 2: Quiet Linear Progress */}
          {scanningFile && (
            <div key="scanning" className="pt-10">
              <ScanStage filename={scanningFile} redactPii={redactPii} />
            </div>
          )}

          {/* STAGE 3: Calm Editorial Results */}
          {report && !scanningFile && (
            <motion.section
              key="results"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.22 }}
              className="space-y-6"
            >
              {/* Calm typographic header */}
              <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[13px] text-[var(--ink-muted)]">
                    <span className="truncate">
                      {report.document_type || report.filename}
                    </span>
                    <span aria-hidden="true">·</span>
                    <Popover>
                      <PopoverTrigger asChild>
                        <button
                          type="button"
                          className="font-medium text-[var(--accent)] hover:underline"
                        >
                          {report.region_label}
                        </button>
                      </PopoverTrigger>
                      <PopoverContent className="w-64 p-3.5" align="start">
                        <div className="mb-2 text-xs font-medium text-[var(--ink)]">
                          Compare with another region
                        </div>
                        <select
                          value={regionHint}
                          onChange={(e) =>
                            handleChangeRegionAndRescan(e.target.value)
                          }
                          className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
                        >
                          {REGION_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </PopoverContent>
                    </Popover>
                    {report.model_used === "instant-preview" && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span className="font-medium text-[var(--ink-secondary)]">
                          Preview
                        </span>
                      </>
                    )}
                  </div>

                  <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-[-0.03em] text-[var(--ink)]">
                    {verdictHeadline}
                  </h1>

                  <p className="mt-1.5 text-[13px] text-[var(--ink-muted)]">
                    {report.verified_count} of {report.total_findings} quotes verified
                    {" · "}
                    {report.total_pages} pages
                    {totalPiiScrubbed > 0
                      ? ` · ${totalPiiScrubbed} personal ${
                          totalPiiScrubbed === 1 ? "detail" : "details"
                        } hidden`
                      : ""}
                    {counts.standard > 0 && counts.worthAsking > 0
                      ? ` · ${counts.standard} common locally`
                      : ""}
                  </p>
                </div>

                {/* Clean Apple-style action buttons */}
                <div className="flex shrink-0 items-center gap-2">
                  {selectedReplyFindings.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setReplyOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-4 py-2 text-[13px] font-medium text-white transition hover:bg-[var(--accent-hover)]"
                    >
                      <Mail className="h-3.5 w-3.5" />
                      Draft reply ({selectedReplyFindings.length})
                    </button>
                  )}

                  {speechSupported && (
                    <button
                      type="button"
                      onClick={() =>
                        toggleSpeak("summary", buildSummarySpeech())
                      }
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-[13px] font-medium transition",
                        speakingId === "summary"
                          ? "bg-[#ff3b30] text-white"
                          : "bg-[var(--surface)] text-[var(--ink)] shadow-[0_1px_2px_rgba(0,0,0,0.06)] ring-1 ring-[var(--border)] hover:bg-[var(--surface-subtle)]"
                      )}
                    >
                      {speakingId === "summary" ? (
                        <>
                          <Square className="h-3 w-3 fill-current" />
                          Stop
                        </>
                      ) : (
                        <>
                          <Volume2 className="h-3.5 w-3.5 text-[var(--ink-muted)]" />
                          Listen
                        </>
                      )}
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={resetToHome}
                    title="Scan another contract"
                    aria-label="Scan another contract"
                    className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-[var(--surface)] text-[var(--ink-muted)] shadow-[0_1px_2px_rgba(0,0,0,0.06)] ring-1 ring-[var(--border)] transition hover:text-[var(--ink)]"
                  >
                    <RotateCcw className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {/* Minimalist hairline page scrubber */}
              {report.findings.length > 0 && report.total_pages > 1 && (
                <div className="pt-1">
                  <div className="relative flex h-5 items-center">
                    <div className="h-[2px] w-full rounded-full bg-[var(--border-strong)]" />
                    {report.findings.map((f, i) => {
                      const page = f.verified_page ?? f.page_number;
                      const pct = Math.max(
                        2,
                        Math.min(
                          98,
                          ((page - 1) / (report.total_pages - 1)) * 100
                        )
                      );
                      const dotColor =
                        f.severity === "High"
                          ? "bg-[#ff3b30]"
                          : f.severity === "Medium"
                          ? "bg-[#ff9500]"
                          : "bg-[#0071e3]";
                      return (
                        <button
                          key={`${page}-${i}`}
                          type="button"
                          title={`Page ${page}: ${f.clause_title}`}
                          aria-label={`Inspect ${f.clause_title} on page ${page}`}
                          onClick={() =>
                            setProofModal({ pageNum: page, finding: f })
                          }
                          style={{ left: `${pct}%` }}
                          className={cn(
                            "absolute h-2.5 w-2.5 -translate-x-1/2 rounded-full ring-2 ring-[var(--canvas)] transition-transform hover:scale-150 focus:outline-none",
                            dotColor
                          )}
                        />
                      );
                    })}
                  </div>
                  <div className="mt-1 flex justify-between text-[11px] text-[var(--ink-muted)]">
                    <span>Page 1</span>
                    <span>Page {report.total_pages}</span>
                  </div>
                </div>
              )}

              {/* Segmented Control (horizontally scrollable on narrow phones) + Expand/Collapse All + Export */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div
                  role="tablist"
                  className="inline-flex max-w-full overflow-x-auto whitespace-nowrap rounded-[10px] bg-[var(--segment-bg)] p-[3px] text-[13px] font-medium"
                >
                  {(
                    [
                      { key: "all", label: `All (${report.total_findings})` },
                      {
                        key: "negotiate",
                        label: `Worth asking (${counts.worthAsking})`,
                      },
                      ...(counts.standard > 0
                        ? [
                            {
                              key: "standard",
                              label: `Common locally (${counts.standard})`,
                            },
                          ]
                        : []),
                    ] as { key: SegmentTab; label: string }[]
                  ).map((tab) => (
                    <button
                      key={tab.key}
                      role="tab"
                      aria-selected={activeTab === tab.key}
                      type="button"
                      onClick={() => setActiveTab(tab.key)}
                      className={cn(
                        "rounded-[7px] px-3 py-1 transition",
                        activeTab === tab.key
                          ? "bg-[var(--surface)] text-[var(--ink)] shadow-[0_1px_2px_rgba(0,0,0,0.08)]"
                          : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                      )}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-4 text-[13px] font-medium">
                  {orderedEntries.length > 1 && (
                    <button
                      type="button"
                      onClick={toggleExpandAll}
                      className="text-[var(--accent)] hover:underline"
                    >
                      {allVisibleExpanded ? "Collapse all" : "Expand all"}
                    </button>
                  )}

                  <Popover>
                    <PopoverTrigger asChild>
                      <button
                        type="button"
                        className="inline-flex items-center gap-1.5 text-[var(--ink-muted)] transition hover:text-[var(--ink)]"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Export
                      </button>
                    </PopoverTrigger>
                    <PopoverContent className="w-44 p-1.5">
                      <button
                        type="button"
                        onClick={exportMarkdown}
                        className="flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-left text-[13px] hover:bg-[var(--surface-subtle)]"
                      >
                        Markdown (.md)
                      </button>
                      <button
                        type="button"
                        onClick={exportJson}
                        className="flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-left text-[13px] hover:bg-[var(--surface-subtle)]"
                      >
                        JSON (.json)
                      </button>
                    </PopoverContent>
                  </Popover>
                </div>
              </div>

              {/* Numbered Grouped Editorial Sheet */}
              {orderedEntries.length === 0 ? (
                <div className="rounded-2xl bg-[var(--surface)] p-10 text-center text-sm text-[var(--ink-muted)] shadow-[0_1px_3px_rgba(0,0,0,0.05)] ring-1 ring-[var(--border)]">
                  No clauses in this view.
                </div>
              ) : (
                <div className="divide-y divide-[var(--border)] overflow-hidden rounded-2xl bg-[var(--surface)] shadow-[0_1px_3px_rgba(0,0,0,0.05)] ring-1 ring-[var(--border)]">
                  {orderedEntries.map(({ finding, key }, idx) => {
                    const speechKey = `finding-${key}`;
                    const plainLine =
                      finding.everyday_summary || finding.plain_english_risk;
                    const regionalLine = finding.regional_context
                      ? `${finding.regional_norm} in ${report.region_label}. ${finding.regional_context}`
                      : "";
                    const speechText = `Item ${idx + 1}. ${plainLine} ${regionalLine} Suggested response: ${finding.suggested_pushback_point}`;
                    return (
                      <RiskCard
                        key={key}
                        finding={finding}
                        regionLabel={report.region_label}
                        number={idx + 1}
                        expanded={expandedKeys.includes(key)}
                        onToggleExpand={() => toggleSingleExpand(key)}
                        isSpeaking={speakingId === speechKey}
                        speechSupported={speechSupported}
                        selectedForReply={selectedReplyKeys.includes(key)}
                        onToggleReply={() => toggleReplySelection(key)}
                        onToggleSpeak={() => toggleSpeak(speechKey, speechText)}
                        onInspectPage={(pageNum, item) =>
                          setProofModal({ pageNum, finding: item })
                        }
                      />
                    );
                  })}
                </div>
              )}

              {/* Quiet footnote disclaimer */}
              <p className="pt-2 text-center text-[12px] text-[var(--ink-muted)]">
                Plain-English contract helper, not legal advice. Review major commitments with a qualified local attorney.
              </p>
            </motion.section>
          )}
        </AnimatePresence>

        {/* Persistent attribution footer (AGPL-3.0 Section 7(b)) */}
        <footer className="mt-14 border-t border-[var(--border)] pt-5 text-center text-[12px] text-[var(--ink-muted)]">
          FinePrintLens · Built by{" "}
          <a
            href="https://github.com/AnmolMittal98"
            target="_blank"
            rel="noreferrer"
            className="font-medium text-[var(--ink-secondary)] hover:text-[var(--accent)] hover:underline"
          >
            Anmol Mittal
          </a>{" "}
          ·{" "}
          <a
            href="https://github.com/AnmolMittal98/clausecatcher"
            target="_blank"
            rel="noreferrer"
            className="font-medium text-[var(--ink-secondary)] hover:text-[var(--accent)] hover:underline"
          >
            GitHub (AGPL-3.0)
          </a>
        </footer>
      </main>

      {/* Draft Polite Reply Dialog */}
      <Dialog open={replyOpen} onOpenChange={setReplyOpen}>
        <DialogContent className="p-0">
          <div className="border-b border-[var(--border)] px-6 py-4 pr-12">
            <DialogTitle className="tracking-[-0.02em]">Draft reply</DialogTitle>
            <DialogDescription className="mt-0.5 text-[13px]">
              Ready to copy or open in your mail app.
            </DialogDescription>
          </div>
          <div className="space-y-4 overflow-y-auto px-6 py-5">
            <div className="inline-flex rounded-lg bg-[var(--segment-bg)] p-0.5 text-xs font-medium">
              {(["friendly", "firm"] as const).map((tone) => (
                <button
                  key={tone}
                  type="button"
                  onClick={() => setReplyTone(tone)}
                  className={cn(
                    "rounded-md px-3.5 py-1 capitalize transition",
                    replyTone === tone
                      ? "bg-[var(--surface)] text-[var(--ink)] shadow-xs"
                      : "text-[var(--ink-muted)]"
                  )}
                >
                  {tone}
                </button>
              ))}
            </div>

            <textarea
              readOnly
              rows={10}
              value={draftReplyText}
              className="w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] p-4 text-[13px] leading-relaxed text-[var(--ink)] focus:outline-none"
            />

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={copyDraftReply}
                className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-4 py-2 text-[13px] font-medium text-white transition hover:bg-[var(--accent-hover)]"
              >
                {copiedReply ? (
                  <>
                    <Check className="h-3.5 w-3.5" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    Copy message
                  </>
                )}
              </button>

              <a
                href={`mailto:?subject=${encodeURIComponent(
                  `Quick questions on ${report?.document_type || "the agreement"}`
                )}&body=${encodeURIComponent(draftReplyText)}`}
                className="inline-flex items-center gap-1.5 rounded-full bg-[var(--surface-subtle)] px-4 py-2 text-[13px] font-medium text-[var(--ink)] transition hover:opacity-80"
              >
                <Mail className="h-3.5 w-3.5 text-[var(--ink-muted)]" />
                Open in Mail
              </a>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Proof on Page Dialog (pure React JSX highlighting — zero dangerouslySetInnerHTML) */}
      <Dialog
        open={proofModal !== null}
        onOpenChange={(open) => {
          if (!open) setProofModal(null);
        }}
      >
        <DialogContent className="p-0">
          {proofModal && report && (
            <>
              <div className="border-b border-[var(--border)] px-6 py-4 pr-12">
                <DialogTitle className="tracking-[-0.02em]">
                  Page {proofModal.pageNum}
                </DialogTitle>
                <DialogDescription className="mt-0.5 text-[13px]">
                  {proofModal.finding.clause_title}
                </DialogDescription>
              </div>
              <div className="overflow-y-auto px-6 py-5">
                <div className="whitespace-pre-wrap rounded-xl bg-[var(--surface-subtle)] p-4 font-mono text-xs leading-relaxed text-[var(--ink-secondary)]">
                  {renderHighlightedPage(
                    report.pages[String(proofModal.pageNum)] ||
                      "Page text unavailable.",
                    proofModal.finding.exact_quote
                  )}
                </div>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
