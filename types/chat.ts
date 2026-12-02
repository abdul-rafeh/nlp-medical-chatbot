export interface Citation {
  id: string;
  title: string;
  publisher: string;
  excerpt: string;
  url?: string | null;
  link_kind: 'source' | 'search' | 'unavailable';
}

export interface MessageMetadata {
  source_tag?: string;
  database_used?: string;
  entity_type?: string | null;
  model_a_intent?: string;
  model_a_confidence?: number;
  final_derived_intent?: string;
  original_query?: string;
  rewritten_query?: string | null;
  retrieved_context?: string[];
  citations?: Citation[];
  suggested_questions?: string[];
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  source_tag?: string;
  metadata?: MessageMetadata;
  isEmergency?: boolean;
  timestamp?: number;
  status?: 'success' | 'error' | 'emergency' | 'rejected' | 'clarification';
}

export interface PredictRequest {
  text: string;
  history: { role: string; content: string }[];
}

export interface PredictResponse {
  status: 'success' | 'rejected' | 'error' | 'emergency' | 'clarification';
  final_answer: string;
  source_tag?: string;
  original_query?: string;
  rewritten_query?: string | null;
  llm_judge_filter?: string;
  model_a_intent?: string;
  model_a_confidence?: number;
  final_derived_intent?: string;
  entity_type?: string | null;
  database_used?: string;
  retrieved_context?: string[];
  citations?: Citation[];
  suggested_questions?: string[];
  reason?: string;
  is_emergency?: boolean;
}

export type StreamEventType = 'metadata' | 'content' | 'done';

export interface StreamMetadataEvent {
  type: 'metadata';
  status: 'success' | 'rejected' | 'error' | 'emergency' | 'clarification';
  original_query?: string;
  rewritten_query?: string | null;
  llm_judge_filter?: string;
  model_a_intent?: string;
  model_a_confidence?: number;
  final_derived_intent?: string;
  entity_type?: string | null;
  database_used?: string;
  source_tag?: string;
  retrieved_context?: string[];
  citations?: Citation[];
  suggested_questions?: string[];
  is_emergency?: boolean;
  reason?: string;
}

export interface StreamContentEvent {
  type: 'content';
  content: string;
}

export interface StreamDoneEvent {
  type: 'done';
}

export interface StreamErrorEvent { type: 'error'; message: string }
export type StreamEvent = StreamMetadataEvent | StreamContentEvent | StreamDoneEvent | StreamErrorEvent;
