(() => {
  const I18N = {
    en: {
      'nav.why': 'Why',
      'nav.pillars': 'Architecture',
      'nav.principles': 'Principles',
      'nav.quickstart': 'Quick Start',
      'hero.pill1': 'macOS & Windows',
      'hero.pill2': 'Electron + React + Python',
      'hero.title': 'Turn a live desktop kickoff into verified, end-to-end work.',
      'hero.subtitle':
        'CyberColleague watches your shared screen, listens in English and Chinese, asks only the blockers that change execution, runs tools behind hard safety boundaries, and verifies results before delivery.',
      'hero.ctaPrimary': 'View on GitHub',
      'hero.ctaSecondary': 'Try Interactive Workbench',
      'wb.subtitle': 'Interactive 3-Stage Preview',
      'wb.connected': 'BrainSession · Connected',
      'wb.tabIntake': 'Quick Intake',
      'wb.tabResearch': 'Deep Research',
      'wb.tabExecution': 'Execution & Verify',
      'compare.kicker': 'Why CyberColleague',
      'compare.title': 'Stop acting as a context courier for AI.',
      'compare.lead':
        'Most assistants live inside a text box. CyberColleague joins the real work on your desktop and refuses to pretend unverified work is done.',
      'compare.colDim': 'Dimension',
      'compare.colChat': 'Chat Shells',
      'compare.colAgent': 'One-Shot Agents',
      'compare.colCyber': 'CyberColleague',
      'compare.r1d': 'Context Handoff',
      'compare.r1c': 'Copy, paste, and re-explain',
      'compare.r1a': 'Detailed upfront prompt',
      'compare.r1y': 'Share your screen and talk naturally',
      'compare.r2d': 'Ambiguity & Follow-ups',
      'compare.r2c': 'Guesses or dumps questionnaires',
      'compare.r2a': 'Hidden assumptions',
      'compare.r2y': '0 questions when clear; 1–3 grounded blockers when not',
      'compare.r3d': 'Perception Honesty',
      'compare.r3c': 'Blur between glance and full read',
      'compare.r3a': 'Opaque background actions',
      'compare.r3y': 'Explicitly separates glanced, transcribed, studied & verified',
      'compare.r4d': 'Cross-Phase Continuity',
      'compare.r4c': 'Fragmented prompt handoffs',
      'compare.r4a': 'Resets after each task',
      'compare.r4y': 'Single persisted BrainSession across restarts',
      'compare.r5d': 'Safety Boundary',
      'compare.r5c': 'Text suggestions only',
      'compare.r5a': 'Soft prompt-only guardrails',
      'compare.r5y': 'Hard PreToolUse & canUseTool interception',
      'compare.r6d': 'Delivery Standard',
      'compare.r6c': 'Confident prose',
      'compare.r6a': 'Unchecked completion claims',
      'compare.r6y': 'Verification required before DELIVERED',
      'pillars.kicker': 'Engineering Pillars',
      'pillars.title': 'Built for continuous desktop collaboration.',
      'pillars.lead':
        'Six focused systems keep perception fast, state durable, orchestration invisible, and tool execution safe.',
      'p1.t': 'Time-Aligned Screen & Voice',
      'p1.d':
        'Full-display capture and Silero VAD / Whisper / optional Doubao realtime speech bind every utterance to its contemporaneous capture_id.',
      'p2.t': '95% Auditable Readiness Gate',
      'p2.d':
        'Simple reversible tasks start with zero questions. Complex tasks ask grounded blockers and never auto-approve consequential risk offline.',
      'p3.t': 'Shared Task Brain',
      'p3.d':
        'One BrainSession stores goals, constraints, sources, decisions, verification logs, and layered memory across intake, research, and execution.',
      'p4.t': 'macOS & Win32 Semantics',
      'p4.d':
        'Native accessibility and Win32 probes detect foreground apps, document titles, file paths, and page changes alongside OCR.',
      'p5.t': 'Hard Boundary Guard',
      'p5.d':
        'Deterministic interception pauses destructive deletes, git push, deploys, outbound POSTs, global installs, and secret or out-of-workspace writes.',
      'p6.t': 'Async Multiplexed Bridge',
      'p6.d':
        'Stdio JSON-RPC over asyncio serves non-blocking reads, serializes writes per session key, flushes memory in the background, and boots with stdlib.',
      'principles.kicker': 'Colleague Contract',
      'principles.title': 'Rules the product refuses to break.',
      'pr1.t': 'Glancing at one page is not reading the document.',
      'pr1.d':
        'Every conclusion tracks provenance and depth. Visual snapshots are labeled honestly until the underlying file is fully parsed and studied.',
      'pr2.t': 'Zero questionnaires for clear tasks.',
      'pr2.d':
        'Internal checklists stay backstage. If a request is concrete and reversible, CyberColleague begins working instead of interrogating the user.',
      'pr3.t': 'Hard pauses on irreversible boundaries.',
      'pr3.d':
        'Publishing, spending, deleting, credential access, and out-of-workspace writes require explicit user approval in the UI.',
      'pr4.t': 'No verified check, no delivery.',
      'pr4.d':
        'After any tool action, the task must pass verification before entering DELIVERED. Failed checks loop back to diagnose and retry.',
      'qs.kicker': 'Quick Start',
      'qs.title': 'Run locally from source.',
      'qs.lead':
        'Requires Python 3.10+ with uv for the bridge and Node / corepack pnpm for the Electron desktop workbench.',
      'qs.pyTitle': 'Python Bridge (Tests & Lint)',
      'qs.appTitle': 'Electron Desktop App',
      'qs.copy': 'Copy',
      'qs.copied': 'Copied',
      'footer.copy': 'CyberColleague · Independent open-source desktop AI colleague (AGPL-3.0)',
      'footer.docs': 'Docs'
    },
    zh: {
      'nav.why': '为什么做它',
      'nav.pillars': '系统架构',
      'nav.principles': '行为准则',
      'nav.quickstart': '快速开始',
      'hero.pill1': 'macOS 与 Windows',
      'hero.pill2': 'Electron + React + Python',
      'hero.title': '把一次桌面启动会，直接变成经验证的端到端交付。',
      'hero.subtitle':
        'CyberColleague 读取共享屏幕、持续听取中英文说明，只追问真正阻塞执行的少量问题，在硬安全边界内调用工具，并在交付前严格验证结果。',
      'hero.ctaPrimary': '查看 GitHub 仓库',
      'hero.ctaSecondary': '体验交互式工作台',
      'wb.subtitle': '三阶段交互式预览',
      'wb.connected': 'BrainSession · 已连接',
      'wb.tabIntake': '快速摄取',
      'wb.tabResearch': '深入研究',
      'wb.tabExecution': '执行与验证',
      'compare.kicker': '为什么需要 CyberColleague',
      'compare.title': '别再替 AI 当上下文搬运工。',
      'compare.lead': '大多数助手困在对话框里。CyberColleague 直接加入你的桌面工作流，并且绝不把未验证的输出假装成完成。',
      'compare.colDim': '维度',
      'compare.colChat': '常规聊天壳',
      'compare.colAgent': '一次性 Agent',
      'compare.colCyber': 'CyberColleague',
      'compare.r1d': '上下文交接',
      'compare.r1c': '复制粘贴、反复重讲背景',
      'compare.r1a': '提前写好长 Prompt',
      'compare.r1y': '共享屏幕，边翻材料边自然口述',
      'compare.r2d': '模糊需求澄清',
      'compare.r2c': '盲猜硬做或抛表单问卷',
      'compare.r2a': '隐式假设直接推进',
      'compare.r2y': '明确任务零追问；复杂任务仅问 1–3 个有证据阻塞点',
      'compare.r3d': '感知诚实度',
      'compare.r3c': '混淆截图与读完全文',
      'compare.r3a': '后台过程黑箱不透明',
      'compare.r3y': '严格区分只看到、已转写、已深读与已验证',
      'compare.r4d': '跨阶段连续性',
      'compare.r4c': '多阶段 Prompt 易断裂',
      'compare.r4a': '单次交付即重置',
      'compare.r4y': '持久化单一 BrainSession，支持重启恢复',
      'compare.r5d': '安全边界',
      'compare.r5c': '仅给文本建议',
      'compare.r5a': '仅靠系统提示软约束',
      'compare.r5y': 'PreToolUse 与 canUseTool 硬拦截授权',
      'compare.r6d': '交付标准',
      'compare.r6c': '输出自信文字',
      'compare.r6a': '未检查即宣称完成',
      'compare.r6y': '通过验证门控后才允许 DELIVERED',
      'pillars.kicker': '工程支柱',
      'pillars.title': '为持续桌面协作而构建。',
      'pillars.lead': '六个清晰的系统模块，保证感知足够快、状态可持久化、编排全隐身、工具执行可控。',
      'p1.t': '时间对齐的屏幕与语音',
      'p1.d': '整屏捕获结合 Silero VAD / Whisper / 可选豆包实时语音，每段口述严格绑定说话当下的 capture_id。',
      'p2.t': '可审计 95% 准备度门控',
      'p2.d': '简单可逆任务零追问启动；复杂任务依据用户原话提出阻塞问题，离线时绝不对高风险动作自动放行。',
      'p3.t': '共享任务大脑',
      'p3.d': '单一 BrainSession 统一存储目标、约束、来源、决策、验证记录与分层记忆，贯通三个工作阶段。',
      'p4.t': 'macOS / Win32 窗口语义',
      'p4.d': '结合原生 Accessibility 与 Win32 API 提取前台应用、窗口标题、文件路径与页码变化。',
      'p5.t': '工具执行硬边界门控',
      'p5.d': '确定性拦截递归删除、git push、部署发布、外发 POST、全局安装以及敏感或工作区外文件写入。',
      'p6.t': '异步多路复用 Bridge',
      'p6.d': '基于 asyncio 的 JSON-RPC bridge 实现读请求无阻塞、写操作按会话加锁、后台异步刷盘及标准库冷启动。',
      'principles.kicker': '同事契约',
      'principles.title': '绝不妥协的四条底线。',
      'pr1.t': '看到一页，绝不声称读完全文。',
      'pr1.d': '每条结论都绑定来源与阅读深度。文件未完整解析前，状态诚实标注为“只看到”。',
      'pr2.t': '明确任务不弹问卷。',
      'pr2.d': '内部动态清单始终留在后台；只要任务明确可逆，就直接开始推进。',
      'pr3.t': '不可逆边界强制暂停授权。',
      'pr3.d': '发布、付费、删除、密钥访问与工作区外写入必须在界面得到明确批准。',
      'pr4.t': '未通过验证，禁止进入交付。',
      'pr4.d': '每次工具动作后必须完成验证；失败自动返回排查与重做。',
      'qs.kicker': '快速开始',
      'qs.title': '从源码本地运行。',
      'qs.lead': 'Bridge 需要 Python 3.10+ 与 uv；桌面工作台需要 Node 与 corepack pnpm。',
      'qs.pyTitle': 'Python Bridge（测试与检查）',
      'qs.appTitle': 'Electron 桌面应用',
      'qs.copy': '复制',
      'qs.copied': '已复制',
      'footer.copy': 'CyberColleague · 独立开源桌面 AI 同事（AGPL-3.0）',
      'footer.docs': '文档'
    }
  }

  const STAGES = {
    intake: {
      readiness: 65,
      en: {
        badges: { intake: '● Active', research: 'Pending', execution: 'Pending' },
        title: 'Live Screen & Voice Kickoff',
        chip: 'Listening',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: 'Captured full Display 1 + foreground Adobe Acrobat',
            detail: 'Window event: FILE_OPENED requirements.pdf · PAGE_CHANGED page 3'
          },
          {
            done: true,
            title: 'Transcribed speech segment #02 (bound to capture_id #02)',
            detail: '“Compare our baseline logs with requirements.pdf and keep everything local.”'
          },
          {
            done: false,
            title: 'One grounded blocker detected',
            detail: '“Should the final metrics report be English only, or bilingual EN/ZH?”'
          }
        ],
        goal: 'Compare baseline models and prepare report',
        constraints: ['Local workspace only'],
        sources: [
          { name: 'requirements.pdf (p.3)', depth: 'Glanced', glanced: true },
          { name: 'voice_seg_02.wav', depth: 'Transcribed', glanced: true }
        ],
        memory: 'working: 2 · context: 3 · exec: 0',
        floatTitle: 'Display 1 Shared',
        floatSub: 'Silero VAD · capture_id #02 · synced'
      },
      zh: {
        badges: { intake: '● 进行中', research: '待开始', execution: '待开始' },
        title: '实时屏幕与语音启动会',
        chip: '收音中',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: '已捕获显示器 1 与前台 Adobe Acrobat 窗口',
            detail: '语义事件：FILE_OPENED requirements.pdf · PAGE_CHANGED 第 3 页'
          },
          {
            done: true,
            title: '已转写语音段 #02（绑定当时 capture_id #02）',
            detail: '“对照 requirements.pdf 比较基线日志，所有内容先留在本地。”'
          },
          {
            done: false,
            title: '识别到 1 个真实阻塞问题',
            detail: '“最终指标报告只需要英文版，还是中英双语版？”'
          }
        ],
        goal: '对照基线模型结果并整理报告',
        constraints: ['仅本地工作区'],
        sources: [
          { name: 'requirements.pdf (p.3)', depth: '只看到', glanced: true },
          { name: 'voice_seg_02.wav', depth: '已转写', glanced: true }
        ],
        memory: 'working: 2 · context: 3 · exec: 0',
        floatTitle: '显示器 1 共享中',
        floatSub: 'Silero VAD · capture_id #02 · 已对齐'
      }
    },
    research: {
      readiness: 92,
      en: {
        badges: { intake: '✓ Done', research: '● Active', execution: 'Pending' },
        title: 'Deep Reading & Evidence Cross-Check',
        chip: 'Studying Files',
        chipClass: '',
        items: [
          {
            done: true,
            title: 'Parsed full requirements.pdf (pages 1–12)',
            detail: 'Extracted 3 hard rubric constraints with page citations; zero conflicts found.'
          },
          {
            done: true,
            title: 'Inspected baseline_eval.py & raw experiment logs',
            detail: 'Matched metric definitions (macro-F1 & p95 latency) against the PDF specification.'
          },
          {
            done: true,
            title: 'User answered Round-2 decision question',
            detail: '“Deliver both English and Chinese tables, and ask before any git push.”'
          }
        ],
        goal: 'Compare baseline models and ship bilingual report',
        constraints: ['Local workspace only', 'Bilingual EN / ZH', 'Ask before git push'],
        sources: [
          { name: 'requirements.pdf', depth: 'Studied', glanced: false },
          { name: 'slides.pdf (p.3)', depth: 'Glanced', glanced: true },
          { name: 'baseline_eval.py', depth: 'Studied', glanced: false }
        ],
        memory: 'working: 3 · research: 6 · exec: 0',
        floatTitle: 'Display 1 Shared',
        floatSub: 'Deep reader active · 2 files studied'
      },
      zh: {
        badges: { intake: '✓ 已完成', research: '● 进行中', execution: '待开始' },
        title: '材料深读与证据交叉验证',
        chip: '深读中',
        chipClass: '',
        items: [
          {
            done: true,
            title: '已完整解析 requirements.pdf（第 1–12 页）',
            detail: '提取 3 条硬性评分约束并标注页码出处；未发现来源冲突。'
          },
          {
            done: true,
            title: '已核查 baseline_eval.py 与原始实验日志',
            detail: '已将 macro-F1 与 p95 延迟口径与 PDF 规范逐项对应。'
          },
          {
            done: true,
            title: '已记录第二轮决策回答',
            detail: '“交付中英双语表格，执行 git push 前先征得确认。”'
          }
        ],
        goal: '对照基线模型结果并交付双语报告',
        constraints: ['仅本地工作区', '中英双语', 'push 前需确认'],
        sources: [
          { name: 'requirements.pdf', depth: '已深读', glanced: false },
          { name: 'slides.pdf (p.3)', depth: '只看到', glanced: true },
          { name: 'baseline_eval.py', depth: '已深读', glanced: false }
        ],
        memory: 'working: 3 · research: 6 · exec: 0',
        floatTitle: '显示器 1 共享中',
        floatSub: '后台深读运行中 · 已深读 2 份材料'
      }
    },
    execution: {
      readiness: 97,
      en: {
        badges: { intake: '✓ Done', research: '✓ Done', execution: '● Active' },
        title: 'Current Work',
        chipPending: 'Awaiting Approval',
        chipAllowed: 'Verified & Delivered',
        chipDenied: 'Paused safely',
        items: [
          {
            done: true,
            title: 'Studied requirements.pdf & baseline repository',
            detail: 'Full PDF read (pages 1–12) · 3 hard constraints verified.'
          },
          {
            done: true,
            title: 'Generated bilingual metrics report & verified outputs',
            detail: 'pytest: 515 passed · report_en.md & report_zh.md matched raw logs.'
          }
        ],
        approvalTitle: 'Hard Execution Boundary — User Authorization Required',
        approvalDesc: 'Dimension: deploy · Intercepted by PreToolUse guard before executing.',
        approvalCmd: '$ git push origin main',
        btnDeny: 'Deny & Stop',
        btnAllow: 'Allow Once',
        btnReset: 'Reset Demo',
        allowedTitle: 'Authorized once — Verification passed & delivered',
        allowedDesc: 'Remote push simulated and final deliverable moved to DELIVERED.',
        deniedTitle: 'Denied — Local deliverables preserved safely',
        deniedDesc: 'No external command ran. Verified reports remain in your local workspace.',
        goal: 'Compare baseline models and ship verified report',
        constraints: ['Local workspace only', 'Bilingual EN / ZH', 'Ask before git push'],
        sources: [
          { name: 'requirements.pdf', depth: 'Studied', glanced: false },
          { name: 'slides.pdf (p.3)', depth: 'Glanced', glanced: true },
          { name: 'baseline_eval.py', depth: 'Verified', glanced: false }
        ],
        memory: 'working: 4 · research: 6 · exec: 3',
        floatTitle: 'Display 1 Shared',
        floatSub: 'Silero VAD · Doubao Live · #04'
      },
      zh: {
        badges: { intake: '✓ 已完成', research: '✓ 已完成', execution: '● 进行中' },
        title: '当前执行工作',
        chipPending: '等待授权',
        chipAllowed: '已验证并交付',
        chipDenied: '已安全暂停',
        items: [
          {
            done: true,
            title: '已深读 requirements.pdf 与基线仓库',
            detail: '完整阅读第 1–12 页 · 3 条硬约束已核验。'
          },
          {
            done: true,
            title: '已生成中英双语指标报告并通过核对',
            detail: 'pytest: 515 passed · 报告数字与原始日志一致。'
          }
        ],
        approvalTitle: '硬执行边界门控 — 需要你的明确授权',
        approvalDesc: '维度：deploy · 已由 PreToolUse 守卫在执行前自动拦截。',
        approvalCmd: '$ git push origin main',
        btnDeny: '拒绝并停止',
        btnAllow: '允许本次操作',
        btnReset: '重置演示',
        allowedTitle: '已授权执行 — 验证通过并完成交付',
        allowedDesc: '已模拟完成远端推送，任务状态更新为 DELIVERED。',
        deniedTitle: '已拒绝 — 本地成果安全保留',
        deniedDesc: '未执行任何外部命令，经验证的报告仍保存在本地工作区。',
        goal: '对照基线模型结果并交付双语报告',
        constraints: ['仅本地工作区', '中英双语', 'push 前需确认'],
        sources: [
          { name: 'requirements.pdf', depth: '已深读', glanced: false },
          { name: 'slides.pdf (p.3)', depth: '只看到', glanced: true },
          { name: 'baseline_eval.py', depth: '已验证', glanced: false }
        ],
        memory: 'working: 4 · research: 6 · exec: 3',
        floatTitle: '显示器 1 共享中',
        floatSub: 'Silero VAD · 豆包实时语音 · #04'
      }
    }
  }

  let lang = 'en'
  let stage = 'execution'
  let approvalState = 'pending' // pending | allowed | denied

  const mainEl = document.getElementById('wbMain')
  const sidebarEl = document.getElementById('wbSidebar')
  const langToggle = document.getElementById('langToggle')
  const themeToggle = document.getElementById('themeToggle')
  const tabs = Array.from(document.querySelectorAll('.wb-tab'))

  function el(tag, className, text) {
    const node = document.createElement(tag)
    if (className) node.className = className
    if (text !== undefined) node.textContent = text
    return node
  }

  function applyStaticI18n() {
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en'
    document.querySelectorAll('[data-i18n]').forEach((node) => {
      const key = node.getAttribute('data-i18n')
      const val = I18N[lang][key]
      if (val) node.textContent = val
    })
    langToggle.textContent = lang === 'en' ? '中文' : 'EN'
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark'
    themeToggle.textContent = isDark ? (lang === 'en' ? 'Light' : '浅色') : (lang === 'en' ? 'Dark' : '深色')
  }

  function renderWorkbench() {
    const data = STAGES[stage][lang]
    const readiness = STAGES[stage].readiness

    tabs.forEach((tab) => {
      const selected = tab.dataset.stage === stage
      tab.setAttribute('aria-selected', String(selected))
    })
    document.getElementById('badge-intake').textContent = data.badges.intake
    document.getElementById('badge-research').textContent = data.badges.research
    document.getElementById('badge-execution').textContent = data.badges.execution

    mainEl.replaceChildren()
    const head = el('div', 'wb-main-head')
    head.appendChild(el('h3', '', data.title))
    if (stage === 'execution') {
      const chipText =
        approvalState === 'allowed'
          ? data.chipAllowed
          : approvalState === 'denied'
            ? data.chipDenied
            : data.chipPending
      const chipClass =
        approvalState === 'allowed' ? 'wb-chip success' : approvalState === 'denied' ? 'wb-chip danger' : 'wb-chip amber'
      head.appendChild(el('span', chipClass, chipText))
    } else {
      head.appendChild(el('span', data.chipClass ? `wb-chip ${data.chipClass}` : 'wb-chip', data.chip))
    }
    mainEl.appendChild(head)

    const list = el('ul', 'wb-list')
    data.items.forEach((item) => {
      const li = el('li', 'wb-item')
      li.appendChild(el('span', item.done ? 'wb-item-icon' : 'wb-item-icon pending', item.done ? '✓' : '?'))
      const body = el('div')
      body.appendChild(el('div', 'wb-item-title', item.title))
      body.appendChild(el('div', 'wb-item-detail', item.detail))
      li.appendChild(body)
      list.appendChild(li)
    })
    mainEl.appendChild(list)

    if (stage === 'execution') {
      const box = el(
        'div',
        approvalState === 'allowed'
          ? 'wb-approval allowed'
          : approvalState === 'denied'
            ? 'wb-approval denied'
            : 'wb-approval'
      )
      box.appendChild(
        el(
          'div',
          'wb-approval-title',
          approvalState === 'allowed'
            ? data.allowedTitle
            : approvalState === 'denied'
              ? data.deniedTitle
              : data.approvalTitle
        )
      )
      box.appendChild(
        el(
          'p',
          'wb-approval-desc',
          approvalState === 'allowed'
            ? data.allowedDesc
            : approvalState === 'denied'
              ? data.deniedDesc
              : data.approvalDesc
        )
      )
      if (approvalState === 'pending') {
        box.appendChild(el('code', 'wb-cmd', data.approvalCmd))
      }
      const actions = el('div', 'wb-approval-actions')
      if (approvalState === 'pending') {
        const deny = el('button', 'btn btn-secondary btn-sm', data.btnDeny)
        deny.type = 'button'
        deny.addEventListener('click', () => {
          approvalState = 'denied'
          renderWorkbench()
        })
        const allow = el('button', 'btn btn-primary btn-sm', data.btnAllow)
        allow.type = 'button'
        allow.addEventListener('click', () => {
          approvalState = 'allowed'
          renderWorkbench()
        })
        actions.append(deny, allow)
      } else {
        const reset = el('button', 'btn btn-secondary btn-sm', data.btnReset)
        reset.type = 'button'
        reset.addEventListener('click', () => {
          approvalState = 'pending'
          renderWorkbench()
        })
        actions.appendChild(reset)
      }
      box.appendChild(actions)
      mainEl.appendChild(box)
    }

    const floating = el('div', 'wb-floating')
    const floatLeft = el('div', 'wb-floating-left')
    floatLeft.appendChild(el('div', 'wb-screen-thumb'))
    const floatText = el('div')
    const floatTitle = el('div', 'wb-floating-title')
    floatTitle.appendChild(el('span', 'dot'))
    floatTitle.appendChild(document.createTextNode(data.floatTitle))
    floatText.appendChild(floatTitle)
    floatText.appendChild(el('div', 'wb-floating-sub', data.floatSub))
    floatLeft.appendChild(floatText)
    floating.appendChild(floatLeft)

    const wave = el('div', 'wb-wave')
    wave.setAttribute('aria-hidden', 'true')
    for (let i = 0; i < 4; i += 1) wave.appendChild(document.createElement('i'))
    floating.appendChild(wave)
    mainEl.appendChild(floating)

    sidebarEl.replaceChildren()
    const sHead = el('div', 'wb-side-head')
    sHead.appendChild(el('h4', '', lang === 'en' ? 'Shared Task Brain' : '共享任务大脑'))
    sHead.appendChild(el('span', 'wb-readiness-num', `${readiness}%`))
    sidebarEl.appendChild(sHead)

    const bar = el('div', 'wb-bar')
    const fill = el('div', 'wb-bar-fill')
    fill.style.width = `${readiness}%`
    bar.appendChild(fill)
    sidebarEl.appendChild(bar)

    const goalSec = el('div', 'wb-side-section')
    goalSec.appendChild(el('div', 'wb-side-label', lang === 'en' ? 'Task Goal' : '任务目标'))
    goalSec.appendChild(el('p', 'wb-side-goal', data.goal))
    sidebarEl.appendChild(goalSec)

    const cSec = el('div', 'wb-side-section')
    cSec.appendChild(el('div', 'wb-side-label', lang === 'en' ? 'Confirmed Constraints' : '已确认约束'))
    const tags = el('div', 'wb-tags')
    data.constraints.forEach((c) => tags.appendChild(el('span', 'wb-tag', `✓ ${c}`)))
    cSec.appendChild(tags)
    sidebarEl.appendChild(cSec)

    const srcSec = el('div', 'wb-side-section')
    srcSec.appendChild(el('div', 'wb-side-label', lang === 'en' ? 'Sources & Depth' : '来源与深度'))
    const ul = el('ul', 'wb-sources')
    data.sources.forEach((s) => {
      const li = el('li')
      li.appendChild(el('span', '', s.name))
      li.appendChild(el('span', s.glanced ? 'wb-depth glanced' : 'wb-depth', s.depth))
      ul.appendChild(li)
    })
    srcSec.appendChild(ul)
    sidebarEl.appendChild(srcSec)

    const memSec = el('div', 'wb-side-section')
    memSec.appendChild(el('div', 'wb-side-label', lang === 'en' ? 'Layered Memory' : '分层记忆'))
    memSec.appendChild(el('div', 'wb-code', data.memory))
    sidebarEl.appendChild(memSec)
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      stage = tab.dataset.stage || 'execution'
      renderWorkbench()
    })
  })

  langToggle.addEventListener('click', () => {
    lang = lang === 'en' ? 'zh' : 'en'
    applyStaticI18n()
    renderWorkbench()
  })

  themeToggle.addEventListener('click', () => {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark'
    if (isDark) document.documentElement.removeAttribute('data-theme')
    else document.documentElement.setAttribute('data-theme', 'dark')
    applyStaticI18n()
  })

  document.querySelectorAll('.copy-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const target = document.getElementById(btn.dataset.copyTarget)
      if (!target) return
      try {
        await navigator.clipboard.writeText(target.textContent || '')
        btn.textContent = I18N[lang]['qs.copied']
        setTimeout(() => {
          btn.textContent = I18N[lang]['qs.copy']
        }, 1600)
      } catch {
        // Ignore clipboard errors in restricted contexts.
      }
    })
  })

  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
    document.documentElement.setAttribute('data-theme', 'dark')
  }
  applyStaticI18n()
  renderWorkbench()
})()
