import { getFreshIdToken } from "@/lib/firebase";
import type {
  ApiErrorPayload,
  ChatDetailResponse,
  ChatRequest,
  ChatResponse,
  ChatSummary,
  ChatUpdateRequest,
  CourseSummaryResponse,
  CreateQuizRequest,
  CreateQuizResponse,
  PlanRequest,
  PlanResponse,
  QuizAnswerRequest,
  QuizAnswerResponse,
  ReadinessResponse,
  SaveAnswerRequest,
  SavedAnswerResponse,
  SearchResponse,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;
  requestId?: string;
  retryAfterSeconds?: number;

  constructor(
    message: string,
    options: {
      status: number;
      code?: string;
      requestId?: string;
      retryAfterSeconds?: number;
    }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code || `http_${options.status}`;
    this.requestId = options.requestId;
    this.retryAfterSeconds = options.retryAfterSeconds;
  }
}

export function getApiBaseUrl(): string {
  const base =
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000";
  return base.replace(/\/+$/, "");
}

type UnauthorizedHandler = () => void | Promise<void>;

let onUnauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorizedHandler = handler;
}

async function parseError(res: Response): Promise<ApiError> {
  const retryHeader = res.headers.get("Retry-After");
  const retryAfterSeconds = retryHeader ? Number.parseInt(retryHeader, 10) : undefined;
  let message = `Request failed (${res.status})`;
  let code = `http_${res.status}`;
  let requestId: string | undefined;

  try {
    const body = (await res.json()) as ApiErrorPayload;
    if (body.error?.message) {
      message = body.error.message;
      code = body.error.code || code;
      requestId = body.error.request_id;
    } else if (body.detail) {
      message = body.detail;
    }
  } catch {
    // Response was not JSON
  }

  return new ApiError(message, {
    status: res.status,
    code,
    requestId,
    retryAfterSeconds: Number.isFinite(retryAfterSeconds) ? retryAfterSeconds : undefined,
  });
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  retriedAuth = false
): Promise<T> {
  const token = await getFreshIdToken(false);
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...init,
      headers,
    });
  } catch {
    throw new ApiError("Network error. Check your internet connection and API server.", {
      status: 0,
      code: "network_error",
    });
  }

  if (response.status === 401 && !retriedAuth) {
    const refreshedToken = await getFreshIdToken(true);
    if (refreshedToken) {
      return request<T>(path, init, true);
    }
    if (onUnauthorizedHandler) {
      await onUnauthorizedHandler();
    }
    throw new ApiError("Session expired. Please sign in again.", {
      status: 401,
      code: "unauthorized",
    });
  }

  if (response.status === 401 && retriedAuth) {
    if (onUnauthorizedHandler) {
      await onUnauthorizedHandler();
    }
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  uploadCourse(file: File, title?: string): Promise<CourseSummaryResponse> {
    const formData = new FormData();
    formData.append("file", file);
    if (title?.trim()) {
      formData.append("title", title.trim());
    }
    return request<CourseSummaryResponse>("/courses", {
      method: "POST",
      body: formData,
    });
  },

  listCourses(): Promise<CourseSummaryResponse[]> {
    return request<CourseSummaryResponse[]>("/courses");
  },

  getCourse(courseId: string): Promise<CourseSummaryResponse> {
    return request<CourseSummaryResponse>(`/courses/${encodeURIComponent(courseId)}`);
  },

  deleteCourse(courseId: string): Promise<{ deleted: boolean; id: string }> {
    return request<{ deleted: boolean; id: string }>(
      `/courses/${encodeURIComponent(courseId)}`,
      { method: "DELETE" }
    );
  },

  chat(courseId: string, body: ChatRequest): Promise<ChatResponse> {
    return request<ChatResponse>(`/courses/${encodeURIComponent(courseId)}/chat`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  listChats(courseId: string): Promise<ChatSummary[]> {
    return request<ChatSummary[]>(`/courses/${encodeURIComponent(courseId)}/chats`);
  },

  getChat(chatId: string): Promise<ChatDetailResponse> {
    return request<ChatDetailResponse>(`/chats/${encodeURIComponent(chatId)}`);
  },

  updateChat(chatId: string, body: ChatUpdateRequest): Promise<ChatSummary> {
    return request<ChatSummary>(`/chats/${encodeURIComponent(chatId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  },

  deleteChat(chatId: string): Promise<{ deleted: boolean; id: string }> {
    return request<{ deleted: boolean; id: string }>(
      `/chats/${encodeURIComponent(chatId)}`,
      { method: "DELETE" }
    );
  },

  createQuiz(courseId: string, body: CreateQuizRequest): Promise<CreateQuizResponse> {
    return request<CreateQuizResponse>(`/courses/${encodeURIComponent(courseId)}/quiz`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  answerQuiz(quizId: string, body: QuizAnswerRequest): Promise<QuizAnswerResponse> {
    return request<QuizAnswerResponse>(`/quiz/${encodeURIComponent(quizId)}/answer`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  getReadiness(courseId: string): Promise<ReadinessResponse> {
    return request<ReadinessResponse>(`/courses/${encodeURIComponent(courseId)}/readiness`);
  },

  generatePlan(courseId: string, body: PlanRequest): Promise<PlanResponse> {
    return request<PlanResponse>(`/courses/${encodeURIComponent(courseId)}/plan`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  getPlan(courseId: string): Promise<PlanResponse> {
    return request<PlanResponse>(`/courses/${encodeURIComponent(courseId)}/plan`);
  },

  saveAnswer(courseId: string, body: SaveAnswerRequest): Promise<SavedAnswerResponse> {
    return request<SavedAnswerResponse>(`/courses/${encodeURIComponent(courseId)}/saved`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  listSavedAnswers(courseId: string): Promise<SavedAnswerResponse[]> {
    return request<SavedAnswerResponse[]>(`/courses/${encodeURIComponent(courseId)}/saved`);
  },

  search(params: {
    q: string;
    course_id?: string;
    type?: "chat" | "chapter" | "saved";
  }): Promise<SearchResponse> {
    const query = new URLSearchParams();
    query.set("q", params.q);
    if (params.course_id) {
      query.set("course_id", params.course_id);
    }
    if (params.type) {
      query.set("type", params.type);
    }
    return request<SearchResponse>(`/search?${query.toString()}`);
  },
};
