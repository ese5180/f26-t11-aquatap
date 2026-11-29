// Local static server for AquaTap Live. Web Bluetooth needs a secure context,
// which http://127.0.0.1 is. Listens on this computer only.
//   node tools/dashboard/server.mjs [--port 8788] [--open]
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';

const base = path.dirname(fileURLToPath(import.meta.url));
const portArg = process.argv.indexOf('--port');
const port = Number(portArg > 0 ? process.argv[portArg + 1] : process.env.PORT || 8788);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('The port must be between 1024 and 65535.');
const types = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon',
  '.json': 'application/json; charset=utf-8', '.md': 'text/markdown; charset=utf-8'};

const server = http.createServer((req, res) => {
  let file;
  try { file = path.resolve(base, '.' + decodeURIComponent(new URL(req.url, 'http://localhost').pathname)); }
  catch { res.writeHead(400).end(); return; }
  if (file === base) file = path.join(base, 'index.html');
  if (!file.startsWith(base + path.sep)) { res.writeHead(403).end(); return; }
  if (!['GET', 'HEAD'].includes(req.method)) { res.writeHead(405).end(); return; }
  fs.readFile(file, (error, body) => {
    if (error) { res.writeHead(404).end('Not found'); return; }
    res.writeHead(200, {'Content-Type': types[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store',
      'Permissions-Policy': 'bluetooth=(self)', 'X-Content-Type-Options': 'nosniff'}).end(req.method === 'HEAD' ? undefined : body);
  });
});
server.on('error', error => {
  console.error(error.code === 'EADDRINUSE' ? `Port ${port} is already in use. Close the previous AquaTap launcher, or pass --port.` : error.message);
  process.exitCode = 1;
});
server.listen(port, '127.0.0.1', () => {
  const url = `http://127.0.0.1:${port}`;
  console.log(`AquaTap Live is ready: ${url}\nKeep this window open. Press Ctrl+C to stop.\nClick Connect AquaTap in the browser and select your board.`);
  if (process.argv.includes('--open')) {
    const browser = [path.join(process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)', 'Microsoft/Edge/Application/msedge.exe'),
      path.join(process.env.ProgramFiles || 'C:\\Program Files', 'Google/Chrome/Application/chrome.exe'),
      path.join(process.env.LOCALAPPDATA || '', 'Google/Chrome/Application/chrome.exe')].find(p => fs.existsSync(p));
    if (browser) { const child = spawn(browser, [url], {detached: true, stdio: 'ignore'}); child.on('error', e => console.error(`Open ${url} in Chrome or Edge. ${e.message}`)); child.unref(); }
    else console.log('Open the address above in Chrome or Edge.');
  }
});
