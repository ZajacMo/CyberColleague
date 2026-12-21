import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'

import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@main/services/agents/services/SessionMessageOrchestrator', () => ({
  sessionMessageOrchestrator: { createSessionMessage: vi.fn() }
}))

import { CyberColleagueManagedExecutor } from './ManagedExecutor'

const temporaryRoots: string[] = []

afterEach(async () => {
  await Promise.all(temporaryRoots.splice(0).map((root) => fs.rm(root, { recursive: true, force: true })))
})

describe('CyberColleagueManagedExecutor', () => {
  it('creates and runs its own managed colleague without user agent setup', async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'cybercolleague-executor-'))
    temporaryRoots.push(root)
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      model: 'kimi:kimi-k2',
      accessiblePaths: [path.join(root, 'cybercolleague')],
      configuration: { cybercolleague_managed: true },
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    }
    const managedSession = {
      ...managedAgent,
      id: 'session-1',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    }
    const agents = {
      listAgents: vi.fn().mockResolvedValue({ agents: [], total: 0 }),
      createAgent: vi.fn().mockResolvedValue(managedAgent)
    }
    const sessions = {
      listSessions: vi.fn().mockResolvedValue({ sessions: [], total: 0 }),
      createSession: vi.fn().mockResolvedValue(managedSession)
    }
    const messages = {
      createSessionMessage: vi.fn().mockResolvedValue({
        stream: new ReadableStream({
          start(controller) {
            controller.enqueue({ type: 'text-delta', text: '我先检查内部工作区。' })
            controller.enqueue({ type: 'text-end' })
            controller.enqueue({ type: 'text-delta', text: '已完成' })
            controller.enqueue({ type: 'text-delta', text: '已完成第一轮检查。' })
            controller.enqueue({ type: 'text-end' })
            controller.close()
          }
        }),
        completion: Promise.resolve({})
      })
    }
    const executor = new CyberColleagueManagedExecutor({
      agents: agents as never,
      sessions: sessions as never,
      models: {
        getModels: vi.fn().mockResolvedValue({
          object: 'list',
          data: [
            {
              id: 'kimi:kimi-k2',
              object: 'model',
              created: 1,
              name: 'Kimi K2',
              owned_by: 'Kimi',
              provider: 'kimi',
              provider_model_id: 'kimi-k2',
              provider_type: 'anthropic'
            }
          ]
        })
      },
      messages: () => messages as never,
      getPreferredModelId: () => 'kimi::kimi-k2',
      getWorkspaceRoot: () => root
    })

    await expect(executor.execute('继续推进当前任务。')).resolves.toBe('已完成第一轮检查。')
    expect(agents.createAgent).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'CyberColleague',
        model: 'kimi:kimi-k2',
        allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
        configuration: expect.objectContaining({
          cybercolleague_managed: true,
          permission_mode: 'acceptEdits'
        })
      })
    )
    expect(agents.createAgent.mock.calls[0][0].accessiblePaths.map(path.dirname)).toEqual([
      path.join(root, 'cybercolleague', 'tasks')
    ])
    expect(sessions.createSession).toHaveBeenCalledWith('managed-1', { name: '主要任务' })
    expect(messages.createSessionMessage).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'session-1', agentId: 'managed-1' }),
      { content: '继续推进当前任务。' },
      expect.any(AbortController),
      { persist: true, displayContent: '继续推进当前任务。' }
    )
  })

  it('keeps only the newest cumulative snapshot from a streaming text block', async () => {
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
      configuration: { cybercolleague_managed: true, permission_mode: 'acceptEdits' }
    }
    const managedSession = {
      ...managedAgent,
      id: 'session-1',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    }
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn()
      } as never,
      sessions: {
        listSessions: vi.fn().mockResolvedValue({ sessions: [managedSession], total: 1 }),
        createSession: vi.fn()
      } as never,
      models: { getModels: vi.fn() },
      messages: {
        createSessionMessage: vi.fn().mockResolvedValue({
          stream: new ReadableStream({
            start(controller) {
              controller.enqueue({ type: 'text-delta', text: '任务' })
              controller.enqueue({ type: 'text-delta', text: '任务已完成' })
              controller.enqueue({ type: 'text-delta', text: '任务已完成。已在桌面生成 Word 文档。' })
              controller.enqueue({ type: 'text-end' })
              controller.close()
            }
          }),
          completion: Promise.resolve({})
        })
      } as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => '/unused'
    })

    await expect(executor.execute('执行任务。')).resolves.toBe('任务已完成。已在桌面生成 Word 文档。')
  })

  it('explains how to enable automatic execution when no compatible model is configured', async () => {
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [], total: 0 }),
        createAgent: vi.fn()
      } as never,
      sessions: {
        listSessions: vi.fn(),
        createSession: vi.fn()
      } as never,
      models: {
        getModels: vi.fn().mockResolvedValue({ object: 'list', data: [] })
      },
      messages: {
        createSessionMessage: vi.fn()
      } as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => '/unused'
    })

    await expect(executor.execute('继续')).rejects.toThrow('请先在“模型服务”中启用')
  })

  it('creates an isolated session for a newly captured task', async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'cybercolleague-new-task-'))
    temporaryRoots.push(root)
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      accessiblePaths: [path.join(root, 'cybercolleague', 'tasks', 'previous-task')],
      allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
      configuration: { cybercolleague_managed: true }
    }
    const oldSession = { id: 'old-session', agentId: managedAgent.id, agentType: 'claude-code' }
    const newSession = { id: 'new-session', agentId: managedAgent.id, agentType: 'claude-code' }
    const sessions = {
      listSessions: vi.fn().mockResolvedValue({ sessions: [oldSession], total: 1 }),
      createSession: vi.fn().mockResolvedValue(newSession)
    }
    const messages = {
      createSessionMessage: vi.fn().mockResolvedValue({
        stream: new ReadableStream({
          start(controller) {
            controller.enqueue({ type: 'text-delta', text: '开始新任务。' })
            controller.close()
          }
        }),
        completion: Promise.resolve({})
      })
    }
    const updateAgent = vi.fn(async (_id: string, update: Record<string, unknown>) => ({
      ...managedAgent,
      ...update
    }))
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn(),
        updateAgent
      } as never,
      sessions: sessions as never,
      models: { getModels: vi.fn() },
      messages: messages as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => root
    })

    await expect(executor.execute('执行刚摄取的任务。', { newSession: true })).resolves.toBe('开始新任务。')

    expect(sessions.listSessions).not.toHaveBeenCalled()
    expect(sessions.createSession).toHaveBeenCalledWith('managed-1', { name: '主要任务' })
    expect(updateAgent).toHaveBeenCalledWith(
      'managed-1',
      expect.objectContaining({
        accessiblePaths: [expect.not.stringContaining(path.join('cybercolleague', 'tasks', 'previous-task'))]
      })
    )
    expect(messages.createSessionMessage).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'new-session' }),
      expect.objectContaining({ content: '执行刚摄取的任务。' }),
      expect.any(AbortController),
      expect.anything()
    )
  })

  it('reuses the persisted task workspace id while starting a clean recovery session', async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'cybercolleague-recovered-task-'))
    temporaryRoots.push(root)
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      accessiblePaths: [path.join(root, 'cybercolleague', 'tasks', 'another-task')],
      allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
      configuration: { cybercolleague_managed: true }
    }
    const recoveredSession = { id: 'recovered-session', agentId: managedAgent.id, agentType: 'claude-code' }
    const updateAgent = vi.fn(async (_id: string, update: Record<string, unknown>) => ({
      ...managedAgent,
      ...update
    }))
    const sessions = {
      listSessions: vi.fn(),
      createSession: vi.fn().mockResolvedValue(recoveredSession)
    }
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn(),
        updateAgent
      } as never,
      sessions: sessions as never,
      models: { getModels: vi.fn() },
      messages: {
        createSessionMessage: vi.fn().mockResolvedValue({
          stream: new ReadableStream({
            start(controller) {
              controller.enqueue({ type: 'text-delta', text: '已核验并继续。' })
              controller.close()
            }
          }),
          completion: Promise.resolve({})
        })
      } as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => root
    })

    executor.beginTask('execution-running-42')
    await expect(executor.execute('恢复长任务。')).resolves.toBe('已核验并继续。')

    const expectedWorkspace = path.join(root, 'cybercolleague', 'tasks', 'execution-running-42')
    expect(updateAgent).toHaveBeenCalledWith(
      'managed-1',
      expect.objectContaining({ accessiblePaths: [expectedWorkspace] })
    )
    expect(sessions.listSessions).not.toHaveBeenCalled()
    expect(sessions.createSession).toHaveBeenCalledWith('managed-1', { name: '主要任务' })
    await expect(fs.stat(expectedWorkspace)).resolves.toMatchObject({})
  })

  it('aborts a managed turn when its deadline expires', async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'cybercolleague-executor-timeout-'))
    temporaryRoots.push(root)
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      configuration: { cybercolleague_managed: true }
    }
    const managedSession = {
      ...managedAgent,
      id: 'session-1',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    }
    let executionSignal: AbortSignal | undefined
    const messages = {
      createSessionMessage: vi.fn(async (_session: unknown, _input: unknown, abortController: AbortController) => {
        executionSignal = abortController.signal
        return {
          stream: new ReadableStream({ start: () => undefined }),
          completion: new Promise(() => undefined)
        }
      })
    }
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn()
      } as never,
      sessions: {
        listSessions: vi.fn().mockResolvedValue({ sessions: [managedSession], total: 1 }),
        createSession: vi.fn()
      } as never,
      models: { getModels: vi.fn() },
      messages: messages as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => root
    })

    await expect(
      executor.execute('整理刚才的信息。', {
        timeoutMs: 10,
        effort: 'low',
        thinking: { type: 'disabled' }
      })
    ).rejects.toThrow('执行超时')
    expect(executionSignal?.aborted).toBe(true)
    expect(messages.createSessionMessage).toHaveBeenCalledWith(
      expect.anything(),
      {
        content: '整理刚才的信息。',
        effort: 'low',
        thinking: { type: 'disabled' }
      },
      expect.any(AbortController),
      expect.anything()
    )
  })

  it('can explicitly cancel a managed turn', async () => {
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
      configuration: { cybercolleague_managed: true, permission_mode: 'acceptEdits' }
    }
    const managedSession = {
      ...managedAgent,
      id: 'session-1',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    }
    let executionSignal: AbortSignal | undefined
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn()
      } as never,
      sessions: {
        listSessions: vi.fn().mockResolvedValue({ sessions: [managedSession], total: 1 }),
        createSession: vi.fn()
      } as never,
      models: { getModels: vi.fn() },
      messages: {
        createSessionMessage: vi.fn(async (_session: unknown, _input: unknown, abortController: AbortController) => {
          executionSignal = abortController.signal
          return {
            stream: new ReadableStream({ start: () => undefined }),
            completion: new Promise(() => undefined)
          }
        })
      } as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => '/unused'
    })

    const execution = executor.execute('继续执行。')
    await vi.waitFor(() => expect(executionSignal).toBeDefined())
    expect(executor.cancel()).toBe(true)
    expect(executionSignal?.aborted).toBe(true)
    expect(executor.cancel()).toBe(false)
    void execution.catch(() => undefined)
  })

  it('surfaces an SDK completion failure even when its stream never closes', async () => {
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      configuration: { cybercolleague_managed: true }
    }
    const managedSession = {
      ...managedAgent,
      id: 'session-1',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    }
    let executionSignal: AbortSignal | undefined
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn()
      } as never,
      sessions: {
        listSessions: vi.fn().mockResolvedValue({ sessions: [managedSession], total: 1 }),
        createSession: vi.fn()
      } as never,
      models: { getModels: vi.fn() },
      messages: {
        createSessionMessage: vi.fn(async (_session: unknown, _input: unknown, abortController: AbortController) => {
          executionSignal = abortController.signal
          return {
            stream: new ReadableStream({ start: () => undefined }),
            completion: Promise.reject(new Error('执行子进程已退出'))
          }
        })
      } as never,
      getPreferredModelId: () => null,
      getWorkspaceRoot: () => '/unused'
    })

    await expect(executor.execute('继续执行。')).rejects.toThrow('执行子进程已退出')
    expect(executionSignal?.aborted).toBe(true)
  })

  it('pins the dedicated execution model on existing managed agents and refuses silent drift', async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'cybercolleague-pinned-model-'))
    temporaryRoots.push(root)
    let pinnedModel: string | null = 'deepseek:deepseek-chat'
    const managedAgent = {
      id: 'managed-1',
      type: 'claude-code',
      name: 'CyberColleague',
      model: 'kimi:kimi-k2',
      accessiblePaths: [path.join(root, 'cybercolleague', 'tasks', 'task-1')],
      allowedTools: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash'],
      configuration: { cybercolleague_managed: true, permission_mode: 'acceptEdits' }
    }
    const updateAgent = vi.fn(async (_id: string, update: Record<string, unknown>) => ({
      ...managedAgent,
      ...update
    }))
    const createSession = vi.fn().mockResolvedValue({
      id: 'session-pinned',
      agentId: managedAgent.id,
      agentType: 'claude-code'
    })
    const available = [
      {
        id: 'kimi:kimi-k2',
        object: 'model',
        created: 1,
        name: 'Kimi K2',
        owned_by: 'Kimi',
        provider: 'kimi',
        provider_model_id: 'kimi-k2',
        provider_type: 'anthropic'
      },
      {
        id: 'deepseek:deepseek-chat',
        object: 'model',
        created: 2,
        name: 'DeepSeek V3',
        owned_by: 'DeepSeek',
        provider: 'deepseek',
        provider_model_id: 'deepseek-chat',
        provider_type: 'anthropic'
      }
    ]
    const executor = new CyberColleagueManagedExecutor({
      agents: {
        listAgents: vi.fn().mockResolvedValue({ agents: [managedAgent], total: 1 }),
        createAgent: vi.fn(),
        updateAgent
      } as never,
      sessions: {
        listSessions: vi.fn().mockResolvedValue({ sessions: [], total: 0 }),
        createSession
      } as never,
      models: {
        getModels: vi.fn().mockResolvedValue({ object: 'list', data: available })
      } as never,
      messages: {
        createSessionMessage: vi.fn(async () => ({
          stream: new ReadableStream({
            start(controller) {
              controller.enqueue({ type: 'text-delta', text: '已使用固定执行模型。' })
              controller.close()
            }
          }),
          completion: Promise.resolve({})
        }))
      } as never,
      getPreferredModelId: () => 'kimi::kimi-k2',
      getPinnedModelId: () => pinnedModel,
      getWorkspaceRoot: () => root
    })

    const inspection = await executor.inspectExecutionModels()
    expect(inspection.configured).toBe(true)
    expect(inspection.selectedModelId).toBe('deepseek:deepseek-chat')
    expect(inspection.pinnedModelId).toBe('deepseek:deepseek-chat')

    await expect(executor.execute('执行任务。')).resolves.toBe('已使用固定执行模型。')
    expect(updateAgent).toHaveBeenCalledWith(
      'managed-1',
      expect.objectContaining({ model: 'deepseek:deepseek-chat' })
    )

    pinnedModel = 'removed-provider:missing-model'
    const drifted = await executor.inspectExecutionModels()
    expect(drifted.configured).toBe(false)
    expect(drifted.driftError).toContain('避免静默切换')
    await expect(executor.execute('再次执行。')).rejects.toThrow('避免静默切换')
  })
})
