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

function startBackend() {
  const python = process.env.PYTHON || "python";
  const probe = spawnSync(python, ["--version"], { encoding: "utf8", shell: false });
  const probeText = `${probe.stdout || ""}${probe.stderr || ""}`.trim();
  if (probe.error || probe.status !== 0 || !/Python\s+\d+\.\d+/i.test(probeText)) {
    console.log("[backend] Python interpreter tidak ditemukan.");
    console.log("[backend] Install Python 3.10+ lalu jalankan: pip install -r backend/requirements.txt");
    console.log("[backend] Setelah itu jalankan ulang npm run dev, atau set env PYTHON ke path python.exe yang benar.");
    return null;
  }
  const args = ["-m", "uvicorn", "backend.main:app", "--host", HOST, "--port", String(BACKEND_PORT)];

  console.log(`[backend] Starting FastAPI at http://${HOST}:${BACKEND_PORT}`);
  const child = spawn(python, args, {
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
  const backendAlreadyRunning = await isPortOpen(BACKEND_PORT);

  if (backendAlreadyRunning) {
    console.log(`[backend] Reusing existing server at http://${HOST}:${BACKEND_PORT}`);
  } else {
    backendProcess = startBackend();
  }

  const frontendPort = await findAvailablePort(FRONTEND_PORT);
  if (frontendPort !== FRONTEND_PORT) {
    console.log(`[frontend] Port ${FRONTEND_PORT} is busy, using ${frontendPort} instead.`);
  }

  const frontendProcess = startFrontendServer(frontendPort);
  const ready = backendProcess === null ? false : await waitForBackend();
  if (backendProcess === null) {
    console.log("[backend] API tidak berjalan. Fitur scraper, upload, training, dan prediksi membutuhkan FastAPI di port 8000.");
  } else if (!ready) {
    console.log("[backend] Still booting. The app may need a little longer before data loads.");
  }

  const url = `http://${HOST}:${frontendPort}`;
  await waitForFrontend(frontendPort);
  openBrowser(url);
  console.log("[dev] Press Ctrl+C to stop the dev server.");

  const shutdown = () => {
    frontendProcess.kill();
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
