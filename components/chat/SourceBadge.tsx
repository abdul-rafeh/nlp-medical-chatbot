import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Colors, Spacing, Radius } from '@/constants/theme';

interface SourceBadgeProps {
  sourceTag: string;
  onPress?: () => void;
}

function getSourceConfig(tag: string): { color: string; icon: string } {
  const normalized = tag.toUpperCase();
  if (normalized.includes('FDA'))
    return { color: Colors.sourceFDA, icon: 'medkit' };
  if (normalized.includes('NIH'))
    return { color: Colors.sourceNIH, icon: 'body' };
  if (normalized.includes('PUBMED'))
    return { color: Colors.sourcePubMed, icon: 'school' };
  return { color: Colors.sourceDefault, icon: 'library' };
}

export function SourceBadge({ sourceTag, onPress }: SourceBadgeProps) {
  const { color, icon } = getSourceConfig(sourceTag);

  return (
    <TouchableOpacity
      style={[styles.container, { backgroundColor: color + '12', borderColor: color + '30' }]}
      accessibilityRole="button"
      accessibilityLabel={`View sources: ${sourceTag}`}
      onPress={onPress}
      activeOpacity={0.65}
      disabled={!onPress}
    >
      <Ionicons name={icon as any} size={13} color={color} />
      <Text style={[styles.text, { color }]}>{sourceTag}</Text>
      {onPress && (
        <View style={[styles.infoCircle, { backgroundColor: color + '18' }]}>
          <Ionicons name="chevron-forward" size={10} color={color} />
        </View>
      )}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    paddingHorizontal: Spacing.md,
    paddingVertical: 10,
    minHeight: 44,
    borderRadius: Radius.sm,
    borderWidth: 1,
    marginTop: Spacing.md,
    gap: 6,
  },
  text: {
    fontSize: 12,
    fontWeight: '600',
    letterSpacing: 0.2,
  },
  infoCircle: {
    width: 18,
    height: 18,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: 2,
  },
});
