const { execFileSync } = require('node:child_process')
const fs = require('node:fs/promises')
const path = require('node:path')

const sharp = require('sharp')

const root = path.resolve(__dirname, '..')
const source = path.join(root, 'src', 'renderer', 'assets', 'brand', 'cybercolleague-icon.svg')
const buildDir = path.join(root, 'build')
const rendererLogo = path.join(root, 'src', 'renderer', 'assets', 'images', 'logo.png')
const iconsetDir = path.join(buildDir, '.cybercolleague.iconset')
const macEntitlements = `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
  <dict>
    <key>com.apple.security.cs.allow-jit</key>
    <true/>
    <key>com.apple.security.cs.allow-unsigned-executable-memory</key>
    <true/>
    <key>com.apple.security.cs.disable-library-validation</key>
    <true/>
  </dict>
</plist>
`

async function png(size) {
  return await sharp(source).resize(size, size).png().toBuffer()
}

async function writePng(target, size) {
  await fs.writeFile(target, await png(size))
}

async function writeTrayPng(target, color) {
  const traySvg = Buffer.from(`
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
      <path d="M22 7.2A11 11 0 1 0 22 24.8" fill="none" stroke="${color}" stroke-width="5" stroke-linecap="round"/>
      <path d="M15.8 16h9" fill="none" stroke="${color}" stroke-width="2.6" stroke-linecap="round"/>
      <circle cx="15.8" cy="16" r="2.4" fill="${color}"/>
      <circle cx="25" cy="16" r="2.8" fill="${color}"/>
    </svg>
  `)
  await fs.writeFile(target, await sharp(traySvg).resize(32, 32).png().toBuffer())
}

async function buildIco(target) {
  const sizes = [16, 32, 48, 256]
  const images = await Promise.all(sizes.map(png))
  const headerSize = 6 + sizes.length * 16
  const header = Buffer.alloc(headerSize)
  header.writeUInt16LE(0, 0)
  header.writeUInt16LE(1, 2)
  header.writeUInt16LE(sizes.length, 4)

  let offset = headerSize
  images.forEach((image, index) => {
    const entry = 6 + index * 16
    const size = sizes[index]
    header.writeUInt8(size === 256 ? 0 : size, entry)
    header.writeUInt8(size === 256 ? 0 : size, entry + 1)
    header.writeUInt8(0, entry + 2)
    header.writeUInt8(0, entry + 3)
    header.writeUInt16LE(1, entry + 4)
    header.writeUInt16LE(32, entry + 6)
    header.writeUInt32LE(image.length, entry + 8)
    header.writeUInt32LE(offset, entry + 12)
    offset += image.length
  })

  await fs.writeFile(target, Buffer.concat([header, ...images]))
}

async function main() {
  await fs.mkdir(path.join(buildDir, 'icons'), { recursive: true })
  await fs.rm(iconsetDir, { recursive: true, force: true })
  await fs.mkdir(iconsetDir, { recursive: true })

  await Promise.all([
    fs.writeFile(path.join(buildDir, 'entitlements.mac.plist'), macEntitlements),
    writePng(path.join(buildDir, 'icon.png'), 1024),
    writePng(path.join(buildDir, 'logo.png'), 1024),
    writePng(rendererLogo, 1024),
    writeTrayPng(path.join(buildDir, 'tray_icon.png'), '#1f4b45'),
    writeTrayPng(path.join(buildDir, 'tray_icon_dark.png'), '#000000'),
    writeTrayPng(path.join(buildDir, 'tray_icon_light.png'), '#ffffff'),
    ...[16, 24, 32, 48, 64, 128, 256, 512, 1024].map((size) =>
      writePng(path.join(buildDir, 'icons', `${size}x${size}.png`), size)
    ),
    writePng(path.join(iconsetDir, 'icon_16x16.png'), 16),
    writePng(path.join(iconsetDir, 'icon_16x16@2x.png'), 32),
    writePng(path.join(iconsetDir, 'icon_32x32.png'), 32),
    writePng(path.join(iconsetDir, 'icon_32x32@2x.png'), 64),
    writePng(path.join(iconsetDir, 'icon_128x128.png'), 128),
    writePng(path.join(iconsetDir, 'icon_128x128@2x.png'), 256),
    writePng(path.join(iconsetDir, 'icon_256x256.png'), 256),
    writePng(path.join(iconsetDir, 'icon_256x256@2x.png'), 512),
    writePng(path.join(iconsetDir, 'icon_512x512.png'), 512),
    writePng(path.join(iconsetDir, 'icon_512x512@2x.png'), 1024),
    buildIco(path.join(buildDir, 'icon.ico'))
  ])

  if (process.platform === 'darwin') {
    execFileSync('iconutil', ['-c', 'icns', iconsetDir, '-o', path.join(buildDir, 'icon.icns')], {
      stdio: 'inherit'
    })
  }
  await fs.rm(iconsetDir, { recursive: true, force: true })
  console.log('CyberColleague brand assets generated.')
}

main().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
