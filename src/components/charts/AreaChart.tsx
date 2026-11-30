import { LineChart, type LineChartProps } from './LineChart.tsx'

export type AreaChartProps = Omit<LineChartProps, 'area' | 'line'>

/**
 * Flächendiagramm (Linie mit gefüllter Fläche), z. B. Tagesverlauf des Stress-Scores:
 *   <AreaChart data={pts} xDomain={[0, 24]} yDomain={[0, 3]} colorStops={STRESS_COLOR_STOPS} />
 */
export function AreaChart(props: AreaChartProps) {
  return <LineChart dots={false} strokeWidth={1.75} height={160} {...props} area line />
}
