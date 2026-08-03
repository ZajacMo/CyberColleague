import { Navbar, NavbarCenter } from '@renderer/components/app/Navbar'
import CyberColleagueSettings from '@renderer/pages/settings/CyberColleagueSettings'
import type { FC } from 'react'
import { useTranslation } from 'react-i18next'

const CyberColleaguePage: FC = () => {
  const { t } = useTranslation()

  return (
    <div className="flex h-full min-h-0 flex-col bg-background">
      <Navbar>
        <NavbarCenter>{t('settings.cyberColleague.sidebarLabel')}</NavbarCenter>
      </Navbar>
      <div className="flex min-h-0 flex-1">
        <CyberColleagueSettings />
      </div>
    </div>
  )
}

export default CyberColleaguePage
