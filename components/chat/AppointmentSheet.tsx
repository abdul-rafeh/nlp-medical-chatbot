import { useState } from 'react';
import { Modal, View, Text, TextInput, TouchableOpacity, StyleSheet, Share, Alert, KeyboardAvoidingView, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { ChatMessage } from '@/types/chat';
import { Colors } from '@/constants/theme';
import { buildAppointmentNote } from '@/utils/appointment';

export function AppointmentSheet({ messages, onClose }: { messages: ChatMessage[]; onClose: () => void }) {
  const [note, setNote] = useState(() => buildAppointmentNote(messages));
  const share = async () => {
    try { await Share.share({ title: 'Appointment discussion note', message: note }); }
    catch { Alert.alert('Unable to share', 'Please try again. Your draft is still here.'); }
  };
  const close = () => Alert.alert('Close appointment note?', 'Your edits will be discarded. Share or copy the note first if you want to keep it.', [{ text: 'Keep editing', style: 'cancel' }, { text: 'Discard draft', style: 'destructive', onPress: onClose }]);
  return <Modal animationType="slide" onRequestClose={close}>
    <SafeAreaView style={styles.screen}><View style={styles.header}><Text accessibilityRole="header" style={styles.title}>Prepare for a visit</Text><TouchableOpacity accessibilityLabel="Close appointment note" accessibilityRole="button" style={styles.icon} onPress={close}><Ionicons name="close" size={24} color={Colors.text} /></TouchableOpacity></View>
      <Text style={styles.description}>Review and edit your discussion note. Questions from your chat are not treated as confirmed symptoms or diagnoses. Nothing is sent to a clinician automatically.</Text>
      <KeyboardAvoidingView style={styles.editorArea} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <TextInput accessibilityLabel="Appointment note" style={styles.editor} value={note} onChangeText={setNote} multiline textAlignVertical="top" maxLength={20000} />
        <TouchableOpacity accessibilityRole="button" style={[styles.share, !note.trim() && { opacity: 0.5 }]} disabled={!note.trim()} onPress={share}><Ionicons name="share-outline" size={20} color="white" /><Text style={styles.shareText}>Share reviewed note</Text></TouchableOpacity>
      </KeyboardAvoidingView>
    </SafeAreaView>
  </Modal>;
}
const styles = StyleSheet.create({ screen: { flex: 1, backgroundColor: Colors.background, paddingHorizontal: 20 }, header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 12 }, title: { fontSize: 23, fontWeight: '600', color: Colors.text }, icon: { width: 44, height: 44, justifyContent: 'center', alignItems: 'center' }, description: { color: Colors.textSecondary, fontSize: 13, lineHeight: 20, marginBottom: 20 }, editorArea: { flex: 1 }, editor: { flex: 1, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.surface, borderRadius: 14, padding: 16, color: Colors.text, fontSize: 15, lineHeight: 24 }, share: { flexDirection: 'row', gap: 8, justifyContent: 'center', alignItems: 'center', borderRadius: 14, padding: 16, backgroundColor: Colors.primary, marginVertical: 16 }, shareText: { color: 'white', fontSize: 15, fontWeight: '600' } });
