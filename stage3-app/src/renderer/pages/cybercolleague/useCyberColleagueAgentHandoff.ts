import { cacheService } from '@data/CacheService'
import { dataApiService } from '@data/DataApiService'
import { loggerService } from '@logger'
import { useAgents } from '@renderer/hooks/agents/useAgents'
import { useApiServer } from '@renderer/hooks/useApiServer'
import { getModel } from '@renderer/hooks/useModel'
import { defaultConfiguration } from '@renderer/pages/agents/AgentSettings/shared'
import { EVENT_NAMES, EventEmitter } from '@renderer/services/EventService'
import { estimateUserPromptUsage } from '@renderer/services/TokenService'
import { useAppDispatch } from '@renderer/store'
import { sendMessage as dispatchSendMessage } from '@renderer/store/thunk/messageThunk'
import type {
  AddAgentForm,
  AgentEntity,
  Assistant,
  CreateAgentSessionResponse,
  CreateSessionForm
} from '@renderer/types'
import type { MessageBlock } from '@renderer/types/newMessage'
import { MessageBlockStatus } from '@renderer/types/newMessage'
import { buildAgentSessionTopicId, getModelFilterByAgentType } from '@renderer/utils/agentSession'
import { createMainTextBlock, createMessage } from '@renderer/utils/messageUtils/create'
import { useNavigate } from '@tanstack/react-router'
import { useCallback } from 'react'
import { v4 as uuid } from 'uuid'

const logger = loggerService.withContext('CyberColleagueAgentHandoff')

const DEFAULT_AGENT_NAME = 'CyberColleague Agent'

const getSessionForm = (agent: AgentEntity): CreateSessionForm => ({
  name: 'CyberColleague',
  description: agent.description,
  instructions: agent.instructions,
  model: agent.model,
  accessiblePaths: [...(agent.accessiblePaths ?? [])],
  allowedTools: [...(agent.allowedTools ?? [])],
  mcps: agent.mcps ? [...agent.mcps] : [],
  configuration: agent.configuration ? { ...agent.configuration } : undefined
})

const getAssistantStub = (agent: AgentEntity, session: CreateAgentSessionResponse): Assistant => {
  const [providerId, actualModelId] = session.model?.split(':') ?? [undefined, undefined]
  const actualModel = actualModelId ? getModel(actualModelId, providerId) : undefined

  return {
    id: agent.id,
    name: session.name ?? DEFAULT_AGENT_NAME,
    prompt: session.instructions ?? '',
    topics: [],
    type: 'agent-session',
    model: actualModel,
    defaultModel: actualModel,
    tags: [],
    enableWebSearch: false
  } satisfies Assistant
}

export const useCyberColleagueAgentHandoff = () => {
  const { agents, addAgent, isLoading } = useAgents()
  const { apiServerConfig, apiServerRunning } = useApiServer()
  const dispatch = useAppDispatch()
  const navigate = useNavigate()

  const createDefaultAgent = useCallback(async (): Promise<AgentEntity> => {
    const modelResponse = await window.api.agent.getModels(getModelFilterByAgentType('claude-code'))
    const model = modelResponse.data[0]

    if (!model?.id) {
      throw new Error('No Claude Code agent model is available')
    }

    const result = await addAgent({
      type: 'claude-code',
      name: DEFAULT_AGENT_NAME,
      description: 'CyberColleague autonomous handoff agent',
      instructions:
        'You receive prepared CyberColleague handoffs. Continue autonomously, make concrete progress, and only ask the user when a missing answer blocks execution.',
      model: model.id,
      accessiblePaths: [],
      allowedTools: [],
      mcps: [],
      configuration: {
        ...defaultConfiguration,
        permission_mode: 'acceptEdits'
      }
    } satisfies AddAgentForm)

    if (!result.success) {
      throw result.error
    }

    return result.data
  }, [addAgent])

  const ensureAgent = useCallback(async (): Promise<AgentEntity> => {
    const existing = agents[0]
    if (existing) {
      return existing
    }

    return createDefaultAgent()
  }, [agents, createDefaultAgent])

  const createSession = useCallback(async (agent: AgentEntity): Promise<CreateAgentSessionResponse> => {
    const session = (await dataApiService.post(`/agents/${agent.id}/sessions` as never, {
      body: getSessionForm(agent) as never
    })) as unknown as CreateAgentSessionResponse

    if (!session?.id) {
      throw new Error('Agent session creation returned no session id')
    }

    return session
  }, [])

  const sendInitialMessage = useCallback(
    async (agent: AgentEntity, session: CreateAgentSessionResponse, text: string) => {
      const sessionTopicId = buildAgentSessionTopicId(session.id)
      const assistant = getAssistantStub(agent, session)
      const userMessageId = uuid()
      const mainBlock = createMainTextBlock(userMessageId, text, {
        status: MessageBlockStatus.SUCCESS
      })
      const userMessageBlocks: MessageBlock[] = [mainBlock]
      const usage = await estimateUserPromptUsage({ content: text })
      const userMessage = createMessage('user', sessionTopicId, agent.id, {
        id: userMessageId,
        blocks: userMessageBlocks.map((block) => block.id),
        model: assistant.model,
        modelId: assistant.model?.id,
        usage
      })

      await dispatch(
        dispatchSendMessage(userMessage, userMessageBlocks, assistant, sessionTopicId, {
          agentId: agent.id,
          sessionId: session.id
        })
      )

      void EventEmitter.emit(EVENT_NAMES.SEND_MESSAGE, { topicId: sessionTopicId })
    },
    [dispatch]
  )

  const handoffToAgent = useCallback(
    async (text: string): Promise<boolean> => {
      if (isLoading) {
        throw new Error('Agent list is still loading')
      }

      if (!apiServerConfig.enabled || !apiServerRunning) {
        throw new Error('Agent API server is not available')
      }

      try {
        const agent = await ensureAgent()
        const session = await createSession(agent)
        const currentMap = cacheService.get('agent.session.active_id_map') ?? {}

        cacheService.set('agent.active_id', agent.id)
        cacheService.set('agent.session.active_id_map', { ...currentMap, [agent.id]: session.id })

        // Navigate first so the user always sees a reaction. Sending the
        // initial message may hang or fail if no model API is configured, so
        // it must not block the jump to the agent page.
        await navigate({ to: '/app/agents' })
        window.toast?.success?.('已交给 Cherry Agent 自主执行。')
        void sendInitialMessage(agent, session, text).catch((error) => {
          logger.warn('Failed to send initial agent message', error as Error)
        })
        return true
      } catch (error) {
        logger.warn('Agent handoff failed; falling back to chat handoff', error as Error)
        return false
      }
    },
    [apiServerConfig.enabled, apiServerRunning, createSession, ensureAgent, isLoading, navigate, sendInitialMessage]
  )

  return { handoffToAgent }
}
