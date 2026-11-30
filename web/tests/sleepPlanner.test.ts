// Prüft die Bettzeit-Berechnung gegen die gemeinsamen Testvektoren des Sync (sync/tests/vectors/bedtime.json).
// Ausführen: npm test (node --test, Node ≥ 22 mit nativem TypeScript-Stripping).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { bedtime } from '../src/lib/sleepPlanner.ts'

interface Vector { name: string; wake: string; need_min: number; goal_pct: number; efficiency: number; expected: string }
const file = new URL('../../sync/tests/vectors/bedtime.json', import.meta.url)
const vectors = (JSON.parse(readFileSync(file, 'utf8')) as { vectors: Vector[] }).vectors

for (const v of vectors) {
  test(`Bettzeit ${v.name}`, () => {
    assert.equal(bedtime(`${v.wake}:00`, v.need_min, v.goal_pct, v.efficiency), v.expected)
    assert.equal(bedtime(v.wake, v.need_min, v.goal_pct, v.efficiency), v.expected)
  })
}
