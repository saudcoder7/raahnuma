"use client";

import { Loader2 } from "lucide-react";
import { AssignmentView } from "@/components/assignment/AssignmentView";
import { SignInScreen } from "@/components/auth/SignInScreen";
import { ChatView } from "@/components/chat/ChatView";
import { CourseHistoryPanel } from "@/components/chat/CourseHistoryPanel";
import { AppShell } from "@/components/layout/AppShell";
import { FinalPrepView } from "@/components/plan/FinalPrepView";
import { useAppState } from "@/components/providers/AppContext";
import { QuizView } from "@/components/quiz/QuizView";
import { SubjectsView } from "@/components/subjects/SubjectsView";
import { SummariseView } from "@/components/summarise/SummariseView";
import { UploadView } from "@/components/upload/UploadView";

export default function HomePage() {
  const { user, authLoading, activeView } = useAppState();

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-bg text-text">
        <Loader2 className="h-8 w-8 animate-spin text-accent" aria-label="Loading session" />
      </div>
    );
  }

  if (!user) {
    return <SignInScreen />;
  }

  const renderView = () => {
    switch (activeView) {
      case "upload":
        return <UploadView />;
      case "subjects":
        return <SubjectsView />;
      case "quiz":
        return <QuizView />;
      case "summarise":
        return <SummariseView />;
      case "assignment":
        return <AssignmentView />;
      case "final_prep":
        return <FinalPrepView />;
      case "chat":
      default:
        return <ChatView sidePanel={<CourseHistoryPanel />} />;
    }
  };

  return <AppShell>{renderView()}</AppShell>;
}
