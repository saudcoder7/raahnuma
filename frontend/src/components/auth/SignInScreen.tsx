"use client";

import { useState } from "react";
import { ShieldCheck, BookOpenCheck, Sparkles, AlertCircle } from "lucide-react";
import { RaahnumaLogo } from "@/components/brand/RaahnumaLogo";
import { useAppState } from "@/components/providers/AppContext";
import { Button, Card } from "@/components/ui/primitives";

export function SignInScreen() {
  const { signIn, authError, firebaseReady, t } = useAppState();
  const [submitting, setSubmitting] = useState(false);

  const handleSignIn = async () => {
    setSubmitting(true);
    try {
      await signIn();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg px-4 py-10">
      <Card className="w-full max-w-md p-8">
        <div className="mb-6 flex flex-col items-start gap-3">
          <RaahnumaLogo />
          <p className="text-sm leading-relaxed text-muted">{t("tagline")}</p>
        </div>

        <div className="mb-6 space-y-3 rounded-2xl border border-line bg-panel2 p-4 text-xs text-muted">
          <div className="flex items-center gap-2.5 text-text">
            <BookOpenCheck className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            <span>Every answer cites exact page numbers from your PDFs.</span>
          </div>
          <div className="flex items-center gap-2.5 text-text">
            <Sparkles className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            <span>Practice quizzes, chapter summaries, and exam plans.</span>
          </div>
          <div className="flex items-center gap-2.5 text-text">
            <ShieldCheck className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            <span>Your files are scoped privately to your Google account.</span>
          </div>
        </div>

        {!firebaseReady && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              Firebase configuration is missing. Add{" "}
              <code>NEXT_PUBLIC_FIREBASE_*</code> keys in{" "}
              <code>frontend/.env.local</code>.
            </span>
          </div>
        )}

        {authError && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-700 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{authError}</span>
          </div>
        )}

        <Button
          onClick={handleSignIn}
          disabled={submitting || !firebaseReady}
          className="w-full"
        >
          {submitting ? t("signingIn") : t("signInWithGoogle")}
        </Button>
      </Card>
    </main>
  );
}
