import type { Model as RuntimeModel } from '@shared/data/types/model'
import { ENDPOINT_TYPE, isUniqueModelId, parseUniqueModelId } from '@shared/data/types/model'
import type { Provider as RuntimeProvider } from '@shared/data/types/provider'
import type { EndpointType, Model, Provider, ProviderType } from '@types'

const RUNTIME_TO_LEGACY_ENDPOINT: Partial<Record<string, EndpointType>> = {
  [ENDPOINT_TYPE.OPENAI_CHAT_COMPLETIONS]: 'openai',
  [ENDPOINT_TYPE.OPENAI_RESPONSES]: 'openai-response',
  [ENDPOINT_TYPE.ANTHROPIC_MESSAGES]: 'anthropic',
  [ENDPOINT_TYPE.GOOGLE_GENERATE_CONTENT]: 'gemini',
  [ENDPOINT_TYPE.OPENAI_IMAGE_GENERATION]: 'image-generation',
  [ENDPOINT_TYPE.JINA_RERANK]: 'jina-rerank'
}
function providerType(provider: RuntimeProvider): ProviderType {
  if (provider.authType === 'iam-azure') return 'azure-openai'
  if (provider.authType === 'iam-gcp') return 'vertexai'
  if (provider.authType === 'iam-aws' || provider.authType === 'api-key-aws') return 'aws-bedrock'
  if (provider.id === 'new-api' || provider.presetProviderId === 'new-api') return 'new-api'
  if (provider.id === 'gateway') return 'gateway'
  if (provider.id === 'mistral' || provider.presetProviderId === 'mistral') return 'mistral'

  switch (provider.defaultChatEndpoint) {
    case ENDPOINT_TYPE.OPENAI_RESPONSES:
      return 'openai-response'
    case ENDPOINT_TYPE.ANTHROPIC_MESSAGES:
      return 'anthropic'
    case ENDPOINT_TYPE.GOOGLE_GENERATE_CONTENT:
      return 'gemini'
    case ENDPOINT_TYPE.OLLAMA_CHAT:
    case ENDPOINT_TYPE.OLLAMA_GENERATE:
      return 'ollama'
    default:
      return 'openai'
  }
}

function defaultApiHost(provider: RuntimeProvider): string {
  const endpoint = provider.defaultChatEndpoint ?? ENDPOINT_TYPE.OPENAI_CHAT_COMPLETIONS
  return (
    provider.endpointConfigs?.[endpoint]?.baseUrl ??
    provider.endpointConfigs?.[ENDPOINT_TYPE.OPENAI_CHAT_COMPLETIONS]?.baseUrl ??
    provider.endpointConfigs?.[ENDPOINT_TYPE.ANTHROPIC_MESSAGES]?.baseUrl ??
    ''
  )
}

function modelApiId(model: RuntimeModel): string {
  if (model.apiModelId?.trim()) return model.apiModelId.trim()
  return isUniqueModelId(model.id) ? parseUniqueModelId(model.id).modelId : model.id
}

export function toLegacyModel(model: RuntimeModel): Model {
  const supportedEndpoints = model.endpointTypes
    ?.map((endpoint) => RUNTIME_TO_LEGACY_ENDPOINT[endpoint])
    .filter((endpoint): endpoint is EndpointType => Boolean(endpoint))

  return {
    id: modelApiId(model),
    provider: model.providerId,
    name: model.name,
    group: model.group ?? '',
    owned_by: model.ownedBy,
    description: model.description,
    endpoint_type: supportedEndpoints?.[0],
    supported_endpoint_types: supportedEndpoints
  }
}

export function toLegacyProvider(provider: RuntimeProvider, models: RuntimeModel[], apiKey: string): Provider {
  const features = provider.apiFeatures

  return {
    id: provider.id,
    presetProviderId: provider.presetProviderId,
    name: provider.name,
    type: providerType(provider),
    apiKey,
    apiHost: defaultApiHost(provider),
    anthropicApiHost: provider.endpointConfigs?.[ENDPOINT_TYPE.ANTHROPIC_MESSAGES]?.baseUrl,
    models: models.map(toLegacyModel),
    enabled: provider.isEnabled,
    isSystem: provider.presetProviderId != null,
    rateLimit: provider.settings.rateLimit,
    apiVersion: provider.settings.apiVersion,
    serviceTier: provider.settings.serviceTier as Provider['serviceTier'],
    verbosity: provider.settings.verbosity as Provider['verbosity'],
    apiOptions: {
      isNotSupportArrayContent: !features.arrayContent,
      isNotSupportStreamOptions: !features.streamOptions,
      isSupportDeveloperRole: features.developerRole,
      isNotSupportDeveloperRole: !features.developerRole,
      isSupportServiceTier: features.serviceTier,
      isNotSupportServiceTier: !features.serviceTier,
      isNotSupportVerbosity: !features.verbosity,
      isNotSupportEnableThinking: !features.enableThinking
    },
    extra_headers: provider.settings.extraHeaders,
    notes: provider.settings.notes
  }
}
