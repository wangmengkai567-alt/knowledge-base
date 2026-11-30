import { get, patch } from './request'

export interface ModelEndpoint {
  provider: string
  base_url: string
  model: string
}

type Chat = ModelEndpoint & { context_tokens: number }
type Embedding = ModelEndpoint & { dimension: number; send_dimensions: boolean }

export interface ModelSettings {
  chat: Chat | null
  embedding: Embedding | null
  rerank: ModelEndpoint | null
}

type WithKey<T> = T & { api_key?: string }

export interface ModelSettingsUpdate {
  chat: WithKey<Chat>
  embedding: WithKey<Embedding>
  rerank: WithKey<ModelEndpoint> | null
}

export const modelSettingsApi = {
  load: () => get<ModelSettings>('/v1/model-settings'),
  save: (settings: ModelSettingsUpdate) => patch<ModelSettings>('/v1/model-settings', settings, { timeout: 0 }),
}
