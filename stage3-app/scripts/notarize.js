require('dotenv').config()
const { execFileSync } = require('node:child_process')
const path = require('node:path')
const { notarize } = require('@electron/notarize')
const { verifyMacSignature } = require('./smoke-packaged-app')

exports.default = async function notarizing(context) {
  if (context.electronPlatformName !== 'darwin') {
    return
  }

  const appName = context.packager.appInfo.productFilename
  const appPath = `${context.appOutDir}/${appName}.app`
  const localIdentity = process.env.CYBERCOLLEAGUE_LOCAL_SIGN_IDENTITY?.trim()
  if (localIdentity) {
    execFileSync(
      'codesign',
      [
        '--force',
        '--deep',
        '--sign',
        localIdentity,
        '--options',
        'runtime',
        '--entitlements',
        path.resolve(__dirname, '../build/entitlements.mac.plist'),
        appPath
      ],
      { stdio: 'inherit' }
    )
    verifyMacSignature(path.join(appPath, 'Contents/MacOS', appName), 'darwin')
    console.log('Local macOS signature verified:', appPath)
    return
  }

  if (!process.env.APPLE_ID || !process.env.APPLE_APP_SPECIFIC_PASSWORD || !process.env.APPLE_TEAM_ID) {
    return
  }

  await notarize({
    appPath,
    appBundleId: 'com.cybercolleague.desktop',
    appleId: process.env.APPLE_ID,
    appleIdPassword: process.env.APPLE_APP_SPECIFIC_PASSWORD,
    teamId: process.env.APPLE_TEAM_ID
  })

  console.log('  • Notarized app:', appPath)
}
