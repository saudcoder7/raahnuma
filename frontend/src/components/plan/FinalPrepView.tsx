"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CalendarClock, CheckSquare, Loader2 } from "lucide-react";
import { AnswerCard } from "@/components/chat/AnswerCard";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { PlanResponse } from "@/lib/api/types";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export function FinalPrepView() {
  const { activeCourse, setActiveView, t } = useAppState();
  const [examDate, setExamDate] = useState("");
  const [planResponse, setPlanResponse] = useState<PlanResponse | null>(null);
  const [checkedLast15, setCheckedLast15] = useState<Record<number, boolean>>({});
  const [loading, setLoading] = useState(false);
  const [fetchingExisting, setFetchingExisting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeCourse || activeCourse.status !== "ready") {
      setPlanResponse(null);
      return;
    }
    let cancelled = false;
    setFetchingExisting(true);
    setError(null);
    apiClient
      .getPlan(activeCourse.id)
      .then((res) => {
        if (!cancelled) {
          setPlanResponse(res);
          if (res.plan?.exam_date) {
            setExamDate(res.plan.exam_date);
          }
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(formatApiErrorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setFetchingExisting(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeCourse]);

  if (!activeCourse || activeCourse.status !== "ready") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <p className="text-sm text-muted">
          Select a ready course PDF to build a final preparation plan.
        </p>
        <Button className="mt-4" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  const handleGenerate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!examDate.trim()) {
      setError("Please select your exam date.");
      return;
    }
    setError(null);
    setLoading(true);
    setCheckedLast15({});
    try {
      const res = await apiClient.generatePlan(activeCourse.id, {
        exam_date: examDate.trim(),
      });
      setPlanResponse(res);
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const plan = planResponse?.plan;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Card className="p-6">
        <h2 className="text-xl font-bold text-text">{t("finalPrepTitle")}</h2>
        <p className="mt-1 text-sm text-muted">
          Builds a prioritised study plan from your weak quiz spots and course chapters.
        </p>

        <form onSubmit={handleGenerate} className="mt-4 flex flex-wrap items-end gap-3">
          <div className="min-w-[200px] flex-1">
            <label
              htmlFor="exam-date-input"
              className="mb-1.5 block text-xs font-medium text-muted"
            >
              Exam date
            </label>
            <Input
              id="exam-date-input"
              type="date"
              value={examDate}
              onChange={(e) => setExamDate(e.target.value)}
              required
            />
          </div>
          <Button type="submit" disabled={loading || !examDate}>
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Building plan...</span>
              </>
            ) : (
              <>
                <CalendarClock className="h-4 w-4" aria-hidden="true" />
                <span>Build Study Plan</span>
              </>
            )}
          </Button>
        </form>
      </Card>

      {fetchingExisting && (
        <div className="flex items-center gap-2 text-sm text-muted" role="status">
          <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
          <span>Checking saved study plan...</span>
        </div>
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

      {plan && (
        <div className="space-y-5">
          <div className="space-y-3">
            <h3 className="text-base font-bold text-text">
              Day-by-Day Schedule (Exam: {plan.exam_date})
            </h3>
            {plan.days.map((day) => (
              <Card key={day.day} className="p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-text">
                      Day {day.day}
                      {day.date ? ` · ${day.date}` : ""}
                    </span>
                    <Badge
                      variant={
                        day.priority === "high"
                          ? "warning"
                          : day.priority === "medium"
                          ? "accent"
                          : "chip"
                      }
                    >
                      {day.priority} priority
                    </Badge>
                  </div>
                  <span className="text-xs font-medium text-muted">
                    {day.hours} hrs
                  </span>
                </div>

                {day.topics.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {day.topics.map((topic) => (
                      <Badge key={topic} variant="chip">
                        {topic}
                      </Badge>
                    ))}
                  </div>
                )}

                {day.tasks.length > 0 && (
                  <ul className="mt-3 list-disc space-y-1 ps-5 text-sm text-text">
                    {day.tasks.map((task, idx) => (
                      <li key={idx}>{task}</li>
                    ))}
                  </ul>
                )}
              </Card>
            ))}
          </div>

          {plan.must_remember.length > 0 && (
            <Card className="p-5">
              <h3 className="text-base font-bold text-text">Must-Remember Points</h3>
              <ul className="mt-3 list-disc space-y-1.5 ps-5 text-sm text-text">
                {plan.must_remember.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </Card>
          )}

          {plan.last_15_minutes.length > 0 && (
            <Card className="p-5">
              <div className="flex items-center gap-2">
                <CheckSquare className="h-4 w-4 text-accent" aria-hidden="true" />
                <h3 className="text-base font-bold text-text">
                  Last-15-Minutes Checklist
                </h3>
              </div>
              <ul className="mt-3 space-y-2">
                {plan.last_15_minutes.map((item, idx) => (
                  <li key={idx}>
                    <label className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-xl px-2 hover:bg-panel2">
                      <input
                        type="checkbox"
                        checked={Boolean(checkedLast15[idx])}
                        onChange={(e) =>
                          setCheckedLast15((prev) => ({
                            ...prev,
                            [idx]: e.target.checked,
                          }))
                        }
                        className="h-4 w-4 accent-[var(--accent)]"
                      />
                      <span className="text-sm text-text">{item}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}

      {planResponse?.answer && (
        <AnswerCard
          text={planResponse.answer.text}
          citations={planResponse.answer.citations}
          steps={planResponse.answer.steps}
          status={planResponse.answer.status}
          checked={planResponse.answer.checked}
        />
      )}
    </div>
  );
}
