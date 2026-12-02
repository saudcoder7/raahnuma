"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Bookmark,
  FileText,
  Loader2,
  MessageSquare,
  Search,
  X,
} from "lucide-react";
import { formatApiErrorMessage, useAppState } from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import type { SearchHit } from "@/lib/api/types";
import { Badge, Card, Input } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

type FilterType = "all" | "chat" | "chapter" | "saved";

export function SearchPalette() {
  const {
    searchOpen,
    setSearchOpen,
    setActiveCourseId,
    setActiveChatId,
    setPreselectedChapterId,
    setPreselectedSavedId,
    setActiveView,
    t,
  } = useAppState();

  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [filterType, setFilterType] = useState<FilterType>("all");
  const [results, setResults] = useState<SearchHit[]>([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (searchOpen) {
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    } else {
      setQuery("");
      setResults([]);
      setError(null);
    }
  }, [searchOpen]);

  useEffect(() => {
    if (!searchOpen) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      setError(null);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.search({
          q: trimmed,
          type: filterType === "all" ? undefined : filterType,
        });
        if (!cancelled) {
          setResults(res.results);
          setActiveIndex(0);
        }
      } catch (err) {
        if (!cancelled) {
          setError(formatApiErrorMessage(err));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }, 200);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, filterType, searchOpen]);

  if (!searchOpen) {
    return null;
  }

  const navigateToHit = (hit: SearchHit) => {
    setActiveCourseId(hit.course_id);
    const queryStr = hit.target.split("?")[1] || "";
    const params = new URLSearchParams(queryStr);

    if (hit.type === "chat") {
      setActiveChatId(params.get("chatId"));
      setActiveView("chat");
    } else if (hit.type === "chapter") {
      setPreselectedChapterId(params.get("chapter"));
      setActiveChatId(null);
      setActiveView("chat");
    } else if (hit.type === "saved") {
      setPreselectedSavedId(params.get("savedId"));
      setActiveView("chat");
    }
    setSearchOpen(false);
  };

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setSearchOpen(false);
      return;
    }
    if (event.key === "ArrowDown" && results.length > 0) {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % results.length);
      return;
    }
    if (event.key === "ArrowUp" && results.length > 0) {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + results.length) % results.length);
      return;
    }
    if (event.key === "Enter" && results[activeIndex]) {
      event.preventDefault();
      navigateToHit(results[activeIndex]);
    }
  };

  const typeIcon = (type: SearchHit["type"]) => {
    if (type === "chat") return <MessageSquare className="h-4 w-4 text-accent" aria-hidden="true" />;
    if (type === "saved") return <Bookmark className="h-4 w-4 text-accent" aria-hidden="true" />;
    return <FileText className="h-4 w-4 text-accent" aria-hidden="true" />;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 px-4 pt-16 sm:pt-24"
      role="dialog"
      aria-modal="true"
      aria-label="Global workspace search"
      onClick={() => setSearchOpen(false)}
      onKeyDown={handleKeyDown}
    >
      <Card
        className="w-full max-w-xl overflow-hidden p-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-line pb-3">
          <Search className="h-5 w-5 shrink-0 text-muted" aria-hidden="true" />
          <Input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("searchPlaceholder")}
            aria-label={t("searchPlaceholder")}
            className="border-0 bg-transparent px-1"
          />
          <button
            type="button"
            onClick={() => setSearchOpen(false)}
            aria-label="Close search"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-muted hover:bg-chip"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {/* Type filter pills */}
        <div
          role="group"
          aria-label="Filter search results by type"
          className="mt-3 flex flex-wrap gap-2"
        >
          {(["all", "chat", "chapter", "saved"] as FilterType[]).map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={filterType === item}
              onClick={() => setFilterType(item)}
              className={cn(
                "min-h-[44px] rounded-full border px-3.5 text-xs font-medium capitalize",
                filterType === item
                  ? "border-accent bg-accent text-on-accent"
                  : "border-line bg-panel2 text-text hover:bg-chip"
              )}
            >
              {item}
            </button>
          ))}
        </div>

        <div className="mt-3 max-h-80 overflow-y-auto">
          {loading && (
            <div className="flex items-center gap-2 p-3 text-sm text-muted" role="status">
              <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
              <span>Searching...</span>
            </div>
          )}

          {error && (
            <p role="alert" className="p-3 text-sm text-red-600 dark:text-red-300">
              {error}
            </p>
          )}

          {!loading && !error && query.trim() && results.length === 0 && (
            <p className="p-3 text-sm text-muted">{t("noSearchResults")}</p>
          )}

          <ul role="listbox" aria-label="Search results" className="space-y-1.5">
            {results.map((hit, idx) => (
              <li key={`${hit.type}-${hit.target}-${idx}`}>
                <button
                  type="button"
                  role="option"
                  aria-selected={idx === activeIndex}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => navigateToHit(hit)}
                  className={cn(
                    "flex min-h-[44px] w-full items-start gap-3 rounded-2xl p-3 text-start transition-colors",
                    idx === activeIndex ? "bg-chip" : "hover:bg-panel2"
                  )}
                >
                  <div className="mt-0.5 shrink-0">{typeIcon(hit.type)}</div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-semibold text-text">
                        {hit.title}
                      </span>
                      <Badge variant="chip" className="shrink-0 capitalize">
                        {hit.type}
                      </Badge>
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-xs text-muted">
                      {hit.snippet}
                    </p>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </Card>
    </div>
  );
}
