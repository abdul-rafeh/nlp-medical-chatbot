import { useRef, useEffect } from 'react';
import { Platform, StyleSheet, Text, View, Animated, Easing } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { Colors, Spacing, Radius, Shadows } from '@/constants/theme';
import { ChatMessage, MessageMetadata } from '@/types/chat';
import { SourceBadge } from './SourceBadge';

interface MessageBubbleProps {
  message: ChatMessage;
  onSourcePress?: (metadata: MessageMetadata) => void;
}

function formatTime(timestamp?: number): string | null {
  if (!timestamp) return null;
  const d = new Date(timestamp);
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

export function MessageBubble({ message, onSourcePress }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  const isEmergency = message.isEmergency === true;
  const fadeAnim = useRef(new Animated.Value(0)).current;
  const slideAnim = useRef(new Animated.Value(isUser ? 20 : -20)).current;

  useEffect(() => {
    const animation = Animated.parallel([
      Animated.timing(fadeAnim, {
        toValue: 1,
        duration: 300,
        useNativeDriver: true,
        easing: Easing.out(Easing.cubic),
      }),
      Animated.timing(slideAnim, {
        toValue: 0,
        duration: 300,
        useNativeDriver: true,
        easing: Easing.out(Easing.cubic),
      }),
    ]);
    animation.start();
    return () => animation.stop();
  }, [fadeAnim, slideAnim]);

  const handleSourcePress = () => {
    if (message.metadata && onSourcePress) {
      onSourcePress(message.metadata);
    }
  };

  const timeStr = formatTime(message.timestamp);

  return (
    <Animated.View
      style={[
        styles.container,
        isUser ? styles.userContainer : styles.assistantContainer,
        { opacity: fadeAnim, transform: [{ translateX: slideAnim }] },
      ]}
    >
      {!isUser && (
        <LinearGradient
          colors={
            isEmergency
              ? [Colors.error, Colors.errorDark]
              : [Colors.gradientStart, Colors.gradientEnd]
          }
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }}
          style={styles.avatarContainer}
        >
          <Text style={styles.avatarText}>{isEmergency ? '!' : 'M'}</Text>
        </LinearGradient>
      )}
      <View style={[styles.bubbleColumn, !isUser && styles.answerColumn]}>
        {!isUser && <Text style={styles.author}>MEDIASSIST · HEALTH INFORMATION</Text>}
        <View
          style={[
            styles.bubble,
            isUser ? styles.userBubble : styles.assistantBubble,
            isEmergency && styles.emergencyBubble,
          ]}
        >
          {isEmergency && (
            <View style={styles.emergencyHeader}>
              <View style={styles.emergencyDot} />
              <Text style={styles.emergencyLabel}>Emergency Alert</Text>
            </View>
          )}
          <Text
            selectable
            style={[
              styles.messageText,
              isUser ? styles.userText : styles.assistantText,
              isEmergency && styles.emergencyText,
            ]}
          >
            {message.content.split(/(\[\d+\])/g).map((part, i) => {
              const citation = message.metadata?.citations?.find(c => `[${c.id}]` === part);
              return citation ? <Text key={i} accessibilityRole="link" accessibilityLabel={`Source ${citation.id}: ${citation.title}`} onPress={handleSourcePress} style={{ color: Colors.primary, fontWeight: '700' }}>{part}</Text> : part;
            })}
          </Text>
          {!isUser && message.source_tag && (
            <SourceBadge
              sourceTag={message.source_tag}
              onPress={message.metadata ? handleSourcePress : undefined}
            />
          )}
        </View>
        {timeStr && (
          <Text style={[styles.timestamp, isUser && styles.timestampUser]}>
            {timeStr}
          </Text>
        )}
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    marginVertical: 12,
    paddingHorizontal: Spacing.lg,
  },
  userContainer: {
    justifyContent: 'flex-end',
  },
  assistantContainer: {
    justifyContent: 'flex-start',
    alignItems: 'flex-start',
  },
  avatarContainer: {
    width: 30,
    height: 30,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.sm,
    marginTop: 4,
  },
  avatarText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '700',
  },
  bubbleColumn: {
    maxWidth: '85%',
    flexShrink: 1,
  },
  answerColumn: { flex: 1 },
  author: { fontSize: 8, letterSpacing: 0.8, fontWeight: '600', color: Colors.textSecondary, marginBottom: 8, marginTop: 5 },
  bubble: {
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: Radius.lg,
  },
  userBubble: {
    backgroundColor: Colors.userBubble,
    borderBottomRightRadius: 6,
    ...Platform.select({
      ios: {
        shadowColor: Colors.primary,
        shadowOffset: { width: 0, height: 2 },
        shadowOpacity: 0.2,
        shadowRadius: 6,
      },
      android: { elevation: 3 },
    }),
  },
  assistantBubble: {
    backgroundColor: Colors.assistantBubble,
    borderBottomLeftRadius: 6,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: Colors.border,
    ...Shadows.sm,
  },
  messageText: {
    fontSize: 15,
    lineHeight: 25,
  },
  userText: {
    color: Colors.userBubbleText,
  },
  assistantText: {
    color: Colors.assistantBubbleText,
  },
  emergencyBubble: {
    backgroundColor: Colors.errorLight,
    borderColor: Colors.error,
    borderWidth: 1.5,
  },
  emergencyHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
    gap: 6,
  },
  emergencyDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: Colors.error,
  },
  emergencyLabel: {
    fontSize: 12,
    fontWeight: '700',
    color: Colors.error,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  emergencyText: {
    color: '#991B1B',
  },
  timestamp: {
    fontSize: 11,
    color: Colors.textTertiary,
    marginTop: 4,
    marginLeft: 4,
  },
  timestampUser: {
    textAlign: 'right',
    marginRight: 4,
    marginLeft: 0,
  },
});
