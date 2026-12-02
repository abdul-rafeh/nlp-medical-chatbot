import { useState } from 'react';
import { StyleSheet, TextInput, TouchableOpacity, View, Text, ActivityIndicator } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { VoiceInput } from './VoiceInput';
import { Colors } from '@/constants/theme';

export function ChatInput({ onSend, isLoading }: { onSend: (text: string) => void; isLoading: boolean }) {
  const [text, setText] = useState('');
  const [focused, setFocused] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [transcribed, setTranscribed] = useState(false);
  const insets = useSafeAreaInsets();
  const canSend = text.trim().length > 0 && !isLoading && !voiceBusy;
  const send = () => { if (canSend) { onSend(text.trim()); setText(''); setTranscribed(false); } };
  return <View style={[styles.container, { paddingBottom: Math.max(insets.bottom, 12) }]}>
    <VoiceInput disabled={isLoading} onBusyChange={setVoiceBusy} onTranscript={value => { setText(previous => `${previous}${previous ? ' ' : ''}${value}`.slice(0, 2000)); setTranscribed(true); }} render={(micButton, voicePanel) => <>
    {voicePanel}
    {transcribed && <Text style={styles.review}>Review the transcript, especially medication names, before sending.</Text>}
    <View style={[styles.composer, focused && styles.focused]}>
      <TextInput accessibilityLabel="Your health question" style={styles.input} value={text} onChangeText={setText} placeholder="Ask a health question…" placeholderTextColor={Colors.placeholder} multiline maxLength={2000} editable={!isLoading && !voiceBusy} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} />
      {micButton}
      <TouchableOpacity accessibilityRole="button" accessibilityLabel="Send question" accessibilityState={{ disabled: !canSend }} onPress={send} disabled={!canSend} style={[styles.send, !canSend && styles.disabled]}>
        {isLoading ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="arrow-up" size={21} color={canSend ? '#FFFFFF' : '#71817B'} />}
      </TouchableOpacity>
    </View>
    </>} />
    <View style={styles.captionRow}><Text style={styles.caption}>AI-assisted information · Not medical advice</Text>{text.length > 1600 && <Text style={styles.caption}>{2000 - text.length} left</Text>}</View>
  </View>;
}
const styles = StyleSheet.create({
  review: { fontSize: 11, lineHeight: 16, color: Colors.primary, marginBottom: 8 },
  container: { backgroundColor: Colors.background, paddingHorizontal: 20, paddingTop: 12, borderTopWidth: 1, borderTopColor: Colors.border },
  composer: { flexDirection: 'row', alignItems: 'flex-end', padding: 7, paddingLeft: 15, backgroundColor: Colors.surface, borderColor: '#CAD8CF', borderWidth: 1, borderRadius: 17 }, focused: { borderColor: Colors.primary },
  input: { flex: 1, fontSize: 14, lineHeight: 21, maxHeight: 120, minHeight: 44, paddingTop: 11, paddingBottom: 10, color: Colors.text }, send: { width: 44, height: 44, borderRadius: 12, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center', marginLeft: 5 }, disabled: { backgroundColor: '#E9EEE8' },
  captionRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 8, marginBottom: 4 }, caption: { fontSize: 9, color: Colors.textSecondary },
});
