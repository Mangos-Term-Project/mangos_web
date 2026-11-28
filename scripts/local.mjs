// Run Mangos on this computer with one command: `npm run local` (after `npm install`).
//
// The first time, it creates .env from .env.example and installs the API's Python
// packages. Then it starts the local database if .env points at it (Docker), and
// starts the API and the website together. Ctrl+C stops everything.
import { spawn, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const api = join(root, 'api')
const isWindows = process.platform === 'win32'
const venvPython = join(api, '.venv', isWindows ? 'Scripts/python.exe' : 'bin/python')

function step(message) {
	console.log(`\n▶ ${message}`)
}

function stop(message) {
	console.error(`\n✖ ${message}\n`)
	process.exit(1)
}

function run(command, args, options = {}) {
	const result = spawnSync(command, args, { cwd: root, stdio: 'inherit', ...options })
	return result.status === 0
}

// 1. .env
const envFile = join(root, '.env')
if (!existsSync(envFile)) {
	copyFileSync(join(root, '.env.example'), envFile)
	step('Created .env from .env.example (your own local copy of the data, in Docker).')
}
const env = Object.fromEntries(readFileSync(envFile, 'utf8').split(/\r?\n/)
	.map((line) => line.match(/^\s*([A-Z_]+)\s*=\s*(.*)\s*$/)).filter(Boolean).map((m) => [m[1], m[2]]))
if (!env.DATABASE_URL || !env.REDIS_URL) stop('Set DATABASE_URL and REDIS_URL in .env (see the comments in .env.example).')
if (!env.PIXABAY_API_KEY) console.log('\n! PIXABAY_API_KEY is empty in .env: everything works except picture search. Ask the team for the key.')
const usesLocalDatabase = /@(127\.0\.0\.1|localhost)[:/]/.test(env.DATABASE_URL)

// 2. Python packages (first time, or after pyproject.toml changes)
if (!existsSync(venvPython)) {
	step('Setting up Python for the API (first time only)...')
	const python = ['python', 'python3', 'py'].find((name) => spawnSync(name, ['--version']).status === 0)
	if (!python) stop('Python is not installed. Install Python 3.10 or newer from python.org, then run this again.')
	if (!run(python, ['-m', 'venv', join(api, '.venv')])) stop('Could not create the Python environment in api/.venv.')
}
step('Checking the API\'s Python packages...')
if (!run(venvPython, ['-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-e', api])) {
	stop('Could not install the API\'s Python packages (see the error above).')
}

// 3. Local database (only when .env points at this computer)
if (usesLocalDatabase) {
	step('Starting the local database in Docker...')
	if (spawnSync('docker', ['info'], { stdio: 'ignore' }).status !== 0) {
		stop('Docker is not running. Open Docker Desktop and wait for "Engine running", then run this again.\n'
			+ '  Or use the shared database instead: see Option A in .env.example.')
	}
	if (!run('docker', ['compose', '-f', 'docker-compose.local.yml', 'up', '-d', '--wait'])) {
		stop('Docker could not start the local database (see the error above).')
	}
	if (!run(venvPython, [join(api, 'db', 'setup_local.py')])) stop('Could not set up the local database (see the error above).')
} else {
	step('Using the shared live database from .env (be careful: real data).')
}

// 4. API and website together
step('Starting the API and the website. Press Ctrl+C to stop both.')
const children = [
	spawn(venvPython, ['main.py'], { cwd: api, stdio: 'inherit', env: { ...process.env, RELOAD: 'false' } }),
	spawn('npm', ['run', 'dev'], { cwd: root, stdio: 'inherit', shell: isWindows }),
]
setTimeout(() => console.log('\n✔ Mangos is running: open http://localhost:5173\n'), 4000)
for (const child of children) {
	child.on('exit', (code) => {
		for (const other of children) if (other !== child) other.kill()
		process.exit(code ?? 0)
	})
}
process.on('SIGINT', () => children.forEach((child) => child.kill()))
