import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'doc-gate',
  component: 'Pane',
  requestId: 'doc-gate',
  props: {
    title: '지시 문서 수정 제안',
    isFocused: false,
    bodyColumns: 80,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const TOOL = 'mcp__doc-gate__doc_gate'
const ORCH = Array.from({ length: 30 }, (_, i) => `orchestration line number ${i + 1}`).join('\r\n') + '\r\n'

// The engine beneath the plugin: a tiny disk, one root, panes that place.
// The kit may spell a path with a drive and backslashes; the fake disk keys do not.
const norm = (p: string): string => p.replace(/\\/g, '/').replace(/^[A-Za-z]:/, '')

function engine(on: any, opts: { surfaces?: string[]; placed?: boolean } = {}) {
  // `asked` flips when a command opens the pane: only the person's command is placed on a narrow terminal.
  const flags = { placed: opts.placed !== false, shown: false }
  const disk: Record<string, string> = { '/proj/ORCHESTRATION.md': ORCH, '/proj/notes.md': 'notes\n' }
  const writes: string[] = []
  const removed: string[] = []
  on('tool.register', () => ({ value: { tool: 'doc_gate' } }))
  on('session.root', () => ({ value: '/proj' }))
  on('session.surfaces', () => ({ value: opts.surfaces ?? ['terminal'] }))
  on('ui.open', () => {
    flags.shown = flags.placed
    return { value: flags.placed ? { isPlaced: true } : { isPlaced: false, reason: 'narrow' } }
  })
  on('ui.panes', () => ({ value: flags.shown ? [{ id: 'doc-gate', title: 't', isShown: true, isFocused: false, isPlaced: true }] : [] }))
  on('command.register', () => ({ value: { command: 'doc-gate' } }))
  on('ui.close', () => {
    flags.shown = false
    return { value: undefined }
  })
  on('fs.read', (_: unknown, e: { path: string }) => {
    if (!(norm(e.path) in disk)) throw new Error('ENOENT ' + e.path)
    return { value: disk[norm(e.path)] }
  })
  on('fs.write', (_: unknown, e: { path: string; text: string }) => {
    disk[norm(e.path)] = e.text
    writes.push(norm(e.path))
    return { value: undefined }
  })
  on('process.run', (_: unknown, e: { argv: string[] }) => {
    const target = e.argv[e.argv.length - 1] as string
    removed.push(norm(target))
    delete disk[norm(target)]
    return { value: { exitCode: 0, stdout: '', stderr: '' } }
  })
  // The engine's question dialog: answers are queued by the test; none queued = it cannot be shown.
  const asks: { question: string; options: string[]; header: string }[] = []
  const answers: string[] = []
  on('tool.call', (_: unknown, e: any) => {
    if (e.tool !== 'AskUserQuestion') return { result: { ok: true } }
    const q = e.questions[0]
    asks.push({ question: q.question, options: q.options.map((o: { label: string }) => o.label), header: q.header })
    const a = answers.shift()
    if (a === undefined || a === 'DISMISS') return { deny: 'dismissed' }
    return { result: { answers: { [q.question]: a } } }
  })
  return { disk, writes, removed, flags, asks, answers }
}

const SHORT = { f: 'ORCHESTRATION.md', at: '5', was: 'orchestration line number 5', to: 'five CHANGED', why: '문구 정리' }
const LONG = {
  f: 'ORCHESTRATION.md',
  at: '10-18',
  was: 'orchestration line number 10',
  to: 'p1\np2\np3\np4',
  why: '문단 정리',
}

test('a short and a long proposal are drawn as two tabs, on every surface', async ($, on) => {
  const eng = engine(on)
  const ran = await $.tool.call({ tool: TOOL, edits: [SHORT, LONG] } as never)
  expect((ran as { result: string }).result).toBe('접수 2건(1~2번) — 사용자 결정 대기')
  // nothing written yet but the proposed file of the long edit
  expect(eng.writes).toEqual(['/proj/.scratch/doc-gate/2-ORCHESTRATION.md'])
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)

  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    await ui.press({ key: 'tab-1' })
    expect((await ui.find({ key: 'tab-1' }))?.props.label).toBe('1 ORCH:5')
    expect((await ui.find({ key: 'tab-2' }))?.props.label).toBe('2 ORCH:10-18')
    // tab 1 is shown: context, old (-), new (+), reason, three buttons
    expect(await ui.find({ type: 'Text', text: /- 5 {2}orchestration line number 5/ }), 'old line').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /five CHANGED/ }), 'new line').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /orchestration line number 3$/ }), 'find /orchestration line number 3$/').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /orchestration line number 7$/ }), 'find /orchestration line number 7$/').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /사유: 문구 정리/ }), 'find /사유: 문구 정리/').toBeDefined()
    expect(await ui.find({ key: 'approve' }), 'key approve').toBeDefined()
    expect(await ui.find({ key: 'reject' }), 'key reject').toBeDefined()
    expect(await ui.find({ key: 'approve-all' }), 'key approve-all').toBeDefined()
    await ui.press({ key: 'tab-2' })
    expect(await ui.find({ type: 'Text', text: /문단 단위 수정: 9행 → 4행/ }), 'find /문단 단위 수정: 9행 → 4행/').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /제안 파일: \.scratch\/doc-gate\/2-ORCHESTRATION\.md/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /실제 파일: ORCHESTRATION\.md:10/ }), 'find /실제 파일: ORCHESTRATION\.md:10/').toBeDefined()
    expect(await ui.find({ type: 'Text', text: /편집기에서 두 파일을 나란히/ }), 'find /편집기에서 두 파일을 나란히/').toBeDefined()
    // only the first 3 old lines are drawn
    expect(await ui.find({ type: 'Text', text: /orchestration line number 13$/ })).toBeUndefined()
    await ui.unmount()
  }
})

test('pressing the buttons applies, rejects and moves on; the file stays byte exact', async ($, on) => {
  const eng = engine(on)
  await $.tool.call({ tool: TOOL, edits: [LONG, SHORT] } as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })

  // 1 = long (rejected), 2 = short (approved afterwards)
  await ui.press({ key: 'reject' })
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)
  expect(eng.removed.length).toBe(1)
  expect(eng.disk['/proj/.scratch/doc-gate/1-ORCHESTRATION.md']).toBeUndefined()
  // focus moved to the undecided tab
  expect(await ui.find({ key: 'approve' }), 'key approve').toBeDefined()
  await ui.press({ key: 'approve' })
  const want = ORCH.replace('orchestration line number 5\r\n', 'five CHANGED\r\n')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(want)
  expect(await ui.find({ type: 'Text', text: /모두 결정됨/ }), 'find /모두 결정됨/').toBeDefined()
  await ui.unmount()
})

test('approve-all applies every edit of one file whatever the line shifts', async ($, on) => {
  const eng = engine(on)
  const top = { f: 'orchestration.md', at: '0+', was: '', to: 'a\nb\nc', why: '위' }
  const mid = { f: 'ORCHESTRATION.md', at: '20-21', was: 'orchestration line number 20', to: 'one', why: '' }
  const low = { f: 'ORCHESTRATION.md', at: '2', was: 'orchestration line number 2', to: 'TWO', why: '' }
  await $.tool.call({ tool: TOOL, edits: [low, mid, top] } as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'approve-all' })
  const lines = (eng.disk['/proj/ORCHESTRATION.md'] as string).split('\r\n')
  expect(lines.slice(0, 6)).toEqual(['a', 'b', 'c', 'orchestration line number 1', 'TWO', 'orchestration line number 3'])
  expect(lines.filter(l => l === 'one').length).toBe(1)
  expect(lines).not.toContain('orchestration line number 20')
  expect(lines).not.toContain('orchestration line number 21')
  expect(lines.length).toBe(30 - 2 + 1 + 3 + 1) // 30 lines + final empty piece; -1 net for 20-21, +3 on top
  await ui.unmount()
})

test('an edit whose file changed on disk is refused, not applied', async ($, on) => {
  const eng = engine(on)
  await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)
  eng.disk['/proj/ORCHESTRATION.md'] = ORCH.replace('line number 1\r\n', 'line number ONE\r\n')
  const changed = eng.disk['/proj/ORCHESTRATION.md']
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'approve' })
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(changed)
  expect(await ui.find({ type: 'Text', text: /적용 안 됨: 파일이 바뀜/ }), 'find /적용 안 됨: 파일이 바뀜/').toBeDefined()
  await ui.unmount()
})

test('refusals are one line: unprotected path, stale was, bad at, subagent', async ($, on) => {
  engine(on)
  const bad = [
    { f: 'notes.md', at: '1', was: 'notes', to: 'x', why: '' },
    { ...SHORT, was: 'not what is there' },
    { ...SHORT, at: '99' },
  ]
  const r = (await $.tool.call({ tool: TOOL, edits: bad } as never)) as { result: string }
  expect(r.result).toBe('접수 0 · 오류 3(1번째 대상 아님 — 편집 도구를 쓰세요, 2번째 was 불일치, 3번째 at 범위 밖(30행))')
  const sub = (await $.tool.call({ tool: TOOL, edits: [SHORT], agentId: 'a1' } as never)) as { deny: string }
  expect(sub.deny).toBe('하위 에이전트는 제안할 수 없습니다 — PM에게 보고하세요')
})

test('fail closed: no surface at all', async ($, on) => {
  const none = engine(on, { surfaces: [] })
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT, LONG] } as never)) as { result: string }
  expect(r.result).toBe('화면이 없어 승인받을 수 없습니다 — 적용 안 함 (직접 수정도 불가)')
  expect(none.writes).toEqual([])
})

const BAND = {
  plugin: 'doc-gate',
  component: 'AbovePrompt',
  requestId: 'band',
  props: { hasSurvey: false, bodyColumns: 80 },
} as const

test('a surface without a placed pane keeps the proposals; /doc-gate opens them; the buttons then work', async ($, on) => {
  const eng = engine(on, { placed: false })
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT, LONG] } as never)) as { result: string }
  expect(r.result).toBe('접수 2건(1~2번) — 패널이 열리지 않았습니다. 사용자가 /doc-gate 를 입력하면 열립니다')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)
  expect(eng.disk['/proj/.scratch/doc-gate/2-ORCHESTRATION.md']).toBeDefined()

  // The band names the way in while the pane is not drawn.
  const band = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect((await band.find({ type: 'Text', text: /제안 2건 대기 — [/]doc-gate 로 열기/ }))?.props.color).toBe('warning')
  await band.unmount()

  // The command is placed at any width.
  eng.flags.placed = true
  const cmd = (await $.command.run({ command: 'doc-gate' } as never)) as { text: string }
  expect(cmd.text).toBe('제안 2건 대기 중 — 패널을 열었습니다')
  const band2 = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await band2.find({ type: 'Text' })).toBeUndefined()
  await band2.unmount()

  // A second call with undecided tabs only refocuses.
  const again = (await $.command.run({ command: 'doc-gate' } as never)) as { text: string }
  expect(again.text).toBe('제안 2건 대기 중 — 패널로 이동했습니다')

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'approve' })
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH.replace('orchestration line number 5\r\n', 'five CHANGED\r\n'))
  await ui.press({ key: 'reject' })
  await ui.unmount()
  // Nothing undecided: the next call closes the pane.
  const closed = (await $.command.run({ command: 'doc-gate' } as never)) as { text: string }
  expect(closed.text).toBe('패널을 닫았습니다')
})

test('/doc-gate with nothing waiting says so; a later call appends tabs with continuing numbers', async ($, on) => {
  const eng = engine(on, { placed: false })
  const none = (await $.command.run({ command: 'doc-gate' } as never)) as { text: string }
  expect(none.text).toBe('대기 중인 제안이 없습니다')
  await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)
  const r = (await $.tool.call({ tool: TOOL, edits: [{ ...SHORT, at: '9', was: 'orchestration line number 9', to: 'nine' }] } as never)) as { result: string }
  expect(r.result).toBe('접수 1건(2번) — 패널이 열리지 않았습니다. 사용자가 /doc-gate 를 입력하면 열립니다')
  eng.flags.placed = true
  await $.command.run({ command: 'doc-gate' } as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ key: 'tab-2' }))?.props.label).toBe('2 ORCH:9')
  await ui.unmount()
})

test('Edit and Write on protected files are denied, other paths pass', async ($, on) => {
  engine(on)
  const edit = (await $.tool.call({ tool: 'Edit', file_path: '/proj/ORCHESTRATION.md', old_string: 'a', new_string: 'b' } as never)) as { deny?: string }
  expect(edit.deny).toBe('지시 문서는 직접 고칠 수 없습니다 — doc_gate로 제안하세요')
  const write = (await $.tool.call({ tool: 'Write', file_path: '/proj/.claude/skills/x/SKILL.md', content: 'x' } as never)) as { deny?: string }
  expect(write.deny).toBe('지시 문서는 직접 고칠 수 없습니다 — doc_gate로 제안하세요')
  const ok = (await $.tool.call({ tool: 'Edit', file_path: '/proj/notes.md', old_string: 'a', new_string: 'b' } as never)) as { deny?: string; result?: unknown }
  expect(ok.deny).toBeUndefined()
  expect(ok.result).toEqual({ ok: true })
})

test('the next prompt carries one outcome line, once', async ($, on) => {
  engine(on)
  on('prompt.submit', (_: unknown, e: { context?: string[] }) => ({ text: 'hi', context: e.context }))
  await $.tool.call({ tool: TOOL, edits: [SHORT, LONG] } as never)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'approve' })
  const first = (await $.prompt.submit({ text: 'next' } as never)) as { context?: string[] }
  expect(first.context).toEqual(['doc_gate 결과: 적용 1 · 거절 0 · 오류 0 · 대기 1'])
  const again = (await $.prompt.submit({ text: 'next' } as never)) as { context?: string[] }
  expect(again.context ?? []).toEqual([])
  await ui.unmount()
})

// A clock that moves on: a dialog that fails after 5 s was dismissed by the person, not unavailable.
const slowClock = (on: any) => {
  let t = 0
  on('clock.now', () => ({ value: (t += 5000) }))
}

test('a blocking dialog: approve applies at once and the result line is final', async ($, on) => {
  slowClock(on)
  on('prompt.submit', (_: unknown, e: { context?: string[] }) => ({ text: 'hi', context: e.context }))
  const eng = engine(on)
  eng.answers.push('승인')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)) as { result: string }
  expect(r.result).toBe('적용 1 · 거절 0 · 오류 0')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH.replace('orchestration line number 5\r\n', 'five CHANGED\r\n'))
  expect(eng.asks.length).toBe(1)
  expect(eng.asks[0]?.options).toEqual(['승인', '거절'])
  expect(eng.asks[0]?.question).toContain('- 5  orchestration line number 5')
  expect(eng.asks[0]?.question).toContain('+ 5  five CHANGED')
  expect(eng.asks[0]?.question).toContain('사유: 문구 정리')
  // no follow-up line on the next prompt
  const p = (await $.prompt.submit({ text: 'next' } as never)) as { context?: string[] }
  expect(p.context ?? []).toEqual([])
})

test('a blocking dialog: reject leaves the file alone', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  eng.answers.push('거절')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)) as { result: string }
  expect(r.result).toBe('적용 0 · 거절 1(1번) · 오류 0')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)
})

test('a blocking dialog: several edits, one dialog each, mixed answers', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  const low = { f: 'ORCHESTRATION.md', at: '20', was: 'orchestration line number 20', to: 'twenty', why: '' }
  eng.answers.push('거절', '승인')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT, low] } as never)) as { result: string }
  expect(r.result).toBe('적용 1 · 거절 1(1번) · 오류 0')
  expect(eng.asks[0]?.options).toEqual(['승인', '거절', '전부 승인', '전부 거절'])
  expect(eng.asks[1]?.options).toEqual(['승인', '거절'])
  expect((eng.disk['/proj/ORCHESTRATION.md'] as string).includes('twenty')).toBe(true)
  expect((eng.disk['/proj/ORCHESTRATION.md'] as string).includes('five CHANGED')).toBe(false)
})

test('a blocking dialog: 전부 승인 and 전부 거절 decide the rest without more questions', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  const mid = { f: 'ORCHESTRATION.md', at: '20', was: 'orchestration line number 20', to: 'twenty', why: '' }
  eng.answers.push('전부 승인')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT, mid] } as never)) as { result: string }
  expect(r.result).toBe('적용 2 · 거절 0 · 오류 0')
  expect(eng.asks.length).toBe(1)
})

test('a blocking dialog: 전부 거절 after one approval', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  const mid = { f: 'ORCHESTRATION.md', at: '20', was: 'orchestration line number 20', to: 'twenty', why: '' }
  const mid2 = { ...mid, at: '21', was: 'orchestration line number 21' }
  eng.answers.push('승인', '전부 거절')
  const r = (await $.tool.call({ tool: TOOL, edits: [{ ...SHORT, at: '3', was: 'orchestration line number 3' }, mid, mid2] } as never)) as { result: string }
  expect(r.result).toBe('적용 1 · 거절 2(2번, 3번) · 오류 0')
})

test('a blocking dialog: dismissing rejects this edit and the rest, and says so', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  const other = { ...SHORT, at: '20', was: 'orchestration line number 20' }
  eng.answers.push('DISMISS')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT, other] } as never)) as { result: string }
  expect(r.result).toBe('적용 0 · 거절 2(1번, 2번) · 오류 0 · 질문 닫음 — 나머지 거절')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)
  expect(eng.asks.length).toBe(1)
})

test('a blocking dialog: free text under Other is a refusal', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  eng.answers.push('네 좋아요')
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)) as { result: string }
  expect(r.result).toBe('적용 0 · 거절 1(1번) · 오류 0')
})

test('a long edit in the dialog names the two files and removes the proposed file after', async ($, on) => {
  slowClock(on)
  const eng = engine(on)
  eng.answers.push('거절')
  await $.tool.call({ tool: TOOL, edits: [LONG] } as never)
  const q = eng.asks[0]?.question as string
  expect(q).toContain('문단 단위 수정: 9행 → 4행')
  expect(q).toContain('실제 파일: ORCHESTRATION.md:10')
  expect(q).toContain('제안 파일: .scratch/doc-gate/1-ORCHESTRATION.md')
  expect(eng.disk['/proj/.scratch/doc-gate/1-ORCHESTRATION.md']).toBeUndefined()
})

test('a dialog that cannot be shown falls back to the pane path, nothing decided', async ($, on) => {
  const eng = engine(on, { placed: false })
  const r = (await $.tool.call({ tool: TOOL, edits: [SHORT] } as never)) as { result: string }
  expect(r.result).toBe('접수 1건(1번) — 패널이 열리지 않았습니다. 사용자가 /doc-gate 를 입력하면 열립니다')
  expect(eng.disk['/proj/ORCHESTRATION.md']).toBe(ORCH)
})
