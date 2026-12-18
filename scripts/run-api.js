const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const root = path.resolve(__dirname, '..');
const backendDir = path.join(root, 'backend');
const isWin = process.platform === 'win32';
const venvPython = path.join(backendDir, '.venv', isWin ? 'Scripts/python.exe' : 'bin/python');

if (!fs.existsSync(venvPython)) {
  console.error('Backend virtualenv not found. Run "npm run setup" first.');
  process.exit(1);
}

const child = spawn(
  venvPython,
  ['-m', 'uvicorn', 'app.main:app', '--reload', '--host', '0.0.0.0', '--port', '8000'],
  {
    cwd: backendDir,
    stdio: 'inherit',
    env: { ...process.env, APP_ENV: 'development', PHARMACY_OTP_MODE: 'local' },
  }
);

child.on('exit', (code) => process.exit(code ?? 0));