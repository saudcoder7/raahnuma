"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type {
  CreateQuizResponse,
  QuizAnswerResponse,
} from "@/lib/api/types";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export function QuizView() {
  const {
    activeCourse,
    preselectedChapterId,
    setPreselectedChapterId,
    setActiveView,
    t,
  } = useAppState();

  const [selectedChapterIds, setSelectedChapterIds] = useState<string[]>([]);
  const [questionCount, setQuestionCount] = useState<number>(5);
  const [quizSession, setQuizSession] = useState<CreateQuizResponse | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [selectedOption, setSelectedOption] = useState("");
  const [resultsByQuestion, setResultsByQuestion] = useState<
    Record<string, QuizAnswerResponse>
  >({});
  const [finished, setFinished] = useState(false);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeCourse) return;
    if (preselectedChapterId) {
      setSelectedChapterIds([preselectedChapterId]);
      setPreselectedChapterId(null);
    } else if (activeCourse.chapters.length > 0) {
      setSelectedChapterIds([activeCourse.chapters[0].id]);
    }
    setQuizSession(null);
    setResultsByQuestion({});
    setCurrentIndex(0);
    setFinished(false);
    setError(null);
  }, [activeCourse?.id, preselectedChapterId, setPreselectedChapterId, activeCourse]);

  if (!activeCourse || activeCourse.status !== "ready") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <p className="text-sm text-muted">
          Select a ready course PDF to generate practice quizzes.
        </p>
        <Button className="mt-4" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  const toggleChapter = (id: string) => {
    setSelectedChapterIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const startQuiz = async () => {
    if (selectedChapterIds.length === 0) {
      setError("Select at least one chapter.");
      return;
    }
    setError(null);
    setLoading(true);
    setFinished(false);
    setResultsByQuestion({});
    setCurrentIndex(0);
    setSelectedOption("");
    try {
      const created = await apiClient.createQuiz(activeCourse.id, {
        chapter_ids: selectedChapterIds,
        n: questionCount,
        question_types: ["mcq"],
      });
      setQuizSession(created);
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitAnswer = async () => {
    if (!quizSession || !selectedOption.trim()) return;
    const currentQ = quizSession.questions[currentIndex];
    setSubmitting(true);
    setError(null);
    try {
      const graded = await apiClient.answerQuiz(quizSession.quiz_id, {
        question_id: currentQ.question_id,
        answer: selectedOption.trim(),
      });
      setResultsByQuestion((prev) => ({
        ...prev,
        [currentQ.question_id]: graded,
      }));
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const resetQuiz = () => {
    setQuizSession(null);
    setResultsByQuestion({});
    setCurrentIndex(0);
    setSelectedOption("");
    setFinished(false);
    setError(null);
  };

  if (finished && quizSession) {
    const total = quizSession.questions.length;
    const correctCount = quizSession.questions.filter(
      (q) => resultsByQuestion[q.question_id]?.is_correct
    ).length;
    const pct = total > 0 ? Math.round((correctCount / total) * 100) : 0;

    return (
      <div className="mx-auto max-w-2xl space-y-5">
        <Card className="p-6 sm:p-8">
          <h2 className="text-xl font-bold text-text">Quiz Summary</h2>
          <p className="mt-2 text-3xl font-bold text-accent">
            {correctCount} / {total} ({pct}%)
          </p>

          <div className="mt-6 space-y-3">
            {quizSession.questions.map((q, idx) => {
              const res = resultsByQuestion[q.question_id];
              return (
                <div
                  key={q.question_id}
                  className="rounded-2xl border border-line bg-panel2 p-4 text-sm"
                >
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-medium text-text">
                      {idx + 1}. {q.question}
                    </p>
                    {res?.is_correct ? (
                      <Badge variant="success">Correct</Badge>
                    ) : (
                      <Badge variant="warning">Incorrect</Badge>
                    )}
                  </div>
                  {res && (
                    <div className="mt-2 space-y-1 text-xs text-muted">
                      <p>
                        <strong className="text-text">Answer:</strong>{" "}
                        {res.correct_answer}
                      </p>
                      <p>{res.explanation}</p>
                      <p>
                        Source: {res.file_name} (p. {res.pages.join(", ")})
                      </p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <Button onClick={resetQuiz}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              <span>New Quiz</span>
            </Button>
            <Button variant="secondary" onClick={() => setActiveView("subjects")}>
              View Readiness
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  if (quizSession && quizSession.questions.length > 0) {
    const currentQ = quizSession.questions[currentIndex];
    const graded = resultsByQuestion[currentQ.question_id];
    const isLast = currentIndex === quizSession.questions.length - 1;

    return (
      <div className="mx-auto max-w-2xl space-y-5">
        <Card className="p-6 sm:p-8">
          <div className="mb-4 flex items-center justify-between text-xs text-muted">
            <span>
              Question {currentIndex + 1} of {quizSession.questions.length}
            </span>
            <Badge variant="chip">p. {currentQ.pages.join(", ")}</Badge>
          </div>

          <h2 className="text-lg font-bold text-text">{currentQ.question}</h2>

          {currentQ.options.length > 0 ? (
            <div role="radiogroup" aria-label="Answer options" className="mt-5 space-y-2.5">
              {currentQ.options.map((opt) => {
                const chosen = selectedOption === opt;
                return (
                  <button
                    key={opt}
                    type="button"
                    disabled={Boolean(graded)}
                    onClick={() => setSelectedOption(opt)}
                    aria-checked={chosen}
                    role="radio"
                    className={cn(
                      "flex min-h-[44px] w-full items-center rounded-2xl border px-4 py-3 text-start text-sm transition-colors",
                      chosen
                        ? "border-accent bg-chip font-medium text-text"
                        : "border-line bg-panel2 text-text hover:bg-chip"
                    )}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          ) : (
            <div className="mt-5">
              <Input
                value={selectedOption}
                disabled={Boolean(graded)}
                onChange={(e) => setSelectedOption(e.target.value)}
                placeholder="Type your short answer..."
                aria-label="Your answer"
              />
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-700 dark:text-red-300"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {graded && (
            <div
              role="status"
              className={cn(
                "mt-5 rounded-2xl border p-4 text-sm",
                graded.is_correct
                  ? "border-emerald-500/40 bg-emerald-500/10"
                  : "border-amber-500/40 bg-amber-500/10"
              )}
            >
              <div className="flex items-center gap-2 font-bold text-text">
                {graded.is_correct ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                    <span>Correct</span>
                  </>
                ) : (
                  <>
                    <XCircle className="h-4 w-4 text-amber-600" aria-hidden="true" />
                    <span>Incorrect — Correct answer: {graded.correct_answer}</span>
                  </>
                )}
              </div>
              <p className="mt-2 text-text">{graded.explanation}</p>
              <p className="mt-2 text-xs text-muted">
                Source: {graded.file_name} (p. {graded.pages.join(", ")})
              </p>
            </div>
          )}

          <div className="mt-6 flex flex-wrap justify-between gap-3">
            <Button variant="secondary" onClick={resetQuiz}>
              Exit Quiz
            </Button>

            {!graded ? (
              <Button
                disabled={submitting || !selectedOption.trim()}
                onClick={() => void handleSubmitAnswer()}
              >
                {submitting ? "Checking..." : t("submitAnswer")}
              </Button>
            ) : (
              <Button
                onClick={() => {
                  if (isLast) {
                    setFinished(true);
                  } else {
                    setCurrentIndex((prev) => prev + 1);
                    setSelectedOption("");
                  }
                }}
              >
                {isLast ? t("finishQuiz") : t("nextQuestion")}
              </Button>
            )}
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Card className="p-6 sm:p-8">
        <h2 className="text-xl font-bold text-text">{t("quizSetupTitle")}</h2>
        <p className="mt-1 text-sm text-muted">
          Questions are generated strictly from {activeCourse.title} with source page citations.
        </p>

        <div className="mt-5">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Select chapters
          </p>
          <div className="flex flex-wrap gap-2">
            {activeCourse.chapters.map((ch) => {
              const selected = selectedChapterIds.includes(ch.id);
              return (
                <button
                  key={ch.id}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => toggleChapter(ch.id)}
                  className={cn(
                    "min-h-[44px] rounded-full border px-4 py-1.5 text-xs font-medium",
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
        </div>

        <div className="mt-5">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Number of questions
          </p>
          <div className="flex gap-2">
            {[3, 5, 10].map((count) => (
              <button
                key={count}
                type="button"
                aria-pressed={questionCount === count}
                onClick={() => setQuestionCount(count)}
                className={cn(
                  "min-h-[44px] min-w-[56px] rounded-full border px-4 text-sm font-medium",
                  questionCount === count
                    ? "border-accent bg-accent text-on-accent"
                    : "border-line bg-panel2 text-text hover:bg-chip"
                )}
              >
                {count}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-700 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <Button
          className="mt-6"
          disabled={loading || selectedChapterIds.length === 0}
          onClick={() => void startQuiz()}
        >
          {loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Generating quiz...</span>
            </>
          ) : (
            t("startQuiz")
          )}
        </Button>
      </Card>
    </div>
  );
}
