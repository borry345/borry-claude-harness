export type OpenItemsNode = { text: string; isDone: boolean; children: OpenItemsNode[] }

export type OpenItemsView = {
  focus: string
  plan: OpenItemsNode[]
  decisions: string[]
  deferred: string[]
}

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

declare module 'claude-code' {
  interface PluginState {
    'open-items': { view: OpenItemsView; pane: OpenItemsPane; tree: OpenItemsTree; changes: OpenItemsChange[]; mirror: OpenItemsMirror }
  }
}
