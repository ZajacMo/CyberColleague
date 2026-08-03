/**
 * @fileoverview Shared Anthropic AI client utilities for Cherry Studio
 *
 * Provides an Anthropic SDK client builder for API-key authenticated providers
 * (standard Anthropic API or proxies that speak the Anthropic protocol).
 * Process-agnostic, but the only caller is the main-process API server
 * (apiServer/services/messages.ts) since the legacy renderer OAuth path
 * was removed.
 */

import Anthropic from '@anthropic-ai/sdk'
import { loggerService } from '@logger'
import { withoutTrailingApiVersion } from '@shared/utils/api'
import type { Provider } from '@types'

const logger = loggerService.withContext('anthropic-sdk')
const DEEPSEEK_ANTHROPIC_PATH = '/anthropic'

/**
 * Resolve an Anthropic-compatible endpoint without requiring users to maintain
 * a second host field for providers whose official API exposes both protocols.
 *
 * Older CyberColleague profiles may predate `anthropicApiHost`, so the official
 * DeepSeek host is upgraded in memory instead of forcing a manual provider edit.
 */
export function resolveAnthropicApiHost(provider: Provider): string | undefined {
  const configuredHost = provider.anthropicApiHost?.trim()
  if (configuredHost) return configuredHost
  if (provider.type === 'anthropic') return provider.apiHost

  const apiHost = provider.apiHost?.trim()
  if (!apiHost) return undefined

  try {
    const url = new URL(apiHost)
    if (url.hostname !== 'api.deepseek.com') return undefined
    url.pathname = DEEPSEEK_ANTHROPIC_PATH
    url.search = ''
    url.hash = ''
    return url.toString().replace(/\/$/, '')
  } catch {
    return undefined
  }
}

/**
 * Creates and configures an Anthropic SDK client for API-key authenticated
 * providers. The base URL strips any trailing `/v<n>` segment so callers can
 * pass the same `apiHost` they store for OpenAI-shaped requests.
 */
export function getSdkClient(provider: Provider, extraHeaders?: Record<string, string | string[]>): Anthropic {
  const rawBaseURL = resolveAnthropicApiHost(provider) || provider.apiHost
  const baseURL = withoutTrailingApiVersion(rawBaseURL)

  logger.debug('Anthropic API baseURL', { baseURL, providerId: provider.id })

  if (provider.id === 'aihubmix') {
    return new Anthropic({
      apiKey: provider.apiKey,
      baseURL,
      dangerouslyAllowBrowser: true,
      defaultHeaders: {
        'anthropic-beta': 'output-128k-2025-02-19',
        'APP-Code': 'MLTG2087',
        ...provider.extra_headers,
        ...extraHeaders
      }
    })
  }

  return new Anthropic({
    apiKey: provider.apiKey,
    authToken: provider.apiKey,
    baseURL,
    dangerouslyAllowBrowser: true,
    defaultHeaders: {
      'anthropic-beta': 'output-128k-2025-02-19',
      ...provider.extra_headers
    }
  })
}
