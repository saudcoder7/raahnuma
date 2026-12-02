/**
 * TypeScript types derived directly from the Raahnuma FastAPI OpenAPI schema.
 */

export type AgentMode =
  | "chat"
  | "quiz"
  | "summarise_chapter"
  | "assignment_guide"
  | "final_prep";

export type AgentStatus = "ok" | "limited" | "unverified";

export type StepType = "plan" | "tool" | "check" | "repair" | "limit" | "answer";

export interface Citation {
  chunk_id: string;
  file_name: string;
  pages: number[];
}

export interface AgentStep {
  step_type: StepType;
  tool_name?: string | null;
  description: string;
  duration_ms: number;
}

export interface AgentAnswer {
  text: string;
  citations: Citation[];
  steps: AgentStep[];
  status: AgentStatus;
  checked: boolean;
}

export interface ChapterInfo {
  id: string;
  title: string;
  start_page: number;
  end_page: number;
  method: string;
}

export interface CourseSummaryResponse {
  id: string;
  title: string;
  fileName: string;
  status: "processing" | "ready" | "failed";
  errorMessage?: string | null;
  chapters: ChapterInfo[];
  pageCount: number;
  chunkCount: number;
  warnings: string[];
  createdAt: string;
  expiresAt?: string | null;
}

export interface ChatRequest {
  mode: AgentMode;
  message: string;
  chapter_ids?: string[] | null;
  chat_id?: string | null;
  exam_date?: string | null;
}

export interface ChatResponse {
  chat_id: string;
  text: string;
  citations: Citation[];
  steps: AgentStep[];
  status: AgentStatus;
  checked: boolean;
}

export interface ChatSummary {
  id: string;
  courseId: string;
  title: string;
  pinned: boolean;
  mode: string;
  createdAt: string;
  updatedAt: string;
}

export interface ChatMessageRecord {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
  agentSteps?: AgentStep[];
  status?: AgentStatus;
  createdAt: string;
}

export interface ChatDetailResponse extends ChatSummary {
  messages: ChatMessageRecord[];
}

export interface ChatUpdateRequest {
  title?: string | null;
  pinned?: boolean | null;
}

export interface CreateQuizRequest {
  chapter_ids: string[];
  n?: number;
  question_types?: Array<"mcq" | "short_answer">;
}

export interface PublicQuizQuestion {
  question_id: string;
  chapter_id: string;
  question_type: "mcq" | "short_answer";
  question: string;
  options: string[];
  pages: number[];
}

export interface CreateQuizResponse {
  quiz_id: string;
  course_id: string;
  questions: PublicQuizQuestion[];
}

export interface QuizAnswerRequest {
  question_id: string;
  answer: string;
}

export interface QuizAnswerResponse {
  quiz_id: string;
  question_id: string;
  chapter_id: string;
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  file_name: string;
  pages: number[];
}

export interface ChapterWeakSpot {
  chapter_id: string;
  chapter_title: string;
  start_page: number;
  end_page: number;
  attempts: number;
  correct: number;
  accuracy: number;
  is_weak: boolean;
}

export interface ReadinessResponse {
  course_id: string;
  chapters: ChapterWeakSpot[];
  study_next: ChapterWeakSpot | null;
}

export interface StudyPlanDay {
  day: number;
  date: string;
  topics: string[];
  hours: number;
  priority: "high" | "medium" | "low";
  tasks: string[];
}

export interface StudyPlan {
  exam_date: string;
  days: StudyPlanDay[];
  must_remember: string[];
  last_15_minutes: string[];
  created_at: string;
}

export interface PlanRequest {
  exam_date: string;
}

export interface PlanResponse {
  course_id: string;
  plan: StudyPlan | null;
  answer: AgentAnswer | null;
}

export interface SaveAnswerRequest {
  title: string;
  text: string;
  citations: Citation[];
}

export interface SavedAnswerResponse {
  id: string;
  courseId: string;
  title: string;
  text: string;
  citations: Citation[];
  createdAt: string;
}

export interface SearchHit {
  type: "chat" | "chapter" | "saved";
  title: string;
  snippet: string;
  target: string;
  course_id: string;
  score: number;
}

export interface SearchResponse {
  query: string;
  results: SearchHit[];
}

export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
  };
  detail?: string;
}
