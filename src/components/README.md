# Puls – Bausteine für Bildschirme (Komponenten, Hilfsmodule, Datenzugriff)

Diese Datei ist die Referenz für alle, die weitere Bildschirme bauen. Die Props sind **stabil**: bitte nicht umbenennen.
Alle Texte in der Oberfläche sind Deutsch. Alle Importe benötigen die Dateiendung (`'../components/Card.tsx'`), Typen mit `import type`.
Lebende Referenz: `screens/Home.tsx` (fertiger Bildschirm) und die Galerie `#/dev/charts` (nur `npm run dev`, alle Diagramme mit Demo-Daten, Quelle `screens/dev/ChartGallery.tsx`).

Demo-Modus zum Entwickeln: `npm run dev`, dann `http://localhost:5173/?demo` öffnen (Beispieldaten, kein Backend nötig).

## 0. Grundregeln

- **Daten nur über `useData()`** (Interface `DataSource`, siehe 5). Nie direkt Supabase importieren.
- **Fehlende Werte = `null` → Anzeige `–`** (`DASH` aus `lib/format.ts`). Nie `0` erfinden, nie `NaN`/`undefined` ausgeben. Alle `fmt*`-Funktionen akzeptieren `null`/`undefined`.
- **Stress-Reihe** (`intraday_series.metric = 'stress'`) ist als `round(score·100)` gespeichert (0–300). `intradayPoints(row, 100)` teilt zurück auf 0–3.
- **Genäherte Scores** (Recovery, Strain, Schlaf, Stress, Körperbatterie-Ableitungen) brauchen auf Home, Recovery, Strain, Schlaf und Berichten die Fußzeile `<ApproxNote />` (SPEC 6.5).
- **Banner** (Sync >24 h, Garmin-Key, Auth-Fehler) rendert der Shell **automatisch** oben auf jedem Bildschirm; Bildschirme zeigen sie nicht selbst.
- **Kontrast ≥ 4,5 : 1, Tippziele ≥ 44 px**: Texte nur mit `--text`, `--text-2`, `--text-3`; Buttons/Zeilen mind. 44 px hoch (`.btn`, `.iconbtn`, `.list__row` erfüllen das).
- **Farben** immer als CSS-Variable aus `styles/tokens.css` (`var(--rec-green)`), nicht als Hex. `--text-3` ist gegenüber SPEC 6.4 auf `#868C97` angehoben (Kontrast); der Spec-Wert steht als `--text-3-spec` nur für dekorative Linien bereit.
- **Layout eines Bildschirms**: ein Wurzel-`<div className="stack">` mit `<PageHeader …/>`, dann `<Card>`s. Die Breite (max. 1100 px) und das Padding liefert der Shell.
- **Eigenes CSS** pro Bildschirm: Datei `screens/<Name>.css` anlegen und im Bildschirm mit `import './Recovery.css'` laden; Klassen mit Präfix des Bildschirms (`.recovery__x`). `styles/screens.css` gehört Home/Login/Settings/More, bitte dort nichts ändern.

## 1. Komponenten (`import … from '../components/index.ts'` oder Einzeldatei)

### Card
```ts
interface CardProps { title?: ReactNode; action?: ReactNode; children?: ReactNode; to?: string; onClick?: () => void; className?: string; flush?: boolean; id?: string }
```
Karte mit optionalem Titel (Versalien) und Aktion rechts oben. `to` macht die ganze Karte zum Link (Router), `onClick` zum Button. `flush` entfernt das Innenpadding (für randlose Listen/Diagramme).
```tsx
<Card title="Schlaf" action={<Chip tone="ok">Ziel erreicht</Chip>} to="/sleep"><p className="num">7:12 h</p></Card>
```

### Chip
```ts
type ChipTone = 'neutral' | 'ok' | 'warn' | 'alert' | 'info' | 'sleep' | 'strain'
interface ChipProps { tone?: ChipTone; color?: string; icon?: ReactNode; to?: string; onClick?: () => void; selected?: boolean; children: ReactNode; title?: string }
```
Kleine Pille. `color` überschreibt die Tonfarbe (z. B. `EVENT_TYPE_COLOR`). Mit `to`/`onClick` wird sie antippbar (44 px Tippfläche).
```tsx
<Chip tone="warn" icon={<Icon name="alert" size={14} />} to="/health">Auffällig</Chip>
```

### Banner
```ts
type BannerTone = 'info' | 'warn' | 'alert' | 'demo'
interface BannerAction { label: string; to?: string; onClick?: () => void }
interface BannerProps { tone?: BannerTone; title?: string; children?: ReactNode; action?: BannerAction; onDismiss?: () => void }
```
Hinweisleiste. Die globalen Status-Banner kommen aus `useBanners()` (siehe 5); eigene Banner nur für bildschirmspezifische Hinweise.
```tsx
<Banner tone="info" title="Vorläufig">Der Schlaf des Tages ist noch nicht verbucht.</Banner>
```

### EmptyState, NoDataState, ErrorCard, SkeletonCard, Loadable, NoDayData (aus `EmptyState.tsx`)
```ts
interface EmptyStateProps { title: string; children?: ReactNode; icon?: IconName; action?: ReactNode }
NoDataState(): Karte "Noch keine Daten" (Sync-Hinweis)          // keine Props
ErrorCard({ error: { message: string; kind?: string; maybePaused?: boolean }; onRetry?: () => void })
SkeletonCard({ height?: number })                               // Standard 160
interface LoadableProps<T> { q: AsyncState<T>; children: (data: T) => ReactNode; skeleton?: ReactNode }
NoDayData({ children?: ReactNode })                             // "Für diesen Tag liegen keine Daten vor."
```
`Loadable` kapselt die drei Zustände von `useAsync` (Platzhalter, Fehlerkarte mit "Erneut versuchen", Inhalt). Beim Neuladen bleiben die alten Daten sichtbar.
```tsx
const q = useAsync(() => data.getDailyRange(from, to), [data, from, to])
<Loadable q={q}>{(rows) => rows.length ? <Verlauf rows={rows} /> : <NoDataState />}</Loadable>
```

### Segment (Umschalter, z. B. 7 / 30 / 90 Tage)
```ts
interface SegmentOption<T extends string | number> { value: T; label: ReactNode; ariaLabel?: string }
interface SegmentProps<T extends string | number> { options: readonly SegmentOption<T>[]; value: T; onChange: (v: T) => void; ariaLabel: string; size?: 'md' | 'sm'; fullWidth?: boolean }
```
```tsx
const [days, setDays] = useState<7 | 30 | 90>(30)
<Segment ariaLabel="Zeitraum" value={days} onChange={setDays} options={[{ value: 7, label: '7 T' }, { value: 30, label: '30 T' }, { value: 90, label: '90 T' }]} />
```

### InfoSheet (Bottom-Sheet / Dialog)
```ts
interface InfoSheetProps { open: boolean; onClose: () => void; title: string; children: ReactNode }
```
Portal, Esc und Tippen auf den Hintergrund schließen, Body-Scroll gesperrt, Fokus wird verwaltet. Text im Inhalt in `<div className="prose">` (`<h3>`, `<p>`, `<ul>`) setzen.
```tsx
<InfoSheet open={open} onClose={() => setOpen(false)} title="Was ist HRV?"><div className="prose"><p>…</p></div></InfoSheet>
```

### ScoringInfoSheet, ApproxNote
```ts
type ScoringTopic = 'all' | 'recovery' | 'strain' | 'sleep' | 'stress'
ScoringInfoSheet({ open: boolean; onClose: () => void; topic?: ScoringTopic })
ApproxNote({ topic?: ScoringTopic })      // Pflicht-Fußzeile + Button "Wie wird das berechnet?"
```
```tsx
<ApproxNote topic="recovery" />   // ganz unten im Recovery-Bildschirm
```

### StatTile (Kennzahl-Kachel, 2er-/3er-Raster)
```ts
interface StatTileProps { label: string; value: ReactNode | null | undefined; unit?: string; sub?: ReactNode; color?: string; to?: string; children?: ReactNode }
```
`value` null → `–`. `children` unter dem Wert (z. B. `<Sparkline/>`). `to` macht die Kachel zum Link.
```tsx
<div className="grid-tiles"><StatTile label="HRV" value={fmtNum(row.hrv_ms)} unit="ms" sub="Ø 14 Tage: 64 ms" /><StatTile label="Ruhepuls" value={row.resting_hr} unit="bpm" /></div>
```

### Ring (Fortschrittsring wie WHOOP)
```ts
interface RingProps { value: number | null; max: number; color: string; label?: string; sub?: ReactNode; display?: string; unit?: string; size?: number; target?: [number, number] | null; strokeWidth?: number; badge?: string; ariaLabel?: string }
```
`size` fehlt → füllt den Container (Schrift skaliert über Container-Einheiten, im Raster 3 Ringe nebeneinander möglich). `target` zeichnet den Zielkorridor als Bogen. `value` null → leerer Ring mit `–`. `badge` = kleine Pille im Ring ("vorläufig").
```tsx
<Ring value={row.recovery} max={100} unit="%" color={recoveryColor(row.recovery)} label="Recovery" />
<Ring value={row.strain} max={21} display={fmtStrain(row.strain)} color="var(--strain)" label="Strain" target={[row.strain_target_low!, row.strain_target_high!]} />
```

### PageHeader, DateNav
```ts
interface PageHeaderProps { title: string; subtitle?: ReactNode; back?: boolean | string; right?: ReactNode }   // back: true = Browser zurück, string = Zielpfad
interface DateNavProps { date: ISODate; onChange: (d: ISODate) => void; max?: ISODate; min?: ISODate }       // max Standard: heute
```
```tsx
<PageHeader title="Schlaf" subtitle={fmtDateLong(date)} back="/" />
<DateNav date={date} onChange={setDate} />          // ‹ Heute › mit Datumsangabe
```

### Icon, EventTypeIcon, Logo
```ts
type IconName = 'today'|'trends'|'coaching'|'journal'|'more'|'activities'|'health'|'reports'|'events'|'settings'
  |'chevron-right'|'chevron-left'|'chevron-down'|'arrow-left'|'arrow-up'|'arrow-down'|'close'|'check'|'alert'|'info'
  |'download'|'refresh'|'plus'|'logout'|'bed'|'flame'|'moon'|'run'|'dumbbell'|'ball'|'bolt'
  |'exam'|'competition'|'travel'|'illness'|'other'|'edit'|'trash'
Icon({ name: IconName; size?: number | string } & SVGProps)       // erbt currentColor
EventTypeIcon({ type: EventType; size?: number })
Logo({ size?: number })
```

## 2. Diagramme (`components/charts/`, reines SVG, keine Bibliothek)

Gemeinsam (`ChartBase`, `charts/types.ts`):
```ts
type XVal = number | ISODate
interface ChartPoint { x: XVal; y: number | null; color?: string }      // y null = Lücke
interface Band { from: number; to: number; color: string; opacity?: number }
interface ChartBase { xDomain?: [XVal, XVal]; yDomain?: [number, number]; height?: number; bands?: Band[]; events?: EventRow[]; yTicks?: number[]; xTicks?: XVal[]; formatX?: (x: XVal) => string; formatY?: (y: number) => string; ariaLabel?: string }
```
- **x ist ein Datum (`'2026-11-29'`) → Tagesachse** (Datumsbeschriftung, Ereignis-Marker möglich). **x ist eine Zahl → lineare Achse** (z. B. Stunden 0–24 bei Tagesverläufen). Bei Tagesachsen liegt jeder Punkt/Balken mittig in seinem Tag.
- `events` zeichnet Ereignis-Marker (einzelner Tag = gestrichelte Linie + Symbol, mehrtägig = Band; Tippen zeigt Titel/Zeitraum). Darunter `<EventLegend />` setzen.
- Tippen/Hovern zeigt einen Tooltip mit Datum und Wert; Diagramme passen sich der Containerbreite an (ResizeObserver) und laufen nie über.
- Standardhöhen 160–200 px; `height` überschreibt.
- Reihen mit `dailySeries(rows, from, to, pick)` (`lib/stats.ts`) bauen: genau ein Punkt je Tag, fehlende Tage → Lücke.

### LineChart / AreaChart
```ts
interface LineSeries { label?: string; data: ChartPoint[]; color: string; width?: number; dashed?: boolean; dots?: boolean }
interface LineChartProps extends ChartBase { data: ChartPoint[]; color?: string; label?: string; unit?: string; line?: boolean; dots?: boolean; area?: boolean; colorStops?: { at: number; color: string }[]; strokeWidth?: number; extra?: LineSeries[] }
type AreaChartProps = Omit<LineChartProps, 'area' | 'line'>      // AreaChart = LineChart mit Fläche
```
`line={false}` + `dots` = Streudiagramm; `color` je Punkt färbt dessen Marker (z. B. Recovery-Zonenfarbe). `colorStops` färbt Linie/Fläche entlang der y-Achse (`at` = Wert). Standard-Punkte nur bei ≤ 45 Werten.
```tsx
const pts = dailySeries(rows, from, to, (r) => r.recovery).map((p) => ({ ...p, color: recoveryColor(p.y) }))
<LineChart data={pts} line={false} dots xDomain={[from, to]} yDomain={[0, 100]} yTicks={[0, 33, 66, 100]} bands={RECOVERY_BANDS}
  events={events} label="Recovery" unit=" %" extra={[{ label: '7-Tage-Ø', data: movingAverage(pts), color: 'var(--text)', width: 2.5 }]} />
<AreaChart data={intradayPoints(pickIntraday(intr, 'stress'), 100)} xDomain={[0, 24]} yDomain={[0, 3]} colorStops={STRESS_COLOR_STOPS} label="Stress" />
```

### BarChart
```ts
interface BarChartProps extends ChartBase { data: ChartPoint[]; color?: string; categories?: string[]; line?: ChartPoint[]; lineColor?: string; lineLabel?: string; corridor?: { x: XVal; low: number; high: number }[]; corridorColor?: string; corridorLabel?: string; label?: string; unit?: string }
```
`corridor` = Zielband hinter den Balken (Strain-Ziel je Tag), `line` = überlagerte Linie (Schlafbedarf). `categories` = kategoriale x-Achse (Wochentage): `x` der Daten sind Indizes 0…n−1, `xDomain` entfällt.
```tsx
<BarChart data={dailySeries(rows, from, to, (r) => r.strain)} xDomain={[from, to]} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} corridor={targets} events={events} label="Strain" />
<BarChart categories={['Mo','Di','Mi','Do','Fr','Sa','So']} data={avgByWeekday} yDomain={[0, 21]} label="Ø Strain" />
```

### Sparkline
```ts
interface SparklineProps { data: Array<number | null> | ChartPoint[]; dates?: ISODate[]; height?: number; color?: string; band?: { low: number | null; high: number | null } | null; showLast?: boolean; events?: EventRow[]; yDomain?: [number, number]; formatY?: (v: number) => string; unit?: string; ariaLabel?: string }
```
Kleine Verlaufslinie ohne Achsen (Standard 40 px hoch, `showLast` markiert den letzten Wert), `band` = Normalbereich als Hintergrund. Mit `dates` zeigt Tippen Datum und Wert.
```tsx
<Sparkline data={rows.map((r) => r.hrv_ms)} dates={rows.map((r) => r.date)} band={{ low: 55, high: 85 }} color="var(--rec-green)" unit=" ms" />
```

### StackedBar, ZoneBar
```ts
interface StackSegment { key: string; label: string; value: number; color: string; hint?: string }
interface StackedBarProps { data: StackSegment[]; height?: number; legend?: boolean; formatValue?: (v: number) => string; total?: number; ariaLabel?: string }   // formatValue Standard: fmtDurationShort (Minuten)
interface ZoneBarProps { zoneSeconds: number[] | null | undefined; includeZone0?: boolean; height?: number; legend?: boolean }
```
`StackedBar` = beliebige Anteile (Schlafphasen). `ZoneBar` = fertig für `zone_seconds` (Länge 6, Zone 1–5, optional Zone 0), zeigt "Keine Zonendaten." bei null/leer.
```tsx
<StackedBar data={[{ key: 'deep', label: 'Tief', value: row.sleep_deep_min ?? 0, color: SLEEP_STAGE_COLOR.deep }, …]} />
<ZoneBar zoneSeconds={activity.zone_seconds} />
```

### HalfGauge
```ts
interface HalfGaugeProps { value: number | null; max?: number; colorStops?: { at: number; color: string }[]; digits?: number; label?: string; color?: string; ariaLabel?: string }   // max Standard 3, digits Standard 1
```
```tsx
<HalfGauge value={row.stress_score} colorStops={STRESS_COLOR_STOPS} label={stressLevelLabel(row.stress_score)} />
```

### Heatmap
```ts
interface HeatCell { date: ISODate; value: number | null }
interface HeatmapProps { data: HeatCell[]; from: ISODate; to: ISODate; colorOf: (v: number | null) => string; formatValue?: (v: number) => string; maxCell?: number; legend?: { label: string; color: string }[]; ariaLabel?: string }
```
Kalenderraster (7 Zeilen Mo–So × Wochen), Zellgröße passt sich der Breite an (12 Monate passen auf ein Handy, `maxCell` Standard 28). `colorOf`: `recoveryHeatColor`, `strainHeatColor`, `sleepHeatColor` (`lib/zones.ts`).
```tsx
<Heatmap data={rows.map((r) => ({ date: r.date, value: r.strain }))} from={addDays(today, -111)} to={today} colorOf={strainHeatColor} formatValue={(v) => v.toFixed(1)} />
```

### EventMarkers, EventLegend, ChartFrame (für eigene Diagramme)
```ts
interface EventMarkersProps { events: EventRow[]; geo: Geo; domain: [ISODate, ISODate]; layer?: 'all' | 'back' | 'front'; selectedId?: string | null; onSelect?: (id: string | null) => void; minimal?: boolean }
EventLegend({ types?: readonly EventType[] })      // Legende der Ereignistypen mit Symbol + Farbe
interface ChartFrameProps { height: number; xDomain: [XVal, XVal]; yDomain: [number, number]; categories?: string[]; yTicks?; xTicks?; formatX?; formatY?; bands?: Band[]; events?: EventRow[]; minimal?: boolean; ariaLabel?: string; className?: string; padding?: Partial<{left:number;right:number;top:number;bottom:number}>; children: (geo: Geo) => ReactNode; anchors?: (geo: Geo) => Anchor[] }
```
`ChartFrame` misst die Breite, zeichnet Bänder, Gitter, Achsen, Marker und Tooltip; `children` bekommt die Geometrie (`geo.x(v)`, `geo.y(v)`, `geo.plotW`, `geo.binW`, …) und zeichnet die Datenmarken, `anchors` liefert die antippbaren Punkte. Hilfsfunktionen in `charts/util.ts` (`niceTicks`, `autoDomain`, `runs`, `linePath`, `areaPath`, `dateTicks`, `fmtHour`).

## 3. Hilfsmodule (`src/lib/`)

### format.ts – Anzeige (deutsch, Dezimalkomma, `null` → `–`)
`DASH`, `isNum(v)`, `fmtNum(v, digits=0)` (`1.234,5`), `fmtSigned(v, digits)` (`+3`, `-2`), `fmtInt`, `fmt1`, `fmtPct(v, digits=0)` (`72 %`), `fmtUnit(v, unit, digits)`, `fmtStrain(v)` (`12,4`), `fmtRange(a, b, digits)` (`10,5–13,5`), `fmtDistance(m)` (`5,2 km` / `800 m`),
`fmtDuration(min)` (`7:12 h`), `fmtDurationShort(min)` (unter 60 → `45 min`, sonst `1:05 h`), `fmtDurationSec(sec)` (Sekunden, wie `fmtDurationShort`), `fmtMinutes(min)` (`37 min`),
`fmtTimeOfDay(t)` (`"06:30:00"` → `06:30`), `fmtTime(iso)` (lokale Uhrzeit), `fmtDateTime(iso)`,
`fmtWeekdayShort/Long(date)`, `WEEKDAY_LABELS_SHORT` (Mo…So), `monthName(1..12)`, `fmtDayMonth(d)` (`29.11.`), `fmtDateShort(d)` (`So., 29.11.`), `fmtDateNumeric(d)` (`29.11.2026`), `fmtDateLong(d)`, `fmtMonthYear(d)`, `fmtMonthShort(d)`, `fmtDayLabel(d)` (`Heute`/`Gestern`/`Mo., 24.11.`), `fmtDateRange(from, to)`, `fmtDaysRelative(d, ref)` (`heute`/`morgen`/`in 3 Tagen`/`vor 3 Tagen`), `fmtAgo(iso)` (`vor 12 Min.`/`vor 2 Std.`), `hoursSince(iso)`.
```ts
fmtDuration(432) // "7:12 h"      fmtSigned(-2) // "-2"      fmtNum(null) // "–"
```

### dates.ts – Kalendertage als ISO-Strings (`'YYYY-MM-DD'`), Zeitzone der App
Tagesrechnung läuft rein in UTC (keine Sommerzeitfehler). Die App-Zeitzone (Standard `Europe/Berlin`) setzt `SettingsProvider` aus `settings.timezone`.
`setAppTimeZone(tz)`, `getAppTimeZone()`, `todayISO()`, `nowMinutesOfDay()`, `isISODate(s)`, `parseISODate(s)`, `makeISODate(y,m,d)`, `addDays(d, n)`, `diffDays(a, b)` (= b − a), `daysBetween(from, to)` (einschließlich), `weekdayIndex(d)` (Mo = 0), `startOfWeek/endOfWeek/startOfMonth/endOfMonth(d)`, `addMonths(d, n)`, `minDate/maxDate`,
`isoDateOf(iso)` (Zeitstempel → Tag in der App-Zeitzone), `minutesOfDay(iso)`, `hoursSinceLocalMidnight(iso, date)`, `zonedToISO(date, minutes)` (lokale Zeit → ISO-Zeitstempel), `tzOffsetMinutes(utcMs, tz)`, `timeOfDayToMinutes('06:30:00')`, `minutesToTimeOfDay(390)` (`'06:30:00'`).
```ts
const from = addDays(todayISO(), -29); const days = daysBetween(from, todayISO())   // 30 Tage
```

### zones.ts – Farben, Zonen, Beschriftungen (SPEC 5/6.4)
- Recovery: `recoveryZone(v)` (`'red'|'yellow'|'green'|null`; ≤ 33 rot, 34–66 gelb, ≥ 67 grün), `recoveryColor(v | zone)`, `RECOVERY_COLOR`, `RECOVERY_ZONE_LABEL`, `RECOVERY_ZONE_TEXT`, `RECOVERY_ZONE_STATE`, `RECOVERY_BANDS` (für `bands`).
- Strain: `strainZone(v)` (`light|moderate|high|all_out`), `strainZoneLabel(v)` (Leicht < 10 ≤ Moderat < 14 ≤ Hoch < 18 ≤ All Out), `STRAIN_ZONE_LABEL`, `STRAIN_ZONE_BOUNDS`, `STRAIN_BANDS`, `targetStatus(strain, low, high)` (`below|within|above`), `TARGET_STATUS_LABEL`, `STRAIN_COLOR`.
- Herzfrequenzzonen: `HR_ZONE_COLORS`, `HR_ZONE_LABELS`, `HR_ZONE_RANGES`, `HR_ZONE_BOUNDS_HRR`.
- Schlaf: `SLEEP_STAGE_COLOR`, `SLEEP_STAGE_LABEL` (`awake|light|deep|rem`), `SLEEP_COLOR`.
- Heatmaps: `strainHeatColor`, `sleepHeatColor`, `recoveryHeatColor`, `HEAT_EMPTY`.
- Stress: `stressLevel(score)` (`low|medium|high`), `stressLevelLabel`, `stressColor`, `STRESS_COLOR_STOPS`, `STRESS_LEVEL_LABEL/COLOR`.
- Health-Monitor: `HEALTH_METRICS`, `HEALTH_STATUS_COLOR`, `HEALTH_STATUS_LABEL`. Journal: `IMPACT_LABEL`, `IMPACT_COLOR`. Datenhinweise: `DATA_FLAG_TEXT` (Erklärtexte zu `data_flags`).
```ts
recoveryColor(72)        // "var(--rec-green)"        strainZoneLabel(15.2) // "Hoch"
```

### sleepPlanner.ts – Bettzeit-Rechner (SPEC 5.4, gleiche Formel wie der Sync)
`SLEEP_GOALS` (Ziel-Stufen 100/85/70 %), `EFFICIENCY_DEFAULT/MIN/MAX`, `clampEfficiency(e)`, `efficiencyFromNights(effs)` (Mittel der bis zu 14 jüngsten Werte 0–100, geteilt durch 100 und auf 0,80–0,98 geklemmt, sonst 0,90), `timeInBedMin(need, goalPct, eff)`, `bedtimeMinutes(wake, need, goalPct, eff)`, `bedtime(wake, need, goalPct, eff)` → `"HH:MM"`, `wakeTimeFor(settings, wakeDate)` (Mo–Fr / Wochenende), `planSleep(...)` → `{ bedtime, targetSleepMin, timeInBedMin }`.
```ts
bedtime('06:30:00', 480, 100, 0.92)   // "21:45"
```

### stats.ts, intraday.ts, eventTypes.ts, hooks.ts
- `stats.ts`: `mean`, `sd`, `sum`, `minOf`, `maxOf` (ignorieren `null`), `clamp`, `byDate(rows)` → `Map`, `dailySeries(rows, from, to, pick)` → `DayPoint[]` (`{x: ISODate, y: number|null}`, ein Punkt je Tag), `movingAverage(points, window=7, minCount=3)`, `lastValue(points)`.
- `intraday.ts`: `pickIntraday(rows, 'hr'|'stress'|'body_battery'|…)`, `intradayPoints(row, scale=1, until=24)` → `{x: Stunden 0–24, y}[]`, `sliceHours(points, fromH, toH)`.
- `eventTypes.ts`: `EVENT_TYPES`, `EVENT_TYPE_LABEL`, `EVENT_TYPE_COLOR`, `eventEnd(e)`, `eventCoversDate(e, d)`, `eventOverlaps(e, from, to)`, `eventRangeText(e)`, `eventRelativeText(e, ref)`.
- `hooks.ts`: `useAsync(fn, deps)` → `{ data, error, loading, reload }` (veraltete Antworten werden verworfen, alte Daten bleiben beim Neuladen), `useElementWidth()` → `[ref, width]`, `useMediaQuery(query)`, `useNow(everyMs=60000)`.

## 4. Styles (`src/styles/`)

`tokens.css` (Farben, Abstände `--sp-1…6`, Schriftgrößen `--fs-*`, Radien) wird zuerst geladen, dann `global.css` (Reset, Layout, Navigation), `components.css` (Komponenten), `screens.css` (Home/Login/Settings/More).
Nützliche Klassen: Layout `.stack` / `.stack-sm` / `.stack-lg`, `.row`, `.row-between`, `.row-wrap`, `.grow`, `.grid` (1 Spalte; mit `grid-2`/`grid-3` ab Tablet-Breite mehrspaltig), `.grid-tiles` (2 Spalten) / `.grid-tiles--3`, `.span-all`, `.divider`;
Text `.hero` (44 px), `.xl`, `.lg`, `.label` (Versalien), `.sm`, `.xs`, `.muted` (`--text-2`), `.faint` (`--text-3`), `.num` (Tabellenziffern, kein Umbruch), `.unit`, `.nowrap`, `.center`, `.sr-only`;
Bedienung `.btn` (+ `--secondary`, `--ghost`, `--danger`, `--block`, `--sm`, `--link`), `.iconbtn`, `.input`, `.select`, `.field` (+ `__label`, `__hint`), `.form-error`, `.form-ok`, `.list` / `.list__row` / `.list__icon` / `.list__text` / `.list__title` / `.list__sub`, `.skeleton`, `.prose`.
Breakpoint: **< 1024 px** untere Tab-Leiste, **≥ 1024 px** Seitenleiste (Shell). Die unteren 64 px + Safe-Area sind vom Shell-Padding reserviert.

## 5. Daten, Kontexte, Banner

```ts
import { useData } from '../data/DataContext.tsx'     // DataSource (Supabase oder Demo)
const data = useData()
```
`DataSource` (SPEC 6.2): `isDemo`, `getSession`, `signIn`, `signOut`, `getDailyRange(from, to)` (aufsteigend), `getIntraday(date)`, `getActivities(from, to)` (neueste zuerst), `getActivity(id)`, `getSettings`, `saveSettings(patch)`, `getJournalQuestions`, `upsertJournalQuestion(q)`, `getJournalEntries(from, to)`, `setJournalAnswer(date, questionId, answer|null)`, `getJournalImpacts`, `getEvents(from?, to?)` (überlappend), `saveEvent(e)`, `deleteEvent(id)`, `getLatestSyncRuns(limit)`, `getSyncState`, `getLatestProbe`.
Fehler sind `DataError` (`message` deutsch und anzeigbar, `kind`, `maybePaused` = "Supabase-Projekt evtl. pausiert"). Schreibzugriffe im Demo-Modus gelten nur im Speicher.
```tsx
const q = useAsync(() => data.getActivities(addDays(today, -90), today), [data])
await data.saveEvent({ label: 'Klausur', type: 'exam', start_date: '2026-12-10', end_date: null }); q.reload()
```
Weitere Kontexte (alle im `App`-Provider-Baum, Reihenfolge Data → Auth → Settings → Status):
- `useAuth()` (`app/AuthContext.tsx`) → `{ session: {email} | null | undefined, signIn, signOut }`.
- `useSettings()` (`app/SettingsContext.tsx`) → `{ settings: SettingsRow | null, loading, error, reload, save(patch) }`. Der Hook setzt auch die App-Zeitzone.
- `useSyncStatus()` (`app/StatusContext.tsx`) → `{ syncState, runs, loaded, error, reload }`.
- `useBanners()` → `BannerItem[]` (`{ id, tone: 'warn'|'alert', title, text?, action? }`), rote zuerst; rendert der Shell selbst.
- `useDataContext()` → `{ source, configMissing, enterDemo }`; `data/mode.ts`: `isDemoRequested()`, `leaveDemo()`.

Demo-Daten (`data/demoGenerator.ts`, `generateDemo(anchor, nowMs)`): deterministisch (Seed 20261129), 120 Tage bis heute, 5 Ereignisse, ~60 Aktivitäten, Journal, Health-Monitor, Sync-Läufe; absichtliche Lücken (ein fehlender Tag, `no_hrv`, `sleep_stages_missing`, `activities_fallback`) zum Testen der Leerzustände. HF-/Stress-/Körperbatterie-Verläufe nur für die letzten 14 Tage; der heutige Tag ist ab 18:00 abgeschnitten, Schlaf/Recovery des heutigen Tages sind vorhanden.

## 6. Neuen Bildschirm bauen (Schablone)

```tsx
// screens/Recovery.tsx – export default, Route steht schon in routes.tsx
import { useState } from 'react'
import { ApproxNote, Card, DateNav, Loadable, NoDataState, PageHeader, Ring } from '../components/index.ts'
import { useData } from '../data/DataContext.tsx'
import { addDays, todayISO } from '../lib/dates.ts'
import { useAsync } from '../lib/hooks.ts'
import { recoveryColor } from '../lib/zones.ts'

export default function Recovery() {
  const data = useData()
  const [date, setDate] = useState(todayISO())
  const q = useAsync(() => data.getDailyRange(addDays(date, -29), date), [data, date])
  return (
    <div className="stack">
      <PageHeader title="Recovery" back="/" />
      <DateNav date={date} onChange={setDate} />
      <Loadable q={q}>{(rows) => {
        const row = rows.find((r) => r.date === date)
        if (!row) return <NoDataState />
        return <Card title="Recovery"><Ring value={row.recovery} max={100} unit="%" color={recoveryColor(row.recovery)} /></Card>
      }}</Loadable>
      <ApproxNote topic="recovery" />
    </div>
  )
}
```
Prüfen: `npm run typecheck && npm run build`; Sichtprüfung mit `python3 tools/screenshots.py http://localhost:5173 shots recovery="#/recovery"` (Demo-Modus wird automatisch angehängt).
