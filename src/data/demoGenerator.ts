// Deterministische Demo-Daten (SPEC 6.6). PRNG mulberry32(20261129), 120 Tage bis `anchor` (Standard: heute).
// Die Werte werden hier mit denselben Formeln wie in SPEC Kapitel 5 gerechnet (nicht über Python), damit
// Recovery, Strain, Schlafleistung, Zonen, Baselines und Health-Flags zueinander passen. Gleicher Anker → gleiche Ausgabe.
//
// Aufbau: Es werden WARM_DAYS Vorlauftage + 120 Ausgabetage Tag für Tag simuliert (Schlaf → Physiologie → Recovery →
// Aktivitäten → Herzfrequenzreihe → Strain/Stress/Body Battery). Aus der Simulation entstehen alle Tabellen des Vertrags.
import type {
  ActivityRow,
  Baseline,
  DailyMetricsRow,
  DataFlag,
  EventRow,
  HealthFlag,
  HealthStatus,
  ImpactCategory,
  ISODate,
  IntradaySeriesRow,
  JournalEntryRow,
  JournalImpactRow,
  JournalQuestionRow,
  ProbeDumpRow,
  SettingsRow,
  SyncRunRow,
  SyncStateRow,
} from '../types/db.ts'
import { addDays, diffDays, todayISO, weekdayIndex, zonedToISO } from '../lib/dates.ts'
import { bedtime, wakeTimeFor } from '../lib/sleepPlanner.ts'
import { recoveryZone } from '../lib/zones.ts'

export const DEMO_SEED = 20261129
export const DEMO_DAYS = 120
const WARM_DAYS = 30
const TZ = 'Europe/Berlin'
export const DEMO_USER_ID = '00000000-0000-4000-8000-000000000001'

export interface DemoDataset {
  anchor: ISODate
  settings: SettingsRow
  daily: DailyMetricsRow[]
  intraday: IntradaySeriesRow[]
  activities: ActivityRow[]
  questions: JournalQuestionRow[]
  entries: JournalEntryRow[]
  impacts: JournalImpactRow[]
  events: EventRow[]
  syncRuns: SyncRunRow[]
  syncState: SyncStateRow
  probe: ProbeDumpRow
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const clamp = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v))
const r1 = (v: number): number => Math.round(v * 10) / 10
const mean = (a: number[]): number => a.reduce((s, v) => s + v, 0) / a.length
const sdSample = (a: number[]): number => {
  if (a.length < 2) return 0
  const m = mean(a)
  return Math.sqrt(a.reduce((s, v) => s + (v - m) ** 2, 0) / (a.length - 1))
}
const sdPop = (a: number[]): number => {
  if (a.length < 1) return 0
  const m = mean(a)
  return Math.sqrt(a.reduce((s, v) => s + (v - m) ** 2, 0) / a.length)
}
const uuid = (n: number): string => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`

// ---------- feste Parameter (angelehnt an ScoringConfig, SPEC Kapitel 5) ----------
const AGE = 18
const BASE_NEED = 480
const HR_MAX = 208 - 0.7 * AGE // Tanaka (settings.max_hr ist leer → automatisch)
const TRIMP_Y = 1.92 // male
const ZONE_BOUNDS = [0.5, 0.6, 0.7, 0.8, 0.9]
const ZONE_MID = [0.55, 0.65, 0.75, 0.85, 0.95]
const HR_STEP = 120
const ST_STEP = 180
const HR_SLOTS = 86400 / HR_STEP
const ST_SLOTS = 86400 / ST_STEP
/** Heute läuft der Tag noch: Verläufe enden fest um 18:00 (deterministisch, unabhängig von der Uhrzeit des Aufrufs). */
const TODAY_CUTOFF_MIN = 18 * 60

const QUESTIONS: { key: string; text: string }[] = [
  { key: 'alcohol', text: 'Alkohol getrunken?' },
  { key: 'late_caffeine', text: 'Koffein nach 14 Uhr?' },
  { key: 'screen_in_bed', text: 'Handy im Bett genutzt?' },
  { key: 'late_meal', text: 'Weniger als 2 Stunden vor dem Schlafen gegessen?' },
  { key: 'strength', text: 'Krafttraining gemacht?' },
  { key: 'felt_stressed', text: 'Gestresst gefühlt?' },
  { key: 'sick', text: 'Krank oder angeschlagen?' },
  { key: 'late_bed', text: 'Nach 23 Uhr ins Bett?' },
]
/** Einfluss einer Ja-Antwort am Tag d auf die Erholung am Folgetag (in Einheiten der latenten Bereitschaft). */
const ANSWER_EFFECT: Record<string, number> = {
  alcohol: -1.0,
  late_caffeine: -0.35,
  screen_in_bed: -0.2,
  late_meal: -0.3,
  strength: 0.3,
  felt_stressed: -0.45,
  sick: -1.0,
  late_bed: -0.25,
}

type ActType = 'strength_training' | 'running' | 'soccer'
interface SimActivity {
  type: ActType
  name: string
  startMin: number // Minuten seit lokaler Mitternacht (gerade)
  durMin: number // gerade, ganze Slots
  intensity: number // Ziel-%HRR (Mittel)
}
interface SimDay {
  i: number
  date: ISODate
  o: number // Tage relativ zum Anker (≤ 0)
  wd: number
  answers: Record<string, boolean>
  acts: SimActivity[]
  bedMin: number // relativ zur Mitternacht des Aufwachtags (negativ = Vorabend)
  wakeMin: number
  missing: boolean
  // Physiologie
  hrv: number | null
  rhr: number
  resp: number
  spo2Avg: number
  spo2Min: number
  asleep: number
  inBed: number
  light: number | null
  deep: number | null
  rem: number | null
  awake: number
  nap: number | null
  strainAdd: number
  need: number
  deficit: number
  debt: number
  perf: number
  recovery: number | null
  flags: DataFlag[]
  // Tagesverlauf
  hr: (number | null)[]
  trimp: number
  strain: number
  strainSource: 'hr_series' | 'activities_fallback'
  zoneSec: number[]
  stressSlots: (number | null)[]
  stressScore: number | null
  stressHighMin: number | null
  stressMu: number
  stressSigma: number
  bb: (number | null)[]
  bbMin: number
  bbMax: number
  bbCharged: number
  bbDrained: number
  vo2: number
  fallbackDay: boolean
  actRows: Omit<ActivityRow, 'zone_source'>[]
}

function generateEvents(anchor: ISODate): EventRow[] {
  const mk = (n: number, o: number, len: number, type: EventRow['type'], label: string, note: string | null): EventRow => ({
    id: uuid(100 + n),
    user_id: DEMO_USER_ID,
    start_date: addDays(anchor, o),
    end_date: len > 1 ? addDays(anchor, o + len - 1) : null,
    type,
    label,
    note,
    created_at: `${addDays(anchor, o - 3)}T10:00:00.000Z`,
  })
  return [
    mk(1, -75, 5, 'travel', 'Reise Madrid', 'Städtetrip mit der Familie'),
    mk(2, -50, 3, 'illness', 'Erkältung', 'Halsschmerzen, leichtes Fieber'),
    mk(3, -30, 1, 'competition', 'Hallenturnier', 'Zwei Spiele an einem Tag'),
    mk(4, -10, 1, 'exam', 'Klausur Mathe', null),
    // Zusätzlich (nicht in SPEC 6.6): kommendes Ereignis, damit die Marker-Hinweise auf Home sichtbar sind.
    mk(5, 2, 1, 'exam', 'Klausur Deutsch', null),
  ]
}

export function generateDemo(anchor: ISODate = todayISO(), nowMs: number = Date.now()): DemoDataset {
  const rng = mulberry32(DEMO_SEED)
  const randn = (): number => {
    const u1 = Math.max(rng(), 1e-9)
    const u2 = rng()
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2)
  }
  const N = WARM_DAYS + DEMO_DAYS
  const days: SimDay[] = []
  const events = generateEvents(anchor)
  const dateOf = (i: number): ISODate => addDays(anchor, i - (N - 1))
  const oOf = (i: number): number => i - (N - 1)

  // Sonderfälle (Offsets relativ zum Anker)
  const O_MISSING = -60
  const O_NO_HRV = -25
  const O_NO_STAGES = -45
  const O_FALLBACK = [-33, -71]
  const illnessDays = new Set([-50, -49, -48])
  const O_EXAM = -10
  const O_COMP = -30

  const nextBedAbs: number[] = [] // Bettzeit der Nacht NACH Tag i, relativ zur Mitternacht von Tag i+1
  const answersOf: Record<string, boolean>[] = []

  let lat = 0 // latente Bereitschaft (AR(1))
  let vo2 = 51.6
  let bbPrevEnd = 28
  const rhrHist: number[] = []
  const stAgg: { s: number; ss: number; n: number }[] = []

  for (let i = 0; i < N; i++) {
    const date = dateOf(i)
    const o = oOf(i)
    const wd = weekdayIndex(date)
    const prev = days[i - 1]
    const missing = o === O_MISSING

    // ---- 1. Aktivitäten planen ----
    const acts: SimActivity[] = []
    const inIllness = illnessDays.has(o) || illnessDays.has(o + 1)
    const traveling = o >= -75 && o <= -71
    const pAct = [0.62, 0.55, 0.62, 0.45, 0.55, 0.5, 0.4][wd]
    const wantAct = !inIllness && !missing && (traveling ? rng() < 0.2 : rng() < pAct)
    const plan = (type: ActType, startMin: number, durMin: number, intensity: number): void => {
      const names: Record<ActType, string> = {
        strength_training: 'Krafttraining',
        running: 'Laufen',
        soccer: 'Fußball',
      }
      acts.push({ type, name: names[type], startMin: Math.round(startMin / 2) * 2, durMin: Math.round(durMin / 2) * 2, intensity })
    }
    if (o === O_COMP) {
      plan('soccer', 10 * 60 + 20, 56, 0.88)
      plan('soccer', 15 * 60, 60, 0.91)
    } else if (o === 0) {
      plan('strength_training', 16 * 60 + 30, 56, 0.54)
    } else if (o === -1) {
      plan('running', 17 * 60, 46, 0.8)
    } else if (wantAct) {
      const roll = rng()
      const soccerBias = wd === 1 || wd === 3 || wd === 5 ? 0.15 : 0
      if (roll < 0.42 - soccerBias) plan('strength_training', 16 * 60 + Math.floor(rng() * 6) * 15, 52 + rng() * 24, 0.5 + rng() * 0.08)
      else if (roll < 0.72 - soccerBias * 0.5) plan('running', (wd >= 5 ? 9 * 60 + 30 : 17 * 60 + 15) + Math.floor(rng() * 4) * 15, 34 + rng() * 26, 0.74 + rng() * 0.14)
      else plan('soccer', (wd >= 5 ? 11 * 60 : 18 * 60) + Math.floor(rng() * 3) * 15, 66 + rng() * 24, 0.64 + rng() * 0.14)
    }

    // ---- 2. Antworten (Verhalten an Tag i) und Bettzeit der folgenden Nacht ----
    const answers: Record<string, boolean> = {}
    const p = (x: number): boolean => rng() < x
    const examEve = o === O_EXAM - 1
    const examWeek = o >= O_EXAM - 4 && o <= O_EXAM
    answers.alcohol = !inIllness && !examEve && p(wd === 4 || wd === 5 ? 0.35 : 0.06)
    answers.late_caffeine = p(0.3)
    answers.screen_in_bed = p(0.55)
    answers.late_meal = p(0.3)
    answers.strength = acts.some((a) => a.type === 'strength_training')
    answers.felt_stressed = examEve || o === O_EXAM ? true : p(examWeek ? 0.6 : 0.2)
    answers.sick = illnessDays.has(o)
    const lateBed = examEve ? true : p(wd === 4 || wd === 5 ? 0.75 : 0.2)
    answers.late_bed = lateBed
    answersOf.push(answers)
    const bedNextRaw = lateBed
      ? (wd === 4 || wd === 5 ? rng() * 60 : -50 + rng() * 55) // Fr/Sa-Nächte nach Mitternacht
      : -(95 + rng() * 45) // 21:40–22:25 (Minuten relativ zu 24:00)
    nextBedAbs.push(bedNextRaw)

    // ---- 3. Nacht, die am Morgen von Tag i endet ----
    const weekendMorning = wd >= 5
    let wakeMin = weekendMorning ? clamp(7 * 60 + 50 + randn() * 25, 440, 530) : clamp(6 * 60 + 30 + randn() * 7, 380, 410)
    if (traveling) wakeMin = clamp(wakeMin + 60, 420, 600)
    let bedMin = i === 0 ? -80 : nextBedAbs[i - 1]
    const eff = clamp(0.93 + 0.02 * randn(), 0.88, 0.96)
    if (o === 0) {
      bedMin = -75
      wakeMin = 7 * 60 + 20
    }
    let inBed = wakeMin - bedMin
    let asleep = Math.round(inBed * eff)
    if (asleep < 392) {
      asleep = 392 + Math.floor(rng() * 25)
      inBed = Math.round(asleep / eff)
      bedMin = wakeMin - inBed
    }
    if (asleep > 506) {
      asleep = 500 + Math.floor(rng() * 6)
      inBed = Math.round(asleep / eff)
      bedMin = wakeMin - inBed
    }
    inBed = Math.round(wakeMin - bedMin)
    if (i > 0) {
      answersOf[i - 1].late_bed = bedMin >= -60
      nextBedAbs[i - 1] = bedMin
    }
    const awakeMin = inBed - asleep
    const pd = clamp(0.175 + 0.025 * randn(), 0.12, 0.23)
    const pr = clamp(0.225 + 0.025 * randn(), 0.17, 0.28)
    const deep = Math.round(asleep * pd)
    const rem = Math.round(asleep * pr)
    const light = asleep - deep - rem
    const stagesMissing = o === O_NO_STAGES

    // ---- 4. Latente Bereitschaft → Messwerte ----
    let effect = 0
    if (prev) {
      effect -= 0.1 * (prev.strain - 10)
      for (const q of QUESTIONS) if (answersOf[i - 1][q.key]) effect += ANSWER_EFFECT[q.key]
      effect += 0.45 * ((asleep - 440) / 60)
    }
    if (o === O_EXAM) effect -= 0.4
    if (o >= O_COMP + 1 && o <= O_COMP + 2) effect -= 0.5 // Muskelkater/Erschöpfung nach dem Turnier
    lat = 0.35 * lat + 0.35 * randn() + effect
    if (o === 0) lat = 0.95
    if (o === -1) lat = -0.1
    if (illnessDays.has(o)) lat = -2.3
    else if (illnessDays.has(o - 1)) lat = Math.min(lat, -1.2)
    lat = clamp(lat, -2.6, 2.2)

    const fitness = 0.06 * Math.sin(i / 38)
    const zH = clamp(0.8 * lat + 0.3 * randn(), -3.2, 2.6)
    let hrv: number | null = Math.exp(Math.log(70) + fitness + 0.17 * zH)
    hrv = r1(clamp(hrv, 30, 140))
    const sick = illnessDays.has(o) || illnessDays.has(o - 1)
    let rhrF = 52.2 - 0.35 * fitness * 20 - 1.35 * (0.65 * lat + 0.5 * randn()) + (sick ? 3.5 : 0)
    rhrF = clamp(rhrF, 47.6, sick ? 63 : 57.4)
    const rhr = Math.round(rhrF)
    const resp = r1(clamp(14.6 - 0.25 * lat + 0.4 * randn() + (sick ? 1.4 : 0), 12.5, 19))
    const spo2Avg = r1(clamp(96.3 + 0.3 * randn() - (sick ? 1.4 : 0), 92, 98.5))
    const spo2Min = r1(clamp(spo2Avg - 3.2 - Math.abs(0.9 * randn()), 86, 97))

    const nap = !missing && rng() < 0.08 ? 20 + Math.floor(rng() * 4) * 5 : null

    // ---- 5. Schlafbedarf / Schlafleistung (SPEC 5.4) ----
    const strainPrev = prev ? prev.strain : 8
    const strainAdd = Math.min(45, Math.max(0, strainPrev - 10) * 4)
    const def = (k: number): number => (days[i - k] && !days[i - k].missing ? days[i - k].deficit : 0)
    const debt = Math.min(90, 0.5 * def(1) + 0.3 * def(2) + 0.2 * def(3))
    const napCredit = prev && prev.nap ? Math.min(60, prev.nap) : 0
    const need = Math.round(BASE_NEED + strainAdd + debt - napCredit)
    const deficit = Math.max(0, BASE_NEED + strainAdd - asleep)
    const perf = Math.min(100, Math.round((100 * asleep) / need))

    // ---- 6. Recovery (SPEC 5.2) mit Baseline der letzten 14 Tage ----
    const flags: DataFlag[] = ['max_hr_estimated']
    const noHrv = o === O_NO_HRV
    const hrvVal = noHrv ? null : hrv
    if (noHrv) flags.push('no_hrv')
    if (stagesMissing) flags.push('sleep_stages_missing')
    const win = (sel: (d: SimDay) => number | null, n: number): number[] => {
      const out: number[] = []
      for (let k = 1; k <= n; k++) {
        const d = days[i - k]
        if (!d || d.missing) continue
        const v = sel(d)
        if (v !== null && Number.isFinite(v)) out.push(v)
      }
      return out
    }
    const W = 14
    const hLn = win((d) => (d.hrv === null || d.flags.includes('no_hrv') ? null : Math.log(d.hrv)), W)
    const rH = win((d) => d.rhr, W)
    const sR = win((d) => d.resp, W)
    const mHrv = hLn.length ? mean(hLn) : 0
    const sHrv = Math.max(sdSample(hLn), 0.05)
    const mRhr = rH.length ? mean(rH) : 0
    const sRhr = Math.max(sdSample(rH), 1.5)
    const mResp = sR.length ? mean(sR) : 0
    const sResp = Math.max(sdSample(sR), 0.3)
    let recovery: number | null = null
    if (!missing && rH.length >= 4) {
      let num = 0
      let den = 0
      if (hrvVal !== null && hLn.length >= 4) {
        num += 0.55 * clamp((Math.log(hrvVal) - mHrv) / sHrv, -3, 3)
        den += 0.55
      }
      num += 0.25 * clamp(-(rhr - mRhr) / sRhr, -3, 3)
      den += 0.25
      num += 0.05 * clamp(-(resp - mResp) / sResp, -3, 3)
      den += 0.05
      num += 0.15 * clamp((perf - 85) / 15, -3, 3)
      den += 0.15
      const C = num / den
      recovery = clamp(Math.round(1 + 98 / (1 + Math.exp(-1.2 * (C + 0.2)))), 1, 99)
    }
    if (rH.length < 7) flags.push(rH.length < 4 ? 'baseline_insufficient' : 'baseline_provisional')

    rhrHist.push(rhr)
    const rhr14 = mean(rhrHist.slice(-14))

    // ---- 7. Herzfrequenzreihe des Tages (120 s) ----
    const nextBedRel = nextBedAbs[i] // relativ zur Mitternacht von Tag i+1
    const sleepAfter = nextBedRel < 0 ? 1440 + nextBedRel : 99999
    const sleepFrom = Math.max(0, bedMin)
    const hr: (number | null)[] = new Array<number | null>(HR_SLOTS).fill(null)
    const isSleepMin = (m: number): boolean => (m >= sleepFrom && m < wakeMin) || m >= sleepAfter
    const walk: { s: number; e: number; add: number }[] = []
    const nWalk = traveling ? 6 : 2 + Math.floor(rng() * 3)
    for (let k = 0; k < nWalk; k++) {
      const s = 8 * 60 + Math.floor(rng() * 12 * 60)
      walk.push({ s, e: s + 12 + Math.floor(rng() * 24), add: 24 + rng() * 14 + (traveling ? 6 : 0) })
    }
    let noise = 0
    const stressOff = clamp(2.6 * randn() - 1.1 * lat + (answers.felt_stressed ? 3 : 0), -8, 8)
    const gapStart = rng() < 0.12 ? 9 * 60 + Math.floor(rng() * 8 * 60) : -1
    const gapLen = 30 + Math.floor(rng() * 30)
    const cutoff = o === 0 ? TODAY_CUTOFF_MIN : 1440
    const rhrUse = rhr14
    for (let j = 0; j < HR_SLOTS; j++) {
      const m = j * 2 + 1
      noise = 0.75 * noise + 2.6 * randn()
      let v: number
      if (isSleepMin(m)) {
        v = rhr + 2.3 + 1.9 * Math.sin((2 * Math.PI * j) / 46) + 0.8 * noise
      } else {
        const circ = 10.5 + 5 * Math.sin(Math.PI * clamp((m - 420) / 840, 0, 1))
        v = rhr + circ + noise + stressOff
        for (const w of walk) if (m >= w.s && m < w.e) v += w.add * Math.sin((Math.PI * (m - w.s)) / (w.e - w.s)) ** 0.5
      }
      for (const a of acts) {
        if (m >= a.startMin && m < a.startMin + a.durMin) {
          const t = m - a.startMin
          const ramp = clamp(t / (a.type === 'running' ? 7 : 9), 0.15, 1)
          let hrr = a.intensity
          if (a.type === 'strength_training') hrr += 0.12 * Math.sin((2 * Math.PI * t) / 7.5) - 0.04 * (t > a.durMin - 6 ? 1 : 0)
          else if (a.type === 'running') hrr += 0.05 * Math.sin((2 * Math.PI * t) / 25) + 0.0016 * t - (t > a.durMin - 5 ? 0.12 : 0)
          else hrr += 0.14 * Math.sin((2 * Math.PI * t) / 11) - (Math.abs(t - a.durMin / 2) < 4 ? 0.3 : 0)
          hrr = clamp(hrr * ramp + 0.03 * randn(), 0.2, 0.97)
          v = rhrUse + hrr * (HR_MAX - rhrUse)
        }
      }
      let val: number | null = Math.round(clamp(v, 40, 198))
      if (m >= cutoff || missing) val = null
      if (gapStart >= 0 && m >= gapStart && m < gapStart + gapLen && cutoff === 1440) val = null
      hr[j] = val
    }

    // Strain / TRIMP / Zonen (SPEC 5.3)
    const hrrOf = (h: number): number => clamp((h - rhr14) / (HR_MAX - rhr14), 0, 1)
    const slotTrimp = (j: number): number => {
      const h = hr[j]
      if (h === null) return 0
      const x = hrrOf(h)
      return x >= 0.25 ? (HR_STEP / 60) * x * 0.64 * Math.exp(TRIMP_Y * x) : 0
    }
    const zoneOf = (x: number): number => (x < ZONE_BOUNDS[0] ? 0 : x < ZONE_BOUNDS[1] ? 1 : x < ZONE_BOUNDS[2] ? 2 : x < ZONE_BOUNDS[3] ? 3 : x < ZONE_BOUNDS[4] ? 4 : 5)
    let trimp = 0
    const zoneSec = [0, 0, 0, 0, 0, 0]
    let validSlots = 0
    for (let j = 0; j < HR_SLOTS; j++) {
      const h = hr[j]
      if (h === null) continue
      validSlots++
      trimp += slotTrimp(j)
      const z = zoneOf(hrrOf(h))
      const m = j * 2 + 1
      if (z === 0 && isSleepMin(m)) continue
      zoneSec[z] += HR_STEP
    }
    const fallbackDay = O_FALLBACK.includes(o)
    let strainSource: 'hr_series' | 'activities_fallback' = 'hr_series'
    if (fallbackDay) {
      strainSource = 'activities_fallback'
      flags.push('no_hr_series')
    }
    if (!fallbackDay && validSlots < 240 && !missing && o !== 0) flags.push('hr_series_sparse')

    // Aktivitäten-Zeilen
    const actRows: Omit<ActivityRow, 'zone_source'>[] = []
    const actTrimps: number[] = []
    acts.forEach((a, k) => {
      const j0 = a.startMin / 2
      const nSlots = a.durMin / 2
      const zs = [0, 0, 0, 0, 0, 0]
      let tr = 0
      let sum = 0
      let cnt = 0
      let mx = 0
      for (let j = j0; j < j0 + nSlots; j++) {
        const h = hr[j]
        if (h === null) continue
        zs[zoneOf(hrrOf(h))] += HR_STEP
        tr += slotTrimp(j)
        sum += h
        cnt++
        mx = Math.max(mx, h)
      }
      const avg = cnt ? Math.round(sum / cnt) : null
      const distance =
        a.type === 'running' ? Math.round(a.durMin * (160 + 14 * randn()) / 1) : a.type === 'soccer' ? Math.round(a.durMin * (80 + 8 * randn())) : null
      const kcal = Math.round(a.durMin * (avg ? (avg - 60) * 0.07 + 2 : 6))
      if (fallbackDay) {
        tr = 0
        for (let z = 1; z <= 5; z++) tr += (zs[z] / 60) * ZONE_MID[z - 1] * 0.64 * Math.exp(TRIMP_Y * ZONE_MID[z - 1])
      }
      actTrimps.push(tr)
      actRows.push({
        user_id: DEMO_USER_ID,
        garmin_activity_id: 14_000_000_000 + i * 10 + k,
        date,
        start_at: zonedToISO(date, a.startMin, TZ),
        name: a.name,
        type_key: a.type,
        duration_s: a.durMin * 60,
        avg_hr: avg,
        max_hr: cnt ? Math.min(199, Math.round(mx + 3 + rng() * 5)) : null,
        kcal,
        distance_m: distance,
        zone_seconds: zs,
        trimp: Math.round(tr * 10) / 10,
        strain_activity: Math.min(21, r1(5.2 * Math.log(1 + tr / 10))),
        strain_share_pct: 0,
        raw_updated_at: zonedToISO(date, 23 * 60 + 30, TZ),
      })
    })
    let zoneSecOut = zoneSec
    if (fallbackDay) {
      trimp = 15 + actTrimps.reduce((s, v) => s + v, 0)
      zoneSecOut = [0, 0, 0, 0, 0, 0]
      for (const a of actRows) for (let z = 1; z <= 5; z++) zoneSecOut[z] += a.zone_seconds![z]
    }
    const strain = missing ? 0 : Math.min(21, r1(5.2 * Math.log(1 + trimp / 10)))
    for (let k = 0; k < actRows.length; k++) {
      actRows[k].strain_share_pct = trimp > 0 ? r1(Math.min(100, (100 * actTrimps[k]) / trimp)) : 0
    }

    // ---- 8. Stress (SPEC 5.6): Quelle B (HF − Ruhepuls) gegen 14-Tage-Baseline ----
    const stX: (number | null)[] = new Array<number | null>(ST_SLOTS).fill(null)
    let sS = 0
    let sSS = 0
    let sN = 0
    for (let t = 0; t < ST_SLOTS; t++) {
      const m = t * 3 + 1.5
      if (isSleepMin(m) || m >= cutoff) continue
      if (acts.some((a) => m >= a.startMin && m < a.startMin + a.durMin)) continue
      const h = hr[Math.floor(m / 2)]
      if (h === null) continue
      const x = h - rhr
      stX[t] = x
      sS += x
      sSS += x * x
      sN++
    }
    stAgg.push({ s: sS, ss: sSS, n: sN })
    let bS = 0
    let bSS = 0
    let bN = 0
    for (let k = 1; k <= 14; k++) {
      const a = stAgg[stAgg.length - 1 - k]
      if (a) {
        bS += a.s
        bSS += a.ss
        bN += a.n
      }
    }
    const stMu = bN > 50 ? bS / bN : 14
    const stSigma = Math.max(bN > 50 ? Math.sqrt(Math.max(bSS / bN - stMu * stMu, 0)) : 9, 3)
    const stressSlots: (number | null)[] = stX.map((x) => (x === null ? null : Math.round(clamp(1 + (x - stMu) / stSigma, 0, 3) * 100)))
    const stValid = stressSlots.filter((v): v is number => v !== null)
    const stressScore = stValid.length > 20 && !missing ? r1(mean(stValid) / 100) : null
    const stressHighMin = stValid.length > 20 && !missing ? stValid.filter((v) => v >= 200).length * 3 : null

    // ---- 9. Body Battery (180 s) ----
    const wakeBB = Math.round(clamp(40 + 0.46 * (recovery ?? 55) + 0.22 * (perf - 80) + 3 * randn(), 28, 100))
    const bb: (number | null)[] = new Array<number | null>(ST_SLOTS).fill(null)
    const sleepStartBB = bedMin < 0 ? bbPrevEnd + ((wakeBB - bbPrevEnd) * (-bedMin)) / Math.max(1, wakeMin - bedMin) : bbPrevEnd
    let level = bedMin < 0 ? sleepStartBB : bbPrevEnd
    let minBB = 100
    let bbEndOfDay = wakeBB
    const rhrSlot = rhr
    for (let t = 0; t < ST_SLOTS; t++) {
      const m = t * 3 + 1.5
      if (m >= cutoff || missing) break
      if (m < sleepFrom && bedMin > 0) {
        level = Math.max(5, level - 0.05)
      } else if (m < wakeMin) {
        const from = Math.max(0, bedMin)
        const start = bedMin < 0 ? sleepStartBB : level
        level = start + ((wakeBB - start) * (m - from)) / Math.max(1, wakeMin - from)
      } else if (m >= sleepAfter) {
        // Nachtschlaf nach diesem Tag: Wert bleibt (Aufladung gehört zum nächsten Tag)
      } else {
        const h = hr[Math.floor(m / 2)]
        const actv = acts.some((a) => m >= a.startMin && m < a.startMin + a.durMin)
        const hv = h === null ? rhrSlot + 12 : h
        level = Math.max(5, level - (0.05 + 0.006 * Math.max(0, hv - rhrSlot - 4) * (actv ? 1.2 : 1)))
        minBB = Math.min(minBB, level)
        bbEndOfDay = level
      }
      bb[t] = Math.round(level)
    }
    const bbValid = bb.filter((v): v is number => v !== null)
    const bbMax = bbValid.length ? Math.max(...bbValid) : wakeBB
    const bbMinV = bbValid.length ? Math.min(...bbValid) : wakeBB
    const bbCharged = Math.round(wakeBB - (bedMin < 0 ? bbPrevEnd : (bb[0] ?? bbPrevEnd)))
    const bbDrained = Math.round(wakeBB - (o === 0 ? bbEndOfDay : minBB < 100 ? minBB : wakeBB))
    if (!missing && o !== 0) bbPrevEnd = Math.round(bbEndOfDay)
    else if (o === 0) bbPrevEnd = Math.round(bbEndOfDay)

    // VO2max (Garmin aktualisiert nach Läufen)
    if (acts.some((a) => a.type === 'running') && rng() < 0.6) vo2 += 0.1
    else if (rng() < 0.02) vo2 -= 0.1

    days.push({
      i, date, o, wd, answers, acts, bedMin, wakeMin, missing,
      hrv: hrvVal, rhr, resp, spo2Avg, spo2Min,
      asleep, inBed, light: stagesMissing ? null : light, deep: stagesMissing ? null : deep, rem: stagesMissing ? null : rem,
      awake: awakeMin, nap, strainAdd, need, deficit, debt, perf, recovery, flags,
      hr, trimp, strain, strainSource, zoneSec: zoneSecOut,
      stressSlots, stressScore, stressHighMin, stressMu: stMu, stressSigma: stSigma,
      bb, bbMin: bbMinV, bbMax, bbCharged, bbDrained,
      vo2: r1(vo2), fallbackDay, actRows,
    })
  }

  // ===================== Zeilen bauen =====================
  const out0 = WARM_DAYS
  const settings: SettingsRow = {
    user_id: DEMO_USER_ID,
    age: AGE,
    sex: 'male',
    max_hr: null,
    base_sleep_need_min: BASE_NEED,
    wake_time_weekday: '06:30:00',
    wake_time_weekend: '08:30:00',
    sleep_goal_pct: 100,
    garmin_key_expires_on: addDays(anchor, 10),
    baseline_window_days: 14,
    timezone: TZ,
    updated_at: `${addDays(anchor, -118)}T09:00:00.000Z`,
  }

  const daily: DailyMetricsRow[] = []
  const intraday: IntradaySeriesRow[] = []
  const activities: ActivityRow[] = []
  const lastRecovery = (i: number): number | null => {
    for (let k = 0; k <= 2; k++) {
      const d = days[i - k]
      if (d && d.recovery !== null) return d.recovery
    }
    return null
  }
  const healthFor = (
    i: number,
    key: HealthFlag['metric'],
    value: number | null,
    sel: (d: SimDay) => number | null,
    transform: (v: number) => number,
    floor: number,
    dir: 1 | -1,
  ): HealthFlag => {
    const hist: number[] = []
    for (let k = 1; k <= 30; k++) {
      const d = days[i - k]
      if (!d || d.missing) continue
      const v = sel(d)
      if (v !== null) hist.push(transform(v))
    }
    if (value === null || hist.length < 7) return { metric: key, value, low: null, high: null, status: 'insufficient', z: null }
    const mu = mean(hist)
    const sg = Math.max(sdSample(hist), floor)
    const x = transform(value)
    const z = (x - mu) / sg
    const inv = key === 'hrv' ? Math.exp : (v: number) => v
    const low = inv(mu - 2 * sg)
    const high = inv(mu + 2 * sg)
    const bad = dir * z > 2
    let status: HealthStatus = bad ? (Math.abs(z) > 3 ? 'alert' : 'warn') : 'ok'
    if (key === 'spo2' && value < 90) status = 'alert'
    const rd = (v: number): number => (key === 'resting_hr' ? Math.round(v) : r1(v))
    return { metric: key, value: rd(value), low: rd(low), high: rd(high), status, z: Math.round(z * 100) / 100 }
  }

  for (let i = out0; i < N; i++) {
    const d = days[i]
    if (d.missing) continue
    const o = d.o
    const flags = [...d.flags]
    const w = (k: number): SimDay[] => days.slice(Math.max(0, i - k + 1), i + 1).filter((x) => !x.missing)
    const hrvWeek = w(7).map((x) => x.hrv).filter((v): v is number => v !== null)
    const hrvWeekly = hrvWeek.length ? r1(mean(hrvWeek)) : null
    const ratio = d.hrv !== null && hrvWeekly ? d.hrv / hrvWeekly : null
    const hrvStatus = ratio === null ? null : ratio < 0.8 ? 'LOW' : ratio < 0.92 || ratio > 1.15 ? 'UNBALANCED' : 'BALANCED'
    const vo2d = d.vo2
    const steps = Math.round(clamp(
      6200 + 1900 * (d.wd >= 5 ? 0.3 : 0) + d.acts.reduce((s, a) => s + (a.type === 'running' ? a.durMin * 150 : a.type === 'soccer' ? a.durMin * 85 : a.durMin * 35), 0) + 1500 * Math.sin(i * 1.7) + (o >= -75 && o <= -71 ? 6500 : 0),
      2500, 26000,
    ) * (o === 0 ? 0.62 : 1))
    const actRowsOfDay = d.acts.length
    const actKcal = days[i].acts.reduce((s, a) => s + a.durMin * 7, 0)
    const hist = days.slice(Math.max(0, i - 3), i + 1).filter((x) => !x.missing)

    // Konsistenz (SPEC 5.4): Nächte D−3 … D, mind. 3
    let consistency: number | null = null
    if (hist.length >= 3) {
      const bedS = hist.map((x) => 720 + x.bedMin)
      const wakeS = hist.map((x) => 720 + x.wakeMin)
      consistency = clamp(Math.round(100 - ((sdPop(bedS) + sdPop(wakeS)) / 2) * (100 / 90)), 0, 100)
    }
    const eff = Math.round((100 * d.asleep) / d.inBed)
    const restorative = d.deep !== null && d.rem !== null ? Math.round((100 * (d.deep + d.rem)) / d.asleep) : null

    // Coaching (SPEC 5.5)
    const recForTarget = lastRecovery(i) ?? 50
    const targetMid = 6 + 0.12 * recForTarget
    // Schlafbedarf heute Nacht
    const strainAddTonight = Math.min(45, Math.max(0, d.strain - 10) * 4)
    const dk = (k: number): number => (days[i - k] && !days[i - k].missing ? days[i - k].deficit : 0)
    const debtTonight = Math.min(90, 0.5 * d.deficit + 0.3 * dk(1) + 0.2 * dk(2))
    const needTonight = Math.round(BASE_NEED + strainAddTonight + debtTonight - Math.min(60, d.nap ?? 0))
    const effNights = days.slice(Math.max(0, i - 13), i + 1).filter((x) => !x.missing).map((x) => (100 * x.asleep) / x.inBed)
    const effPlan = clamp(mean(effNights) / 100, 0.8, 0.98)
    const wakeTomorrow = wakeTimeFor(settings, addDays(d.date, 1))
    const bedRec = `${bedtime(wakeTomorrow, needTonight, settings.sleep_goal_pct, effPlan)}:00`

    // Health (SPEC 5.7)
    const hf = [
      healthFor(i, 'hrv', d.hrv, (x) => (x.flags.includes('no_hrv') ? null : x.hrv), Math.log, 0.08, -1),
      healthFor(i, 'resting_hr', d.rhr, (x) => x.rhr, (v) => v, 2.0, 1),
      healthFor(i, 'respiration', d.resp, (x) => x.resp, (v) => v, 0.5, 1),
      healthFor(i, 'spo2', d.spo2Avg, (x) => x.spo2Avg, (v) => v, 1.0, -1),
    ]
    const assessed = hf.filter((f) => f.status !== 'insufficient')
    const nWarn = assessed.filter((f) => f.status === 'warn').length
    const healthStatus: HealthStatus = !assessed.length
      ? 'insufficient'
      : assessed.some((f) => f.status === 'alert') || nWarn >= 2
        ? 'alert'
        : nWarn === 1
          ? 'warn'
          : 'ok'

    // Healthspan-Light (SPEC 5.8)
    const win30 = days.slice(Math.max(0, i - 29), i + 1).filter((x) => !x.missing)
    let hsScore: number | null = null
    let hsAge: number | null = null
    if (win30.length >= 14) {
      const subs: number[] = []
      subs.push(win30.filter((x) => x.asleep >= 420 && x.asleep <= 540).length / win30.length)
      const cons: number[] = []
      for (let k = 0; k < win30.length; k++) {
        const idx = days.indexOf(win30[k])
        const h4 = days.slice(Math.max(0, idx - 3), idx + 1).filter((x) => !x.missing)
        if (h4.length >= 3) cons.push(100 - ((sdPop(h4.map((x) => 720 + x.bedMin)) + sdPop(h4.map((x) => 720 + x.wakeMin))) / 2) * (100 / 90))
      }
      if (cons.length) subs.push(clamp((mean(cons) - 50) / 40, 0, 1))
      const stepsAvg = mean(win30.map((x) => 6200 + x.acts.reduce((s, a) => s + a.durMin * 70, 0)))
      subs.push(clamp((stepsAvg - 2000) / 6000, 0, 1))
      const weeks = win30.length / 7
      subs.push(Math.min(1, win30.reduce((s, x) => s + x.zoneSec[1] + x.zoneSec[2] + x.zoneSec[3], 0) / 60 / weeks / 150))
      subs.push(Math.min(1, win30.reduce((s, x) => s + x.zoneSec[4] + x.zoneSec[5], 0) / 60 / weeks / 75))
      subs.push(clamp((75 - mean(win30.map((x) => x.rhr))) / 25, 0, 1))
      subs.push(clamp((vo2d - 35) / 20, 0, 1))
      const S = mean(subs)
      const delta = S >= 0.6 ? (-6 * (S - 0.6)) / 0.4 : (10 * (0.6 - S)) / 0.6
      hsScore = Math.round(S * 100) / 100
      hsAge = r1(AGE + delta)
    }

    const baseline: Baseline = {
      days: Math.min(14, days.slice(Math.max(0, i - 14), i).filter((x) => !x.missing).length),
      hrv_ln_mean: null,
      hrv_ln_sd: null,
      rhr_mean: null,
      rhr_sd: null,
      resp_mean: null,
      resp_sd: null,
      stress_mean: Math.round(d.stressMu * 10) / 10,
      stress_sd: Math.round(d.stressSigma * 10) / 10,
    }
    {
      const prior = days.slice(Math.max(0, i - 14), i).filter((x) => !x.missing)
      const hl = prior.filter((x) => x.hrv !== null && !x.flags.includes('no_hrv')).map((x) => Math.log(x.hrv as number))
      const rr = prior.map((x) => x.rhr)
      const rs = prior.map((x) => x.resp)
      if (hl.length) {
        baseline.hrv_ln_mean = Math.round(mean(hl) * 1000) / 1000
        baseline.hrv_ln_sd = Math.round(Math.max(sdSample(hl), 0.05) * 1000) / 1000
      }
      baseline.rhr_mean = r1(mean(rr))
      baseline.rhr_sd = r1(Math.max(sdSample(rr), 1.5))
      baseline.resp_mean = r1(mean(rs))
      baseline.resp_sd = r1(Math.max(sdSample(rs), 0.3))
    }

    const sleepStartISO = zonedToISO(d.date, d.bedMin, TZ)
    const sleepEndISO = zonedToISO(d.date, d.wakeMin, TZ)
    const quality = d.deep !== null && d.rem !== null ? (100 * (d.deep + d.rem)) / d.asleep : 38
    const garminSleep = Math.round(clamp(20 + 0.45 * d.perf + 0.65 * quality + 2.5 * Math.sin(i * 2.3), 40, 98))
    const dayEnd = o === 0 ? new Date(nowMs).toISOString() : zonedToISO(d.date, 23 * 60 + 45, TZ)
    const scoredAt = o === 0 ? new Date(nowMs - 2 * 3600000).toISOString() : zonedToISO(addDays(d.date, 1), 4 * 60 + 41, TZ)

    daily.push({
      user_id: DEMO_USER_ID,
      date: d.date,
      resting_hr: d.rhr,
      hrv_ms: d.hrv,
      hrv_weekly_avg_ms: hrvWeekly,
      hrv_status: hrvStatus,
      respiration_rate: d.resp,
      spo2_avg: d.spo2Avg,
      spo2_min: d.spo2Min,
      steps,
      distance_m: Math.round(steps * 0.74),
      active_kcal: Math.round(330 + actKcal * 0.85 + steps * 0.012 + (actRowsOfDay ? 0 : 0)),
      body_battery_min: Math.round(d.bbMin),
      body_battery_max: Math.round(d.bbMax),
      body_battery_charged: Math.round(clamp(d.bbCharged, 10, 100)),
      body_battery_drained: Math.round(clamp(d.bbDrained, 10, 100)),
      garmin_sleep_score: garminSleep,
      garmin_stress_avg: d.stressScore === null ? null : Math.round(clamp(25 + 14 * (d.stressScore - 1) + 2 * Math.sin(i), 12, 60)),
      garmin_stress_max: d.stressScore === null ? null : Math.round(clamp(78 + 8 * Math.sin(i * 1.3) + 12 * (d.stressScore - 1), 55, 99)),
      vo2max: vo2d,
      garmin_fitness_age: r1(AGE - 2 - (vo2d - 52) * 0.4),
      sleep_start: sleepStartISO,
      sleep_end: sleepEndISO,
      sleep_asleep_min: d.asleep,
      sleep_light_min: d.light,
      sleep_deep_min: d.deep,
      sleep_rem_min: d.rem,
      sleep_awake_min: d.awake,
      sleep_in_bed_min: d.inBed,
      nap_min: d.nap,
      sleep_need_min: d.need,
      sleep_debt_min: Math.round(d.debt),
      sleep_performance: d.perf,
      sleep_efficiency: eff,
      sleep_consistency: consistency,
      restorative_pct: restorative,
      recovery: d.recovery,
      recovery_zone: recoveryZone(d.recovery),
      trimp: Math.round(d.trimp * 10) / 10,
      strain: d.strain,
      strain_source: d.strainSource,
      zone_seconds: d.zoneSec,
      stress_score: d.stressScore,
      stress_high_min: d.stressHighMin,
      health_status: healthStatus,
      health_flags: hf,
      strain_target_low: r1(clamp(targetMid - 1.5, 0, 21)),
      strain_target_high: r1(clamp(targetMid + 1.5, 0, 21)),
      sleep_need_tonight_min: needTonight,
      recommended_bedtime: bedRec,
      healthspan_score: hsScore,
      healthspan_age: hsAge,
      baseline,
      data_flags: flags,
      scoring_version: '1.0.0',
      raw_updated_at: dayEnd,
      scored_at: scoredAt,
    })

    // Aktivitäten dieses Tages: Zonen stammen aus der HF-Reihe, solange diese noch gespeichert ist (14 Tage), sonst aus Garmin-Zonen
    for (const a of d.actRows) {
      activities.push({ ...a, zone_source: d.fallbackDay || o < -13 ? 'garmin_zones' : 'hr_series' })
    }
  }
  activities.sort((a, b) => (a.start_at < b.start_at ? 1 : -1))

  // ===================== Intraday (letzte 14 Tage) =====================
  for (let i = N - 14; i < N; i++) {
    const d = days[i]
    if (d.missing) continue
    const start = zonedToISO(d.date, 0, TZ)
    intraday.push({ user_id: DEMO_USER_ID, date: d.date, metric: 'hr', start_at: start, step_sec: HR_STEP, values: d.hr })
    intraday.push({ user_id: DEMO_USER_ID, date: d.date, metric: 'stress', start_at: start, step_sec: ST_STEP, values: d.stressSlots })
    intraday.push({ user_id: DEMO_USER_ID, date: d.date, metric: 'body_battery', start_at: start, step_sec: ST_STEP, values: d.bb })
  }

  // ===================== Journal =====================
  const questions: JournalQuestionRow[] = QUESTIONS.map((q, k) => ({
    id: uuid(k + 1),
    user_id: DEMO_USER_ID,
    key: q.key,
    text: q.text,
    active: true,
    sort: k,
    created_at: `${addDays(anchor, -119)}T08:00:00.000Z`,
  }))
  const entries: JournalEntryRow[] = []
  for (let i = N - 60; i < N - 1; i++) {
    const d = days[i]
    if (d.missing) continue
    const skipDay = d.o !== -1 && !d.answers.sick && rng() < 0.05
    if (skipDay) continue
    for (let k = 0; k < QUESTIONS.length; k++) {
      if (d.o !== -1 && !d.answers.sick && rng() < 0.04) continue
      entries.push({
        user_id: DEMO_USER_ID,
        date: d.date,
        question_id: questions[k].id,
        answer: d.answers[QUESTIONS[k].key],
        updated_at: zonedToISO(addDays(d.date, 1), 7 * 60 + 10, TZ),
      })
    }
  }
  const recoveryByDate = new Map<ISODate, number>()
  for (const r of daily) if (r.recovery !== null) recoveryByDate.set(r.date, r.recovery)
  const computedAt = new Date(nowMs - 2 * 3600000).toISOString()
  const impacts: JournalImpactRow[] = questions.map((q) => {
    const yes: number[] = []
    const no: number[] = []
    for (const e of entries) {
      if (e.question_id !== q.id || diffDays(e.date, anchor) > 90) continue
      const rec = recoveryByDate.get(addDays(e.date, 1))
      if (rec === undefined) continue
      ;(e.answer ? yes : no).push(rec)
    }
    const mYes = yes.length ? mean(yes) : null
    const mNo = no.length ? mean(no) : null
    const diff = mYes !== null && mNo !== null ? mYes - mNo : null
    let category: ImpactCategory = 'insufficient'
    if (yes.length >= 5 && no.length >= 5 && diff !== null) {
      const a = Math.abs(diff)
      category = a < 3 ? 'none' : a < 8 ? (diff > 0 ? 'slight_pos' : 'slight_neg') : diff > 0 ? 'strong_pos' : 'strong_neg'
    }
    return {
      user_id: DEMO_USER_ID,
      question_id: q.id,
      n_yes: yes.length,
      n_no: no.length,
      mean_yes: mYes === null ? null : r1(mYes),
      mean_no: mNo === null ? null : r1(mNo),
      diff: diff === null ? null : r1(diff),
      category,
      window_days: 90,
      computed_at: computedAt,
    }
  })

  // ===================== Sync-Betrieb (relativ zu "jetzt") =====================
  const syncRuns: SyncRunRow[] = []
  for (let k = 0; k < 10; k++) {
    const startedMs = nowMs - (2 * 60 + 4) * 60000 - k * 4 * 3600000 - (k % 3) * 7 * 60000
    const status: SyncRunRow['status'] = k === 3 ? 'partial' : k === 7 ? 'rate_limited' : 'success'
    syncRuns.push({
      id: 480 - k,
      user_id: DEMO_USER_ID,
      started_at: new Date(startedMs).toISOString(),
      finished_at: new Date(startedMs + (status === 'rate_limited' ? 41 : 96) * 1000).toISOString(),
      mode: 'sync',
      status,
      days_fetched: status === 'rate_limited' ? 1 : 3,
      days_scored: status === 'rate_limited' ? 0 : 3,
      garmin_requests: status === 'rate_limited' ? 12 : 27,
      endpoints_failed: status === 'partial' ? { spo2: 'HTTP 500' } : {},
      parse_warnings: status === 'partial' ? [{ endpoint: 'sleep', field: 'sleepScores.overall.value', count: 2 }] : k === 1 ? [{ endpoint: 'hrv', field: 'lastNightAvg', count: 1 }] : [],
      error_text: status === 'rate_limited' ? 'Garmin meldet zu viele Anfragen (HTTP 429). Fortsetzung im nächsten Lauf.' : null,
    })
  }
  const syncState: SyncStateRow = {
    user_id: DEMO_USER_ID,
    backfill_complete: true,
    backfill_oldest_date: addDays(anchor, -(N - 1)),
    detail_cursor_date: anchor,
    disabled_endpoints: {},
    last_success_at: syncRuns[0].finished_at,
  }
  const probe: ProbeDumpRow = {
    id: 3,
    user_id: DEMO_USER_ID,
    for_date: addDays(anchor, -1),
    created_at: new Date(nowMs - 26 * 3600000).toISOString(),
    payload: {
      hinweis: 'Demo-Probe – keine echte Garmin-Antwort',
      for_date: addDays(anchor, -1),
      endpoints: {
        daily_sleep: { keys: ['calendarDate', 'sleepStartTimestampGMT', 'sleepEndTimestampGMT', 'deepSleepSeconds'], sample: { calendarDate: addDays(anchor, -1), deepSleepSeconds: 4980 } },
        daily_hrv: { keys: ['calendarDate', 'lastNightAvg'], sample: { calendarDate: addDays(anchor, -1), lastNightAvg: 71 } },
      },
    },
  }

  return { anchor, settings, daily, intraday, activities, questions, entries, impacts, events, syncRuns, syncState, probe }
}
