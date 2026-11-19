export type GateView = {
  // Lines of context before / after the range (dim) and the first line number of `before`.
  before: string[]
  after: string[]
  beforeStart: number
  // Old lines (short edit: all; long edit: first 3) and the new lines likewise.
  oldLines: string[]
  newLines: string[]
  oldCount: number
  newCount: number
}

export type GateItem = {
  n: number
  file: string
  at: string
  s: number
  e: number
  to: string
  was: string
  why: string
  epoch: number
  baseVer: number
  long: boolean
  proposedPath?: string
  view: GateView
  status: 'pending' | 'applied' | 'rejected' | 'error'
  note?: string
  reported: boolean
}

export type GateFile = {
  epoch: number
  ver: number
  hash: string
  log: { ver: number; s: number; e: number; delta: number }[]
}

export type GateState = {
  items: GateItem[]
  files: Record<string, GateFile>
  active: number
  seq: number
  // True while the engine draws the pane; the band above the prompt reads it.
  placed: boolean
}

declare module 'claude-code' {
  interface PluginState {
    'doc-gate': { gate: Shaped<GateState> }
  }
}
