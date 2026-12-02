"use client";

import React, { useState } from "react";
import { AlertCircle, HelpCircle, Info, Loader2 } from "lucide-react";
import { AnswerCard } from "@/components/chat/AnswerCard";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { ChatResponse } from "@/lib/api/types";
import { Button, Card, Textarea } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export function AssignmentView() {
  const { activeCourse, setActiveView, t } = useAppState();
  const [assignmentText, setAssignmentText] = useState("");
  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [result, setResult] = useState<ChatResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  if (!activeCourse || activeCourse.status !== "ready") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <p className="text-sm text-muted">
          Select a ready course PDF to use the assignment guide.
        </p>
        <Button className="mt-4" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  const toggleChapter = (id: string) => {
    setSelectedChapters((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!assignmentText.trim()) return;
    setLoading(true);
    setError(null);
    setSaved(false);
    try {
      const response = await apiClient.chat(activeCourse.id, {
        mode: "assignment_guide",
        message: assignmentText.trim(),
        chapter_ids: selectedChapters.length > 0 ? selectedChapters : null,
      });
      setResult(response);
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Card className="p-6">
        <div className="flex items-center gap-2">
          <HelpCircle className="h-5 w-5 text-accent" aria-hidden="true" />
          <h2 className="text-xl font-bold text-text">{t("assignmentTitle")}</h2>
        </div>

        <div className="mt-3 flex items-start gap-2.5 rounded-2xl border border-line bg-panel2 p-3.5 text-xs text-muted">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
          <span>{t("assignmentNote")}</span>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="assignment-textarea"
              className="mb-1.5 block text-xs font-medium text-muted"
            >
              Paste your assignment question or prompt
            </label>
            <Textarea
              id="assignment-textarea"
              rows={5}
              value={assignmentText}
              onChange={(e) => setAssignmentText(e.target.value)}
              maxLength={4000}
              placeholder="Paste the assignment problem statement here..."
              required
            />
          </div>

          <div className="flex flex-wrap gap-2" role="group" aria-label="Optional chapters">
            {activeCourse.chapters.map((ch) => {
              const selected = selectedChapters.includes(ch.id);
              return (
                <button
                  key={ch.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => toggleChapter(ch.id)}
                  className={cn(
                    "min-h-[44px] rounded-full border px-3.5 text-xs font-medium",
                    selected
                      ? "border-accent bg-accent text-on-accent"
                      : "border-line bg-chip text-text hover:border-accent/60"
                  )}
                >
                  {ch.title}
                </button>
              );
            })}
          </div>

          <Button type="submit" disabled={loading || !assignmentText.trim()}>
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Breaking down steps...</span>
              </>
            ) : (
              "Get Step-by-Step Guide"
            )}
          </Button>
        </form>
      </Card>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <AnswerCard
          text={result.text}
          citations={result.citations}
          steps={result.steps}
          status={result.status}
          checked={result.checked}
          saved={saved}
          onSave={async () => {
            await apiClient.saveAnswer(activeCourse.id, {
              title: `Assignment Guide: ${assignmentText.slice(0, 50)}`,
              text: result.text,
              citations: result.citations,
            });
            setSaved(true);
          }}
        />
      )}
    </div>
  );
}
