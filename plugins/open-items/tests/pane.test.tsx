import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { markDone, setPlan, emptyDoc, paneLines, parse, pathKey, serialise, GATE_DENY } from '../hooks/store'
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
    // The mark is its own pressable (the check); the label is the text beside it.
    expect(await ui.find({ type: 'Text', text: /요리하기 \(3\/3\)/ })).toBeDefined()
    expect((await ui.find({ key: `check:${pathKey(['요리하기'])}` }))?.text).toBe('✔')
    expect(await ui.find({ type: 'Text', text: /컴퓨터로 놀기/ })).toBeDefined()
    expect((await ui.find({ key: `check:${pathKey(['컴퓨터로 놀기'])}` }))?.text).toBe('▸')
    expect(await ui.find({ type: 'Text', text: /사용자 결정 대기 1건/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /1\. A로 갈까요\?/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /미룬 일 1건/ })).toBeDefined()
    await ui.unmount()
  }
})

// An in-memory engine under the plugin: $.state, the session and one plan file.
const FILE = '/proj/OPEN_ITEMS/2026-11-23-abcdef12.md'
const NAME = '2026-11-23-abcdef12.md'

function world(on: unknown, doc: Doc) {
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  const files = new Map<string, string>([[FILE, serialise(doc, '\n')]])
  const mem: Record<string, unknown> = { view: doc }
  const ver: Record<string, number> = {}
  o('state.get', (_: unknown, e: { key: string }) => ({ value: { value: mem[e.key], version: ver[e.key] ?? 0 } }))
  o('state.set', (_: unknown, e: { key: string; value: unknown }) => {
    mem[e.key] = e.value
    ver[e.key] = (ver[e.key] ?? 0) + 1
    return { value: { isSet: true, version: ver[e.key] } }
  })
  o('session.root', () => ({ value: '/proj' }))
  o('session.id', () => ({ value: 'abcdef12-0000' }))
  o('session.surfaces', () => ({ value: [] }))
  o('ui.panes', () => ({ value: [] }))
  // The runner may spell a path with a drive letter and backslashes: compare slash-normalised.
  const at = (p: string) => p.split('\\').join('/').replace(/^[A-Za-z]:/, '')
  o('fs.exists', (_: unknown, e: { path: string }) => ({ value: at(e.path) === '/proj/OPEN_ITEMS' || files.has(at(e.path)) }))
  o('fs.list', () => ({ value: [{ name: NAME, kind: 'file' }] }))
  let isBroken = false
  o('fs.read', (_: unknown, e: { path: string }) => {
    if (isBroken) throw new Error('unreadable')
    return { value: files.get(at(e.path)) ?? '' }
  })
  o('fs.write', (_: unknown, e: { path: string; text: string }) => {
    files.set(at(e.path), e.text)
    return { value: undefined }
  })
  o('prompt.submit', (_: unknown, e: { text: string; context?: string[] }) => ({ text: e.text, context: e.context }))
  return {
    mem,
    file: () => parse(files.get(FILE) ?? ''),
    set: (d: Doc) => files.set(FILE, serialise(d, '\n')),
    breakRead: () => {
      isBroken = true
    },
  }
}

// Draws the pane, presses one Button, and returns what a fresh drawing shows. The test engine
// does not redraw a mounted pane on a state write (the real one does), so each press starts anew.
async function pressAndRedraw($: Engine, key: string): Promise<string[]> {
  if (key !== '') {
    const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
    await ui.press({ key })
    await ui.unmount()
  }
  const again = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const t = (await again.findAll({ type: 'Text' })).map(x => x.text ?? '')
  await again.unmount()
  return t
}

const ask = ($: Engine, text: string) => $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })

const has = (t: string[], s: string): boolean => t.some(x => x.includes(s))

test('pressing +/- overrides the default open state, and the choice persists', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1.1').doc)
  const open = (...p: string[]) => `open:${pathKey(p)}`
  const t0 = await pressAndRedraw($, '')
  expect(has(t0, '도구 준비하기')).toBe(true) // default: the current branch is open
  expect(has(t0, '수학')).toBe(false)
  expect(has(await pressAndRedraw($, open('마무리 숙제하기')), '수학')).toBe(true)
  const t2 = await pressAndRedraw($, open('요리하기'))
  expect(has(t2, '도구 준비하기')).toBe(false)
  expect(has(t2, '수학')).toBe(true) // the earlier choice persisted
  expect(w.mem.tree).toEqual({ open: { [pathKey(['마무리 숙제하기'])]: true, [pathKey(['요리하기'])]: false } })
  expect(has(await pressAndRedraw($, open('요리하기')), '도구 준비하기')).toBe(true)
})

test('pressing the folded row shows and hides the done steps', async ($, on) => {
  const outline = Array.from({ length: 6 }, (_, i) => `단계${i + 1}`).join('\n')
  world(on, markDone(setPlan(emptyDoc(), outline), '1 2 3 4 5').doc)
  expect(has(await pressAndRedraw($, ''), '단계1')).toBe(false)
  expect(has(await pressAndRedraw($, 'open:fold'), '단계1')).toBe(true)
  expect(has(await pressAndRedraw($, 'open:fold'), '단계1')).toBe(false)
})

test('pressing a check writes the file; the reminder names it once, then clears', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  const leaf = `check:${pathKey(['요리하기', '재료 사기'])}`
  // parent: all descendants
  await pressAndRedraw($, `check:${pathKey(['마무리 숙제하기'])}`)
  expect(w.file().plan[2]?.children.every(c => c.isDone)).toBe(true)
  // a leaf checked and unchecked again leaves nothing to tell
  await pressAndRedraw($, leaf)
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(true)
  await pressAndRedraw($, leaf)
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(false)
  const first = await ask($, '다음은?')
  expect((first.context ?? []).filter(c => c.includes('사용자가'))).toEqual(['사용자가 직접 완료 표시: 3 마무리 숙제하기'])
  const second = await ask($, '그다음은?')
  expect((second.context ?? []).some(c => c.includes('사용자가'))).toBe(false)
})

test('unchecking a done parent clears its descendants in the file', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1').doc)
  await pressAndRedraw($, `check:${pathKey(['요리하기'])}`)
  expect(w.file().plan[0]?.children.some(c => c.isDone)).toBe(false)
  const r = await ask($, '?')
  expect(r.context).toContain('사용자가 완료 해제: 1 요리하기')
})

test('pressing a decision or a deferred row removes it and reports it', async ($, on) => {
  const w = world(on, { ...setPlan(emptyDoc(), OUTLINE), decisions: ['A로 갈까요?'], deferred: ['린트'] })
  await pressAndRedraw($, 'decision:A로 갈까요?')
  await pressAndRedraw($, 'deferred:린트')
  expect(w.file().decisions).toEqual([])
  expect(w.file().deferred).toEqual([])
  const r = await ask($, '네')
  expect(r.context).toContain('사용자가 직접 결정 대기에서 지움: A로 갈까요? / 사용자가 직접 미룬 일에서 지움: 린트')
})

// The engine under the tools: the answers TaskCreate, TaskUpdate, TodoWrite and AskUserQuestion get.
function tools(on: unknown) {
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  let n = 0
  o('tool.call', (_: unknown, e: Record<string, any>) => ({
    result:
      e.tool === 'TaskCreate'
        ? { task: { id: `t${++n}`, subject: e.subject } }
        : e.tool === 'TaskUpdate'
          ? { success: true, taskId: e.taskId, updatedFields: ['status'] }
          : e.tool === 'TodoWrite'
            ? { oldTodos: [], newTodos: e.todos }
            : {},
  }))
}

test('built-in tasks are mirrored into the plan', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  const create = (subject: string) => $.tool.call({ tool: 'TaskCreate', subject, description: '' } as never)
  await create('테스트 돌리기') // t1
  await create('컴퓨터로 놀기') // t2: already a step, not ours
  expect(w.file().plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기', '테스트 돌리기'])
  await $.tool.call({ tool: 'TaskUpdate', taskId: 't1', status: 'completed' } as never)
  expect(w.file().plan[3]?.isDone).toBe(true)
  await $.tool.call({ tool: 'TaskUpdate', taskId: 't2', status: 'deleted' } as never)
  expect(w.file().plan.map(n => n.text)).toContain('컴퓨터로 놀기') // not created by the mirror
  await create('임시 일') // t3
  await $.tool.call({ tool: 'TaskUpdate', taskId: 't3', status: 'deleted' } as never)
  expect(w.file().plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기', '테스트 돌리기'])
  await $.tool.call({ tool: 'TaskUpdate', taskId: 'unknown', status: 'completed' } as never)
  await $.tool.call({ tool: 'TodoWrite', todos: [{ content: '할 일 하나', status: 'completed', activeForm: '' }, { content: '요리하기', status: 'pending', activeForm: '' }] } as never)
  const plan = w.file().plan
  expect(plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기', '테스트 돌리기', '할 일 하나'])
  expect(plan[4]?.isDone).toBe(true)
  expect(plan[0]?.children.length).toBe(3)
})

test('a task call from a subagent is not mirrored', async ($, on) => {
  const w = world(on, emptyDoc())
  tools(on)
  await $.tool.call({ tool: 'TaskCreate', subject: '서브 일', description: '', agentId: 'sub1' } as never)
  expect(w.file().plan).toEqual([])
})

// The plan gate: Edit, Write, NotebookEdit and Agent are refused while no step is open.
const callTool = ($: Engine, input: Record<string, unknown>) => $.tool.call(input as never)

// The fake session's root is /proj.
async function inside(_: Engine, rel: string): Promise<string> {
  return `/proj/${rel}`
}

const edit = async ($: Engine, path: string, extra: Record<string, unknown> = {}) =>
  callTool($, { tool: 'Edit', file_path: path, old_string: 'a', new_string: 'b', ...extra })

test('with no open step, Edit, Write, NotebookEdit and Agent are refused', async ($, on) => {
  world(on, emptyDoc())
  tools(on)
  const p = await inside($, 'src/a.ts')
  const r = await edit($, p)
  expect(r.deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'Write', file_path: p, content: 'x' })).deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'NotebookEdit', notebook_path: await inside($, 'n.ipynb'), new_source: 'x' })).deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p' })).deny).toBe(GATE_DENY)
})

test('with an open step the call goes through; with every step done it is refused again', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  const p = await inside($, 'src/a.ts')
  expect((await edit($, p)).deny).toBeUndefined()
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p' })).deny).toBeUndefined()
  w.set(markDone(setPlan(emptyDoc(), OUTLINE), '1 2 3').doc)
  expect((await edit($, p)).deny).toBe(GATE_DENY)
})

test('a subagent, a path outside the root and the OPEN_ITEMS folder are never gated', async ($, on) => {
  world(on, emptyDoc())
  tools(on)
  expect((await edit($, await inside($, 'src/a.ts'), { agentId: 'sub1' })).deny).toBeUndefined()
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p', agentId: 'sub1' })).deny).toBeUndefined()
  expect((await edit($, '/somewhere/else/temp.txt')).deny).toBeUndefined()
  expect((await edit($, 'C:\\Users\\x\\AppData\\Local\\Temp\\t.txt')).deny).toBeUndefined()
  expect((await edit($, await inside($, 'OPEN_ITEMS/2026-11-23-abcdef12.md'))).deny).toBeUndefined()
})

test('an unreadable list never locks the session (fails open)', async ($, on) => {
  const w = world(on, emptyDoc())
  tools(on)
  w.breakRead()
  expect((await edit($, await inside($, 'src/a.ts'))).deny).toBeUndefined()
})

test('a task mirrored by TaskCreate opens the gate', async ($, on) => {
  world(on, emptyDoc())
  tools(on)
  const p = await inside($, 'src/a.ts')
  expect((await edit($, p)).deny).toBe(GATE_DENY)
  await callTool($, { tool: 'TaskCreate', subject: '테스트 돌리기', description: '' })
  expect((await edit($, p)).deny).toBeUndefined()
})

// Pressing a mark twice: the row must still be there after the first press, and the second
// press must put it back to [ ] in the file.
const row = (...p: string[]) => `check:${pathKey(p)}`

test('press the same leaf twice: done, then open again', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  const t1 = await pressAndRedraw($, row('요리하기', '재료 사기'))
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(true)
  expect(has(t1, '재료 사기')).toBe(true)
  const t2 = await pressAndRedraw($, row('요리하기', '재료 사기'))
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(false)
  expect(has(t2, '재료 사기')).toBe(true)
})

test('the last child of a branch stays on screen when its parent becomes done', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2').doc)
  const t1 = await pressAndRedraw($, row('요리하기', '레시피 확인하기'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t1, '레시피 확인하기')).toBe(true) // the row the person pressed did not vanish
  const t2 = await pressAndRedraw($, row('요리하기', '레시피 확인하기'))
  expect(w.file().plan[0]?.children[2]?.isDone).toBe(false)
  expect(w.file().plan[0]?.isDone).toBe(false)
  expect(has(t2, '레시피 확인하기')).toBe(true)
})

test('a top-level step pressed twice, also when checking it would fold it away', async ($, on) => {
  const outline = Array.from({ length: 5 }, (_, i) => `단계${i + 1}`).join('\n')
  const w = world(on, markDone(setPlan(emptyDoc(), outline), '2 3 4').doc) // three done: none folded yet
  const t1 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t1, '단계1')).toBe(true) // four done now: the oldest would fold, but not under the finger
  await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(false)
  const t3 = await pressAndRedraw($, row('단계2'))
  expect(w.file().plan[1]?.isDone).toBe(false)
  expect(has(t3, '단계2')).toBe(true)
})

test('a row revealed by unfolding the done steps can be pressed twice', async ($, on) => {
  const outline = Array.from({ length: 6 }, (_, i) => `단계${i + 1}`).join('\n')
  const w = world(on, markDone(setPlan(emptyDoc(), outline), '1 2 3 4 5').doc)
  await pressAndRedraw($, 'open:fold')
  const t1 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(false)
  expect(has(t1, '단계1')).toBe(true)
  const t2 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t2, '단계1')).toBe(true)
})

test('a done parent can be pressed back to open, and then a leaf under it', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1').doc)
  await pressAndRedraw($, row('요리하기'))
  expect(w.file().plan[0]?.children.some(c => c.isDone)).toBe(false)
  await pressAndRedraw($, row('요리하기'))
  expect(w.file().plan[0]?.children.every(c => c.isDone)).toBe(true)
  const t = await pressAndRedraw($, row('요리하기'))
  expect(has(t, '요리하기')).toBe(true)
})
