import { expect, test } from 'claude-code/testing'

import { markDone, setPlan, emptyDoc, paneLines } from '../hooks/store'
import type { Doc } from '../hooks/store'

const PANE = {
  plugin: 'open-items',
  component: 'Pane',
  requestId: 'progress',
  props: {
    title: '진행 상황',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

const OUTLINE = [
  '요리하기',
  '  재료 사기',
  '  도구 준비하기',
  '  레시피 확인하기',
  '컴퓨터로 놀기',
  '마무리 숙제하기',
  '  수학',
  '  영어',
  '  과학',
  '  국어',
].join('\n')

const seed = (on: unknown, doc: Doc) =>
  (on as (e: string, h: () => unknown) => void)('state.get', () => ({
    value: { value: doc, version: 1 },
  }))

const SURFACES = ['terminal', 'desktop'] as const

test('collapse rules: done parent folded, current parent expanded, others collapsed', async () => {
  const d = markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2 1.3 2').doc
  const lines = paneLines(d).map(l => `${'  '.repeat(l.depth)}${l.text}`)
  expect(lines).toEqual([
    '✔ 요리하기 (3/3)',
    '✔ 컴퓨터로 놀기',
    '☐ 마무리 숙제하기 (0/4)',
    '  ▸ 수학',
    '  ☐ 영어',
    '  ☐ 과학',
    '  ☐ 국어',
  ])
  const mid = paneLines(markDone(setPlan(emptyDoc(), OUTLINE), '1.1').doc)
  expect(mid.map(l => l.text)).toEqual(['☐ 요리하기 (1/3)', '✔ 재료 사기', '▸ 도구 준비하기', '☐ 레시피 확인하기', '☐ 컴퓨터로 놀기', '☐ 마무리 숙제하기 (0/4)'])
  expect(mid[2]?.kind).toBe('next')
})

test('older done top-level steps fold into one line', async () => {
  const d = markDone(setPlan(emptyDoc(), Array.from({ length: 8 }, (_, i) => `단계${i + 1}`).join('\n')), '1 2 3 4 5 6').doc
  const t = paneLines(d).map(l => l.text)
  expect(t[0]).toBe('… 완료 3단계')
  expect(t).toContain('✔ 단계4')
  expect(t).not.toContain('✔ 단계3')
  expect(t).toContain('▸ 단계7')
})

test('an empty doc draws the hint', async ($, on) => {
  seed(on, emptyDoc())
  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /열린 항목이 없습니다/ })).toBeDefined()
    await ui.unmount()
  }
})

test('the tree, progress and decisions are drawn', async ($, on) => {
  const d = markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2 1.3').doc
  seed(on, { ...d, focus: '집안일', decisions: ['A로 갈까요?'], deferred: ['린트'] })
  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await ui.find({ type: 'Text', text: /계획/ }))?.text).toContain('3/8')
    expect(await ui.find({ type: 'Text', text: /✔ 요리하기 \(3\/3\)/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /▸ 컴퓨터로 놀기/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /사용자 결정 대기 1건/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /1\. A로 갈까요\?/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /미룬 일 1건/ })).toBeDefined()
    await ui.unmount()
  }
})
