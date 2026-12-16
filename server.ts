import fs from 'node:fs';
import http from 'node:http';
import https from 'node:https';
import path from 'node:path';
import { spawn, execSync, type ChildProcess } from 'node:child_process';
import dotenv from 'dotenv';
import express from 'express';

dotenv.config();

// Ensure client-side bundle never receives localhost URL in cloud/preview environment
if (process.env.VITE_API_URL && (process.env.VITE_API_URL.includes('localhost') || process.env.VITE_API_URL.includes('127.0.0.1'))) {
  process.env.VITE_API_URL = '';
}

const PORT = Number(
  process.env.DEFAULT_APP_PORT ||
    (!process.env.NGINX_PORT ? process.env.PORT : undefined) ||
    3000
);
const HOST = '0.0.0.0';
const FASTAPI_URL = (process.env.TREEGUARD_FASTAPI_URL || 'http://127.0.0.1:8001').trim().replace(/\/$/, '');

let uvicornProc: ChildProcess | null = null;
let isShuttingDown = false;
let backendRestartAttempts = 0;
let exitHookRegistered = false;

function resolvePythonBinary(rootDir: string): string {
  const candidates = [
    path.join(rootDir, 'backend', '.venv', 'bin', 'python3'),
    '/tmp/tg_venv/bin/python3',
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return 'python3';
}

function hasUvicornModule(pythonBin: string): boolean {
  try {
    execSync(`${JSON.stringify(pythonBin)} -c "import uvicorn"`, { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

async function isBackendAlive(): Promise<boolean> {
  try {
    const res = await fetch(`${FASTAPI_URL}/api/health`, { signal: AbortSignal.timeout(800) });
    return res.ok;
  } catch {
    return false;
  }
}

async function ensureBackendRunning(): Promise<boolean> {
  try {
    if (fs.existsSync('/tmp/pgdata') && fs.existsSync('/usr/lib/postgresql/15/bin/pg_ctl')) {
      const isRoot = typeof process.getuid === 'function' && process.getuid() === 0;
      const cmd = isRoot
        ? 'su - tguser -c "/usr/lib/postgresql/15/bin/pg_ctl -D /tmp/pgdata -l /tmp/pg.log start"'
        : '/usr/lib/postgresql/15/bin/pg_ctl -D /tmp/pgdata -l /tmp/pg.log start';
      execSync(cmd, { stdio: 'ignore' });
    }
  } catch {
    // Ignore if already running or not configured
  }

  if (await isBackendAlive()) {
    console.log(`Python FastAPI backend already healthy at ${FASTAPI_URL}.`);
    return true;
  }

  const rootDir = process.cwd();
  const pythonBin = resolvePythonBinary(rootDir);
  if (!hasUvicornModule(pythonBin)) {
    console.warn(
      `Python FastAPI backend (uvicorn) not available via ${pythonBin}; gateway will serve frontend and wait for external backend at ${FASTAPI_URL}.`
    );
    return false;
  }

  const spawnStartedAt = Date.now();
  console.log(`Starting Python FastAPI backend (Uvicorn) using ${pythonBin} from ${rootDir}...`);
  uvicornProc = spawn(
    pythonBin,
    ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '8001'],
    {
      cwd: rootDir,
      stdio: ['ignore', 'inherit', 'inherit'],
      env: { ...process.env, PYTHONPATH: rootDir, PYTHONUNBUFFERED: '1' },
    }
  );

  uvicornProc.on('error', (err) => {
    console.error('Failed to start Python FastAPI uvicorn process:', err);
  });

  uvicornProc.on('exit', (code, signal) => {
    console.log(`Python FastAPI uvicorn exited with code ${code} and signal ${signal}`);
    uvicornProc = null;
    if (!isShuttingDown) {
      const ranMs = Date.now() - spawnStartedAt;
      backendRestartAttempts = ranMs > 10000 ? 0 : backendRestartAttempts + 1;
      const delayMs = Math.min(30000, 1000 * Math.pow(2, Math.min(backendRestartAttempts, 5)));
      console.log(`Restarting Python FastAPI uvicorn process in ${delayMs}ms...`);
      setTimeout(() => {
        void ensureBackendRunning();
      }, delayMs);
    }
  });

  if (!exitHookRegistered) {
    exitHookRegistered = true;
    process.on('exit', () => {
      isShuttingDown = true;
      try {
        uvicornProc?.kill();
      } catch {}
    });
  }
  return true;
}

async function waitForBackendReady(maxRetries = 12, intervalMs = 250): Promise<boolean> {
  for (let i = 0; i < maxRetries; i++) {
    if (await isBackendAlive()) {
      console.log('Python FastAPI backend is healthy and responding.');
      return true;
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
  console.warn('FastAPI backend did not respond before gateway bind timeout; continuing startup.');
  return false;
}

process.on('uncaughtException', (err) => {
  console.error('Uncaught exception in gateway:', err);
});

process.on('unhandledRejection', (reason) => {
  console.error('Unhandled rejection in gateway:', reason);
});

async function startGateway() {
  // 1. Spawn FastAPI backend process if Python + uvicorn are available
  const spawnedBackend = await ensureBackendRunning();

  // 2. Give FastAPI up to 3s to become ready without blocking port listening
  if (spawnedBackend) {
    await Promise.race([
      waitForBackendReady(12, 250),
      new Promise((resolve) => setTimeout(resolve, 3000)),
    ]);
  }

  const app = express();
  app.set('trust proxy', 1);

  // Proxy /api/* to Python FastAPI backend
  app.use('/api', async (req, res) => {
    if (req.method === 'OPTIONS') {
      res.setHeader('Access-Control-Allow-Origin', req.headers.origin || '*');
      res.setHeader('Access-Control-Allow-Credentials', 'true');
      res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS');
      res.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type, X-Requested-With');
      res.status(200).end();
      return;
    }
    try {
      const target = `${FASTAPI_URL}${req.originalUrl}`;
      const chunks: Buffer[] = [];
      for await (const chunk of req) {
        chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
      }
      const bodyBuf = chunks.length > 0 ? Buffer.concat(chunks) : undefined;
      const hopByHop = new Set([
        'host',
        'connection',
        'keep-alive',
        'proxy-connection',
        'transfer-encoding',
        'upgrade',
        'te',
        'trailer',
        'content-length',
      ]);
      const connHeader = req.headers.connection;
      if (typeof connHeader === 'string') {
        for (const token of connHeader.split(',')) {
          const clean = token.trim().toLowerCase();
          if (clean) hopByHop.add(clean);
        }
      }
      const headers = new Headers();
      for (const [key, val] of Object.entries(req.headers)) {
        const lower = key.toLowerCase();
        if (!val || hopByHop.has(lower)) continue;
        headers.set(key, Array.isArray(val) ? val.join(', ') : val);
      }
      const upstream = await fetch(target, {
        method: req.method,
        headers,
        body: req.method === 'GET' || req.method === 'HEAD' ? undefined : bodyBuf,
        redirect: 'manual',
      });
      res.status(upstream.status);
      const setCookies =
        typeof (upstream.headers as unknown as {getSetCookie?: () => string[]}).getSetCookie === 'function'
          ? (upstream.headers as unknown as {getSetCookie: () => string[]}).getSetCookie()
          : [];
      if (setCookies.length > 0) {
        res.setHeader('set-cookie', setCookies);
      }
      upstream.headers.forEach((value, key) => {
        const low = key.toLowerCase();
        if (low === 'transfer-encoding' || low === 'content-encoding' || low === 'set-cookie') return;
        res.setHeader(key, value);
      });
      const respBuf = Buffer.from(await upstream.arrayBuffer());
      res.send(respBuf);
    } catch (err) {
      console.error('FastAPI backend proxy error:', err);
      res.status(502).json({
        detail: `Unable to reach Python FastAPI backend at ${FASTAPI_URL}. Ensure FastAPI and PostgreSQL/PostGIS are running.`,
      });
    }
  });

  // Frontend serving (static dist/ in production or npm start when built; Vite dev middleware otherwise)
  const distDir = path.resolve(process.cwd(), 'dist');
  const distIndex = path.join(distDir, 'index.html');
  const hasDist = fs.existsSync(distIndex);
  const isProduction =
    process.env.NODE_ENV === 'production' ||
    (process.env.npm_lifecycle_event !== 'dev' && hasDist);

  if (isProduction && hasDist) {
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(distIndex);
    });
  } else {
    try {
      const { createServer: createViteServer } = await import('vite');
      const vite = await createViteServer({
        server: {
          middlewareMode: true,
          proxy: {
            '/api': {
              target: FASTAPI_URL,
              changeOrigin: true,
            },
            '/ws': {
              target: FASTAPI_URL.replace(/^http/, 'ws'),
              ws: true,
            },
          },
        },
        appType: 'spa',
      });
      app.use(vite.middlewares);
    } catch (viteErr) {
      console.error('Frontend dist/ missing and Vite dev middleware unavailable:', viteErr);
      app.get('*', (_req, res) => {
        res.status(503).send('Frontend build not found. Run npm run build first.');
      });
    }
  }

  const server = http.createServer(app);

  // WebSocket proxy upgrade handler for /ws/*
  server.on('upgrade', (req, socket, head) => {
    socket.on('error', () => {
      // Absorb socket errors to prevent unhandled ECONNRESET
    });

    const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    if (!url.pathname.startsWith('/ws')) {
      socket.destroy();
      return;
    }

    const targetUrl = new URL(`${FASTAPI_URL}${req.url}`);
    const requester = targetUrl.protocol === 'https:' ? https.request : http.request;
    const forwardHeaders: Record<string, string | string[]> = {};
    for (const [key, val] of Object.entries(req.headers)) {
      if (!val || key.toLowerCase() === 'host') continue;
      forwardHeaders[key] = val;
    }
    forwardHeaders.host = targetUrl.host;

    const proxyReq = requester(targetUrl, {
      method: 'GET',
      headers: forwardHeaders,
    });
    proxyReq.on('upgrade', (proxyRes, proxySocket, proxyHead) => {
      proxySocket.on('error', () => {});
      const headerLines = [`HTTP/1.1 101 ${proxyRes.statusMessage || 'Switching Protocols'}`];
      for (const [k, v] of Object.entries(proxyRes.headers)) {
        if (!v) continue;
        if (Array.isArray(v)) {
          for (const item of v) headerLines.push(`${k}: ${item}`);
        } else {
          headerLines.push(`${k}: ${v}`);
        }
      }
      socket.write(headerLines.join('\r\n') + '\r\n\r\n');
      if (proxyHead && proxyHead.length > 0) {
        socket.write(proxyHead);
      }
      if (head && head.length > 0) {
        proxySocket.write(head);
      }
      proxySocket.pipe(socket);
      socket.pipe(proxySocket);
    });
    proxyReq.on('response', (proxyRes) => {
      try {
        socket.write(`HTTP/1.1 ${proxyRes.statusCode || 403} ${proxyRes.statusMessage || 'Forbidden'}\r\nConnection: close\r\n\r\n`);
        socket.destroy();
      } catch {}
    });
    proxyReq.on('error', () => {
      try {
        socket.write('HTTP/1.1 502 Bad Gateway\r\n\r\n');
        socket.destroy();
      } catch {}
    });
    proxyReq.end();
  });

  server.listen(PORT, HOST, () => {
    console.log(`TREE GUARD Gateway running at http://${HOST}:${PORT} (Proxying API -> ${FASTAPI_URL})`);
  });
}

startGateway().catch((err) => {
  console.error('Failed to start TREE GUARD gateway:', err);
  process.exit(1);
});
