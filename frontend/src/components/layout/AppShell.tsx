"use client";

import React, { useState } from "react";
import { useTheme } from "next-themes";
import {
  BookOpen,
  CalendarClock,
  CheckSquare,
  FileText,
  HelpCircle,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Plus,
  Search,
  Sun,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import Image from "next/image";
import { RaahnumaLogo } from "@/components/brand/RaahnumaLogo";
import {
  formatApiErrorMessage,
  useAppState,
} from "@/components/providers/AppContext";
import { apiClient } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/primitives";
import { SearchPalette } from "@/components/search/SearchPalette";

export function AppShell({ children }: { children: React.ReactNode }) {
  const {
    user,
    signOut,
    courses,
    activeCourseId,
    setActiveCourseId,
    activeCourse,
    activeView,
    setActiveView,
    setActiveChatId,
    refreshCourses,
    locale,
    setLocale,
    t,
    textSize,
    toggleTextSize,
    setSearchOpen,
  } = useAppState();
  const { resolvedTheme, setTheme } = useTheme();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [deletingCourseId, setDeletingCourseId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const navItems: Array<{
    id: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    isActive: boolean;
    onClick: () => void;
  }> = [
    {
      id: "new-chat",
      label: t("navNewChat"),
      icon: Plus,
      isActive: false,
      onClick: () => {
        setActiveChatId(null);
        setActiveView("chat");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "chat",
      label: t("navChat"),
      icon: MessageSquare,
      isActive: activeView === "chat",
      onClick: () => {
        setActiveView("chat");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "subjects",
      label: t("navSubjects"),
      icon: BookOpen,
      isActive: activeView === "subjects",
      onClick: () => {
        setActiveView("subjects");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "quiz",
      label: t("navQuizMe"),
      icon: CheckSquare,
      isActive: activeView === "quiz",
      onClick: () => {
        setActiveView("quiz");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "summarise",
      label: t("navSummariseChapter"),
      icon: FileText,
      isActive: activeView === "summarise",
      onClick: () => {
        setActiveView("summarise");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "assignment",
      label: t("navAssignmentGuide"),
      icon: HelpCircle,
      isActive: activeView === "assignment",
      onClick: () => {
        setActiveView("assignment");
        setMobileDrawerOpen(false);
      },
    },
    {
      id: "final_prep",
      label: t("navFinalPrep"),
      icon: CalendarClock,
      isActive: activeView === "final_prep",
      onClick: () => {
        setActiveView("final_prep");
        setMobileDrawerOpen(false);
      },
    },
  ];

  const handleSelectCourse = (courseId: string) => {
    setActiveCourseId(courseId);
    setActiveChatId(null);
    if (activeView === "upload") {
      setActiveView("chat");
    }
    setMobileDrawerOpen(false);
  };

  const handleDeleteCourse = async (courseId: string) => {
    setDeleteError(null);
    setDeletingCourseId(courseId);
    try {
      await apiClient.deleteCourse(courseId);
      await refreshCourses();
    } catch (err) {
      setDeleteError(formatApiErrorMessage(err));
    } finally {
      setDeletingCourseId(null);
    }
  };

  const subtitle = activeCourse
    ? t("chaptersSubtitle").replace("{n}", String(activeCourse.chapters.length))
    : t("noCourseSelected");

  const userInitial = (user?.displayName || user?.email || "S").charAt(0).toUpperCase();

  const sidebarContent = (
    <div className="flex h-full flex-col gap-4 overflow-y-auto bg-panel p-4">
      <div className="flex items-center justify-between">
        <RaahnumaLogo />
        <button
          type="button"
          onClick={() => setMobileDrawerOpen(false)}
          aria-label="Close navigation menu"
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-muted hover:bg-chip md:hidden"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex flex-col gap-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={item.onClick}
              aria-current={item.isActive ? "page" : undefined}
              className={cn(
                "flex min-h-[44px] w-full items-center gap-3 rounded-full px-4 py-2 text-start text-sm font-medium transition-colors",
                item.isActive
                  ? "bg-[#1B1830] text-white dark:bg-accent dark:text-on-accent"
                  : "text-text hover:bg-chip"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-line pt-4">
        <div className="mb-2 flex items-center justify-between px-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-muted">
            {t("coursesHeading")}
          </span>
          <button
            type="button"
            onClick={() => {
              setActiveView("upload");
              setMobileDrawerOpen(false);
            }}
            aria-label={t("uploadCourse")}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full text-accent hover:bg-chip"
          >
            <Upload className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {deleteError && (
          <p role="alert" className="mb-2 px-2 text-xs text-red-600 dark:text-red-300">
            {deleteError}
          </p>
        )}

        <ul className="space-y-1">
          {courses.map((course) => {
            const isSelected = course.id === activeCourseId;
            return (
              <li key={course.id} className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => handleSelectCourse(course.id)}
                  className={cn(
                    "flex min-h-[44px] flex-1 items-center justify-between gap-2 rounded-2xl px-3 py-2 text-start text-xs font-medium transition-colors",
                    isSelected
                      ? "bg-chip text-text ring-1 ring-accent/40"
                      : "text-muted hover:bg-panel2 hover:text-text"
                  )}
                >
                  <span className="truncate">{course.title}</span>
                  <span className="shrink-0 rounded-full bg-panel2 px-2 py-0.5 text-[10px] uppercase text-muted">
                    {course.status}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => handleDeleteCourse(course.id)}
                  disabled={deletingCourseId === course.id}
                  aria-label={`${t("deleteCourse")}: ${course.title}`}
                  className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-full text-muted hover:bg-red-500/10 hover:text-red-600 dark:hover:text-red-300"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>

        <Button
          variant="secondary"
          className="mt-3 w-full"
          onClick={() => {
            setActiveView("upload");
            setMobileDrawerOpen(false);
          }}
        >
          <Upload className="h-4 w-4" aria-hidden="true" />
          <span>{t("uploadCourse")}</span>
        </Button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-bg text-text">
      {/* Desktop sidebar (264px) */}
      {sidebarOpen && (
        <aside className="hidden w-[264px] shrink-0 border-e border-line bg-panel md:block">
          <div className="sticky top-0 h-screen">{sidebarContent}</div>
        </aside>
      )}

      {/* Mobile drawer */}
      {mobileDrawerOpen && (
        <div
          className="fixed inset-0 z-40 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Course navigation drawer"
        >
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <aside className="relative z-50 h-full w-[264px] border-e border-line bg-panel shadow-xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-panel/90 px-4 py-3 backdrop-blur">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => {
                if (window.innerWidth < 768) {
                  setMobileDrawerOpen((prev) => !prev);
                } else {
                  setSidebarOpen((prev) => !prev);
                }
              }}
              aria-label="Toggle navigation sidebar"
              aria-expanded={sidebarOpen}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full border border-line bg-panel2 text-text hover:bg-chip"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>

            <div className="min-w-0">
              <h1 className="truncate text-base font-bold text-text">
                {activeCourse ? activeCourse.title : t("brandName")}
              </h1>
              <p className="truncate text-xs text-muted">{subtitle}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Search modal button */}
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label={t("searchShortcut")}
              className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-line bg-panel2 px-3.5 text-xs font-medium text-muted hover:bg-chip hover:text-text"
            >
              <Search className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{t("searchShortcut")}</span>
            </button>

            {/* Light / Dark segmented toggle */}
            <div
              role="group"
              aria-label="Color theme"
              className="inline-flex rounded-full border border-line bg-panel2 p-1"
            >
              <button
                type="button"
                onClick={() => setTheme("light")}
                aria-pressed={resolvedTheme === "light"}
                aria-label={t("lightMode")}
                className={cn(
                  "inline-flex min-h-[36px] min-w-[44px] items-center justify-center gap-1 rounded-full px-3 text-xs font-medium",
                  resolvedTheme === "light"
                    ? "bg-panel text-text shadow-sm"
                    : "text-muted hover:text-text"
                )}
              >
                <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden lg:inline">{t("lightMode")}</span>
              </button>
              <button
                type="button"
                onClick={() => setTheme("dark")}
                aria-pressed={resolvedTheme === "dark"}
                aria-label={t("darkMode")}
                className={cn(
                  "inline-flex min-h-[36px] min-w-[44px] items-center justify-center gap-1 rounded-full px-3 text-xs font-medium",
                  resolvedTheme === "dark"
                    ? "bg-panel text-text shadow-sm"
                    : "text-muted hover:text-text"
                )}
              >
                <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden lg:inline">{t("darkMode")}</span>
              </button>
            </div>

            {/* EN / Urdu toggle */}
            <div
              role="group"
              aria-label="Interface language"
              className="inline-flex rounded-full border border-line bg-panel2 p-1"
            >
              <button
                type="button"
                onClick={() => setLocale("en")}
                aria-pressed={locale === "en"}
                className={cn(
                  "min-h-[36px] min-w-[44px] rounded-full px-3 text-xs font-medium",
                  locale === "en"
                    ? "bg-accent text-on-accent"
                    : "text-muted hover:text-text"
                )}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLocale("ur")}
                aria-pressed={locale === "ur"}
                className={cn(
                  "min-h-[36px] min-w-[44px] rounded-full px-3 font-urdu text-xs font-medium",
                  locale === "ur"
                    ? "bg-accent text-on-accent"
                    : "text-muted hover:text-text"
                )}
              >
                اردو
              </button>
            </div>

            {/* Text-size toggle */}
            <button
              type="button"
              onClick={toggleTextSize}
              aria-pressed={textSize === "large"}
              aria-label="Toggle large text size"
              className={cn(
                "inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full border border-line px-3 text-xs font-bold",
                textSize === "large"
                  ? "bg-accent text-on-accent"
                  : "bg-panel2 text-text hover:bg-chip"
              )}
            >
              {textSize === "large" ? t("textSizeLarge") : t("textSizeNormal")}
            </button>

            {/* User avatar menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setUserMenuOpen((prev) => !prev)}
                aria-label="User account menu"
                aria-expanded={userMenuOpen}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center overflow-hidden rounded-full border border-line bg-accent text-sm font-bold text-on-accent"
              >
                {user?.photoURL ? (
                  <Image
                    src={user.photoURL}
                    alt={user.displayName || "Student avatar"}
                    width={44}
                    height={44}
                    unoptimized
                    referrerPolicy="no-referrer"
                    className="h-full w-full object-cover"
                  />
                ) : (
                  userInitial
                )}
              </button>

              {userMenuOpen && (
                <div className="absolute end-0 top-12 z-30 w-56 rounded-2xl border border-line bg-panel p-3 shadow-lg">
                  <div className="mb-2 border-b border-line pb-2">
                    <p className="truncate text-sm font-semibold text-text">
                      {user?.displayName || "Student"}
                    </p>
                    <p className="truncate text-xs text-muted">{user?.email}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      void signOut();
                    }}
                    className="flex min-h-[44px] w-full items-center gap-2 rounded-xl px-3 text-start text-sm font-medium text-red-600 hover:bg-red-500/10 dark:text-red-300"
                  >
                    <LogOut className="h-4 w-4" aria-hidden="true" />
                    <span>{t("signOut")}</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 p-4 sm:p-6">
          {children}
        </main>
      </div>
      <SearchPalette />
    </div>
  );
}
