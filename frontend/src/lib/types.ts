// 백엔드 app/schemas/*.py 를 손으로 옮긴 타입. 백엔드 실행 중이면 `pnpm gen:api` 로 api-types.ts 생성 가능.

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Me {
  id: number;
  email: string;
  nickname: string;
  is_admin: boolean;
}

export interface SettingsRead {
  nickname: string;
  daily_limit_minutes: number;
  anniversary_notifications: boolean;
  font_scale: number;
}
export type SettingsUpdate = Partial<SettingsRead>;

export interface Consent {
  own_records_only: boolean;
  relation_confirmed: boolean;
  no_known_refusal: boolean;
  understands_ai: boolean;
}

export interface SpaceCreate {
  deceased_name: string;
  deceased_nickname?: string | null;
  relation: string;
  how_deceased_called_user?: string | null;
  birth_date?: string | null;
  death_date?: string | null;
  consent: Consent;
}

export type LLMProviderName = "claude" | "openai" | "gemini";

export interface SpaceUpdate {
  deceased_name?: string;
  deceased_nickname?: string | null;
  relation?: string;
  how_deceased_called_user?: string | null;
  birth_date?: string | null;
  death_date?: string | null;
  profile_image_key?: string | null;
  llm_provider_override?: LLMProviderName | null;
  forbidden_topics?: string[];
  face_clustering_opt_in?: boolean;
  photo_caption_opt_in?: boolean;
}

export interface SpaceRead {
  id: number;
  deceased_name: string;
  deceased_nickname: string | null;
  relation: string;
  how_deceased_called_user: string | null;
  birth_date: string | null;
  death_date: string | null;
  profile_image_url: string | null;
  status: "active" | "archived" | "deleting";
  llm_provider_override: string | null;
  forbidden_topics: string[];
  face_clustering_opt_in: boolean;
  photo_caption_opt_in?: boolean;
  my_role: "owner" | "editor" | "viewer";
  created_at: string;
  pending_deletion_requests: number;
}

export interface MemberRead {
  user_id: number;
  nickname: string;
  role: string;
}

export interface DeletionRead {
  id: number;
  status: string;
  scheduled_purge_at: string | null;
  message: string;
}

export interface FarewellRead {
  id: number;
  content: string;
  created_at: string;
  space_status: string;
}

export type UploadKind = "chat" | "photo" | "zip";
export type UploadStatus = "pending" | "processing" | "needs_mapping" | "done" | "failed";

export interface PresignRead {
  upload_id: number;
  upload_url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface UploadRead {
  id: number;
  kind: UploadKind;
  original_filename: string;
  size_bytes: number;
  status: UploadStatus;
  progress: number;
  detected_format: string | null;
  error_message: string | null;
  created_at: string;
}

export interface ParticipantRead {
  id: number;
  upload_id: number;
  raw_name: string;
  message_count: number;
  mapped_role: "deceased" | "user" | "other" | null;
  preview: string[];
}

export interface ParticipantsUpdate {
  upload_id: number;
  mappings: { participant_id: number; mapped_role: "deceased" | "user" | "other" }[];
}

export interface AnalysisRead {
  uploads: UploadRead[];
  message_count: number;
  photo_count: number;
  event_count: number;
  persona_ready: boolean;
  needs_mapping: number[];
}

export interface PersonaExample {
  id: number;
  context_text: string;
  response_text: string;
  situation_tag: string;
}

export interface PersonaProfileFields {
  how_calls_user?: string[];
  self_reference?: string[];
  speech_style?: string;
  personality?: string;
  catchphrases?: string[];
  emoji?: string[];
  laugh_style?: string;
  interests?: string[];
  affection_expression?: string;
  notes?: string;
}

export interface PersonaRead {
  version: number;
  stats: Record<string, unknown>;
  profile: Record<string, unknown>;
  user_edited: Record<string, unknown> | null;
  effective: PersonaProfileFields & Record<string, unknown>;
  analyzed_at: string | null;
  examples: PersonaExample[];
}

export type PersonaUpdate = PersonaProfileFields & { removed_example_ids?: number[] };

export interface PlaceRead {
  id: number;
  label: string;
  address: string | null;
  place_name: string | null;
  region_1depth: string | null;
  region_2depth: string | null;
  country: string | null;
}

export interface PersonRead {
  id: number;
  display_name: string;
  relation: string | null;
}

export interface CompanionRead extends PersonRead {
  source: string;
  confidence: number;
}

export type EventType = "daily" | "outing" | "trip" | "anniversary";

export interface MemoryEventRead {
  id: number;
  title: string;
  summary: string | null;
  start_at: string;
  end_at: string;
  event_type: EventType;
  place: PlaceRead | null;
  center_lat: number | null;
  center_lng: number | null;
  photo_count: number;
  cover_thumb_url: string | null;
  is_user_edited: boolean;
}

export interface PhotoRead {
  id: number;
  thumb_url: string | null;
  url: string;
  taken_at: string | null;
  date_confidence: string;
  lat: number | null;
  lng: number | null;
}

export interface EventMessageRead {
  speaker_role: string;
  sent_at: string;
  content: string;
  content_type: string;
}

export interface MemoryEventDetail extends MemoryEventRead {
  photos: PhotoRead[];
  companions: CompanionRead[];
  messages: EventMessageRead[];
}

/** 홈 "오늘의 기억 카드" — photo: 추억 이벤트, chat: 그분이 남긴 실제 대화 한 줄 */
export interface TodayCardRead {
  kind: "photo" | "chat";
  title: string;
  date: string;
  event_id: number | null;
  thread_id: number | null;
  thumb_url: string | null;
  on_this_day: boolean;
}

export interface ThreadRead {
  id: number;
  started_at: string;
  ended_at: string;
  messages: EventMessageRead[];
}

export interface MemoryEventUpdate {
  title?: string;
  summary?: string | null;
  event_type?: EventType;
  place_name?: string | null;
  companion_person_ids?: number[];
}

export interface MapPin {
  event_id: number;
  lat: number;
  lng: number;
  title: string;
  start_at: string;
  event_type: EventType;
}

export interface PersonsUpdate {
  persons: { id?: number | null; display_name: string; relation?: string | null }[];
}

export type ChatMode = "free" | "recall" | "farewell";

export interface RefPhoto {
  photo_id: number;
  event_id: number;
}

export interface ChatTurnRead {
  id: number;
  role: "user" | "persona" | "system";
  content: string;
  is_ai_generated: boolean;
  ref_event_ids: number[];
  /** 말풍선 아래 인라인 사진 — 답장과 관련 있다고 확인된 사진만 */
  ref_photos?: RefPhoto[];
  safety_flag: string | null;
  feedback: string | null;
  created_at: string;
}

export interface ChatSessionRead {
  id: number;
  space_id: number;
  mode: ChatMode;
  event_id: number | null;
  started_at: string;
  ended_at: string | null;
  ai_notice: string;
  opening_turn?: ChatTurnRead | null;
  /** 대화 내용을 요약한 제목 (만들어지기 전이면 null) */
  title?: string | null;
  /** 사용자·답장 메시지 수 — 0이면 빈 대화 */
  turn_count?: number;
  last_activity_at?: string | null;
}

export interface UsageRead {
  date: string;
  chat_minutes: number;
  turn_count: number;
  daily_limit_minutes: number;
  over_limit: boolean;
  suggest_counseling: boolean;
}

export interface CrisisResource {
  name: string;
  phone: string;
  hours: string;
}

export interface SafetyResources {
  message: string;
  resources: CrisisResource[];
}

export type LLMTaskName = "persona_chat" | "style_analysis" | "memory_summary" | "safety_check" | "embedding";

export interface LLMSettingItem {
  scope: "global" | "space";
  scope_id: number;
  task: LLMTaskName;
  provider: LLMProviderName | "fake";
  model: string | null;
  params: Record<string, unknown>;
}

export interface LLMSettingsRead {
  available_providers: string[];
  default_provider: string;
  fallback_order: string[];
  env_routing: Record<string, string>;
  overrides: LLMSettingItem[];
}

// SSE 이벤트 (CLAUDE.md 11)
export type ChatStreamEvent =
  | { event: "token"; data: { text: string } }
  | { event: "replace"; data: { text: string } }
  | { event: "refs"; data: { event_ids: number[]; photos?: RefPhoto[] } }
  | { event: "safety"; data: { level: string; message?: string; resources: CrisisResource[] } }
  | { event: "notice"; data: { kind: "break_suggestion" | "counseling"; message: string } }
  | { event: "done"; data: { turn_id: number; usage?: { in: number; out: number } } }
  | { event: "error"; data: { code: string; message?: string } };
