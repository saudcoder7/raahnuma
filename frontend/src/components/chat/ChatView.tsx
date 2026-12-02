"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  FileText,
  HelpCircle,
  Loader2,
  Send,
  Sparkles,
  Upload,
} from "lucide-react";
import { AnswerCard } from "@/components/chat/AnswerCard";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { AgentMode, AgentStep, AgentStatus, Citation } from "@/lib/api/types";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

interface LocalChatTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
  steps?: AgentStep[];
  status?: AgentStatus;
  checked?: boolean;
}

interface PromptPreset {
  id: string;
  title: string;
  subtitle: string;
  mode: AgentMode;
  message: string;
}

const PROMPT_PRESETS: PromptPreset[] = [
  {
    id: "summarise-every-topic",
    title: "Summarise every topic",
    subtitle: "Structured bullet points and key definitions",
    mode: "summarise_chapter",
    message: "Summarise every topic in the selected material with key definitions and exam hints.",
  },
  {
    id: "main-theme",
    title: "Main theme",
    subtitle: "Big-picture concepts across your notes",
    mode: "chat",
    message: "Explain the main theme and core concepts covered in these notes.",
  },
  {
    id: "last-night-revision",
    title: "Last-night revision",
    subtitle: "High-yield definitions, formulas, and key points",
    mode: "chat",
    message: "Create a concise last-night revision sheet from my notes with page citations.",
  },
  {
    id: "quiz-me",
    title: "Quiz me",
    subtitle: "Practice questions one at a time",
    mode: "quiz",
    message: "Quiz me from the selected chapters, one question at a time with page citations.",
  },
  {
    id: "assignment-guide",
    title: "Assignment guide",
    subtitle: "Step-by-step hints without full answers",
    mode: "assignment_guide",
    message: "Explain how to approach assignment questions from these chapters with step-by-step hints.",
  },
  {
    id: "predict-mids",
    title: "Predict Mids questions",
    subtitle: "Likely midterm questions grounded in your file",
    mode: "chat",
    message: "Based strictly on these chapters, what midterm-style conceptual and problem questions should I prepare?",
  },
];

export function ChatView({
  sidePanel,
}: {
  sidePanel?: React.ReactNode;
}) {
  const {
    activeCourse,
    activeChatId,
    setActiveChatId,
    preselectedChapterId,
    setPreselectedChapterId,
    setActiveView,
    refreshCourses,
    bumpHistoryRefresh,
    t,
  } = useAppState();

  const [messages, setMessages] = useState<LocalChatTurn[]>([]);
  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [inputText, setInputText] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingChat, setLoadingChat] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedTurnIds, setSavedTurnIds] = useState<Record<string, boolean>>({});

  // Sync preselected chapter from search/subjects navigation
  useEffect(() => {
    if (preselectedChapterId) {
      setSelectedChapters([preselectedChapterId]);
      setPreselectedChapterId(null);
    }
  }, [preselectedChapterId, setPreselectedChapterId]);

  // Reset messages when course changes
  useEffect(() => {
    if (!activeChatId) {
      setMessages([]);
      setSelectedChapters([]);
      setError(null);
    }
  }, [activeCourse?.id, activeChatId]);

  // Load existing chat history when activeChatId is chosen
  useEffect(() => {
    if (!activeChatId) {
      return;
    }
    let cancelled = false;
    setLoadingChat(true);
    setError(null);
    apiClient
      .getChat(activeChatId)
      .then((detail) => {
        if (cancelled) return;
        setMessages(
          detail.messages.map((m) => ({
            id: m.id,
            role: m.role,
            text: m.text,
            citations: m.citations || [],
            steps: m.agentSteps || [],
            status: m.status || "ok",
            checked: true,
          }))
        );
      })
      .catch((err) => {
        if (!cancelled) {
          setError(formatApiErrorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingChat(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeChatId]);

  // Poll automatically if active course is processing
  useEffect(() => {
    if (!activeCourse || activeCourse.status !== "processing") {
      return;
    }
    const timer = window.setInterval(() => {
      void refreshCourses();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [activeCourse, refreshCourses]);

  if (!activeCourse) {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <BookOpen className="mx-auto mb-3 h-10 w-10 text-accent" aria-hidden="true" />
        <h2 className="text-lg font-bold text-text">{t("noCourseSelected")}</h2>
        <p className="mt-2 text-sm text-muted">
          Upload a course PDF to detect chapters, chat with citations, generate quizzes, and plan exam revision.
        </p>
        <Button className="mt-5" onClick={() => setActiveView("upload")}>
          <Upload className="h-4 w-4" aria-hidden="true" />
          <span>{t("uploadCourse")}</span>
        </Button>
      </Card>
    );
  }

  if (activeCourse.status === "processing") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center" role="status">
        <Loader2 className="mx-auto mb-3 h-8 w-8 animate-spin text-accent" aria-hidden="true" />
        <h2 className="text-lg font-bold text-text">{activeCourse.title}</h2>
        <p className="mt-2 text-sm text-muted">{t("processing")}</p>
      </Card>
    );
  }

  if (activeCourse.status === "failed") {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center" role="alert">
        <AlertCircle className="mx-auto mb-3 h-8 w-8 text-red-600" aria-hidden="true" />
        <h2 className="text-lg font-bold text-text">{activeCourse.title}</h2>
        <p className="mt-2 text-sm text-red-700 dark:text-red-300">
          {activeCourse.errorMessage || "This course PDF could not be processed."}
        </p>
        <Button className="mt-5" onClick={() => setActiveView("upload")}>
          {t("uploadCourse")}
        </Button>
      </Card>
    );
  }

  const toggleChapter = (chapterId: string) => {
    setSelectedChapters((prev) =>
      prev.includes(chapterId)
        ? prev.filter((id) => id !== chapterId)
        : [...prev, chapterId]
    );
  };

  const sendPrompt = async (mode: AgentMode, messageText: string) => {
    const trimmed = messageText.trim();
    if (!trimmed || sending) return;

    setError(null);
    setSending(true);
    const userTurnId = `local-u-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: userTurnId, role: "user", text: trimmed },
    ]);
    setInputText("");

    try {
      const response = await apiClient.chat(activeCourse.id, {
        mode,
        message: trimmed,
        chapter_ids: selectedChapters.length > 0 ? selectedChapters : null,
        chat_id: activeChatId,
      });

      if (!activeChatId) {
        setActiveChatId(response.chat_id);
      }
      bumpHistoryRefresh();

      setMessages((prev) => [
        ...prev,
        {
          id: `local-a-${Date.now()}`,
          role: "assistant",
          text: response.text,
          citations: response.citations,
          steps: response.steps,
          status: response.status,
          checked: response.checked,
        },
      ]);
    } catch (err) {
      setError(formatApiErrorMessage(err));
    } finally {
      setSending(false);
    }
  };

  const handleSaveAnswer = async (turn: LocalChatTurn) => {
    try {
      await apiClient.saveAnswer(activeCourse.id, {
        title: `${activeCourse.title} — Saved Answer`,
        text: turn.text,
        citations: turn.citations || [],
      });
      setSavedTurnIds((prev) => ({ ...prev, [turn.id]: true }));
      bumpHistoryRefresh();
    } catch (err) {
      setError(formatApiErrorMessage(err));
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <div className={cn("space-y-5", sidePanel ? "lg:col-span-8" : "lg:col-span-12")}>
        {/* Welcome card with clickable chapter chips + 6 ready-made prompt cards */}
        <Card className="p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-accent" aria-hidden="true" />
            <div>
              <h2 className="text-base font-bold text-text">
                {activeCourse.title} ({activeCourse.pageCount} pages)
              </h2>
              <p className="mt-1 text-xs text-muted">
                Click any chapter chip below to focus your next question, or choose a ready-made study card.
              </p>
            </div>
          </div>

          {/* Chapter chips */}
          <div
            role="group"
            aria-label="Filter by chapter"
            className="mt-4 flex flex-wrap gap-2"
          >
            {activeCourse.chapters.map((chapter) => {
              const selected = selectedChapters.includes(chapter.id);
              return (
                <button
                  key={chapter.id}
                  type="button"
                  onClick={() => toggleChapter(chapter.id)}
                  aria-pressed={selected}
                  className={cn(
                    "min-h-[44px] rounded-full border px-4 py-1.5 text-xs font-medium transition-colors",
                    selected
                      ? "border-accent bg-accent text-on-accent"
                      : "border-line bg-chip text-text hover:border-accent/60"
                  )}
                >
                  {chapter.title} (pp. {chapter.start_page}-{chapter.end_page})
                </button>
              );
            })}
          </div>

          {/* Six ready-made prompt cards */}
          <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {PROMPT_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={sending}
                onClick={() => void sendPrompt(preset.mode, preset.message)}
                className="flex min-h-[76px] flex-col items-start justify-between rounded-2xl border border-line bg-panel2 p-4 text-start transition-colors hover:border-accent/60 hover:bg-chip disabled:opacity-50"
              >
                <div className="flex items-center gap-2 text-sm font-semibold text-text">
                  {preset.mode === "assignment_guide" ? (
                    <HelpCircle className="h-4 w-4 text-accent" aria-hidden="true" />
                  ) : (
                    <FileText className="h-4 w-4 text-accent" aria-hidden="true" />
                  )}
                  <span>{preset.title}</span>
                </div>
                <span className="mt-1 text-xs text-muted">{preset.subtitle}</span>
              </button>
            ))}
          </div>
        </Card>

        {loadingChat && (
          <Card className="p-5 text-sm text-muted" role="status">
            <div className="flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
              <span>Loading conversation...</span>
            </div>
          </Card>
        )}

        {/* Messages */}
        <div className="space-y-4" aria-live="polite">
          {messages.map((turn) =>
            turn.role === "user" ? (
              <div key={turn.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-card bg-accent px-5 py-3 text-sm text-on-accent">
                  {turn.text}
                </div>
              </div>
            ) : (
              <AnswerCard
                key={turn.id}
                text={turn.text}
                citations={turn.citations}
                steps={turn.steps}
                status={turn.status}
                checked={turn.checked}
                saved={Boolean(savedTurnIds[turn.id])}
                onSave={() => handleSaveAnswer(turn)}
              />
            )
          )}

          {sending && (
            <Card className="p-5 text-sm text-muted" role="status">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
                <span>Searching notes and verifying citations...</span>
              </div>
            </Card>
          )}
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

        {/* Question input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendPrompt("chat", inputText);
          }}
          className="sticky bottom-3 flex items-center gap-2 rounded-card border border-line bg-panel p-2 shadow-md"
        >
          {selectedChapters.length > 0 && (
            <Badge variant="chip" className="hidden sm:inline-flex">
              {selectedChapters.length} ch
            </Badge>
          )}
          <Input
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder={t("askPlaceholder")}
            aria-label={t("askPlaceholder")}
            maxLength={4000}
            className="border-0 bg-transparent"
          />
          <Button type="submit" disabled={sending || !inputText.trim()}>
            <Send className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">{t("send")}</span>
          </Button>
        </form>
      </div>

      {sidePanel && <aside className="lg:col-span-4">{sidePanel}</aside>}
    </div>
  );
}
