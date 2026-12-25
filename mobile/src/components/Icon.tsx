import type { ColorValue } from 'react-native';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

export type IconName = 'wallet' | 'chat' | 'requests' | 'activity' | 'profile';

/** Simple stroke icons for the tab bar, drawn with react-native-svg. */
export function Icon({ name, color, size = 24 }: { name: IconName; color: ColorValue; size?: number }) {
  const common = { stroke: color, strokeWidth: 2, fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {name === 'wallet' && (
        <>
          <Rect x={3} y={6} width={18} height={14} rx={3} {...common} />
          <Path d="M16 13h2M3 9h15a3 3 0 0 0-3-3H7" {...common} />
        </>
      )}
      {name === 'chat' && <Path d="M4 5h16v11H9l-5 4z" {...common} />}
      {name === 'requests' && <Path d="M7 7h11l-3-3M17 17H6l3 3" {...common} />}
      {name === 'activity' && <Path d="M3 12h4l3-7 4 14 3-7h4" {...common} />}
      {name === 'profile' && (
        <>
          <Circle cx={12} cy={8} r={4} {...common} />
          <Path d="M4 21a8 8 0 0 1 16 0" {...common} />
        </>
      )}
    </Svg>
  );
}
