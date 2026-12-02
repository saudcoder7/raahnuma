"use client";

import React, { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FileUp, Loader2 } from "lucide-react";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient, ApiError } from "@/lib/api/client";
import type { CourseSummaryResponse } from "@/lib/api/types";
import { Button, Card, Input } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

const MAX_CLIENT_BYTES = 25 * 1024 * 1024;

export function UploadView() {
  const { refreshCourses, setActiveCourseId, setActiveView, t } = useAppState();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [title, setTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [pollingCourse, setPollingCourse] = useState<CourseSummaryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!pollingCourse || pollingCourse.status !== "processing") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await apiClient.getCourse(pollingCourse.id);
        setPollingCourse(updated);
        if (updated.status === "ready") {
          window.clearInterval(timer);
          await refreshCourses();
          setActiveCourseId(updated.id);
          setActiveView("chat");
        } else if (updated.status === "failed") {
          window.clearInterval(timer);
          setError(updated.errorMessage || "Could not process this PDF file.");
          await refreshCourses();
        }
      } catch (err) {
        window.clearInterval(timer);
        setError(formatApiErrorMessage(err));
      }
    }, 1500);

    return () => window.clearInterval(timer);
  }, [pollingCourse, refreshCourses, setActiveCourseId, setActiveView]);

  const validateAndUpload = async (file: File) => {
    setError(null);

    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setError("Only PDF files are supported. Please select a .pdf file.");
      return;
    }

    if (file.size === 0) {
      setError("This file is empty. Please choose a valid PDF.");
      return;
    }

    if (file.size > MAX_CLIENT_BYTES) {
      setError("File exceeds the 25 MB upload limit.");
      return;
    }

    // Client-side magic byte check before sending over network
    try {
      const slice = await file.slice(0, 16).arrayBuffer();
      const header = new TextDecoder().decode(slice).trimStart();
      if (!header.startsWith("%PDF")) {
        setError("This file does not appear to be a valid PDF (%PDF header missing).");
        return;
      }
    } catch {
      // Allow server-side validation if browser slice fails
    }

    setUploading(true);
    try {
      const created = await apiClient.uploadCourse(file, title || undefined);
      setPollingCourse(created);
      setTitle("");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 413) {
          setError("Upload rejected (413): File is larger than the 25 MB limit.");
        } else if (err.status === 415) {
          setError("Upload rejected (415): Only real PDF files are accepted.");
        } else if (err.status === 422) {
          setError("Upload rejected (422): The uploaded PDF is empty or invalid.");
        } else {
          setError(formatApiErrorMessage(err));
        }
      } else {
        setError(formatApiErrorMessage(err));
      }
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void validateAndUpload(file);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Card className="p-6 sm:p-8">
        <h2 className="text-xl font-bold text-text">{t("uploadTitle")}</h2>
        <p className="mt-1 text-sm text-muted">{t("uploadHint")}</p>

        <div className="mt-5">
          <label
            htmlFor="course-title-input"
            className="mb-1.5 block text-xs font-medium text-muted"
          >
            Course title (optional)
          </label>
          <Input
            id="course-title-input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. CS201 Data Structures"
            maxLength={120}
          />
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          className={cn(
            "mt-5 flex flex-col items-center justify-center rounded-card border-2 border-dashed p-10 text-center transition-colors",
            dragActive
              ? "border-accent bg-chip"
              : "border-line bg-panel2"
          )}
        >
          <FileUp className="mb-3 h-10 w-10 text-accent" aria-hidden="true" />
          <p className="text-sm font-medium text-text">
            Drop your PDF here, or browse from your device
          </p>
          <p className="mt-1 text-xs text-muted">
            Text-based PDFs up to 25 MB and 300 pages. Original PDFs are not stored after indexing.
          </p>

          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            aria-label={t("choosePdf")}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                void validateAndUpload(file);
                e.target.value = "";
              }
            }}
          />

          <Button
            className="mt-5"
            disabled={uploading || pollingCourse?.status === "processing"}
            onClick={() => inputRef.current?.click()}
          >
            {uploading ? t("uploading") : t("choosePdf")}
          </Button>
        </div>

        {pollingCourse && (
          <div
            role="status"
            className="mt-5 rounded-2xl border border-line bg-panel2 p-4 text-sm"
          >
            <div className="flex items-center gap-2 font-medium text-text">
              {pollingCourse.status === "processing" ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
                  <span>
                    Status: {pollingCourse.status} — {t("processing")}
                  </span>
                </>
              ) : pollingCourse.status === "ready" ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                  <span>
                    Status: ready ({pollingCourse.chapters.length} chapters, {pollingCourse.pageCount} pages)
                  </span>
                </>
              ) : (
                <>
                  <AlertCircle className="h-4 w-4 text-red-600" aria-hidden="true" />
                  <span>Status: failed</span>
                </>
              )}
            </div>

            {pollingCourse.warnings.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 ps-5 text-xs text-amber-700 dark:text-amber-300">
                {pollingCourse.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
      </Card>
    </div>
  );
}
