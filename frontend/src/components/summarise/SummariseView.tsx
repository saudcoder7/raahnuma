"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CheckSquare, FileText, Loader2 } from "lucide-react";
import { AnswerCard } from "@/components/chat/AnswerCard";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { ChatResponse } from "@/lib/api/types";
import { Button, Card } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export function SummariseView() {
  const {
    activeCourse,
    preselectedChapterId,
    setPreselectedChapterId,
    setActiveView,
    t,
  } = useAppState();

  const [selectedChapterId, setSelectedChapterId] = useState<string | null>(null);
  const [summaries, setSummaries] = useState<Record<string, ChatResponse>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedByChapter, setSavedByChapter] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setSummaries({});
    setSavedByChapter({});
    setError(null);
    if (activeCourse?.chapters.length) {
      setSelectedChapterId(preselectedChapterId || activeCourse.chapters[0].id);
    } else {
      setSelectedChapterId(null);
    }
  }, [activeCourse?.id, activeCourse?.chapters, preselectedChapterId]);

  if (!activeCourse || activeCourse.status !== "ready") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <p className="text-sm text-muted">
          Select a ready course PDF to view chapter summaries.
        </p>
        <Button className="mt-4" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  const activeChapter =
    activeCourse.chapters.find((c) => c.id === selectedChapterId) ??
    activeCourse.chapters[0];

  const loadSummary = async (chapterId: string) => {
    setSelectedChapterId(chapterId);
    if (summaries[chapterId]) {
      return;
    }
    const ch = activeCourse.chapters.find((c) => c.id === chapterId);
    setLoading(true);
    setError(null);
    try {
      const response = await apiClient.chat(activeCourse.id, {
        mode: "summarise_chapter",
        message: `Summarise chapter "${ch?.title || chapterId}" with key points, one key definition, and one exam hint.`,
        chapter_ids: [chapterId],
      });
      setSummaries((prev) => ({ ...prev, [chapterId]: response }));
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const currentSummary = activeChapter ? summaries[activeChapter.id] : undefined;

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold text-text">{t("summariseTitle")}</h2>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Chapter list on the left */}
        <Card className="p-4 lg:col-span-4">
          <p className="mb-3 px-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Chapters ({activeCourse.chapters.length})
          </p>
          <ul className="space-y-1.5">
            {activeCourse.chapters.map((ch) => {
              const selected = activeChapter?.id === ch.id;
              return (
                <li key={ch.id}>
                  <button
                    type="button"
                    onClick={() => void loadSummary(ch.id)}
                    className={cn(
                      "flex min-h-[44px] w-full flex-col items-start rounded-2xl px-3.5 py-2.5 text-start transition-colors",
                      selected
                        ? "bg-[#1B1830] text-white dark:bg-accent dark:text-on-accent"
                        : "bg-panel2 text-text hover:bg-chip"
                    )}
                  >
                    <span className="text-xs font-semibold">{ch.title}</span>
                    <span
                      className={cn(
                        "text-[11px]",
                        selected ? "opacity-80" : "text-muted"
                      )}
                    >
                      pp. {ch.start_page}-{ch.end_page}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </Card>

        {/* Summary result on the right */}
        <div className="space-y-4 lg:col-span-8">
          {activeChapter && (
            <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
              <div>
                <h3 className="text-base font-bold text-text">
                  {activeChapter.title}
                </h3>
                <p className="text-xs text-muted">
                  Pages {activeChapter.start_page}–{activeChapter.end_page}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={loading}
                  onClick={() => void loadSummary(activeChapter.id)}
                >
                  <FileText className="h-4 w-4" aria-hidden="true" />
                  <span>{currentSummary ? "Regenerate" : "Summarise"}</span>
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setPreselectedChapterId(activeChapter.id);
                    setActiveView("quiz");
                  }}
                >
                  <CheckSquare className="h-4 w-4" aria-hidden="true" />
                  <span>Quiz this chapter</span>
                </Button>
              </div>
            </Card>
          )}

          {loading && (
            <Card className="p-6 text-sm text-muted" role="status">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
                <span>Summarising chapter with page citations...</span>
              </div>
            </Card>
          )}

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {currentSummary && !loading && (
            <AnswerCard
              text={currentSummary.text}
              citations={currentSummary.citations}
              steps={currentSummary.steps}
              status={currentSummary.status}
              checked={currentSummary.checked}
              saved={Boolean(activeChapter && savedByChapter[activeChapter.id])}
              onSave={async () => {
                if (!activeChapter) return;
                await apiClient.saveAnswer(activeCourse.id, {
                  title: `Summary: ${activeChapter.title}`,
                  text: currentSummary.text,
                  citations: currentSummary.citations,
                });
                setSavedByChapter((prev) => ({
                  ...prev,
                  [activeChapter.id]: true,
                }));
              }}
            />
          )}
        </div>
      </div>
    </div>
  );
}
