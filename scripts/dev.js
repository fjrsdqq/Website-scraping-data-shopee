const { spawn, spawnSync } = require("child_process");
const net = require("net");
const path = require("path");

const ROOT_DIR = path.resolve(__dirname, "..");
const BACKEND_PORT = 8000;
const FRONTEND_PORT = Number(process.env.FRONTEND_PORT || 3000);
const HOST = "127.0.0.1";

function isPortOpen(port) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: HOST, port });
    socket.once("connect", () => {
      socket.destroy();
      resolve(true);
    });
    socket.once("error", () => resolve(false));
    socket.setTimeout(700, () => {
      socket.destroy();
      resolve(false);
    });
  });
}

function waitForBackend(timeoutMs = 90000) {
  const startedAt = Date.now();
  return new Promise((resolve) => {
    const check = async () => {
      if (await isPortOpen(BACKEND_PORT)) {
        resolve(true);
        return;
      }
      if (Date.now() - startedAt >= timeoutMs) {
        resolve(false);
        return;
      }
      setTimeout(check, 1000);
    };
    check();
  });
}

function waitForFrontend(port, timeoutMs = 90000) {
  const startedAt = Date.now();
  return new Promise((resolve) => {
    const check = async () => {
      if (await isPortOpen(port)) {
        resolve(true);
        return;
      }
      if (Date.now() - startedAt >= timeoutMs) {
        resolve(false);
        return;
      }
      setTimeout(check, 1000);
    };
    check();
  });
}

async function findAvailablePort(preferredPort) {
  for (let port = preferredPort; port < preferredPort + 20; port += 1) {
    if (!(await isPortOpen(port))) {
      return port;
    }
  }
  throw new Error(`No available frontend port found from ${preferredPort} to ${preferredPort + 19}`);
}

function commandVersion(command, args = ["--version"]) {
  const probe = spawnSync(command, args, { encoding: "utf8", shell: false });
  const probeText = `${probe.stdout || ""}${probe.stderr || ""}`.trim();
  return {
    ok: !probe.error && probe.status === 0 && /Python\s+\d+\.\d+/i.test(probeText),
    text: probeText
  };
}

function resolvePythonCommand() {
  const candidates = [];
  if (process.env.PYTHON) {
    candidates.push({ command: process.env.PYTHON, args: ["--version"], runArgsPrefix: [] });
  }
  if (process.platform === "win32") {
    candidates.push({ command: "py", args: ["-3", "--version"], runArgsPrefix: ["-3"] });
  }
  candidates.push(
    { command: "python3", args: ["--version"], runArgsPrefix: [] },
    { command: "python", args: ["--version"], runArgsPrefix: [] }
  );

  for (const candidate of candidates) {
    const result = commandVersion(candidate.command, candidate.args);
    if (result.ok) {
      return candidate;
    }
  }

  return null;
}

function startBackend() {
  const python = resolvePythonCommand();
  if (!python) {
    console.log("[backend] Python interpreter tidak ditemukan.");
    console.log("[backend] Install Python 3.10+ lalu jalankan: pip install -r backend/requirements.txt");
    console.log("[backend] Setelah itu jalankan ulang npm run dev. Script akan otomatis mencoba python3, python, atau py -3.");
    return null;
  }
  const args = [
    ...python.runArgsPrefix,
    "-m",
    "uvicorn",
    "backend.main:app",
    "--host",
    HOST,
    "--port",
    String(BACKEND_PORT)
  ];

  console.log(`[backend] Starting FastAPI at http://${HOST}:${BACKEND_PORT} using ${python.command}`);
  const child = spawn(python.command, args, {
    cwd: ROOT_DIR,
    stdio: "inherit",
    shell: false
  });

  child.on("exit", (code) => {
    if (code !== 0 && code !== null) {
      console.log(`[backend] Process exited with code ${code}`);
    }
  });

  return child;
}

function startFrontendServer(port) {
  const nextBin = path.join(ROOT_DIR, "node_modules", "next", "dist", "bin", "next");
  const args = [nextBin, "dev", "--hostname", HOST, "--port", String(port)];

  console.log(`[frontend] Starting Next.js at http://${HOST}:${port}`);
  const child = spawn(process.execPath, args, {
    cwd: ROOT_DIR,
    stdio: "inherit",
    shell: false
  });

  child.on("exit", (code) => {
    if (code !== 0 && code !== null) {
      console.log(`[frontend] Process exited with code ${code}`);
    }
  });

  return child;
}

function openBrowser(url) {
  const command = process.platform === "win32"
    ? ["cmd", ["/c", "start", "", url]]
    : process.platform === "darwin"
      ? ["open", [url]]
      : ["xdg-open", [url]];

  spawn(command[0], command[1], {
    detached: true,
    stdio: "ignore",
    shell: false
  }).unref();
}

async function main() {
  let backendProcess = null;
  let frontendProcess = null;
  const backendAlreadyRunning = await isPortOpen(BACKEND_PORT);

  if (backendAlreadyRunning) {
    console.log(`[backend] Reusing existing server at http://${HOST}:${BACKEND_PORT}`);
  } else {
    backendProcess = startBackend();
  }

  const frontendAlreadyRunning = await isPortOpen(FRONTEND_PORT);
  let frontendPort = FRONTEND_PORT;
  if (frontendAlreadyRunning) {
    console.log(`[frontend] Reusing existing server at http://${HOST}:${FRONTEND_PORT}`);
  } else {
    frontendPort = await findAvailablePort(FRONTEND_PORT);
    if (frontendPort !== FRONTEND_PORT) {
      console.log(`[frontend] Port ${FRONTEND_PORT} is busy, using ${frontendPort} instead.`);
    }
    frontendProcess = startFrontendServer(frontendPort);
  }

  const backendReady = backendAlreadyRunning || (backendProcess !== null && await waitForBackend());
  if (!backendReady) {
    console.log("[backend] API tidak berjalan. Fitur scraper, upload, training, dan prediksi membutuhkan FastAPI di port 8000.");
  }

  const url = `http://${HOST}:${frontendPort}`;
  if (!frontendAlreadyRunning) {
    await waitForFrontend(frontendPort);
  }
  openBrowser(url);
  console.log(`[dev] Frontend: ${url}`);
  console.log(`[dev] Backend:  http://${HOST}:${BACKEND_PORT}`);
  console.log("[dev] Press Ctrl+C to stop the dev server.");

  const shutdown = () => {
    if (frontendProcess) {
      frontendProcess.kill();
    }
    if (backendProcess) {
      backendProcess.kill();
    }
    process.exit(0);
  };

  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

main().catch((err) => {
  console.error("[dev] Failed to start:", err.message);
  process.exit(1);
});
