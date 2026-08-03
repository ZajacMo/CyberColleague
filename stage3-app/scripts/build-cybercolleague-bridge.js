const { existsSync } = require('node:fs')
const path = require('node:path')
const { spawnSync } = require('node:child_process')

const projectRoot = path.resolve(__dirname, '../..')
const scriptPath = path.join(projectRoot, 'scripts', 'build_bridge_runtime.py')
const candidates = [
  process.env.CYBERCOLLEAGUE_PYTHON,
  path.join(projectRoot, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'),
  process.platform === 'win32' ? 'python' : 'python3',
  'python'
].filter(Boolean)

const python = candidates.find((candidate) => {
  if (path.isAbsolute(candidate) && !existsSync(candidate)) return false
  return spawnSync(candidate, ['--version'], { stdio: 'ignore' }).status === 0
})

if (!python) {
  throw new Error(
    'Python was not found. Set CYBERCOLLEAGUE_PYTHON or create the repository .venv before building the desktop app.'
  )
}

const result = spawnSync(python, [scriptPath], { stdio: 'inherit' })
if (result.error) throw result.error
if (result.status !== 0) process.exit(result.status ?? 1)
