import '@testing-library/jest-dom/vitest'

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { CyberColleagueWorkbench, toProjectSnapshot } from './CyberColleagueWorkbench'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const fixture = () =>
  toProjectSnapshot({
    goal: '复现研究结果',
    current_phase: 'quick_intake',
    task_status: 'UNDERSTANDING',
    known_facts: { dataset: '已提供数据', baseline: true },
    missing_questions: ['预算是多少？'],
    deep_questions: ['预算是多少？', '使用哪个版本？'],
    checklist: {
      slots: [
        { key: 'constraint', status: 'filled', value: '仅本地运行' },
        { key: 'deadline', status: 'confirmed', value: '周五前交付' }
      ]
    },
    pending_steps: ['运行实验'],
    completed_steps: ['核查材料'],
    research_findings: [
      {
        item_id: 'paper',
        title: '论文结论',
        summary: '正文报告 91.2%',
        read_ok: true,
        analysis_ok: true,
        evidence_excerpt: 'Table 1: 91.2%'
      }
    ],
    memory_by_layer: { working: [{ id: 'decision', title: '固定评估口径', content: '不改变原文指标' }] }
  })

describe('CyberColleagueWorkbench', () => {
  it('normalizes missing data without inventing progress or memory', () => {
    const snapshot = toProjectSnapshot(null)
    expect(snapshot.goal).toBe('')
    expect(snapshot.phase).toBe('quick_intake')
    expect(snapshot.memories).toEqual({})
    expect(snapshot.completed).toEqual([])
    expect(toProjectSnapshot({ current_phase: 'made-up', research_findings: [{}] }).findings[0].verified).toBe(false)
  })

  it('retains structured facts, constraints and de-duplicated questions', () => {
    const snapshot = fixture()
    expect(snapshot.facts).toEqual(['dataset: 已提供数据', 'baseline: true'])
    expect(snapshot.constraints).toEqual(['仅本地运行', '周五前交付'])
    expect(snapshot.questions).toEqual(['预算是多少？', '使用哪个版本？'])
  })

  it('changes the inspected stage without changing the actual phase or losing shared memory', () => {
    const snapshot = fixture()
    const onContinue = vi.fn()
    render(
      <CyberColleagueWorkbench snapshot={snapshot} busy={false} onContinue={onContinue}>
        <div>持续协作区</div>
      </CyberColleagueWorkbench>
    )
    fireEvent.click(screen.getByRole('button', { name: /phaseNames.deep_research/ }))
    expect(screen.getByText('正文报告 91.2%')).toBeInTheDocument()
    expect(screen.getByText('Table 1: 91.2%')).toBeInTheDocument()
    expect(screen.getByText('固定评估口径')).toBeInTheDocument()
    expect(screen.getByText('持续协作区')).toBeInTheDocument()
    expect(snapshot.phase).toBe('quick_intake')
    expect(onContinue).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: /workbench.researchAction/ }))
    expect(onContinue).toHaveBeenCalledWith('settings.cyberColleague.workbench.researchPrompt')
  })

  it('shows real plan progress and disables continuation during execution', () => {
    const snapshot = fixture()
    snapshot.phase = 'execution'
    render(
      <CyberColleagueWorkbench snapshot={snapshot} busy onContinue={vi.fn()}>
        <div>协作区</div>
      </CyberColleagueWorkbench>
    )
    expect(screen.getByText('核查材料')).toBeInTheDocument()
    expect(screen.getByText('运行实验')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /workbench.executionAction/ })).toBeDisabled()
  })
})
