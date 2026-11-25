export type OpenItemsNode = { text: string; isDone: boolean; children: OpenItemsNode[] }

export type OpenItemsHistory = { at: string; text: string }

export type OpenItemsView = {
  focus: string
  plan: OpenItemsNode[]
  decisions: string[]
  deferred: string[]
  history: OpenItemsHistory[] // always empty here: the record lives in OPEN_ITEMS/history/
}

// Subagents of this session by agent id: the label for the pane and the list each keeps.
export type OpenItemsAgents = Record<string, { label: string; doc: OpenItemsView }>

export type OpenItemsPane = {
  isPlaced: boolean
  isDismissed: boolean
  hasAutoOpened: boolean
}

// The person's open/close choices in the pane, by text path (see pathKey in store.ts).
export type OpenItemsTree = {
  open: Record<string, boolean>
}

// What the person changed by hand since the last prompt; the model is told once.
export type OpenItemsChange = {
  kind: 'done' | 'undone' | 'answered' | 'dropped'
  text: string
}

// Built-in task id -> the plan step it was mirrored to; isOwn is true when the mirror created the step.
export type OpenItemsMirror = {
  tasks: Record<string, { text: string; isOwn: boolean }>
}

// The turn-end check: a decision was recorded this turn; the question of a block not yet reported on.
// A subagent report with unverified items not yet put on the board (isTold: a block already named it).
export type OpenItemsReport = { label: string; count: number; items: string[]; isTold: boolean }
export type OpenItemsCheck = { isRecorded: boolean; asked: string | null; reports: OpenItemsReport[] }

declare module 'claude-code' {
  interface PluginState {
    'open-items': { view: OpenItemsView; pane: OpenItemsPane; tree: OpenItemsTree; changes: OpenItemsChange[]; mirror: OpenItemsMirror; agents: OpenItemsAgents; check: OpenItemsCheck }
  }
}
