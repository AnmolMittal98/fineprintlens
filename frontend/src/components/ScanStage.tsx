import { useEffect, useState } from "react";
import { motion } from "motion/react";

interface ScanStageProps {
  filename: string;
  redactPii: boolean;
}

export function ScanStage({ filename, redactPii }: ScanStageProps) {
  const [step, setStep] = useState(0);

  const messages = [
    "Reading pages…",
    redactPii ? "Removing personal details locally…" : "Preparing text…",
    "Checking clauses and verifying quotes…",
  ];

  useEffect(() => {
    const t1 = window.setTimeout(() => setStep(1), 700);
    const t2 = window.setTimeout(() => setStep(2), 1500);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, []);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.22 }}
      className="mx-auto max-w-md rounded-2xl bg-[var(--surface)] px-8 py-12 text-center shadow-[0_1px_3px_rgba(0,0,0,0.06)] ring-1 ring-[var(--border)]"
    >
      {/* Clean Apple-style linear indeterminate progress bar */}
      <div className="mx-auto mb-6 h-1 w-44 overflow-hidden rounded-full bg-[var(--surface-subtle)]">
        <motion.div
          animate={{ x: ["-100%", "220%"] }}
          transition={{ duration: 1.35, repeat: Infinity, ease: "easeInOut" }}
          className="h-full w-1/2 rounded-full bg-[var(--accent)]"
        />
      </div>

      <h2 className="text-lg font-semibold tracking-[-0.02em] text-[var(--ink)]">
        Reviewing {filename}
      </h2>
      <p className="mt-1.5 text-sm text-[var(--ink-muted)]">{messages[step]}</p>
    </motion.div>
  );
}
