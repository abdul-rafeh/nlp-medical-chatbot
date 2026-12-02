import { ReactNode, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, AppState, Text, TouchableOpacity, View, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAudioRecorder, useAudioRecorderState, RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync } from 'expo-audio';
import { File } from 'expo-file-system';
import { transcribeAudio } from '@/services/api';
import { Colors } from '@/constants/theme';

type Phase = 'idle' | 'preparing' | 'recording' | 'ready' | 'transcribing';
export function VoiceInput({ disabled, onTranscript, onBusyChange, render }: { render: (button: ReactNode, panel: ReactNode) => ReactNode; disabled: boolean; onTranscript: (text: string) => void; onBusyChange: (busy: boolean) => void }) {
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const recording = useAudioRecorderState(recorder, 250);
  const [phase, setPhase] = useState<Phase>('idle');
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  const operation = useRef(0);
  const busy = useRef(false);
  const recordingUri = useRef<string | null>(null);
  useEffect(() => { recordingUri.current = recording.url; }, [recording.url]);
  const cleanFile = (uri: string | null) => { try { if (uri) { const file = new File(uri); if (file.exists) file.delete(); } } catch { /* cache cleanup is best effort */ } };
  useEffect(() => { onBusyChange(phase !== 'idle'); }, [phase, onBusyChange]);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; controller.current?.abort(); cleanFile(recordingUri.current); void setAudioModeAsync({ allowsRecording: false }).catch(() => {}); };
  }, [recorder]);
  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state !== 'active' && recorder.isRecording) {
        void recorder.stop().then(() => { if (mounted.current) setPhase('ready'); }).catch(() => { if (mounted.current) setPhase('idle'); });
        void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
      }
    });
    return () => subscription.remove();
  }, [recorder]);
  useEffect(() => {
    if (phase === 'recording' && recording.durationMillis >= 60000) {
      void recorder.stop().then(() => { if (mounted.current) setPhase('ready'); }).catch(() => { if (mounted.current) { setPhase('idle'); setError('Recording could not be saved. Please try again.'); } });
      void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
    }
  }, [phase, recording.durationMillis, recorder]);

  const start = async () => {
    if (busy.current || disabled) return;
    busy.current = true;
    const token = ++operation.current;
    setError(null); setPhase('preparing');
    try {
      const permission = await requestRecordingPermissionsAsync();
      if (!permission.granted) throw new Error('Microphone access is off. Enable it in Settings, or type your question.');
      if (operation.current !== token || !mounted.current) return;
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      if (operation.current !== token || !mounted.current) { await recorder.stop(); return; }
      recorder.record(); setPhase('recording');
    } catch (e) {
      if (mounted.current && token === operation.current) { setError(e instanceof Error ? e.message : 'Unable to start recording.'); setPhase('idle'); }
      void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
    } finally { busy.current = false; }
  };
  const stop = async () => {
    if (busy.current) return;
    busy.current = true;
    try { await recorder.stop(); setPhase('ready'); }
    catch { setError('Unable to save recording. Please try again.'); setPhase('idle'); }
    finally { busy.current = false; void setAudioModeAsync({ allowsRecording: false }).catch(() => {}); }
  };
  const cancel = async () => {
    operation.current++; controller.current?.abort();
    try { await recorder.stop(); } catch { /* already stopped */ }
    cleanFile(recorder.uri); void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
    if (mounted.current) { setPhase('idle'); setError(null); }
  };
  const transcribe = async () => {
    if (!recorder.uri || busy.current) return;
    const uri = recorder.uri;
    const token = ++operation.current;
    busy.current = true; setPhase('transcribing');
    const abort = new AbortController(); controller.current = abort;
    const timeout = setTimeout(() => abort.abort(), 60000);
    try {
      const text = await transcribeAudio(uri, abort.signal);
      if (mounted.current && token === operation.current) { onTranscript(text); setPhase('idle'); }
    } catch (e) {
      if (mounted.current && token === operation.current) { setError(abort.signal.aborted ? 'Transcription timed out. Please record again or type your question.' : e instanceof Error ? e.message : 'Transcription failed.'); setPhase('idle'); }
    } finally { clearTimeout(timeout); cleanFile(uri); busy.current = false; }
  };
  const button = <TouchableOpacity disabled={disabled || phase !== 'idle'} accessibilityState={{ disabled: disabled || phase !== 'idle' }} accessibilityRole="button" accessibilityLabel="Record a voice question" onPress={() => Alert.alert('Voice question', 'Record up to 60 seconds. When you choose Transcribe, your audio is sent to the MediAssist backend and OpenAI to convert it to text. Review the text before sending your question.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Record', onPress: () => void start() }])} style={styles.launch}><Ionicons name="mic-outline" size={22} color={disabled || phase !== 'idle' ? Colors.disabled : Colors.primary} /></TouchableOpacity>;
  const panel = <View>
    {phase !== 'idle' && <View style={styles.panel}>
      <View style={styles.row}>{phase === 'preparing' || phase === 'transcribing' ? <ActivityIndicator color={Colors.primary} size="small" /> : <Ionicons name={phase === 'recording' ? 'radio-button-on' : 'checkmark-circle-outline'} size={18} color={phase === 'recording' ? Colors.errorDark : Colors.primary} />}<Text style={styles.status}>{phase === 'recording' ? `Recording · ${Math.floor(recording.durationMillis / 1000)} / 60 sec` : phase === 'transcribing' ? 'Transcribing…' : phase === 'preparing' ? 'Preparing microphone…' : 'Recording ready'}</Text></View>
      <View style={styles.row}><TouchableOpacity accessibilityRole="button" onPress={() => void cancel()} style={styles.action}><Text style={styles.label}>Cancel</Text></TouchableOpacity>{phase === 'recording' && <TouchableOpacity accessibilityRole="button" onPress={() => void stop()} style={styles.action}><Text style={styles.label}>Stop recording</Text></TouchableOpacity>}{phase === 'ready' && <TouchableOpacity accessibilityRole="button" onPress={() => void transcribe()} style={styles.action}><Text style={styles.label}>Transcribe</Text></TouchableOpacity>}</View>
    </View>}
    {error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
  </View>;
  return render(button, panel);
}
const styles = StyleSheet.create({ launch: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 12 }, label: { fontSize: 12, fontWeight: '600', color: Colors.primary }, panel: { backgroundColor: Colors.primaryLight, padding: 10, borderRadius: 12, marginBottom: 8 }, row: { flexDirection: 'row', gap: 10, alignItems: 'center' }, status: { fontSize: 13, color: Colors.text }, action: { minHeight: 44, paddingHorizontal: 10, alignItems: 'center', justifyContent: 'center' }, error: { fontSize: 12, color: Colors.errorDark, marginBottom: 10 } });
