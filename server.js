const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = process.env.PORT || 3000;
const BACKEND_HOST = process.env.BACKEND_HOST || '127.0.0.1';
const BACKEND_PORT = Number(process.env.BACKEND_PORT || 5000);
const PUBLIC_DIR = path.join(__dirname, 'public');

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
};

function proxyToFlask(req, res) {
  const chunks = [];
  req.on('data', chunk => chunks.push(chunk));
  req.on('end', () => {
    const body = Buffer.concat(chunks);
    const headers = { ...req.headers, host: `${BACKEND_HOST}:${BACKEND_PORT}` };
    if (body.length > 0) {
      headers['content-length'] = Buffer.byteLength(body);
    }

    const proxyReq = http.request(
      {
        hostname: BACKEND_HOST,
        port: BACKEND_PORT,
        path: req.url,
        method: req.method,
        headers,
        timeout: 35000
      },
      proxyRes => {
        res.writeHead(proxyRes.statusCode || 200, proxyRes.headers);
        proxyRes.pipe(res);
      }
    );

    proxyReq.on('timeout', () => {
      proxyReq.destroy();
      if (!res.headersSent) {
        res.writeHead(504, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'Backend API request timed out.' }));
      }
    });

    proxyReq.on('error', err => {
      if (!res.headersSent) {
        res.writeHead(503, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({
          error: 'FarmEase Flask backend (port 5000) is offline. Start it with: python backend/app.py',
          detail: err.message
        }));
      }
    });

    if (body.length > 0) proxyReq.write(body);
    proxyReq.end();
  });
}

const server = http.createServer((req, res) => {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'SAMEORIGIN');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  // Forward all /api/* traffic to the Flask + SQLite backend
  if (req.url.startsWith('/api/')) {
    proxyToFlask(req, res);
    return;
  }

  // PPTX download endpoint
  if (req.url === '/FarmEase_CSP_Project_Review.pptx') {
    const pptxPath = path.join(__dirname, 'FarmEase_CSP_Project_Review.pptx');
    if (fs.existsSync(pptxPath)) {
      res.writeHead(200, {
        'Content-Type': MIME_TYPES['.pptx'],
        'Content-Disposition': 'attachment; filename="FarmEase_CSP_Project_Review.pptx"'
      });
      fs.createReadStream(pptxPath).pipe(res);
      return;
    }
  }

  // Clean routes for User Login & Admin Login pages
  const cleanUrl = req.url.split('?')[0];
  let requestedPath = cleanUrl === '/' ? 'index.html' : cleanUrl.replace(/^\/+/, '');
  if (cleanUrl === '/user-login') requestedPath = 'user-login.html';
  if (cleanUrl === '/admin-login') requestedPath = 'admin-login.html';

  let filePath = path.join(PUBLIC_DIR, requestedPath);

  if (!filePath.startsWith(PUBLIC_DIR)) {
    res.writeHead(403);
    res.end('Access Denied');
    return;
  }

  fs.stat(filePath, (err, stats) => {
    if (err || !stats.isFile()) {
      filePath = path.join(PUBLIC_DIR, 'index.html');
    }

    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_TYPES[ext] || 'application/octet-stream';

    fs.readFile(filePath, (readErr, content) => {
      if (readErr) {
        res.writeHead(500, { 'Content-Type': 'text/plain' });
        res.end('Internal Server Error');
      } else {
        res.writeHead(200, { 'Content-Type': contentType });
        res.end(content);
      }
    });
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`\n======================================================`);
  console.log(`🌾 FarmEase CSP Project Localhost Server is LIVE!`);
  console.log(`👉 Web UI URL: http://localhost:${PORT}`);
  console.log(`👉 Backend Proxy: http://${BACKEND_HOST}:${BACKEND_PORT}/api/*`);
  console.log(`======================================================\n`);
});
