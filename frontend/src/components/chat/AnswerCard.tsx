"use client";

import React, { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  Bookmark,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useAppState } from "@/components/providers/AppContext";
import type { AgentStep, AgentStatus, Citation } from "@/lib/api/types";
import { Badge, Card } from "@/components/ui/primitives";

interface AnswerCardProps {
  text: string;
  citations?: Citation[];
  steps?: AgentStep[];
  status?: AgentStatus;
  checked?: boolean;
  onSave?: () => Promise<void> | void;
  saved?: boolean;
}

function hasUrduScript(value: string): boolean {
  return /[\u0600-\u06FF\uFB50-\uFEFF]/.test(value);
}

export function AnswerCard({
  text,
  citations = [],
  steps = [],
  status = "ok",
  checked = true,
  onSave,
  saved = false,
}: AnswerCardProps) {
  const { t } = useAppState();
  const [copied, setCopied] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [speechSupported, setSpeechSupported] = useState(false);
  const [activityOpen, setActivityOpen] = useState(false);

  useEffect(() => {
    setSpeechSupported(
      typeof window !== "undefined" && "speechSynthesis" in window
    );
    return () => {
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable
    }
  };

  const handleSpeak = () => {
    if (!speechSupported) return;
    const synth = window.speechSynthesis;
    if (speaking) {
      synth.cancel();
      setSpeaking(false);
      return;
    }
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = hasUrduScript(text) ? "ur-PK" : "en-US";
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    synth.speak(utterance);
  };

  const uniquePagePills = Array.from(
    new Map(
      citations.flatMap((cit) =>
        cit.pages.map((page) => [
          `${cit.file_name}-${page}`,
          { file: cit.file_name, page },
        ])
      )
    ).values()
  );

  return (
    <Card className="p-5 sm:p-6">
      {/* Status / checker badges */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {checked && status === "ok" && (
          <Badge variant="success">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t("checkedBadge")}</span>
          </Badge>
        )}
        {status === "unverified" && (
          <Badge variant="warning">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t("unverifiedWarning")}</span>
          </Badge>
        )}
        {status === "limited" && (
          <Badge variant="warning">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t("limitedWarning")}</span>
          </Badge>
        )}
      </div>

      {/* Sanitised Markdown rendered purely via React components (no raw HTML) */}
      <div
        dir={hasUrduScript(text) ? "rtl" : "auto"}
        className="prose prose-sm max-w-none space-y-3 text-sm leading-relaxed text-text dark:prose-invert"
      >
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ children, href }) => (
              <span className="underline decoration-accent/50">
                {children}
                {href ? "" : ""}
              </span>
            ),
          }}
        >
          {text}
        </ReactMarkdown>
      </div>

      {/* Page citation pills */}
      {uniquePagePills.length > 0 && (
        <div
          aria-label="Cited pages"
          className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3"
        >
          {uniquePagePills.map((item) => (
            <Badge key={`${item.file}-${item.page}`} variant="chip">
              <span>{item.file}</span>
              <span>·</span>
              <span>p. {item.page}</span>
            </Badge>
          ))}
        </div>
      )}

      {/* Action bar: Read aloud, Copy, Save */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {speechSupported && (
          <button
            type="button"
            onClick={handleSpeak}
            aria-label={speaking ? t("stopReading") : t("readAloud")}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-line bg-panel2 px-3.5 text-xs font-medium text-text hover:bg-chip"
          >
            {speaking ? (
              <VolumeX className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{speaking ? t("stopReading") : t("readAloud")}</span>
          </button>
        )}

        <button
          type="button"
          onClick={handleCopy}
          aria-label={copied ? t("copied") : t("copy")}
          className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-line bg-panel2 px-3.5 text-xs font-medium text-text hover:bg-chip"
        >
          {copied ? (
            <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
          ) : (
            <Copy className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>{copied ? t("copied") : t("copy")}</span>
        </button>

        {onSave && (
          <button
            type="button"
            onClick={() => void onSave()}
            disabled={saved}
            aria-label={saved ? t("saved") : t("saveAnswer")}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-line bg-panel2 px-3.5 text-xs font-medium text-text hover:bg-chip disabled:opacity-60"
          >
            <Bookmark className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{saved ? t("saved") : t("saveAnswer")}</span>
          </button>
        )}
      </div>

      {/* Collapsible real agent activity steps */}
      {steps.length > 0 && (
        <div className="mt-4 border-t border-line pt-3">
          <button
            type="button"
            onClick={() => setActivityOpen((prev) => !prev)}
            aria-expanded={activityOpen}
            className="flex min-h-[44px] w-full items-center justify-between rounded-xl px-2 text-xs font-semibold text-muted hover:bg-panel2 hover:text-text"
          >
            <span>
              {t("agentActivity")} ({steps.length})
            </span>
            {activityOpen ? (
              <ChevronUp className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            )}
          </button>

          {activityOpen && (
            <ol className="mt-2 space-y-1.5 ps-2 text-xs text-muted">
              {steps.map((step, index) => (
                <li
                  key={`${step.step_type}-${index}`}
                  className="flex items-start justify-between gap-3 rounded-xl bg-panel2 px-3 py-2"
                >
                  <div>
                    <span className="font-semibold uppercase text-accent">
                      {step.step_type}
                    </span>
                    {step.tool_name && (
                      <span className="ms-1.5 font-mono text-[11px] text-text">
                        [{step.tool_name}]
                      </span>
                    )}
                    <p className="mt-0.5 text-text">{step.description}</p>
                  </div>
                  <span className="shrink-0 tabular-nums text-[11px] text-muted">
                    {step.duration_ms}ms
                  </span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </Card>
  );
}
