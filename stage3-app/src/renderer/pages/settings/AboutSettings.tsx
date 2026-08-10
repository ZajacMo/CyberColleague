import { Badge, Button, Divider } from '@cherrystudio/ui'
import LogoAvatar from '@renderer/components/Icons/LogoAvatar'
import { APP_NAME, AppLogo } from '@renderer/config/env'
import { useTheme } from '@renderer/context/ThemeProvider'
import { runAsyncFunction } from '@renderer/utils'
import { BadgeQuestionMark, Bug, Github, Rss, Scale } from 'lucide-react'
import type { FC, ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SettingGroup, SettingRow, SettingRowTitle, SettingsContentColumn, SettingTitle } from '.'

const PROJECT_REPOSITORY = 'https://github.com/ZajacMo/CyberColleague'
const UPSTREAM_REPOSITORY = 'https://github.com/CherryHQ/cherry-studio'

const AboutSettings: FC = () => {
  const [version, setVersion] = useState('')
  const { t } = useTranslation()
  const { theme } = useTheme()

  const onOpenWebsite = (url: string) => {
    void window.api.openWebsite(url)
  }

  const debug = async () => {
    await window.api.devTools.toggle()
  }

  const showReleases = async () => {
    onOpenWebsite(`${PROJECT_REPOSITORY}/releases`)
  }

  useEffect(() => {
    void runAsyncFunction(async () => {
      const appInfo = await window.api.getAppInfo()
      setVersion(appInfo.version)
    })
  }, [])

  const onOpenDocs = () => {
    void window.api.openWebsite(PROJECT_REPOSITORY)
  }

  return (
    <SettingsContentColumn theme={theme}>
      <SettingGroup theme={theme}>
        <SettingTitle className="gap-2">
          <span className="font-semibold text-[15px]">{t('settings.about.title')}</span>
          <button
            type="button"
            onClick={() => onOpenWebsite(PROJECT_REPOSITORY)}
            className="inline-flex items-center justify-center rounded-md p-1 text-(--color-foreground) transition-colors hover:bg-(--color-muted)">
            <Github className="size-5" />
          </button>
        </SettingTitle>

        <Divider className="my-1.5" />

        <div className="flex flex-wrap items-center justify-between gap-3 py-1">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <button type="button" onClick={() => onOpenWebsite(PROJECT_REPOSITORY)} className="relative cursor-pointer">
              <LogoAvatar logo={AppLogo} size={72} className="rounded-full" />
            </button>

            <div className="flex min-h-[72px] flex-col items-start justify-center">
              <div className="mb-1 font-bold text-(--color-foreground) text-lg">{APP_NAME}</div>
              <div className="text-(--color-foreground-secondary) text-sm">{t('settings.about.description')}</div>
              <button type="button" onClick={() => onOpenWebsite(`${PROJECT_REPOSITORY}/releases`)} className="mt-1.5">
                <Badge className="cursor-pointer rounded-md border-primary/20 bg-primary/10 px-1.5 py-0 font-medium text-[11px] text-primary leading-4 transition-colors hover:bg-primary/15">
                  v{version}
                </Badge>
              </button>
            </div>
          </div>
        </div>
      </SettingGroup>

      <SettingGroup theme={theme}>
        <AboutActionRow
          icon={<BadgeQuestionMark className="size-4.5" />}
          title={t('settings.about.project.title')}
          actionLabel={t('settings.about.website.button')}
          onAction={onOpenDocs}
        />
        <Divider className="my-3" />
        <AboutActionRow
          icon={<Rss className="size-4.5" />}
          title={t('settings.about.releases.title')}
          actionLabel={t('settings.about.releases.button')}
          onAction={showReleases}
        />
        <Divider className="my-3" />
        <AboutActionRow
          icon={<Github className="size-4.5" />}
          title={t('settings.about.feedback.title')}
          actionLabel={t('settings.about.feedback.button')}
          onAction={() => onOpenWebsite(`${PROJECT_REPOSITORY}/issues/new/choose`)}
        />
        <Divider className="my-3" />
        <AboutActionRow
          icon={<Scale className="size-4.5" />}
          title={t('settings.about.upstream.title')}
          actionLabel={t('settings.about.upstream.button')}
          onAction={() => onOpenWebsite(UPSTREAM_REPOSITORY)}
        />
        <Divider className="my-3" />
        <AboutActionRow
          icon={<Bug className="size-4.5" />}
          title={t('settings.about.debug.title')}
          actionLabel={t('settings.about.debug.open')}
          onAction={debug}
        />
      </SettingGroup>
    </SettingsContentColumn>
  )
}

function AboutActionRow({
  actionLabel,
  icon,
  onAction,
  title
}: {
  actionLabel: string
  icon: ReactNode
  onAction: () => void | Promise<void>
  title: string
}) {
  return (
    <SettingRow className="gap-3">
      <SettingRowTitle className="gap-2.5">
        {icon}
        {title}
      </SettingRowTitle>
      <Button size="sm" onClick={() => void onAction()} variant="outline">
        {actionLabel}
      </Button>
    </SettingRow>
  )
}

export default AboutSettings
