import { ChatMessage } from '@/types/chat';
/** Preserve user wording; never turn a general question into a diagnosis or symptom. */
export function buildAppointmentNote(messages: ChatMessage[]): string {
  const topics = messages.filter(m => m.role === 'user').map(m => m.content);
  const questions = [...new Set(messages.filter(m => m.status === 'success').flatMap(m => m.metadata?.suggested_questions ?? []))].slice(0, 4);
  return [
    'APPOINTMENT DISCUSSION NOTE',
    'Prepared from my questions in MediAssist. Review and edit before sharing. This is not a medical assessment.',
    '', 'Questions I asked (not confirmed symptoms or diagnoses)',
    ...topics.map((text, i) => `${i + 1}. ${text}`),
    '', 'My main concern', '[Add what you want to discuss.]',
    '', 'Symptoms and timeline, if relevant', '[Add onset, duration, changes, and impact on daily life.]',
    '', 'Current medications, supplements, and allergies', '[Add names and details yourself; none have been inferred from this chat.]',
    '', 'Questions to discuss with my clinician',
    ...(questions.length ? questions.map(q => `• ${q}`) : ['• What information would help evaluate my concern?', '• What next steps should we discuss?']),
    '', 'Notes from my appointment', '[Add notes here.]',
  ].join('\n');
}
