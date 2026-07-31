import { ENDPOINT_TYPE, type Model as RuntimeModel } from '@shared/data/types/model'
import {
  DEFAULT_API_FEATURES,
  DEFAULT_PROVIDER_SETTINGS,
  type Provider as RuntimeProvider
} from '@shared/data/types/provider'
import { describe, expect, it } from 'vitest'

import { toLegacyProvider } from '../legacyProviderAdapter'

describe('toLegacyProvider', () => {
  it('bridges the SQLite runtime DeepSeek provider into the Claude Code compatibility model', () => {
    const provider: RuntimeProvider = {
      id: 'deepseek',
      presetProviderId: 'deepseek',
      name: 'DeepSeek',
      endpointConfigs: {
        [ENDPOINT_TYPE.OPENAI_CHAT_COMPLETIONS]: { baseUrl: 'https://api.deepseek.com' },
        [ENDPOINT_TYPE.ANTHROPIC_MESSAGES]: { baseUrl: 'https://api.deepseek.com/anthropic' }
      },
      defaultChatEndpoint: ENDPOINT_TYPE.OPENAI_CHAT_COMPLETIONS,
      apiKeys: [{ id: 'key-1', isEnabled: true }],
      authType: 'api-key',
      apiFeatures: DEFAULT_API_FEATURES,
      settings: DEFAULT_PROVIDER_SETTINGS,
      isEnabled: true
    }
    const models: RuntimeModel[] = [
      {
        id: 'deepseek::deepseek-v4-flash',
        providerId: 'deepseek',
        apiModelId: 'deepseek-v4-flash',
        name: 'DeepSeek V4 Flash',
        capabilities: [],
        supportsStreaming: true,
        isEnabled: true,
        isHidden: false
      }
    ]

    expect(toLegacyProvider(provider, models, 'sk-configured')).toEqual(
      expect.objectContaining({
        id: 'deepseek',
        type: 'openai',
        apiKey: 'sk-configured',
        apiHost: 'https://api.deepseek.com',
        anthropicApiHost: 'https://api.deepseek.com/anthropic',
        models: [
          expect.objectContaining({
            id: 'deepseek-v4-flash',
            provider: 'deepseek',
            name: 'DeepSeek V4 Flash'
          })
        ]
      })
    )
  })
})
