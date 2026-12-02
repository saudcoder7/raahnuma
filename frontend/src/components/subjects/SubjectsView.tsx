"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, ArrowRight, BookOpen, Loader2, Target } from "lucide-react";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { ReadinessResponse } from "@/lib/api/types";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function SubjectsView() {
  const {
    courses,
    setActiveCourseId,
    setPreselectedChapterId,
    setActiveView,
    t,
  } = useAppState();

  const [readinessByCourse, setReadinessByCourse] = useState<
    Record<string, ReadinessResponse>
  >({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const readyCourses = courses.filter((c) => c.status === "ready");
    if (readyCourses.length === 0) {
      setReadinessByCourse({});
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all(
      readyCourses.map(async (course) => {
        const res = await apiClient.getReadiness(course.id);
        return [course.id, res] as const;
      })
    )
      .then((entries) => {
        if (!cancelled) {
          setReadinessByCourse(Object.fromEntries(entries));
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(formatApiErrorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [courses]);

  if (courses.length === 0) {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <BookOpen className="mx-auto mb-3 h-10 w-10 text-accent" aria-hidden="true" />
        <p className="text-sm text-muted">{t("noCourseSelected")}</p>
        <Button className="mt-4" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  // Find global weakest chapter with attempts across courses for "Study this next"
  const weakestCandidate = Object.values(readinessByCourse)
    .map((r) => ({ courseId: r.course_id, chapter: r.study_next }))
    .filter((item) => item.chapter !== null)
    .sort((a, b) => (a.chapter!.accuracy - b.chapter!.accuracy))[0];

  const weakestCourse = weakestCandidate
    ? courses.find((c) => c.id === weakestCandidate.courseId)
    : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-text">{t("subjectsTitle")}</h2>
        <Button variant="secondary" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {weakestCandidate?.chapter && weakestCourse && (
        <Card className="border-accent/40 bg-panel2 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-accent">
                <Target className="h-4 w-4" aria-hidden="true" />
                <span>{t("studyThisNext")}</span>
              </div>
              <h3 className="mt-1 text-lg font-bold text-text">
                {weakestCourse.title} — {weakestCandidate.chapter.chapter_title}
              </h3>
              <p className="mt-1 text-xs text-muted">
                Current accuracy: {Math.round(weakestCandidate.chapter.accuracy * 100)}% (
                {weakestCandidate.chapter.correct}/{weakestCandidate.chapter.attempts} attempts · pp.{" "}
                {weakestCandidate.chapter.start_page}-{weakestCandidate.chapter.end_page})
              </p>
            </div>
            <Button
              onClick={() => {
                setActiveCourseId(weakestCourse.id);
                setPreselectedChapterId(weakestCandidate.chapter!.chapter_id);
                setActiveView("quiz");
              }}
            >
              <span>Practice weak chapter</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </Card>
      )}

      {loading && (
        <div className="flex items-center gap-2 text-sm text-muted" role="status">
          <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
          <span>Loading readiness metrics...</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {courses.map((course) => {
          const readiness = readinessByCourse[course.id];
          return (
            <Card key={course.id} className="flex flex-col justify-between p-6">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold text-text">{course.title}</h3>
                    <p className="text-xs text-muted">
                      {course.pageCount} pages · {course.chapters.length} chapters
                    </p>
                  </div>
                  <Badge variant={course.status === "ready" ? "success" : "chip"}>
                    {course.status}
                  </Badge>
                </div>

                {readiness && readiness.chapters.length > 0 && (
                  <div className="mt-4 space-y-2.5">
                    {readiness.chapters.map((ch) => {
                      const pct = Math.round(ch.accuracy * 100);
                      return (
                        <div key={ch.chapter_id} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="truncate font-medium text-text">
                              {ch.chapter_title}
                            </span>
                            <span className="shrink-0 tabular-nums text-muted">
                              {ch.attempts > 0 ? `${pct}% (${ch.correct}/${ch.attempts})` : "Not quizzed"}
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-panel2">
                            <div
                              className="h-full rounded-full bg-accent transition-all"
                              style={{ width: `${ch.attempts > 0 ? pct : 0}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="mt-5 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  onClick={() => {
                    setActiveCourseId(course.id);
                    setActiveView("chat");
                  }}
                >
                  Open Chat
                </Button>
                {course.status === "ready" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setActiveCourseId(course.id);
                      setActiveView("quiz");
                    }}
                  >
                    Quiz me
                  </Button>
                )}
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
