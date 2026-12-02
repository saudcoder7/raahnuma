"use client";

import React, { useEffect, useState } from "react";
import {
  Bookmark,
  Check,
  Loader2,
  MessageSquare,
  Pencil,
  Pin,
  Trash2,
  X,
} from "lucide-react";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { ChatSummary, SavedAnswerResponse } from "@/lib/api/types";
import { Badge, Card, Input } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export function CourseHistoryPanel() {
  const {
    activeCourse,
    activeChatId,
    setActiveChatId,
    preselectedSavedId,
    setPreselectedSavedId,
    historyRefreshKey,
    t,
  } = useAppState();

  const [tab, setTab] = useState<"chats" | "saved">("chats");
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [savedItems, setSavedItems] = useState<SavedAnswerResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingChatId, setEditingChatId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");

  useEffect(() => {
    if (preselectedSavedId) {
      setTab("saved");
    }
  }, [preselectedSavedId]);

  useEffect(() => {
    if (!activeCourse || activeCourse.status !== "ready") {
      setChats([]);
      setSavedItems([]);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.listChats(activeCourse.id),
      apiClient.listSavedAnswers(activeCourse.id),
    ])
      .then(([chatList, savedList]) => {
        if (!cancelled) {
          setChats(chatList);
          setSavedItems(savedList);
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
  }, [activeCourse, historyRefreshKey]);

  if (!activeCourse || activeCourse.status !== "ready") {
    return null;
  }

  const handleTogglePin = async (chat: ChatSummary) => {
    try {
      const updated = await apiClient.updateChat(chat.id, {
        pinned: !chat.pinned,
      });
      setChats((prev) =>
        prev
          .map((item) => (item.id === updated.id ? updated : item))
          .sort((a, b) => Number(b.pinned) - Number(a.pinned))
      );
    } catch (err) {
      setError(formatApiErrorMessage(err));
    }
  };

  const handleRenameSubmit = async (chatId: string) => {
    const clean = renameDraft.trim();
    if (!clean) {
      setEditingChatId(null);
      return;
    }
    try {
      const updated = await apiClient.updateChat(chatId, { title: clean });
      setChats((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      setEditingChatId(null);
    } catch (err) {
      setError(formatApiErrorMessage(err));
    }
  };

  const handleDeleteChat = async (chatId: string) => {
    try {
      await apiClient.deleteChat(chatId);
      setChats((prev) => prev.filter((item) => item.id !== chatId));
      if (activeChatId === chatId) {
        setActiveChatId(null);
      }
    } catch (err) {
      setError(formatApiErrorMessage(err));
    }
  };

  return (
    <Card className="p-4">
      <div
        role="tablist"
        aria-label="Course history and saved answers"
        className="grid grid-cols-2 gap-1 rounded-full border border-line bg-panel2 p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={tab === "chats"}
          onClick={() => setTab("chats")}
          className={cn(
            "min-h-[44px] rounded-full px-3 text-xs font-semibold",
            tab === "chats" ? "bg-panel text-text shadow-sm" : "text-muted"
          )}
        >
          {t("chatHistory")} ({chats.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "saved"}
          onClick={() => {
            setTab("saved");
            setPreselectedSavedId(null);
          }}
          className={cn(
            "min-h-[44px] rounded-full px-3 text-xs font-semibold",
            tab === "saved" ? "bg-panel text-text shadow-sm" : "text-muted"
          )}
        >
          {t("savedAnswers")} ({savedItems.length})
        </button>
      </div>

      {loading && (
        <div className="mt-4 flex items-center gap-2 text-xs text-muted" role="status">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" aria-hidden="true" />
          <span>Loading...</span>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-3 text-xs text-red-600 dark:text-red-300">
          {error}
        </p>
      )}

      {tab === "chats" && !loading && (
        <div className="mt-3 space-y-2">
          {chats.length === 0 ? (
            <p className="p-2 text-xs text-muted">{t("noChatsYet")}</p>
          ) : (
            <ul className="space-y-1.5">
              {chats.map((chat) => {
                const isActive = chat.id === activeChatId;
                const isEditing = editingChatId === chat.id;
                return (
                  <li
                    key={chat.id}
                    className={cn(
                      "rounded-2xl border p-2 transition-colors",
                      isActive
                        ? "border-accent/50 bg-chip"
                        : "border-line bg-panel2"
                    )}
                  >
                    {isEditing ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          void handleRenameSubmit(chat.id);
                        }}
                        className="flex items-center gap-1"
                      >
                        <Input
                          value={renameDraft}
                          onChange={(e) => setRenameDraft(e.target.value)}
                          aria-label="Rename chat"
                          maxLength={120}
                          className="min-h-[44px] px-2.5 text-xs"
                        />
                        <button
                          type="submit"
                          aria-label="Save chat name"
                          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-emerald-600 hover:bg-panel"
                        >
                          <Check className="h-4 w-4" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingChatId(null)}
                          aria-label="Cancel rename"
                          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-muted hover:bg-panel"
                        >
                          <X className="h-4 w-4" aria-hidden="true" />
                        </button>
                      </form>
                    ) : (
                      <div className="flex items-center justify-between gap-1">
                        <button
                          type="button"
                          onClick={() => setActiveChatId(chat.id)}
                          className="flex min-h-[44px] min-w-0 flex-1 items-center gap-2 px-1 text-start text-xs font-medium text-text"
                        >
                          <MessageSquare className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
                          <span className="truncate">{chat.title}</span>
                        </button>

                        <div className="flex shrink-0 items-center">
                          <button
                            type="button"
                            onClick={() => void handleTogglePin(chat)}
                            aria-label={chat.pinned ? `Unpin ${chat.title}` : `Pin ${chat.title}`}
                            aria-pressed={chat.pinned}
                            className={cn(
                              "inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full hover:bg-panel",
                              chat.pinned ? "text-accent" : "text-muted"
                            )}
                          >
                            <Pin className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingChatId(chat.id);
                              setRenameDraft(chat.title);
                            }}
                            aria-label={`Rename ${chat.title}`}
                            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-muted hover:bg-panel hover:text-text"
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteChat(chat.id)}
                            aria-label={`Delete ${chat.title}`}
                            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-muted hover:bg-red-500/10 hover:text-red-600 dark:hover:text-red-300"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {tab === "saved" && !loading && (
        <div className="mt-3 space-y-2">
          {savedItems.length === 0 ? (
            <p className="p-2 text-xs text-muted">{t("noSavedYet")}</p>
          ) : (
            <ul className="space-y-2">
              {savedItems.map((item) => (
                <li
                  key={item.id}
                  className={cn(
                    "rounded-2xl border p-3 text-xs",
                    preselectedSavedId === item.id
                      ? "border-accent bg-chip"
                      : "border-line bg-panel2"
                  )}
                >
                  <div className="flex items-center gap-1.5 font-semibold text-text">
                    <Bookmark className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
                    <span className="truncate">{item.title}</span>
                  </div>
                  <p className="mt-1.5 line-clamp-4 whitespace-pre-wrap text-muted">
                    {item.text}
                  </p>
                  {item.citations.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {item.citations.map((cit) => (
                        <Badge key={cit.chunk_id} variant="chip">
                          p. {cit.pages.join(", ")}
                        </Badge>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
