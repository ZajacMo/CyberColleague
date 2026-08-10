import Store from 'electron-store'

export enum ConfigKeys {
  GitBashPath = 'gitBashPath',
  GitBashPathSource = 'gitBashPathSource' // 'manual' | 'auto' | null
}

export class ConfigManager {
  private readonly store: Store

  constructor() {
    this.store = new Store()
  }

  set(key: string, value: unknown) {
    this.store.set(key, value)
  }

  get<T>(key: string, defaultValue?: T) {
    return this.store.get(key, defaultValue) as T
  }
}

export const configManager = new ConfigManager()
