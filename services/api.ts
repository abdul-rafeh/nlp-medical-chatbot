import { PredictRequest, PredictResponse, StreamEvent, StreamMetadataEvent } from '@/types/chat';
import axios from 'axios';
import { File } from 'expo-file-system';
import { fetch as expoFetch } from 'expo/fetch';
import EventSource from 'react-native-sse';

let API_BASE_URL = 'http://localhost:8000';
const client = axios.create({ baseURL: API_BASE_URL, timeout: 60000 });
export async function predict(request: PredictRequest): Promise<PredictResponse> {
  return (await client.post<PredictResponse>('/predict', request)).data;
}

export function predictStream(request: PredictRequest, callbacks: {
  onMetadata: (event: StreamMetadataEvent) => void;
  onContent: (content: string) => void;
  onDone: () => void;
  onError: (error: Error) => void;
}): () => void {
  let settled = false;
  const es = new EventSource<'message'>(`${API_BASE_URL}/predict/stream`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request), pollingInterval: 0,
  });
  const close = () => { settled = true; clearTimeout(timer); es.close(); };
  const fail = (message: string) => { if (!settled) { close(); callbacks.onError(new Error(message)); } };
  const timer = setTimeout(() => fail('The response timed out. Please try again.'), 120000);
  es.addEventListener('message', event => {
    if (!event.data || settled) return;
    let parsed: StreamEvent;
    try { parsed = JSON.parse(event.data); } catch { fail('An unreadable response was received. Please try again.'); return; }
    if (parsed.type === 'metadata') callbacks.onMetadata(parsed);
    else if (parsed.type === 'content') callbacks.onContent(parsed.content);
    else if (parsed.type === 'done') { close(); callbacks.onDone(); }
    else if (parsed.type === 'error') fail(parsed.message);
  });
  es.addEventListener('error', () => fail('Could not complete the response. Check your connection and try again.'));
  return close;
}

export async function transcribeAudio(uri: string, signal: AbortSignal): Promise<string> {
  const file = new File(uri);
  if (file.size > 10 * 1024 * 1024) throw new Error('This recording is too large. Please try a shorter question.');
  // Expo treats File as a Blob and overrides Content-Type with File.type.
  // Send bytes to preserve the known AAC/M4A recording MIME type.
  const bytes = await file.bytes();
  if (bytes.byteLength < 100) throw new Error('Recording is empty or too short. Please record again.');
  const response = await expoFetch(`${API_BASE_URL}/transcribe`, {
    method: 'POST', body: bytes, headers: { 'Content-Type': 'audio/mp4' }, signal,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Transcription failed. Please try again.');
  if (typeof data.text !== 'string' || !data.text.trim()) throw new Error('No speech detected. Please try again.');
  return data.text;
}
export function setBaseUrl(url: string) { API_BASE_URL = url; client.defaults.baseURL = url; }
