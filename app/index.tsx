import { useRef, useState, useCallback } from 'react';
import { StyleSheet, View, FlatList, Text, TouchableOpacity, ScrollView, KeyboardAvoidingView, Platform, ActivityIndicator, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { Colors } from '@/constants/theme';
import { ChatMessage, MessageMetadata } from '@/types/chat';
import { MessageBubble } from '@/components/chat/MessageBubble';
import { AppointmentSheet } from '@/components/chat/AppointmentSheet';
import { ChatInput } from '@/components/chat/ChatInput';
import { SourceBottomSheet } from '@/components/chat/SourceBottomSheet';
import { useChat } from '@/hooks/useChat';

const TOPICS = [
  { icon: 'medical-outline', title: 'Medications', detail: 'Uses & side effects', question: 'What are the side effects of ibuprofen?' },
  { icon: 'pulse-outline', title: 'Symptoms', detail: 'Understand the signs', question: 'What are the symptoms of high blood pressure?' },
  { icon: 'heart-outline', title: 'Everyday health', detail: 'Prevention & wellbeing', question: 'How can I lower my cholesterol?' },
  { icon: 'book-outline', title: 'Conditions', detail: 'Learn the essentials', question: 'What is type 2 diabetes?' },
] as const;

function Welcome({ onAsk }: { onAsk: (text: string) => void }) {
  return (
    <ScrollView contentContainerStyle={styles.welcome} showsVerticalScrollIndicator={false}>
      <View style={styles.eyebrowRow}><View style={styles.line} /><Text style={styles.eyebrow}>YOUR HEALTH, BETTER UNDERSTOOD</Text></View>
      <Text accessibilityRole="header" style={styles.heroTitle}>A little clarity.{'\n'}A healthier you.</Text>
      <Text style={styles.heroDescription}>Make sense of medical information, one question at a time.</Text>
      <View style={styles.feature}>
        <View style={styles.featureTop}><View style={styles.featureIcon}><Ionicons name="reader-outline" size={23} color="#D9EEE8" /></View><Text style={styles.featureLabel}>INFORMED BY MEDICAL SOURCES</Text></View>
        <Text style={styles.featureTitle}>Information you can explore.</Text>
        <Text style={styles.featureDescription}>Ask a question, then review the sources behind your answer.</Text>
        <View style={styles.sourceRow}>{['FDA', 'NIH', 'PubMed'].map(source => <View key={source} style={styles.sourcePill}><Text style={styles.sourceText}>{source}</Text></View>)}<Ionicons name="library-outline" size={18} color="#B4D7CB" style={{ marginLeft: 'auto' }} /></View>
      </View>
      <View style={styles.sectionHeading}><Text accessibilityRole="header" style={styles.sectionTitle}>Where would you like to start?</Text><Text style={styles.sectionHint}>EXPLORE</Text></View>
      <View style={styles.grid}>{TOPICS.map(topic => <TouchableOpacity key={topic.title} accessibilityRole="button" accessibilityLabel={`${topic.title}: ${topic.question}`} onPress={() => onAsk(topic.question)} activeOpacity={0.7} style={styles.topic}>
        <View style={styles.topicTop}><View style={styles.topicIcon}><Ionicons name={topic.icon} size={22} color={Colors.primary} /></View><Ionicons name="arrow-forward" size={16} color={Colors.textSecondary} /></View>
        <Text style={styles.topicTitle}>{topic.title}</Text><Text style={styles.topicDetail}>{topic.detail}</Text>
      </TouchableOpacity>)}</View>
      <View style={styles.note}><Ionicons name="information-circle-outline" size={18} color={Colors.textSecondary} /><Text style={styles.noteText}>For learning, not diagnosis. Always consult a healthcare professional for personal medical advice.</Text></View>
    </ScrollView>
  );
}

export default function ChatScreen() {
  const { messages, isLoading, isStreaming, isReady, error, sendMessage, clearChat } = useChat();
  const list = useRef<FlatList<ChatMessage>>(null);
  const [metadata, setMetadata] = useState<MessageMetadata | null>(null);
  const [sourcesVisible, setSourcesVisible] = useState(false);
  const [appointmentVisible, setAppointmentVisible] = useState(false);
  const busy = isLoading || isStreaming || !isReady;
  const lastMessage = messages[messages.length - 1];
  const suggestions = !busy && lastMessage?.status === 'success' ? lastMessage.metadata?.suggested_questions ?? [] : [];
  const onSource = useCallback((value: MessageMetadata) => { setMetadata(value); setSourcesVisible(true); }, []);
  const newChat = () => Alert.alert('Start a new conversation?', 'This will clear the current conversation on this device.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Start new', onPress: clearChat }]);
  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <View style={styles.header}>
        <View style={styles.brand}><View style={styles.logo}><Ionicons name="add" size={30} color="white" /></View><View><Text style={styles.brandTitle}>MediAssist<Text style={styles.brandDot}>.</Text></Text><Text style={styles.brandSubtitle}>HEALTH INFORMATION ASSISTANT</Text></View></View>
        {messages.length > 0 ? <TouchableOpacity style={styles.headerAction} accessibilityRole="button" accessibilityLabel="Start a new conversation" onPress={newChat}><Ionicons name="create-outline" size={23} color={Colors.primary} /></TouchableOpacity> : <View style={styles.aiBadge}><Text style={styles.aiText}>AI</Text></View>}
      </View>
      {messages.some(m => m.role === 'user') && <TouchableOpacity accessibilityRole="button" disabled={busy} onPress={() => setAppointmentVisible(true)} style={styles.appointmentButton}><Ionicons name="clipboard-outline" size={17} color={Colors.primary} /><Text style={styles.appointmentText}>Prepare for an appointment</Text><Ionicons name="chevron-forward" size={15} color={Colors.primary} /></TouchableOpacity>}
      <KeyboardAvoidingView style={styles.body} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        {messages.length === 0 ? <Welcome onAsk={sendMessage} /> : <FlatList ref={list} data={messages} keyExtractor={(_, index) => String(index)} renderItem={({ item }) => <MessageBubble message={item} onSourcePress={onSource} />} contentContainerStyle={styles.messages} keyboardDismissMode="interactive" keyboardShouldPersistTaps="handled" onContentSizeChange={() => list.current?.scrollToEnd({ animated: true })} ListHeaderComponent={<Text style={styles.conversationLabel}>YOUR HEALTH CONVERSATION</Text>} ListFooterComponent={<View>{isLoading && <View style={styles.loading}><ActivityIndicator size="small" color={Colors.primary} /><Text style={styles.loadingText}>Reviewing your question…</Text></View>}{suggestions.length > 0 && <View style={styles.suggestions}><Text style={styles.suggestionTitle}>YOU COULD ASK NEXT</Text>{suggestions.map(question => <TouchableOpacity key={question} accessibilityRole="button" style={styles.suggestionButton} onPress={() => sendMessage(question)}><Text style={styles.suggestionText}>{question}</Text><Ionicons name="arrow-forward" size={16} color={Colors.primary} /></TouchableOpacity>)}</View>}</View>} />}
        <ChatInput onSend={sendMessage} isLoading={busy} />
        {error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
      </KeyboardAvoidingView>
      {appointmentVisible && <AppointmentSheet messages={messages} onClose={() => setAppointmentVisible(false)} />}
      <SourceBottomSheet visible={sourcesVisible} onClose={() => setSourcesVisible(false)} metadata={metadata} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  appointmentButton: { flexDirection: 'row', gap: 8, alignItems: 'center', paddingHorizontal: 24, minHeight: 44, backgroundColor: Colors.primaryLight }, appointmentText: { flex: 1, color: Colors.primary, fontSize: 12, fontWeight: '600' }, suggestions: { marginHorizontal: 24, marginTop: 16, gap: 8 }, suggestionTitle: { fontSize: 9, letterSpacing: 1, color: Colors.textSecondary, marginBottom: 4 }, suggestionButton: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.surface }, suggestionText: { flex: 1, fontSize: 13, lineHeight: 19, color: Colors.primary }, error: { fontSize: 12, color: Colors.errorDark, paddingHorizontal: 20, paddingBottom: 10 },
  screen: { flex: 1, backgroundColor: Colors.background }, body: { flex: 1 },
  header: { paddingHorizontal: 24, paddingVertical: 17, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: 1, borderBottomColor: Colors.border },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 11 }, logo: { width: 42, height: 42, borderRadius: 13, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  brandTitle: { fontSize: 23, fontWeight: '700', letterSpacing: -0.8, color: Colors.text }, brandDot: { color: Colors.primary }, brandSubtitle: { marginTop: 3, fontSize: 8, fontWeight: '600', letterSpacing: 1.2, color: Colors.textSecondary },
  aiBadge: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 8 }, aiText: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary }, headerAction: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  welcome: { padding: 24, paddingTop: 29 }, eyebrowRow: { flexDirection: 'row', alignItems: 'center', gap: 8 }, line: { width: 18, height: 2, backgroundColor: Colors.primary }, eyebrow: { fontSize: 9, letterSpacing: 1.4, fontWeight: '700', color: Colors.primary },
  heroTitle: { fontSize: 37, lineHeight: 43, letterSpacing: -1.5, fontWeight: '600', color: Colors.text, marginTop: 16 }, heroDescription: { fontSize: 15, lineHeight: 23, color: Colors.textSecondary, marginTop: 12, maxWidth: 300 },
  feature: { marginTop: 25, backgroundColor: '#164C45', padding: 20, borderRadius: 18 }, featureTop: { flexDirection: 'row', alignItems: 'center', gap: 10 }, featureIcon: { width: 35, height: 35, borderRadius: 9, backgroundColor: '#2A5D55', alignItems: 'center', justifyContent: 'center' }, featureLabel: { fontSize: 8, letterSpacing: 1.2, color: '#D2E8DF', fontWeight: '600', flexShrink: 1 }, featureTitle: { fontSize: 19, letterSpacing: -0.4, color: '#FFFFFF', fontWeight: '600', marginTop: 16 }, featureDescription: { fontSize: 13, lineHeight: 20, color: '#CCE0D9', marginTop: 7 }, sourceRow: { flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 18, paddingTop: 15, borderTopWidth: 1, borderTopColor: '#3A6860' }, sourcePill: { borderWidth: 1, borderColor: '#527C72', borderRadius: 6, paddingVertical: 5, paddingHorizontal: 10 }, sourceText: { fontSize: 10, fontWeight: '600', color: '#E1EEE8' },
  sectionHeading: { marginTop: 27, marginBottom: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }, sectionTitle: { fontSize: 15, fontWeight: '600', color: Colors.text, flexShrink: 1 }, sectionHint: { fontSize: 8, letterSpacing: 1.2, color: Colors.textSecondary }, grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 }, topic: { width: '48%', flexGrow: 1, backgroundColor: Colors.surface, borderWidth: 1, borderColor: Colors.border, borderRadius: 14, padding: 15 }, topicTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }, topicIcon: { width: 34, height: 34, alignItems: 'center', justifyContent: 'center', borderRadius: 10, backgroundColor: Colors.primaryLight }, topicTitle: { color: Colors.text, fontSize: 14, fontWeight: '600' }, topicDetail: { color: Colors.textSecondary, fontSize: 11, lineHeight: 16, marginTop: 5 },
  note: { flexDirection: 'row', gap: 8, marginTop: 22, alignItems: 'flex-start' }, noteText: { flex: 1, fontSize: 11, lineHeight: 17, color: Colors.textSecondary }, messages: { paddingVertical: 22 }, conversationLabel: { textAlign: 'center', fontSize: 9, letterSpacing: 1.5, color: Colors.textSecondary, marginBottom: 25 }, loading: { flexDirection: 'row', gap: 10, padding: 24, alignItems: 'center' }, loadingText: { fontSize: 13, color: Colors.textSecondary },
});
