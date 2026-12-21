const { spawn, spawnSync } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const STARTUP_TIMEOUT_MS = 45_000
const BRIDGE_TIMEOUT_MS = 45_000
const POLL_INTERVAL_MS = 250

function resolveExecutable(platform = process.platform, cwd = process.cwd(), env = process.env) {
  const platformPath = platform === 'win32' ? path.win32 : path
  if (env.CYBERCOLLEAGUE_PACKAGED_EXECUTABLE) {
    return platformPath.resolve(cwd, env.CYBERCOLLEAGUE_PACKAGED_EXECUTABLE)
  }

  if (platform === 'darwin') {
    return platformPath.resolve(cwd, 'dist/mac-arm64/CyberColleague.app/Contents/MacOS/CyberColleague')
  }

  if (platform === 'win32') {
    return platformPath.resolve(cwd, 'dist/win-unpacked/CyberColleague.exe')
  }

  return platformPath.resolve(cwd, 'dist/linux-unpacked/cybercolleague')
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function resolveResourcesDir(executable, platform = process.platform) {
  const platformPath = platform === 'win32' ? path.win32 : path
  if (platform === 'darwin') {
    return platformPath.resolve(platformPath.dirname(executable), '../Resources')
  }
  return platformPath.join(platformPath.dirname(executable), 'resources')
}

function resolvePackagedBridge(executable, platform = process.platform) {
  const platformPath = platform === 'win32' ? path.win32 : path
  const bridgeName = platform === 'win32' ? 'cybercolleague-bridge.exe' : 'cybercolleague-bridge'
  return platformPath.join(resolveResourcesDir(executable, platform), 'cybercolleague-runtime', bridgeName)
}

function verifyMacSignature(executable, platform = process.platform, run = spawnSync) {
  if (platform !== 'darwin') return

  const appPath = path.resolve(path.dirname(executable), '../..')
  const result = run('codesign', ['--verify', '--deep', '--strict', appPath], {
    encoding: 'utf8',
    timeout: STARTUP_TIMEOUT_MS
  })
  if (result.error) throw result.error
  if (result.status !== 0) {
    throw new Error(`macOS app signature verification failed: ${appPath}: ${(result.stderr || '').trim()}`)
  }
}

function smokeBridge(executable) {
  const bridge = resolvePackagedBridge(executable)
  if (!fs.existsSync(bridge)) {
    throw new Error(`Packaged CyberColleague bridge not found: ${bridge}`)
  }

  const response = spawnSync(bridge, [], {
    encoding: 'utf8',
    input: `${JSON.stringify({ id: 'packaged-smoke', method: 'ping', params: {} })}\n`,
    timeout: BRIDGE_TIMEOUT_MS,
    windowsHide: true
  })

  if (response.error) throw response.error
  if (response.status !== 0) {
    throw new Error(
      `Packaged bridge exited with code ${response.status} and signal ${response.signal ?? 'none'}: ` +
        response.stderr.trim()
    )
  }

  const payload = JSON.parse(response.stdout.trim())
  if (payload.id !== 'packaged-smoke' || payload.ok !== true || payload.result?.pong !== true) {
    throw new Error(`Packaged bridge returned an invalid ping response: ${response.stdout.trim()}`)
  }
}

async function getFreePort() {
  const net = require('node:net')
  return await new Promise((resolve, reject) => {
    const server = net.createServer()
    server.unref()
    server.once('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const address = server.address()
      const port = typeof address === 'object' && address ? address.port : 0
      server.close((error) => (error ? reject(error) : resolve(port)))
    })
  })
}

async function hasRenderedMainWindow(port) {
  try {
    const response = await fetch(`http://127.0.0.1:${port}/json/list`, {
      signal: AbortSignal.timeout(1_000)
    })
    if (!response.ok) return false
    const targets = await response.json()
    return (
      Array.isArray(targets) &&
      targets.some((target) => target?.type === 'page' && String(target.title).includes('CyberColleague'))
    )
  } catch {
    return false
  }
}

function stopProcess(child) {
  if (!child.pid || child.exitCode !== null) return

  if (process.platform === 'win32') {
    spawnSync('taskkill', ['/pid', String(child.pid), '/t', '/f'], { stdio: 'ignore' })
  } else {
    child.kill('SIGTERM')
  }
}

async function main() {
  const executable = resolveExecutable()
  if (!fs.existsSync(executable)) {
    throw new Error(`Packaged executable not found: ${executable}`)
  }

  verifyMacSignature(executable)
  smokeBridge(executable)

  const userData = fs.mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-packaged-smoke-'))
  const database = path.join(userData, 'cherrystudio.sqlite')
  const debuggingPort = await getFreePort()
  const output = []
  const child = spawn(executable, [`--user-data-dir=${userData}`, `--remote-debugging-port=${debuggingPort}`], {
    env: { ...process.env, ELECTRON_ENABLE_LOGGING: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true
  })

  child.stdout.on('data', (chunk) => output.push(chunk.toString()))
  child.stderr.on('data', (chunk) => output.push(chunk.toString()))

  try {
    const deadline = Date.now() + STARTUP_TIMEOUT_MS
    let databaseReady = false
    let rendererReady = false
    while (Date.now() < deadline) {
      if (child.exitCode !== null) {
        throw new Error(`Packaged app exited during startup with code ${child.exitCode}`)
      }

      databaseReady ||= fs.existsSync(database) && fs.statSync(database).size > 0
      rendererReady ||= await hasRenderedMainWindow(debuggingPort)

      if (databaseReady && rendererReady) {
        await wait(3_000)
        if (child.exitCode !== null) {
          throw new Error(`Packaged app exited after rendering its main window with code ${child.exitCode}`)
        }
        console.log(`Packaged app smoke test passed: ${executable}`)
        return
      }

      await wait(POLL_INTERVAL_MS)
    }

    throw new Error(
      `Packaged app did not finish first-run initialization within ${STARTUP_TIMEOUT_MS / 1000}s ` +
        `(databaseReady=${databaseReady}, rendererReady=${rendererReady})`
    )
  } catch (error) {
    const diagnostic = output.join('').trim().slice(-4_000)
    if (diagnostic) {
      console.error(diagnostic)
    }
    throw error
  } finally {
    stopProcess(child)
    fs.rmSync(userData, { recursive: true, force: true, maxRetries: 8, retryDelay: 300 })
  }
}

if (require.main === module) {
  main().catch((error) => {
    console.error(error)
    process.exitCode = 1
  })
}

module.exports = {
  resolveExecutable,
  resolvePackagedBridge,
  resolveResourcesDir,
  verifyMacSignature
}
