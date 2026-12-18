const { spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');

const isWin = process.platform === 'win32';
const root = path.resolve(__dirname, '..');
const backendDir = path.join(root, 'backend');
const venvDir = path.join(backendDir, '.venv');
const venvPython = path.join(venvDir, isWin ? 'Scripts/python.exe' : 'bin/python');

function run(cmd, args, opts = {}) {
  const result = spawnSync(cmd, args, { stdio: 'inherit', shell: isWin, ...opts });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

if (!fs.existsSync(venvPython)) {
  console.log('Creating backend virtualenv...');
  if (isWin) {
    const hasPyLauncher = spawnSync('py', ['-3', '--version'], { shell: true }).status === 0;
    run(hasPyLauncher ? 'py' : 'python', [...(hasPyLauncher ? ['-3'] : []), '-m', 'venv', venvDir]);
  } else {
    run('python3', ['-m', 'venv', venvDir]);
  }
}

console.log('Installing backend dependencies...');
run(venvPython, ['-m', 'pip', 'install', '-r', 'requirements.txt'], { cwd: backendDir });

console.log('Installing frontend dependencies...');
run('npm', ['ci', '--prefix', 'carewell']);

console.log('Setup complete. Run "npm run dev" to start the project.');