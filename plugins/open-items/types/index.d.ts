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

declare module 'claude-code' {
  interface PluginState {
    'open-items': { view: OpenItemsView; pane: OpenItemsPane }
  }
}
