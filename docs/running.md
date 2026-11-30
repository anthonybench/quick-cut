# Running quick-cut

quick-cut runs as a single Docker container listening on port **8000**. It needs no internet
connection once the image is built, no GPU and no accounts. A machine with 2 GB of free RAM is plenty.

- [Quick start (any OS)](#quick-start-any-os)
- [macOS](#macos)
- [Windows](#windows)
- [Linux](#linux)
- [Shop PC with no internet](#shop-pc-with-no-internet)
- [Using it from other devices on your network](#using-it-from-other-devices-on-your-network)
- [Running without Docker](#running-without-docker)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)

---

## Quick start (any OS)

1. Install a Docker runtime for your OS (see the sections below).
2. Open a terminal (macOS: Terminal; Windows: PowerShell) in the `quick-cut` folder.
3. Run:

   ```bash
   docker compose up --build -d
   ```

4. Open <http://localhost:8000> in a browser.

To stop it:

```bash
docker compose down
```

The first build downloads the Python base image and libraries, which takes a few minutes. Later starts take
a few seconds. The container is set to `restart: unless-stopped`, so it comes back after a reboot whenever the
Docker runtime itself starts.

> Older Docker installs use `docker-compose` (with a hyphen) instead of `docker compose`. Either works.

---

## macOS

### Apple Silicon (M1/M2/M3/M4…) and Intel Macs

Both work with the same files. The base image (`python:3.12-slim`) and every dependency publish native
`arm64` and `amd64` builds, so Docker builds the right one for your Mac automatically. It does not run under
emulation.

**Option A: Docker Desktop (easiest)**

1. Download Docker Desktop for Mac from <https://www.docker.com/products/docker-desktop/>. Pick the
   *Apple Silicon* or *Intel* build to match your Mac (Apple menu → *About This Mac* → *Chip*/*Processor*).
2. Open Docker Desktop once and wait until it says *Engine running*.
3. Optional, so the app survives reboots: *Settings → General → Start Docker Desktop when you sign in*.
4. Follow the [quick start](#quick-start-any-os).

> Docker Desktop is free for personal use, education and small businesses. Larger companies need a paid
> subscription. Check Docker's current terms if this is for a business.

**Option B: Colima (free, no GUI)**

```bash
brew install colima docker docker-compose
colima start
docker compose up --build -d
```

Colima doesn't start on its own after a reboot. Run `colima start` again, or use
`brew services start colima`.

**Option C: OrbStack or Rancher Desktop.** Both provide the same `docker` commands and work the same way.

---

## Windows

### Windows 10 / 11 (x64)

1. **Enable WSL 2** (Docker Desktop's recommended backend). In an *Administrator* PowerShell:

   ```powershell
   wsl --install
   ```

   Reboot when asked. If WSL is already installed, `wsl --update` brings it current.

2. **Install Docker Desktop for Windows** from <https://www.docker.com/products/docker-desktop/>. Leave
   *Use WSL 2 instead of Hyper-V* checked during setup.
3. Start Docker Desktop and wait for *Engine running*. Optional: *Settings → General → Start Docker Desktop
   when you sign in*.
4. Open **PowerShell** in the `quick-cut` folder (in File Explorer, Shift + right-click the folder →
   *Open in Terminal* / *Open PowerShell window here*), then run:

   ```powershell
   docker compose up --build -d
   ```

5. Open <http://localhost:8000>.

**Hardware virtualization must be on.** If Docker Desktop complains that virtualization is disabled, enable
*Intel VT-x* / *AMD-V* (sometimes called *SVM*) in the PC's BIOS/UEFI setup.

**Windows 10/11 Home** works fine with the WSL 2 backend. Hyper-V is not required.

**Older or locked-down PCs:** if WSL 2 can't be enabled (some corporate images block it), Docker Desktop can
use the Hyper-V backend on Pro/Enterprise editions. On machines where neither is possible, use
[Running without Docker](#running-without-docker).

### Windows on ARM (Surface Pro X / Copilot+ PCs with Snapdragon)

Recent Docker Desktop releases support Windows on ARM. The image builds natively as `arm64`, the same as on
Apple Silicon. If your Docker Desktop version doesn't support ARM, use
[Running without Docker](#running-without-docker).

### Windows tips

- **Firewall prompt:** the first time the container starts, Windows may ask whether to allow Docker through
  the firewall. Allow *Private networks* if you want to use the app from other devices (see below).
  Otherwise you can decline; `localhost` still works.
- **Performance:** keep the `quick-cut` folder on the normal Windows drive. Building from a network share is
  slow and occasionally fails.
- **Line endings:** the project contains no shell scripts, so Git's CRLF conversion on Windows doesn't
  affect the build.

---

## Linux

Install Docker Engine and the Compose plugin from your distribution or from
<https://docs.docker.com/engine/install/>, then follow the [quick start](#quick-start-any-os). This works on
x86_64 and arm64, including a Raspberry Pi 4/5 running a 64-bit OS. 32-bit Raspberry Pi OS is not
supported, because the Python libraries don't publish 32-bit ARM builds.

To run without `sudo`, add your user to the `docker` group: `sudo usermod -aG docker $USER`, then log
out and back in.

---

## Shop PC with no internet

Build the image on a machine with internet, copy it over on a USB stick, and load it there.

**The CPU architecture must match.** An image built on an Apple Silicon Mac (`arm64`) won't run on a normal
Windows PC (`amd64`). Either build on the same kind of machine, or build for the target explicitly:

```bash
# On the connected machine, building for a typical Intel/AMD Windows or Linux PC:
docker buildx build --platform linux/amd64 -t quick-cut:latest --load .
docker save quick-cut:latest -o quick-cut.tar
```

Copy `quick-cut.tar` to the shop PC, then:

```bash
docker load -i quick-cut.tar
docker run -d --name quick-cut -p 8000:8000 --restart unless-stopped quick-cut:latest
```

Use `--platform linux/arm64` instead when the target is an Apple Silicon Mac, a Windows on ARM PC or a
Raspberry Pi.

---

## Using it from other devices on your network

By default the port is published on all network interfaces. Another computer, tablet or phone on the
same network can open `http://<host-ip>:8000`, where `<host-ip>` is the address of the machine running
Docker:

- macOS: *System Settings → Network → (your connection) → Details → IP address*, or run
  `ipconfig getifaddr en0`
- Windows: run `ipconfig` and look for *IPv4 Address*

This lets you run the container on an office machine and download files from a laptop next to the table.

**To keep it private to the host machine**, change the port line in `docker-compose.yml` to:

```yaml
    ports:
      - "127.0.0.1:8000:8000"
```

The app has no login. Don't expose it to the internet.

**To use a different port** (for example, if something already uses 8000), change only the left-hand number,
e.g. `"8080:8000"`, then open `http://localhost:8080`.

---

## Running without Docker

You need Python 3.11 – 3.13 (64-bit).

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use `--host 0.0.0.0` instead of `127.0.0.1` to allow other devices on the network.

---

## Updating

After pulling or copying in new source files:

```bash
docker compose up --build -d
```

This rebuilds the image and replaces the running container. Old images can be cleaned up with
`docker image prune`.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot connect to the Docker daemon` / `error during connect` | The Docker runtime isn't running. Start Docker Desktop (or `colima start`) and wait for it to finish starting. |
| `port is already allocated` / `address already in use` | Something else is on port 8000. Change the left-hand port in `docker-compose.yml` (see above). |
| `no matching manifest for ...` or `exec format error` | The image was built for a different CPU architecture. Rebuild on the target machine, or use `--platform` (see [Shop PC with no internet](#shop-pc-with-no-internet)). |
| Windows: *WSL 2 installation is incomplete* / *Virtualization not enabled* | Run `wsl --update` as Administrator. Enable VT-x / AMD-V in the BIOS. |
| Build fails downloading packages | The build needs internet access (PyPI and Docker Hub). On a corporate network, configure Docker Desktop's proxy under *Settings → Resources → Proxies*. |
| Page loads but processing errors on large photos | Very large uploads are limited to 25 MB. Images are downscaled to 1600 px on the long side automatically, so a smaller export of the same image gives the same result. |
| App not back after reboot | The container restarts only when the Docker runtime starts. Turn on *Start Docker Desktop when you sign in*, or `brew services start colima`. |

Check the container's status and logs:

```bash
docker compose ps
docker compose logs -f
```
