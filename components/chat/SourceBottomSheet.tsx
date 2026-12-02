import { StyleSheet, Text, View, Modal, TouchableOpacity, ScrollView, Pressable, Linking, Alert } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { Colors } from '@/constants/theme';
import { MessageMetadata } from '@/types/chat';

export function SourceBottomSheet({ visible, onClose, metadata }: { visible: boolean; onClose: () => void; metadata: MessageMetadata | null }) {
  const insets = useSafeAreaInsets();
  if (!metadata) return null;
  const citations = metadata.citations ?? (metadata.retrieved_context ?? []).map((excerpt, i) => ({ id: String(i + 1), title: `Retrieved excerpt ${i + 1}`, publisher: metadata.source_tag ?? 'Context', excerpt, url: null, link_kind: 'unavailable' as const }));
  const open = async (url: string) => {
    try {
      const parsed = new URL(url);
      if (parsed.protocol !== 'https:' || !['medlineplus.gov', 'www.fda.gov', 'api.fda.gov', 'pubmed.ncbi.nlm.nih.gov', 'dailymed.nlm.nih.gov'].includes(parsed.hostname)) throw new Error();
      await Linking.openURL(url);
    } catch { Alert.alert('Unable to open source', 'This source link could not be opened.'); }
  };
  return <Modal transparent visible={visible} animationType="slide" onRequestClose={onClose}>
    <View style={styles.overlay}><Pressable accessibilityLabel="Close sources" style={StyleSheet.absoluteFill} onPress={onClose} />
      <View accessibilityViewIsModal style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) }]}>
        <View style={styles.header}><Text accessibilityRole="header" style={styles.title}>Sources & context</Text><TouchableOpacity accessibilityRole="button" accessibilityLabel="Close sources" onPress={onClose} style={styles.close}><Ionicons name="close" size={24} color={Colors.text} /></TouchableOpacity></View>
        <ScrollView contentContainerStyle={styles.content}>
          <Text style={styles.description}>Numbered excerpts are the material retrieved for this answer. A source label does not guarantee that every claim is supported.</Text>
          {metadata.rewritten_query && <View style={styles.context}><Text style={styles.publisher}>QUESTION UNDERSTOOD AS</Text><Text style={styles.body}>{metadata.rewritten_query}</Text></View>}
          {citations.map(citation => <View key={citation.id} style={styles.card}>
            <Text style={styles.publisher}>[{citation.id}] {citation.publisher}</Text><Text style={styles.cardTitle}>{citation.title}</Text>
            <Text selectable style={styles.body}>{citation.excerpt}</Text>
            {citation.url ? <><Text style={styles.notice}>{citation.link_kind === 'search' ? 'The original URL was not retained in this dataset. This opens a source search, not the exact cited record.' : 'Opens the source website.'}</Text><TouchableOpacity accessibilityRole="link" onPress={() => open(citation.url!)} style={styles.link}><Text style={styles.linkText}>{citation.link_kind === 'search' ? 'Search source website' : 'Open original source'}</Text><Ionicons name="open-outline" size={17} color={Colors.primary} /></TouchableOpacity></> : <Text style={styles.notice}>Original source URL is unavailable in this dataset.</Text>}
          </View>)}
          {!citations.length && <Text style={styles.body}>No source excerpts were returned for this answer.</Text>}
        </ScrollView>
      </View>
    </View>
  </Modal>;
}
const styles = StyleSheet.create({
  overlay: { flex: 1, justifyContent: 'flex-end', backgroundColor: Colors.overlay }, sheet: { maxHeight: '88%', backgroundColor: Colors.background, borderTopLeftRadius: 24, borderTopRightRadius: 24 }, header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 20, borderBottomWidth: 1, borderBottomColor: Colors.border }, title: { fontSize: 20, fontWeight: '600', color: Colors.text }, close: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }, content: { padding: 20 }, description: { fontSize: 13, lineHeight: 20, color: Colors.textSecondary, marginBottom: 18 }, card: { padding: 18, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.surface, marginBottom: 16 }, publisher: { fontSize: 10, fontWeight: '700', color: Colors.primary, letterSpacing: 0.5 }, cardTitle: { fontSize: 17, fontWeight: '600', color: Colors.text, marginVertical: 12 }, body: { fontSize: 14, lineHeight: 22, color: Colors.text }, notice: { fontSize: 12, lineHeight: 18, color: Colors.textSecondary, marginTop: 16 }, link: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 44, marginTop: 8 }, linkText: { fontSize: 14, color: Colors.primary, fontWeight: '600' }, context: { padding: 16, borderRadius: 12, backgroundColor: Colors.primaryLight, gap: 8, marginBottom: 16 },
});
