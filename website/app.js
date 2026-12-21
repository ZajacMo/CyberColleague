(() => {
  const PAGE_TITLE = {
    en: 'CyberColleague — Brief Like a Colleague, Get Verified Work',
    zh: 'CyberColleague — 像真人同事一样交接与交付的开源桌面 AI'
  }

  const I18N = {
    en: {
      'nav.deliveries': 'What It Delivers',
      'nav.highlights': 'Highlights',
      'nav.compare': 'How It Differs',
      'nav.quickstart': 'Run Locally',
      'hero.pill1': 'macOS & Windows Desktop',
      'hero.pill2': 'Zero Prompt Packaging · Zero Agent Setup',
      'hero.pill3': 'Local-First · Open Source (AGPL-3.0)',
      'hero.title': 'Brief it like a real colleague. Get back verified, finished work.',
      'hero.subtitle':
        'Stop screenshotting, copy-pasting, and babysitting prompts. Share your screen and talk through your files—CyberColleague reads every source in full, asks only when a real decision matters, completes the work locally, and checks its own output before handing it back.',
      'hero.ctaDownload': 'Download for Windows & macOS',
      'hero.ctaPrimary': 'Try Interactive Preview',
      'hero.ctaSecondary': 'View on GitHub',
      'liveCapture.summary': 'Real Desktop App Recording: 1-Key Setup → Conflict Caught → Verified Local File',
      'wb.subtitle': 'From a 2-Minute Briefing to Verified Files',
      'wb.connected': 'Local Workspace · Every Step Traceable',
      'wb.tabIntake': 'Show & Talk (Briefing)',
      'wb.tabResearch': 'Read & Align (Decisions)',
      'wb.tabExecution': 'Verify & Deliver (Results)',
      'deliv.kicker': 'What Lands on Your Desk',
      'deliv.title': 'You don’t need more chat advice. You need finished work you can trust.',
      'deliv.lead':
        'Whether it’s messy experiment logs, a 12-page project spec, or scattered team notes, you spend two minutes showing what you have—and get back checked, traceable deliverables.',
      'deliv.lblHandoff': 'You Hand Off',
      'deliv.lblDelivered': 'Delivered to You',
      'deliv.lblSaved': 'Why It Saves Rework',
      's1.title': 'Research Data & Verified Report',
      's1.handoff':
        'Open your reference PDF, raw result CSVs, and script folder; talk through the comparison you need.',
      's1.delivered':
        'Fixed, runnable evaluation script + regenerated charts + a markdown report where every number traces back to the exact log and page.',
      's1.saved':
        'Zero fabricated metrics—and any file only glanced at on screen is clearly marked instead of cited as read.',
      's2.title': 'Spec-Driven Code & Project Submission',
      's2.handoff':
        'Scroll through a multi-page specification PDF, rubric, and starter repo while explaining your constraints.',
      's2.delivered':
        'Working code implementation + local test pass log + documentation checked item-by-item against every mandatory rule.',
      's2.saved':
        'Reads the whole spec before coding—so hidden rules on page 8 don’t force a last-minute rewrite.',
      's3.title': 'Multi-File Synthesis & Iteration',
      's3.handoff':
        'Flip across meeting notes, spreadsheets, web tabs, and an existing draft while pointing out what needs updating.',
      's3.delivered':
        'Reconciled spec or prototype updates + an upfront list of conflicting numbers caught across your files.',
      's3.saved':
        'No 30-minute prompt-packing prep—and when you reopen your laptop tomorrow, every rule and decision is still there.',
      'hl.kicker': 'Why CyberColleague',
      'hl.title': 'Six habits of a dependable colleague—built into software.',
      'hl.lead':
        'All complex orchestration stays invisible backstage. What you experience is clear communication and verified work.',
      'h1.k': '01 · ZERO-PREP BRIEFING',
      'h1.t': 'Show and talk—stop acting as a copy-paste courier',
      'h1.d':
        'No screenshotting, summarizing, or prompt tuning. Flip through PDFs, code, and tabs at your normal pace—it links what you say to what’s on screen.',
      'h2.k': '02 · HONEST READING',
      'h2.t': 'Reads the whole file—never fakes knowledge from a glance',
      'h2.d':
        'Seeing one page on screen is labeled honestly as “saw p.3 only” until the full file is read in the background. Every claim points to its source.',
      'h3.k': '03 · NO QUESTIONNAIRES',
      'h3.t': 'Zero filler forms—asks only when a real choice changes the result',
      'h3.d':
        'Clear tasks start right away. When two documents contradict each other, it brings the exact excerpts and a recommended option for a 5-second call.',
      'h4.k': '04 · SELF-VERIFIED DELIVERY',
      'h4.t': 'Checks its own work before handing anything back',
      'h4.d':
        'Broken scripts, mismatched table numbers, and skipped requirements don’t get dumped on your desk. Failed checks trigger diagnosis and rework automatically.',
      'h5.k': '05 · CLEAR BOUNDARIES',
      'h5.t': 'Autonomous in your folder, explicit sign-off at every boundary',
      'h5.d':
        'Local drafting and testing run smoothly without nagging; deleting files, pushing to Git, posting externally, or spending money always pauses for your click.',
      'h6.k': '06 · CONTINUOUS MEMORY',
      'h6.t': 'Remembers the whole project across days and restarts',
      'h6.d':
        'Never re-explain your project in a fresh chat thread. Sources, rules, decisions, and verified progress persist cleanly across interruptions and restarts.',
      'compare.kicker': 'How It Differs',
      'compare.title': 'Spend less time feeding context—and zero time fixing fake completions.',
      'compare.lead':
        'From handing off messy files to trusting what comes back, every step is designed around real project delivery.',
      'compare.colDim': 'What You Care About',
      'compare.colChat': 'Chatbots',
      'compare.colAgent': 'Black-Box Agents',
      'compare.colCyber': 'CyberColleague',
      'compare.r1d': 'Handing off a messy task',
      'compare.r1c': 'Screenshot, copy-paste, and summarize everything yourself',
      'compare.r1a': 'Write a long, rigid specification prompt upfront',
      'compare.r1y': 'Share your screen and talk through your files naturally',
      'compare.r2d': 'Handling long docs & repos',
      'compare.r2c': 'Skims snippets and often treats a screenshot as the whole file',
      'compare.r2a': 'Works silently; hard to tell what was actually read',
      'compare.r2y': 'Reads full files and honestly separates glanced vs. read',
      'compare.r3d': 'Unclear or conflicting specs',
      'compare.r3c': 'Either guesses blindly or dumps a 10-question checklist',
      'compare.r3a': 'Makes silent assumptions that break things later',
      'compare.r3y': 'Starts immediately when clear; brings evidence when blocked',
      'compare.r4d': 'What actually gets delivered',
      'compare.r4c': 'Polished advice you still have to assemble and test',
      'compare.r4a': 'Claims “done” even when tests or numbers don’t match',
      'compare.r4y': 'Finished local files with verification proof—or fixes them first',
      'compare.r5d': 'Safety with files & external actions',
      'compare.r5c': 'Safe only because it cannot touch your project',
      'compare.r5a': 'Broad access guarded mostly by polite instructions',
      'compare.r5y': 'Free inside your workspace; always stops for deletes, pushes, or sends',
      'compare.r6d': 'Continuing across days',
      'compare.r6c': 'Fragmented threads; context gets lost quickly',
      'compare.r6a': 'Usually resets once a single run ends',
      'compare.r6y': 'Keeps rules, sources, and progress intact across restarts',
      'qs.kicker': 'Open Source & Local-First',
      'qs.title': 'Your files stay on your machine. Run locally in minutes.',
      'qs.lead':
        'Screen frames, voice notes, project files, and memory stay strictly on your device—and your camera is never requested.',
      'qs.pyTitle': 'Python Bridge (Tests & Lint)',
      'qs.appTitle': 'Electron Desktop App',
      'qs.copy': 'Copy',
      'qs.copied': 'Copied',
      'dev.summary': 'For Developers: Expand System Architecture (Electron + React + Python)',
      'dev.n1':
        'Live perception layer pairs native display capture, window/document accessibility probes, and bilingual voice activity segmentation with contemporaneous frame IDs.',
      'dev.n2':
        'Async Python bridge persists unified task state (BrainSession), checklist readiness scoring, layered memory, and evidence provenance across phases and restarts.',
      'dev.n3':
        'Electron desktop executor enforces deterministic pre-execution tool boundaries before running commands, writing outside the workspace, or pushing externally.',
      'footer.copy': 'CyberColleague · Independent open-source desktop AI colleague (AGPL-3.0)',
      'footer.docs': 'Docs'
    },
    zh: {
      'nav.deliveries': '交付场景',
      'nav.highlights': '核心亮点',
      'nav.compare': '体验对比',
      'nav.quickstart': '本地运行',
      'hero.pill1': 'macOS 与 Windows 桌面端',
      'hero.pill2': '免写长 Prompt · 免配 Agent',
      'hero.pill3': '本地优先 · AGPL-3.0 开源',
      'hero.title': '像给真人同事交接一样讲清任务，直接拿到验算过的交付成果。',
      'hero.subtitle':
        '不用截屏拼贴资料，也不用写几百字提示词。共享桌面边翻文档边口述，它会自己读完全文、在关键分歧处带证据找你拍板、在本地把活干完，并逐项核验无误后再交卷。',
      'hero.ctaDownload': '下载客户端（Windows & macOS）',
      'hero.ctaPrimary': '体验交互式交付预览',
      'hero.ctaSecondary': '查看 GitHub 仓库',
      'liveCapture.summary': '真实桌面客户端实录：单密钥配置 → 揪出跨表冲突 → 本地验算交付',
      'wb.subtitle': '从 2 分钟口头交接到成品交付',
      'wb.connected': '本地项目进行中 · 来源全程可查',
      'wb.tabIntake': '边看边讲（交接）',
      'wb.tabResearch': '全文深读（拍板）',
      'wb.tabExecution': '验算交卷（成果）',
      'deliv.kicker': '真实交付场景',
      'deliv.title': '你要的不是“陪聊建议”，而是能直接交出去的成品。',
      'deliv.lead':
        '无论是科研实验、复杂工程规范还是散落在多份文件里的方案改版，你只管像开短会一样把背景讲清楚，剩下的深读、动手与验算交给它。',
      'deliv.lblHandoff': '你只需做',
      'deliv.lblDelivered': '交到你手里',
      'deliv.lblSaved': '为什么省心',
      's1.title': '科研实验核对与分析报告',
      's1.handoff':
        '打开论文或要求 PDF、实验结果目录和脚本窗口，口述需要对比哪些指标、生成什么格式。',
      's1.delivered':
        '修正并跑通的评估脚本 + 重新绘制的图表 + 每个数字都标明日志与页码出处的对比报告。',
      's1.saved':
        '绝不编造实验数字，没读完的参考材料会诚实标出，不会混进结论充数。',
      's2.title': '多页规范驱动的工程与课程交付',
      's2.handoff':
        '边翻十几页的需求文档、评分标准与现有代码仓库，边讲清你的设计思路和限制。',
      's2.delivered':
        '可直接运行的代码实现 + 本地自测通过记录 + 按规范要求逐条自检过的说明文档。',
      's2.saved':
        '动工前先通读全文，不会做完才发现漏掉第 8 页的环境限制、禁用写法或打包格式。',
      's3.title': '跨多份散乱材料的方案汇总与迭代',
      's3.handoff':
        '在会议纪要、数据表格、网页参考与旧版稿件之间自由切换，口头指明这次要改哪里。',
      's3.delivered':
        '口径统一的新版文档或原型改动 + 自动揪出的多份资料前后矛盾清单。',
      's3.saved':
        '不用先花半小时把五份资料整理成一段长提示词；隔天打开电脑仍记得上次定下的全部规矩。',
      'hl.kicker': '核心亮点',
      'hl.title': '为什么它像靠谱的同事，而不是又一个聊天框。',
      'hl.lead':
        '把复杂的编排留在后台，把省心、诚实和可验收的交付放到台前。',
      'h1.k': '01 · 零整理交接',
      'h1.t': '边翻屏幕边开口讲，告别复制粘贴',
      'h1.d':
        '不用截屏、不用提炼摘要、不用调教提示词。打开桌面文件自然口述，你翻到哪一页、指着哪张表，它都能一一对应记住。',
      'h2.k': '02 · 诚实深读',
      'h2.t': '真读完才敢引用，扫过一眼绝不装懂',
      'h2.d':
        '屏幕上闪过一页只会老实记为“仅看到第 3 页”；真正动工前在后台通读完整文档与代码，每条结论都能查到原件出处。',
      'h3.k': '03 · 克制沟通',
      'h3.t': '清楚的活直接干，真有冲突带方案找你拍板',
      'h3.d':
        '简单明确的任务零追问直接推进；只有发现多份资料矛盾或关键取舍影响交付时，才附上原文证据与推荐选项请你决定。',
      'h4.k': '04 · 自检交卷',
      'h4.t': '交付前先自己验算，不过关绝不交卷',
      'h4.d':
        '跑不通的代码、和原始日志对不上的表格、漏掉硬性要求的文档不会直接丢给你。每次产出后先自动核验，失败先自行返工。',
      'h5.k': '05 · 越界必请示',
      'h5.t': '本地工作区放手干，删改外发必先经你点头',
      'h5.d':
        '项目文件夹内的常规编写与测试顺畅完成；一旦涉及删除文件、推送远端、对外发送、产生费用或改动外部目录，强制停下等你确认。',
      'h6.k': '06 · 跨天不断线',
      'h6.t': '记住整个项目，合上电脑明天接着推进',
      'h6.d':
        '不用每次新开窗口重讲一遍背景。读过的材料、定下的规矩、已验证的阶段成果全程留存，随时打断改主意，随时续接。',
      'compare.kicker': '体验与交付对比',
      'compare.title': '少花半小时喂上下文，也少花一小时替 AI 返工。',
      'compare.lead':
        '从“怎么把活交出去”到“拿回来的东西敢不敢直接用”，每一步都围绕真实交付设计。',
      'compare.colDim': '你最关心的体验',
      'compare.colChat': '常规聊天框 AI',
      'compare.colAgent': '黑盒自动化 Agent',
      'compare.colCyber': 'CyberColleague',
      'compare.r1d': '把活交出去的方式',
      'compare.r1c': '自己截屏、复制粘贴并整理背景说明',
      'compare.r1a': '动工前得先写好一整段严密的长提示词',
      'compare.r1y': '共享桌面，边翻资料边像平时一样口述',
      'compare.r2d': '面对十几页文档与代码',
      'compare.r2c': '扫一眼片段，常把单页截图当成全文结论',
      'compare.r2a': '后台静默运行，说不清到底读了哪些内容',
      'compare.r2y': '完整通读文件，诚实区分“扫过一眼”和“已读完”',
      'compare.r3d': '需求模糊或资料打架时',
      'compare.r3c': '要么盲猜硬做，要么甩出十几个问题让你填表',
      'compare.r3a': '暗中替你做假设，做到一半才发现走偏',
      'compare.r3y': '明确的直接开干；有分歧带原文证据让你拍板',
      'compare.r4d': '最终交到你手里的东西',
      'compare.r4c': '一段看似完整的建议，还得自己拼装和验证',
      'compare.r4a': '没跑通或数据对不上就直接宣布“已完成”',
      'compare.r4y': '本地跑通并附核验记录的成品，不过关先返工',
      'compare.r5d': '本机文件与外部操作安全',
      'compare.r5c': '安全只是因为它根本没法动手改文件',
      'compare.r5a': '权限很大，主要靠提示词“自觉遵守”',
      'compare.r5y': '项目文件夹内顺畅执行；删改、推送、外发必先请示',
      'compare.r6d': '跨天或中断后续做项目',
      'compare.r6c': '对话越拖越长，换个窗口就得重讲一遍',
      'compare.r6a': '往往跑完一次任务状态就重置了',
      'compare.r6y': '读过的资料、定下的规矩和进度重启后依然完整',
      'qs.kicker': '开源与本地运行',
      'qs.title': '数据留在本机，几分钟即可从源码启动。',
      'qs.lead':
        '所有屏幕画面、语音记录、项目文件与记忆默认均保存在你的本地设备中，绝不请求摄像头权限。',
      'qs.pyTitle': 'Python 后台服务（测试与检查）',
      'qs.appTitle': 'Electron 桌面应用',
      'qs.copy': '复制',
      'qs.copied': '已复制',
      'dev.summary': '面向开发者：展开查看三层系统架构（Electron + React + Python）',
      'dev.n1':
        '实时感知层将桌面画面采集、窗口与文档辅助语义读取、中英文语音停顿分段与当时的画面编号一一对齐。',
      'dev.n2':
        '异步 Python 服务持久化统一任务状态（BrainSession）、准备度清单评估、分层记忆与来源证据，支持跨阶段与重启恢复。',
      'dev.n3':
        'Electron 桌面执行器在调用命令前执行确定性安全边界检查，拦截未授权删除、外部目录写入及远端推送操作。',
      'footer.copy': 'CyberColleague · 独立开源桌面 AI 同事（AGPL-3.0）',
      'footer.docs': '文档'
    }
  }

  const SIDEBAR_LABELS = {
    en: {
      title: 'Project Brief & Checks',
      goal: 'Target Deliverable',
      rules: 'Confirmed Rules',
      sources: 'Material Reading Honesty',
      receipt: 'Self-Check Receipt'
    },
    zh: {
      title: '项目备忘与核验单',
      goal: '你要的交付物',
      rules: '已锁定的要求',
      sources: '材料阅读诚实度',
      receipt: '交付自检结果'
    }
  }

  const STAGES = {
    intake: {
      readiness: 65,
      en: {
        badges: { intake: '● Now', research: 'Next', execution: 'Result' },
        title: '2-Minute Live Briefing (Zero Prep)',
        chip: 'Listening & Watching',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: 'Noted the files you flipped through on screen',
            detail: 'Opened requirements.pdf (page 3) and your baseline_logs folder—no screenshots pasted.'
          },
          {
            done: true,
            title: 'Linked what you said to the exact page you showed',
            detail: '“Compare these logs against the PDF spec and keep everything inside this folder.”'
          },
          {
            done: false,
            title: 'Held back filler questions—caught just one real gap',
            detail: '“Should the final comparison report be English only, or bilingual EN / ZH?”'
          }
        ],
        goal: 'Verified model comparison report + runnable script',
        constraints: ['Stay in local folder'],
        sources: [
          { name: 'requirements.pdf (p.3)', depth: 'Saw p.3 only', glanced: true },
          { name: 'Your 2-min briefing', depth: 'Noted', glanced: true }
        ],
        receipt: 'Waiting to finish reading all 12 pages before drafting a single line.',
        floatTitle: 'Screen & mic active',
        floatSub: 'No camera requested · stays on your computer',
        prev: null,
        next: { stage: 'research', label: 'Next: See how it reads the full file →' }
      },
      zh: {
        badges: { intake: '● 当前', research: '下一步', execution: '看成果' },
        title: '2 分钟口头交接（零整理启动）',
        chip: '边看边记中',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: '自动记下你翻开的资料顺序',
            detail: '你打开了 requirements.pdf（第 3 页）和基线日志目录，全程无需手动截图粘贴。'
          },
          {
            done: true,
            title: '把你说的话和当时看到的页面一一对应',
            detail: '“对照这份要求 PDF 对比一下日志里的指标，所有改动先留在这个本地文件夹。”'
          },
          {
            done: false,
            title: '不抛问卷，只记下 1 个真正影响交付的缺口',
            detail: '“最终交出去的对比报告需要英文版，还是中英双语版？”'
          }
        ],
        goal: '经核验的模型对比报告 + 可复现脚本',
        constraints: ['仅限本地文件夹'],
        sources: [
          { name: 'requirements.pdf (p.3)', depth: '仅扫过第 3 页', glanced: true },
          { name: '你的 2 分钟口述说明', depth: '已记录', glanced: true }
        ],
        receipt: '动工前会先在后台通读完整 12 页文档，绝不凭一页截图开工。',
        floatTitle: '屏幕与麦克风共享中',
        floatSub: '绝不请求摄像头 · 内容仅保存在本机',
        prev: null,
        next: { stage: 'research', label: '下一步：看它如何全文深读并找你拍板 →' }
      }
    },
    research: {
      readiness: 92,
      en: {
        badges: { intake: '✓ Done', research: '● Now', execution: 'Result' },
        title: 'Full Reading & One-Click Alignment',
        chip: '1 Decision Needed',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: 'Read all 12 pages of requirements.pdf & checked raw logs',
            detail: 'Found 3 mandatory metrics rules with exact page numbers—no skipped footnotes.'
          },
          {
            done: true,
            title: 'Left slides.pdf (p.3) out of conclusions honestly',
            detail: 'Only flashed on screen briefly; marked as unread so assumptions never sneak in.'
          }
        ],
        decisionTitle: 'Caught a real conflict before writing code — your 5-second call',
        decisionDesc:
          'Page 7 of requirements.pdf requires both Macro-F1 and p95 latency, but your existing evaluate.py only prints Accuracy.',
        options: [
          {
            id: 'recommended',
            title: 'Update script for both metrics',
            tag: 'Recommended',
            desc: 'Matches page 7 of the spec and keeps Accuracy for comparison.'
          },
          {
            id: 'conservative',
            title: 'Use existing Accuracy logs only',
            tag: '',
            desc: 'Faster, but flags the missing metrics transparently in the report.'
          }
        ],
        goal: 'Verified bilingual comparison report + runnable script',
        constraintsByChoice: {
          recommended: ['Stay in local folder', 'Bilingual EN / ZH', 'Compute Macro-F1 + p95'],
          conservative: ['Stay in local folder', 'Bilingual EN / ZH', 'Use Accuracy logs only']
        },
        sources: [
          { name: 'requirements.pdf (12p)', depth: 'Read in full', glanced: false },
          { name: 'evaluate.py & CSV logs', depth: 'Read in full', glanced: false },
          { name: 'slides.pdf (p.3)', depth: 'Glanced · not cited', glanced: true }
        ],
        receiptByChoice: {
          recommended: 'Choice locked: will patch evaluate.py, re-run locally, and cross-check every number.',
          conservative: 'Choice locked: will leave evaluate.py untouched and flag missing p95 latency clearly.'
        },
        floatTitle: 'Reading in background',
        floatSub: '2 full sources checked · 1 brief glance excluded',
        prev: { stage: 'intake', label: '← Back: Briefing' },
        next: { stage: 'execution', label: 'Next: See the verified deliverables →' }
      },
      zh: {
        badges: { intake: '✓ 完成', research: '● 当前', execution: '看成果' },
        title: '全文深读与关键分歧拍板',
        chip: '待你拍板 1 项',
        chipClass: 'amber',
        items: [
          {
            done: true,
            title: '已完整读完 requirements.pdf（共 12 页）并核对原始日志',
            detail: '提取出 3 条必选评分规则并标注页码，没有漏掉附录或脚注。'
          },
          {
            done: true,
            title: '诚实排除仅闪过一眼的 slides.pdf（第 3 页）',
            detail: '未完整读取的文件明确标为“未当依据”，绝不拿半截信息充数。'
          }
        ],
        decisionTitle: '动手前发现资料矛盾 —— 5 秒钟由你拍板',
        decisionDesc:
          'requirements.pdf 第 7 页要求同时汇报 Macro-F1 与 p95 延迟，但你现有的 evaluate.py 只输出了 Accuracy。',
        options: [
          {
            id: 'recommended',
            title: '补齐脚本计算双指标',
            tag: '推荐',
            desc: '严格对齐第 7 页规范，并保留原 Accuracy 方便前后对比。'
          },
          {
            id: 'conservative',
            title: '仅使用现有 Accuracy 日志',
            tag: '',
            desc: '改动最小，同时在报告中如实注明缺少延迟指标。'
          }
        ],
        goal: '经核验的双语对比报告 + 可复现脚本',
        constraintsByChoice: {
          recommended: ['仅限本地文件夹', '中英双语', '补齐 Macro-F1 与 p95'],
          conservative: ['仅限本地文件夹', '中英双语', '仅用现有 Accuracy 日志']
        },
        sources: [
          { name: 'requirements.pdf (12 页)', depth: '全文已读', glanced: false },
          { name: 'evaluate.py 与原始日志', depth: '全文已读', glanced: false },
          { name: 'slides.pdf (p.3)', depth: '仅扫过 · 未当依据', glanced: true }
        ],
        receiptByChoice: {
          recommended: '已锁定方案：补全评估脚本并在本地重跑，逐项核对全部数字后出报告。',
          conservative: '已锁定方案：不改原脚本，仅用现有日志生成报告并标明缺失项。'
        },
        floatTitle: '后台深读核对中',
        floatSub: '已完整核对 2 份材料 · 1 份仅扫过未引用',
        prev: { stage: 'intake', label: '← 上一步：口头交接' },
        next: { stage: 'execution', label: '下一步：查看最终验算交付成果 →' }
      }
    },
    execution: {
      readiness: 100,
      en: {
        badges: { intake: '✓ Done', research: '✓ Done', execution: '● Delivered' },
        title: 'Verified Deliverables Ready in Your Folder',
        chipPending: 'Local Files Ready',
        chipAllowed: 'Pushed & Finished',
        chipDenied: 'Kept Local Only',
        receiptTitle: 'Finished files handed back to you',
        files: [
          {
            name: 'benchmark_report.md',
            desc: 'Bilingual summary with every table figure linked back to raw CSV rows and PDF page rules.',
            badge: '✓ 18 numbers matched'
          },
          {
            name: 'evaluate.py + figures/latency_p95.svg',
            desc: 'Patched script and regenerated charts matching the exact metric definitions on page 7.',
            badge: '✓ Tested & runnable'
          }
        ],
        approvalTitle: 'One external step paused for your click',
        approvalDesc:
          'Everything inside your local folder is finished and verified. Pushing to a remote repository always waits for your approval.',
        approvalCmd: '$ git push origin main',
        btnDeny: 'Keep Local Only',
        btnAllow: 'Approve & Push',
        btnReset: 'Reset Demo',
        allowedTitle: 'Approved — remote repository updated',
        allowedDesc: 'Your verified report, script, and chart are now safely pushed to origin/main.',
        deniedTitle: 'Kept local — nothing left your computer',
        deniedDesc: 'No external command ran. All verified deliverables remain ready in your local workspace.',
        goal: 'Verified bilingual comparison report + runnable script',
        constraints: ['Stay in local folder', 'Bilingual EN / ZH', 'Ask before git push'],
        sources: [
          { name: 'requirements.pdf (12p)', depth: 'Read in full', glanced: false },
          { name: 'evaluate.py & CSV logs', depth: 'Run & verified', glanced: false },
          { name: 'slides.pdf (p.3)', depth: 'Glanced · not cited', glanced: true }
        ],
        receipt: 'All checks passed after the final edit: 0 broken scripts, 0 unmatched table figures.',
        floatTitle: 'Work verified locally',
        floatSub: 'Safe inside folder · asks before external actions',
        prev: { stage: 'research', label: '← See how it caught the page 7 conflict' },
        next: { stage: 'intake', label: 'Walk through from Step 1 →' }
      },
      zh: {
        badges: { intake: '✓ 完成', research: '✓ 完成', execution: '● 已交付' },
        title: '已验算完成的交付成果',
        chipPending: '本地成果已就绪',
        chipAllowed: '已推送并完成',
        chipDenied: '已安全保留本地',
        receiptTitle: '可以直接交出去的成品清单',
        files: [
          {
            name: '对比评估报告.md',
            desc: '中英双语结论与对比表，每一个指标数字都能反查到原始日志行号与要求页码。',
            badge: '✓ 已核验 18 项数据'
          },
          {
            name: 'evaluate.py + figures/latency_p95.svg',
            desc: '按第 7 页规范补齐并重新绘制的评估脚本与图表，本地已实际跑通。',
            badge: '✓ 本地实测通过'
          }
        ],
        approvalTitle: '仅剩 1 步对外操作，等你点头后再执行',
        approvalDesc:
          '本地文件夹里的报告、脚本与图表已经全部核验通过。凡是涉及推送远端或对外发出的操作，必须先经你确认。',
        approvalCmd: '$ git push origin main',
        btnDeny: '仅保留本地成果',
        btnAllow: '确认并推送',
        btnReset: '重置演示',
        allowedTitle: '已获授权 —— 远端仓库已同步更新',
        allowedDesc: '核验通过的报告、脚本与图表已推送至 origin/main。',
        deniedTitle: '已取消推送 —— 所有成品安全留在本地',
        deniedDesc: '未执行任何外部命令，验算好的文件完整保存在你的项目文件夹里。',
        goal: '经核验的双语对比报告 + 可复现脚本',
        constraints: ['仅限本地文件夹', '中英双语', '推送远端需确认'],
        sources: [
          { name: 'requirements.pdf (12 页)', depth: '全文已读', glanced: false },
          { name: 'evaluate.py 与原始日志', depth: '已运行验算', glanced: false },
          { name: 'slides.pdf (p.3)', depth: '仅扫过 · 未当依据', glanced: true }
        ],
        receipt: '最后一次修改后已重新核验：脚本无报错，表格数字与原始日志零偏差。',
        floatTitle: '本地核验已完成',
        floatSub: '文件夹内顺畅干活 · 对外操作必先请示',
        prev: { stage: 'research', label: '← 上一步：看它是怎么深读与核对的' },
        next: { stage: 'intake', label: '从第 1 步体验完整交接 →' }
      }
    }
  }

  const savedLang = (() => {
    try {
      return localStorage.getItem('cc-lang')
    } catch {
      return null
    }
  })()

  let lang =
    savedLang === 'zh' || savedLang === 'en'
      ? savedLang
      : (navigator.language || '').toLowerCase().startsWith('zh')
        ? 'zh'
        : 'en'

  let stage = 'execution'
  let decisionChoice = 'recommended' // recommended | conservative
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
    document.title = PAGE_TITLE[lang]
    document.querySelectorAll('[data-i18n]').forEach((node) => {
      const key = node.getAttribute('data-i18n')
      const val = I18N[lang][key]
      if (val) node.textContent = val
    })
    langToggle.textContent = lang === 'en' ? '中文' : 'EN'
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark'
    themeToggle.textContent = isDark ? (lang === 'en' ? 'Light' : '浅色') : lang === 'en' ? 'Dark' : '深色'
  }

  function renderWorkbench() {
    const data = STAGES[stage][lang]
    const readiness = STAGES[stage].readiness
    const sLabels = SIDEBAR_LABELS[lang]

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
        approvalState === 'allowed' ? 'wb-chip success' : approvalState === 'denied' ? 'wb-chip' : 'wb-chip success'
      head.appendChild(el('span', chipClass, chipText))
    } else {
      head.appendChild(el('span', data.chipClass ? `wb-chip ${data.chipClass}` : 'wb-chip', data.chip))
    }
    mainEl.appendChild(head)

    if (data.items) {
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
    }

    if (stage === 'research') {
      const box = el('div', 'wb-decision')
      box.appendChild(el('div', 'wb-decision-title', data.decisionTitle))
      box.appendChild(el('p', 'wb-decision-desc', data.decisionDesc))
      const opts = el('div', 'wb-decision-options')
      data.options.forEach((opt) => {
        const btn = el('button', `wb-choice${decisionChoice === opt.id ? ' selected' : ''}`)
        btn.type = 'button'
        btn.setAttribute('aria-pressed', String(decisionChoice === opt.id))
        const top = el('div', 'wb-choice-title')
        top.appendChild(el('span', '', opt.title))
        if (opt.tag) top.appendChild(el('span', 'wb-choice-tag', opt.tag))
        btn.appendChild(top)
        btn.appendChild(el('div', 'wb-choice-desc', opt.desc))
        btn.addEventListener('click', () => {
          decisionChoice = opt.id
          renderWorkbench()
        })
        opts.appendChild(btn)
      })
      box.appendChild(opts)
      mainEl.appendChild(box)
    }

    if (stage === 'execution') {
      const receipt = el('div', 'wb-deliverables')
      receipt.appendChild(el('div', 'wb-deliverables-title', data.receiptTitle))
      const fileList = el('div', 'wb-file-list')
      data.files.forEach((f) => {
        const row = el('div', 'wb-file-row')
        const info = el('div')
        info.appendChild(el('div', 'wb-file-name', f.name))
        info.appendChild(el('div', 'wb-file-desc', f.desc))
        row.appendChild(info)
        row.appendChild(el('span', 'wb-file-badge', f.badge))
        fileList.appendChild(row)
      })
      receipt.appendChild(fileList)
      mainEl.appendChild(receipt)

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

    const stepNav = el('div', 'wb-step-nav')
    const leftSlot = el('span')
    if (data.prev) {
      const prevBtn = el('button', 'wb-link-btn', data.prev.label)
      prevBtn.type = 'button'
      prevBtn.addEventListener('click', () => {
        stage = data.prev.stage
        renderWorkbench()
      })
      leftSlot.appendChild(prevBtn)
    }
    const rightSlot = el('span')
    if (data.next) {
      const nextBtn = el('button', 'wb-link-btn', data.next.label)
      nextBtn.type = 'button'
      nextBtn.addEventListener('click', () => {
        stage = data.next.stage
        renderWorkbench()
      })
      rightSlot.appendChild(nextBtn)
    }
    stepNav.append(leftSlot, rightSlot)
    mainEl.appendChild(stepNav)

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
    sHead.appendChild(el('h4', '', sLabels.title))
    sHead.appendChild(el('span', 'wb-readiness-num', `${readiness}%`))
    sidebarEl.appendChild(sHead)

    const bar = el('div', 'wb-bar')
    const fill = el('div', 'wb-bar-fill')
    fill.style.width = `${readiness}%`
    bar.appendChild(fill)
    sidebarEl.appendChild(bar)

    const goalSec = el('div', 'wb-side-section')
    goalSec.appendChild(el('div', 'wb-side-label', sLabels.goal))
    goalSec.appendChild(el('p', 'wb-side-goal', data.goal))
    sidebarEl.appendChild(goalSec)

    const rules =
      stage === 'research'
        ? data.constraintsByChoice[decisionChoice]
        : stage === 'execution'
          ? [
              ...data.constraints,
              decisionChoice === 'recommended'
                ? lang === 'en'
                  ? 'Macro-F1 + p95 included'
                  : '已补齐双指标'
                : lang === 'en'
                  ? 'Accuracy only'
                  : '仅用 Accuracy'
            ]
          : data.constraints

    const cSec = el('div', 'wb-side-section')
    cSec.appendChild(el('div', 'wb-side-label', sLabels.rules))
    const tags = el('div', 'wb-tags')
    rules.forEach((c) => tags.appendChild(el('span', 'wb-tag', `✓ ${c}`)))
    cSec.appendChild(tags)
    sidebarEl.appendChild(cSec)

    const srcSec = el('div', 'wb-side-section')
    srcSec.appendChild(el('div', 'wb-side-label', sLabels.sources))
    const ul = el('ul', 'wb-sources')
    data.sources.forEach((s) => {
      const li = el('li')
      li.appendChild(el('span', '', s.name))
      li.appendChild(el('span', s.glanced ? 'wb-depth glanced' : 'wb-depth', s.depth))
      ul.appendChild(li)
    })
    srcSec.appendChild(ul)
    sidebarEl.appendChild(srcSec)

    const receiptText = stage === 'research' ? data.receiptByChoice[decisionChoice] : data.receipt
    const recSec = el('div', 'wb-side-section')
    recSec.appendChild(el('div', 'wb-side-label', sLabels.receipt))
    recSec.appendChild(el('div', 'wb-receipt', receiptText))
    sidebarEl.appendChild(recSec)
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      stage = tab.dataset.stage || 'execution'
      renderWorkbench()
    })
  })

  langToggle.addEventListener('click', () => {
    lang = lang === 'en' ? 'zh' : 'en'
    try {
      localStorage.setItem('cc-lang', lang)
    } catch {
      // Ignore storage errors in restricted contexts.
    }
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
