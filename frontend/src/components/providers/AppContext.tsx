"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { User } from "firebase/auth";
import { ThemeProvider as NextThemesProvider } from "next-themes";
import { apiClient, ApiError, setUnauthorizedHandler } from "@/lib/api/client";
import type { CourseSummaryResponse } from "@/lib/api/types";
import {
  isFirebaseConfigured,
  signInWithGoogle,
  signOutUser,
  subscribeToAuthState,
} from "@/lib/firebase";
import { Locale, translate, TranslationKey } from "@/lib/i18n";

export type AppView =
  | "chat"
  | "upload"
  | "subjects"
  | "quiz"
  | "summarise"
  | "assignment"
  | "final_prep";

interface AppContextValue {
  user: User | null;
  authLoading: boolean;
  authError: string | null;
  firebaseReady: boolean;
  signIn: () => Promise<void>;
  signOut: () => Promise<void>;

  courses: CourseSummaryResponse[];
  coursesLoading: boolean;
  refreshCourses: () => Promise<void>;
  activeCourseId: string | null;
  setActiveCourseId: (id: string | null) => void;
  activeCourse: CourseSummaryResponse | null;

  activeView: AppView;
  setActiveView: (view: AppView) => void;
  activeChatId: string | null;
  setActiveChatId: (id: string | null) => void;
  preselectedChapterId: string | null;
  setPreselectedChapterId: (id: string | null) => void;
  preselectedSavedId: string | null;
  setPreselectedSavedId: (id: string | null) => void;

  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: TranslationKey) => string;
  textSize: "normal" | "large";
  toggleTextSize: () => void;

  searchOpen: boolean;
  setSearchOpen: (open: boolean) => void;
  historyRefreshKey: number;
  bumpHistoryRefresh: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function formatApiErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      const wait = err.retryAfterSeconds ?? 30;
      return `Too many requests. Please wait ${wait}s before trying again.`;
    }
    if (err.status === 404) {
      return "Course or item not found.";
    }
    if (err.status === 409) {
      return "This course is still processing or failed. Check its status first.";
    }
    return err.message;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "An unexpected error occurred.";
}

function AppStateProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [courses, setCourses] = useState<CourseSummaryResponse[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [activeCourseId, setActiveCourseId] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<AppView>("chat");
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  const [preselectedChapterId, setPreselectedChapterId] = useState<string | null>(null);
  const [preselectedSavedId, setPreselectedSavedId] = useState<string | null>(null);
  const [locale, setLocale] = useState<Locale>("en");
  const [textSize, setTextSize] = useState<"normal" | "large">("normal");
  const [searchOpen, setSearchOpen] = useState(false);
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);

  const bumpHistoryRefresh = useCallback(() => {
    setHistoryRefreshKey((prev) => prev + 1);
  }, []);

  const firebaseReady = isFirebaseConfigured();

  const clearInMemoryState = useCallback(() => {
    setCourses([]);
    setActiveCourseId(null);
    setActiveChatId(null);
    setPreselectedChapterId(null);
    setPreselectedSavedId(null);
    setActiveView("chat");
    setSearchOpen(false);
  }, []);

  const handleSignOut = useCallback(async () => {
    await signOutUser();
    clearInMemoryState();
    setUser(null);
  }, [clearInMemoryState]);

  useEffect(() => {
    setUnauthorizedHandler(async () => {
      await signOutUser();
      clearInMemoryState();
      setUser(null);
      setAuthError("Your session expired. Please sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, [clearInMemoryState]);

  useEffect(() => {
    const unsubscribe = subscribeToAuthState((nextUser) => {
      setUser(nextUser);
      setAuthLoading(false);
      if (!nextUser) {
        clearInMemoryState();
      }
    });
    return unsubscribe;
  }, [clearInMemoryState]);

  const refreshCourses = useCallback(async () => {
    if (!user) return;
    setCoursesLoading(true);
    try {
      const list = await apiClient.listCourses();
      setCourses(list);
      setActiveCourseId((current) => {
        if (current && list.some((c) => c.id === current)) {
          return current;
        }
        return list.length > 0 ? list[0].id : null;
      });
    } catch {
      // Errors handled individually on screens
    } finally {
      setCoursesLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (user) {
      void refreshCourses();
    }
  }, [user, refreshCourses]);

  // Apply RTL direction and language on <html>
  useEffect(() => {
    document.documentElement.dir = locale === "ur" ? "rtl" : "ltr";
    document.documentElement.lang = locale === "ur" ? "ur" : "en";
  }, [locale]);

  // Apply accessible text size preference
  useEffect(() => {
    document.documentElement.dataset.textSize = textSize;
  }, [textSize]);

  // Global Ctrl/Cmd+K shortcut
  useEffect(() => {
    if (!user) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [user]);

  const signIn = useCallback(async () => {
    setAuthError(null);
    try {
      await signInWithGoogle();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Google sign-in failed.");
    }
  }, []);

  const toggleTextSize = useCallback(() => {
    setTextSize((prev) => (prev === "normal" ? "large" : "normal"));
  }, []);

  const t = useCallback(
    (key: TranslationKey) => translate(locale, key),
    [locale]
  );

  const activeCourse = useMemo(
    () => courses.find((c) => c.id === activeCourseId) ?? null,
    [courses, activeCourseId]
  );

  const value: AppContextValue = {
    user,
    authLoading,
    authError,
    firebaseReady,
    signIn,
    signOut: handleSignOut,
    courses,
    coursesLoading,
    refreshCourses,
    activeCourseId,
    setActiveCourseId,
    activeCourse,
    activeView,
    setActiveView,
    activeChatId,
    setActiveChatId,
    preselectedChapterId,
    setPreselectedChapterId,
    preselectedSavedId,
    setPreselectedSavedId,
    locale,
    setLocale,
    t,
    textSize,
    toggleTextSize,
    searchOpen,
    setSearchOpen,
    historyRefreshKey,
    bumpHistoryRefresh,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider attribute="class" defaultTheme="light" enableSystem={false}>
      <AppStateProvider>{children}</AppStateProvider>
    </NextThemesProvider>
  );
}

export function useAppState(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useAppState must be used inside Providers.");
  }
  return ctx;
}
